from myhdl import *
from functions.function_ids import functionId
from interface_axi4s import Axi4sInterface
from component_axi4s_skidbuf import axi4s_skidbuf
from component_axi4s_switch import axi4s_switch
from component_axi4s_last_escaper import axi4s_last_escaper
from component_axi4s_last_deescaper import axi4s_last_deescaper

t_Cmd = enum('C_IDLE', 'C_DRAIN', 'C_WAIT', 'C_REPLY', 'C_BROADCAST')
t_State = enum('S_BOOT', 'S_IDLE', 'S_TX', 'S_STREAM', 'S_RX',
               'S_JOB', 'S_EXT', 'S_EXT0', 'S_EXT1', 'S_PJ1', 'S_EJ1', 'S_POLL', 'S_POLL2', 'S_EXT2',
               'S_START1', 'S_ERASE1', 'S_REC', 'S_STOPPED', 'S_RP1', 'S_RP2')
t_Job = enum('J_READ', 'J_PROGRAM', 'J_ERASE')
t_Sink = enum('K_DROP', 'K_RX', 'K_INJECT')

MARKER = 0x4D414332                                 # 'MAC2'
ESC, END = 0xC0, 0x03                               # as on the UART
CMD_START, CMD_STOP, CMD_STATUS, CMD_ERASE, CMD_REPLAY = 1, 2, 3, 4, 5

# Start-up macro: records the requests that enter the function chain into the SPI flash
# and replays them at boot. Requests to it are one byte: 1 start (erases the macro sector,
# then records), 2 stop (writes the header), 3 status, 4 erase, 5 replay (now). Reply: [0]
# when done, [1] when refused (busy, or no flash); status: [0, flags, bytes (32 bits),
# frames (16), timeouts (16)], flags bit 0 recording, 1 replaying, 2 sector full, 3 a
# recording in the flash, 4 the last replay found a bad header, 5 no flash. Broadcast
# reply: [id], then [id, sector address], 32 bits each; the address is 0 without a flash.
# tap: the frames that enter the chain while recording (from an axi4s_switch); frames to
# the addresses in excluded are not recorded. The others go through axi4s_last_escaper
# (esc C0, end 03, as on the UART) straight into the flash, a page per program request:
# the request waits for the next byte, and ends at the page end, or between frames with
# an FF byte (which programs nothing; the next frame goes on at the same address). The sector at base holds a header (marker, length of the
# stream, 32 bits each; written last, on stop), then from base + 256 the stream. When the
# sector is full, the rest is dropped and the length ends at the last whole frame. Replay
# reads the stream in one request through axi4s_last_deescaper into inject; after each
# frame it waits for a reply on replies (taken and dropped), or timeout clocks.
# rec: high while recording, the switch's toB. sector: the bytes used (less in tests).
# si, so: requests to and replies from the SPI flash function (shared with the chain
# through axi4s_reply_merge). Reads take 4-byte addresses (13); the flash has no 4-byte
# program or erase, so for 02 and D8 the extended address register is set to 0 when it is
# not, and then restored. At boot the recording is replayed unless skip is high or
# flash_size is 0.
@block
def function_macro(reset, clk, i, o, tap, inject, replies, si, so, flash_size, skip, rec,
                   excluded, base=0x0F00000, timeout=125000000, sector=0x10000):
    if len(i.data) != 8:
        raise ValueError("function_macro: the bus must be 8 bits wide, got %d" % len(i.data))
    if base % 0x10000 or base + 0x10000 > 1 << 24 or sector % 256 or not 512 <= sector <= 0x10000:
        raise ValueError("function_macro: base %X must be a 64 KB sector below 16 MB, sector %X "
                         "a multiple of 256 from 512 to 64 KB" % (base, sector))
    entries = base + 256                            # where the stream starts
    sectorEnd = base + sector
    mask = sum(1 << a for a in excluded)
    excludedMask = Signal(intbv(mask)[256:])
    myFunctionId = Signal(intbv(functionId['macro'])[32:])
    esc = Signal(intbv(ESC)[8:])
    escEnd = Signal(intbv(END)[8:])

    # recording: tap -> skid buffer -> drop excluded frames -> escaper -> stream
    tapB, kept, dropped, stream = [Axi4sInterface(8) for _ in range(4)]
    keep = Signal(False)
    drop = Signal(False)
    tap_skidbuf = axi4s_skidbuf(reset, clk, tap, tapB)
    drop_switch = axi4s_switch(reset, clk, tapB, kept, dropped, keep, drop)
    escaper = axi4s_last_escaper(reset, clk, kept, stream, esc, escEnd)
    # replay: read data -> deescaper -> gate (one frame, then its reply) -> skid buffer -> inject
    readData, deesc, gated = [Axi4sInterface(8) for _ in range(3)]
    frameError = Signal(False)
    deescaper = axi4s_last_deescaper(reset, clk, readData, deesc, frameError, esc, escEnd)
    inject_skidbuf = axi4s_skidbuf(reset, clk, gated, inject)

    cState = Signal(t_Cmd.C_IDLE)
    cmd = Signal(intbv(0)[3:])                      # to the engine; it clears it when taken
    engDone = Signal(False)
    reply = Signal(intbv(0)[80:])                   # reply bytes, lowest first
    nReply = Signal(intbv(0, min=0, max=11))
    info = Signal(intbv(0)[64:])
    nBc = Signal(intbv(0, min=0, max=9))

    state = Signal(t_State.S_BOOT)
    rxRet = Signal(t_State.S_IDLE)                  # where S_RX goes when the reply ends
    jobRet = Signal(t_State.S_IDLE)                 # where a flash job returns
    boot = Signal(intbv(0, min=0, max=16))
    skip1 = Signal(False)
    skip2 = Signal(False)
    noFlash = Signal(False)
    # request to the flash function: [n, 16 bits][command bytes][header bytes or the stream]
    txN = Signal(intbv(0)[16:])
    txCmd = Signal(modbv(0)[40:])                   # command byte, then up to 4 address bytes
    txCmdLen = Signal(intbv(0, min=0, max=6))
    txRemain = Signal(intbv(0, min=0, max=16))      # bytes after this one, before the stream
    txMore = Signal(False)                          # the stream follows (S_STREAM)
    txPos = Signal(intbv(0, min=0, max=3))
    header = Signal(modbv(0)[64:])                  # header bytes, highest first
    sink = Signal(t_Sink.K_DROP)
    rxFirst = Signal(False)
    rx = Signal(modbv(0)[64:])                      # received bytes, the last in the low byte
    # flash jobs
    job = Signal(t_Job.J_READ)
    jobAddr = Signal(intbv(0)[24:])
    jobN = Signal(intbv(0)[16:])
    jobSink = Signal(t_Sink.K_DROP)
    jobHeader = Signal(False)                       # program the header, else the stream
    ext = Signal(intbv(0)[8:])                      # the extended address register, restored after
    # recording
    recording = Signal(False)
    full = Signal(False)
    stored = Signal(False)
    bad = Signal(False)
    tapBusy = Signal(False)                         # a frame has started on tapB
    busy = Signal(False)                            # a recorded frame is not all in the stream yet
    keptEnd = Signal(False)                         # the last word of a kept frame goes in now
    streamReady = Signal(False)
    recAddr = Signal(intbv(entries)[24:])
    lastEnd = Signal(intbv(entries)[24:])           # after the last whole frame
    recLen = Signal(intbv(0)[24:])                  # lastEnd - entries
    frames = Signal(modbv(0)[16:])
    # replay
    replaying = Signal(False)
    waiting = Signal(False)                         # a frame is sent; waiting for its reply
    got = Signal(False)
    timer = Signal(intbv(0, min=0, max=timeout + 1))
    timeouts = Signal(modbv(0)[16:])
    # outputs and their copies; VHDL cannot read out ports
    oValid = Signal(False)
    oData = Signal(intbv(0)[8:])
    oLast = Signal(False)
    siValid = Signal(False)
    siData = Signal(intbv(0)[8:])
    siLast = Signal(False)
    oFree = Signal(False)
    siFree = Signal(False)
    iReady = Signal(False)
    soReady = Signal(False)

    @always_comb
    def comb():
        oFree.next = o.ready or not oValid
        siFree.next = si.ready or not siValid
        iReady.next = cState == t_Cmd.C_IDLE or cState == t_Cmd.C_DRAIN
        keep.next = not excludedMask[tapB.data]
        drop.next = excludedMask[tapB.data]
        busy.next = tapBusy or tapB.valid
        keptEnd.next = kept.valid and kept.ready and kept.last
        streamReady.next = (state == t_State.S_STREAM and siFree) or (state == t_State.S_REC and full)
        recLen.next = lastEnd - entries
        readData.valid.next = state == t_State.S_RX and sink == t_Sink.K_INJECT and not rxFirst and so.valid
        if state != t_State.S_RX:
            soReady.next = 0
        elif rxFirst or sink != t_Sink.K_INJECT:
            soReady.next = 1
        else:
            soReady.next = readData.ready

    @always_comb
    def gate():
        gated.valid.next = deesc.valid and not waiting
        deesc.ready.next = gated.ready and not waiting
        gated.data.next = deesc.data
        gated.last.next = deesc.last

    @always_comb
    def out_copy():
        i.ready.next = iReady
        o.valid.next = oValid
        o.data.next = oData
        o.last.next = oLast
        dropped.ready.next = 1
        stream.ready.next = streamReady
        si.valid.next = siValid
        si.data.next = siData
        si.last.next = siLast
        so.ready.next = soReady
        readData.data.next = so.data
        readData.last.next = so.last
        replies.ready.next = 1
        rec.next = recording

    @always_seq(clk.posedge, reset=reset)
    def logic():
        if oValid and o.ready:
            oValid.next = 0
        if siValid and si.ready:
            siValid.next = 0
        if tapB.valid and tapB.ready:
            tapBusy.next = not tapB.last

        # ---- replay: after each frame, wait for its reply or timeout clocks
        if replies.valid and replies.last:
            got.next = 1
        if deesc.valid and deesc.ready and deesc.last:
            waiting.next = 1
            got.next = 0
            timer.next = 0
        elif waiting:
            if got or timer == timeout:
                if not got:
                    timeouts.next = timeouts + 1
                waiting.next = 0
            else:
                timer.next = timer + 1

        # ---- requests to the macro function
        if cState == t_Cmd.C_IDLE:
            if i.valid:
                nReply.next = 1
                reply.next = 1
                if not i.last:
                    cState.next = t_Cmd.C_DRAIN
                elif i.data == 0xFF:
                    nBc.next = 0
                    cState.next = t_Cmd.C_BROADCAST
                elif i.data == CMD_STATUS:
                    reply.next = concat(timeouts, frames, intbv(0)[8:], recLen, intbv(0)[2:],
                                        noFlash, bad, stored, full, replaying, recording, intbv(0)[8:])
                    nReply.next = 10
                    cState.next = t_Cmd.C_REPLY
                elif noFlash:
                    cState.next = t_Cmd.C_REPLY
                elif i.data == CMD_STOP:
                    if recording:
                        cmd.next = CMD_STOP
                        cState.next = t_Cmd.C_WAIT
                    else:
                        cState.next = t_Cmd.C_REPLY
                elif i.data == CMD_START or i.data == CMD_ERASE or i.data == CMD_REPLAY:
                    if state == t_State.S_IDLE and cmd == 0:
                        cmd.next = i.data
                        if i.data == CMD_REPLAY:
                            reply.next = 0
                            cState.next = t_Cmd.C_REPLY
                        else:
                            cState.next = t_Cmd.C_WAIT
                    else:
                        cState.next = t_Cmd.C_REPLY
                else:
                    cState.next = t_Cmd.C_REPLY

        elif cState == t_Cmd.C_DRAIN:
            if i.valid and i.last:
                cState.next = t_Cmd.C_REPLY

        elif cState == t_Cmd.C_WAIT:
            if engDone:
                engDone.next = 0
                reply.next = 0
                nReply.next = 1
                cState.next = t_Cmd.C_REPLY

        elif cState == t_Cmd.C_REPLY:
            if oFree:
                oValid.next = 1
                oData.next = reply[8:0]
                reply.next = reply >> 8
                oLast.next = nReply == 1
                nReply.next = nReply - 1
                if nReply == 1:
                    cState.next = t_Cmd.C_IDLE

        elif cState == t_Cmd.C_BROADCAST:
            # [id], then [id, sector address]
            if oFree:
                oValid.next = 1
                if nBc == 0:
                    oData.next = myFunctionId[8:0]
                    oLast.next = 1
                    if noFlash:
                        info.next = concat(intbv(0)[32:], myFunctionId)
                    else:
                        info.next = concat(intbv(base)[32:], myFunctionId)
                else:
                    oData.next = info[8:0]
                    info.next = info >> 8
                    oLast.next = nBc == 8
                if nBc == 8:
                    cState.next = t_Cmd.C_IDLE
                else:
                    nBc.next = nBc + 1

        # ---- the engine
        if state == t_State.S_BOOT:
            skip1.next = skip
            skip2.next = skip1
            noFlash.next = flash_size == 0
            if boot == 15:
                if flash_size != 0 and not skip2:
                    replaying.next = 1
                    bad.next = 0
                    job.next = t_Job.J_READ
                    jobAddr.next = base
                    jobN.next = 8
                    jobSink.next = t_Sink.K_RX
                    jobRet.next = t_State.S_RP1
                    state.next = t_State.S_JOB
                else:
                    state.next = t_State.S_IDLE
            else:
                boot.next = boot + 1

        elif state == t_State.S_IDLE:
            if cmd == CMD_START or cmd == CMD_ERASE:
                job.next = t_Job.J_ERASE
                jobAddr.next = base
                if cmd == CMD_START:
                    jobRet.next = t_State.S_START1
                else:
                    jobRet.next = t_State.S_ERASE1
                cmd.next = 0
                state.next = t_State.S_JOB
            elif cmd == CMD_REPLAY:
                cmd.next = 0
                replaying.next = 1
                bad.next = 0
                timeouts.next = 0
                job.next = t_Job.J_READ
                jobAddr.next = base
                jobN.next = 8
                jobSink.next = t_Sink.K_RX
                jobRet.next = t_State.S_RP1
                state.next = t_State.S_JOB

        # -- one request to the flash function: the count, the command, the header; then the
        # stream (S_STREAM) or the reply (S_RX)
        elif state == t_State.S_TX:
            if siFree:
                siValid.next = 1
                siLast.next = txRemain == 0 and not txMore
                if txRemain != 0:
                    txRemain.next = txRemain - 1
                if txPos == 0:
                    siData.next = txN[8:0]
                    txPos.next = 1
                elif txPos == 1:
                    siData.next = txN[16:8]
                    txPos.next = 2
                elif txCmdLen != 0:
                    siData.next = txCmd[40:32]
                    txCmd.next = txCmd << 8
                    txCmdLen.next = txCmdLen - 1
                else:
                    siData.next = header[64:56]
                    header.next = header << 8
                if txRemain == 0:
                    if txMore:
                        txMore.next = 0
                        state.next = t_State.S_STREAM
                    else:
                        rxFirst.next = 1
                        state.next = t_State.S_RX

        elif state == t_State.S_STREAM:
            # recorded bytes into the open page, until its end or the end of the frame; an FF
            # (which programs nothing) closes it between frames, so the flash is free for others
            if siFree:
                if stream.valid:
                    siValid.next = 1
                    siData.next = stream.data
                    siLast.next = recAddr[8:0] == 255
                    recAddr.next = recAddr + 1
                    if keptEnd:
                        lastEnd.next = recAddr + 1
                        frames.next = frames + 1
                    if recAddr[8:0] == 255:
                        rxFirst.next = 1
                        state.next = t_State.S_RX
                elif not busy:
                    siValid.next = 1
                    siData.next = 0xFF
                    siLast.next = 1
                    rxFirst.next = 1
                    state.next = t_State.S_RX

        elif state == t_State.S_RX:
            if so.valid and soReady:
                rxFirst.next = 0
                if not rxFirst and sink == t_Sink.K_RX:
                    rx.next = concat(rx[56:0], so.data)
                if so.last:
                    state.next = rxRet

        # -- a flash job: read (13, a 4-byte address); or program (02) or erase (D8) and wait
        # until done, with the extended address register set to 0 for it and then restored
        # (the flash has no 4-byte program or erase)
        elif state == t_State.S_JOB:
            txPos.next = 0
            if job == t_Job.J_READ:
                txN.next = jobN
                txCmd.next = concat(intbv(0x13)[8:], intbv(0)[8:], jobAddr)
                txCmdLen.next = 5
                txRemain.next = 6
                sink.next = jobSink
                rxRet.next = jobRet
            else:
                txN.next = 1
                txCmd.next = 0xC800000000
                txCmdLen.next = 1
                txRemain.next = 2
                sink.next = t_Sink.K_RX
                rxRet.next = t_State.S_EXT
            state.next = t_State.S_TX

        elif state == t_State.S_EXT:
            # write enable, for C5 if the register is not 0, else for the program or erase
            ext.next = rx[8:0]
            txN.next = 0
            txCmd.next = 0x0600000000
            txCmdLen.next = 1
            txRemain.next = 2
            txPos.next = 0
            sink.next = t_Sink.K_DROP
            if rx[8:0] != 0:
                rxRet.next = t_State.S_EXT0
            elif job == t_Job.J_PROGRAM:
                rxRet.next = t_State.S_PJ1
            else:
                rxRet.next = t_State.S_EJ1
            state.next = t_State.S_TX

        elif state == t_State.S_EXT0:
            txCmd.next = 0xC500000000
            txCmdLen.next = 2
            txRemain.next = 3
            txPos.next = 0
            rxRet.next = t_State.S_EXT1
            state.next = t_State.S_TX

        elif state == t_State.S_EXT1:
            txCmd.next = 0x0600000000
            txCmdLen.next = 1
            txRemain.next = 2
            txPos.next = 0
            if job == t_Job.J_PROGRAM:
                rxRet.next = t_State.S_PJ1
            else:
                rxRet.next = t_State.S_EJ1
            state.next = t_State.S_TX

        elif state == t_State.S_PJ1:
            txN.next = 0
            txCmd.next = concat(intbv(0x02)[8:], jobAddr, intbv(0)[8:])
            txCmdLen.next = 4
            if jobHeader:
                txRemain.next = 13
            else:
                txRemain.next = 5
                txMore.next = 1
            txPos.next = 0
            sink.next = t_Sink.K_DROP
            rxRet.next = t_State.S_POLL
            state.next = t_State.S_TX

        elif state == t_State.S_EJ1:
            txN.next = 0
            txCmd.next = concat(intbv(0xD8)[8:], jobAddr, intbv(0)[8:])
            txCmdLen.next = 4
            txRemain.next = 5
            txPos.next = 0
            sink.next = t_Sink.K_DROP
            rxRet.next = t_State.S_POLL
            state.next = t_State.S_TX

        elif state == t_State.S_POLL:
            txN.next = 1
            txCmd.next = 0x0500000000
            txCmdLen.next = 1
            txRemain.next = 2
            txPos.next = 0
            sink.next = t_Sink.K_RX
            rxRet.next = t_State.S_POLL2
            state.next = t_State.S_TX

        elif state == t_State.S_POLL2:
            if rx[0]:
                state.next = t_State.S_POLL
            elif ext != 0:
                txN.next = 0
                txCmd.next = 0x0600000000
                txCmdLen.next = 1
                txRemain.next = 2
                txPos.next = 0
                sink.next = t_Sink.K_DROP
                rxRet.next = t_State.S_EXT2
                state.next = t_State.S_TX
            else:
                state.next = jobRet

        elif state == t_State.S_EXT2:
            txCmd.next = concat(intbv(0xC5)[8:], ext, intbv(0)[24:])
            txCmdLen.next = 2
            txRemain.next = 3
            txPos.next = 0
            rxRet.next = jobRet
            state.next = t_State.S_TX

        # -- start and erase
        elif state == t_State.S_START1:
            recAddr.next = entries
            lastEnd.next = entries
            full.next = 0
            frames.next = 0
            stored.next = 0
            recording.next = 1
            engDone.next = 1
            state.next = t_State.S_REC

        elif state == t_State.S_ERASE1:
            stored.next = 0
            engDone.next = 1
            state.next = t_State.S_IDLE

        # -- recording, between pages: open a page for the next byte; when the sector is full
        # the bytes are dropped (streamReady); on stop, once the last frame is in, the header
        elif state == t_State.S_REC:
            if cmd == CMD_STOP and recording:
                recording.next = 0
            elif cmd == CMD_STOP and not busy and not stream.valid:
                cmd.next = 0
                header.next = concat(intbv(MARKER)[32:], intbv(0)[8:], recLen)
                job.next = t_Job.J_PROGRAM
                jobAddr.next = base
                jobHeader.next = 1
                jobRet.next = t_State.S_STOPPED
                state.next = t_State.S_JOB
            elif stream.valid and not full:
                if recAddr == sectorEnd:
                    full.next = 1
                else:
                    job.next = t_Job.J_PROGRAM
                    jobAddr.next = recAddr
                    jobHeader.next = 0
                    jobRet.next = t_State.S_REC
                    state.next = t_State.S_JOB

        elif state == t_State.S_STOPPED:
            stored.next = 1
            engDone.next = 1
            state.next = t_State.S_IDLE

        # -- replay: check the header, then read the stream into the deescaper in one request
        elif state == t_State.S_RP1:
            if rx[64:32] == MARKER and rx[32:0] <= sector - 256:
                stored.next = 1
                if rx[32:0] != 0:
                    job.next = t_Job.J_READ
                    jobAddr.next = entries
                    jobN.next = rx[16:0]
                    jobSink.next = t_Sink.K_INJECT
                    jobRet.next = t_State.S_RP2
                    state.next = t_State.S_JOB
                else:
                    state.next = t_State.S_RP2
            else:
                bad.next = rx[64:32] == MARKER
                stored.next = 0
                replaying.next = 0
                state.next = t_State.S_IDLE

        elif state == t_State.S_RP2:
            # the last frame is out and answered
            if not waiting and not deesc.valid and not gated.valid:
                replaying.next = 0
                state.next = t_State.S_IDLE

    return (tap_skidbuf, drop_switch, escaper, deescaper, inject_skidbuf,
            comb, gate, out_copy, logic)
