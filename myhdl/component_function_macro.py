from myhdl import *
from functions.function_ids import functionId
from interface_axi4s import Axi4sInterface
from component_axi4s_unpacker import axi4s_unpacker
from component_axi4s_packer import axi4s_packer
from component_axi4s_switch import axi4s_switch
from component_axi4s_merge import axi4s_merge
from component_axi4s_connect import axi4s_connect
from component_axi4s_drop import axi4s_drop
from component_axi4s_skidbuf import axi4s_skidbuf
from component_axi4s_prepender import axi4s_prepender
from component_axi4s_pop_head_until import axi4s_pop_head_until
from component_axi4s_last_escaper import axi4s_last_escaper
from component_axi4s_last_deescaper import axi4s_last_deescaper

t_Cmd = enum('C_IDLE', 'C_BC_ID', 'C_STATUS', 'C_RESPOND')
t_Replay = enum('R_BOOT', 'R_REQ', 'R_WAIT', 'R_DRAIN', 'R_IDLE')

ESC, END = 0xC0, 0x03                               # as on the UART
CMD_RECORD, CMD_STOP = 1, 2
WRITE, READ = 2, 1                                  # function_flash ops
CHUNK = 256                                         # bytes per replay read
CHUNK_LO, CHUNK_HI = CHUNK & 0xFF, CHUNK >> 8

# Start-up macro: records the requests that enter the function chain into the flash and
# replays them at boot. The PC erases the flash first, through the flash function.
# Request: one 32-bit word, 1 record, 2 stop (others only ask). Reply: two 32-bit words,
# the bytes recorded, and flags: bit 0 recording (until the last frame is written, after
# stop), 1 replaying. Broadcast reply: the function id, then the id and the start
# address (0 without a flash). Other frames are dropped without reply.
# Record: the requests pass through, from chainIn to chainOut (an axi4s_switch); while
# recording, the frames to addresses not in excluded (nor FF) are also copied, escaped
# (axi4s_last_escaper: esc C0, end 03, as on the UART), and each is written to the flash
# at the next address: axi4s_prepender puts a write header before it.
# Replay: at boot, unless skip is high or flash_size is 0, the flash is read from base,
# CHUNK bytes a request, through axi4s_last_deescaper into inject, until a frame starts
# with FF (the erased flash after the recording); that frame and the rest are dropped.
# The replies to the replayed frames (replies) are dropped.
# flashReq, flashRep: requests to and replies from function_flash, shared with the chain:
# an axi4s_merge takes flashReq, an axi4s_switch sends a reply to flashRep while toMacro
# is high. toMacro rises when the flash takes the first word of a request from the macro
# (it takes one only when the last is answered) and falls after its reply.
@block
def function_macro(reset, clk, i, o, chainIn, chainOut, inject, replies, flashReq, flashRep, toMacro,
                   flash_size, skip, excluded, base=0x0F00000):
    bw = len(i.data)
    hww = 32
    if bw != 8:
        raise ValueError("function_macro: the bus must be 8 bits wide, got %d" % bw)
    excludedMask = Signal(intbv(sum(1 << a for a in set(excluded) | {0xFF}))[256:])
    myFunctionId = Signal(intbv(functionId['macro'])[hww:])
    baseWord = Signal(intbv(base)[hww:])
    esc = Signal(intbv(ESC)[8:])
    escEnd = Signal(intbv(END)[8:])
    requestWords = hww // bw

    # the interface: unpacker -> command -> packer
    outWords = Signal(intbv(0)[hww:])
    outValid = Signal(False)
    outReady = Signal(False)
    nWords = Signal(intbv(0, min=0, max=requestWords + 1))
    tooLong = Signal(False)
    inWords = Signal(intbv(0)[2 * hww:])
    inValid = Signal(False)
    inReady = Signal(False)
    txOne = Signal(False)
    cState = Signal(t_Cmd.C_IDLE)
    i_unpacker = axi4s_unpacker(reset, clk, i, outWords, outValid, outReady, nWords, tooLong)
    i_packer = axi4s_packer(reset, clk, o, inWords, inValid, inReady, txOne)

    # record: chainIn -> switch -> chainOut, and while recording tap -> escaper ->
    # prepender (write header) -> writes
    tap, escaped, writes = Axi4sInterface(8), Axi4sInterface(8), Axi4sInterface(8)
    toChain = Signal(True)
    toTap = Signal(False)
    writeHeader = Signal(intbv(0)[56:])             # op, address, n (unused), lowest byte first
    rec_switch = axi4s_switch(reset, clk, chainIn, chainOut, tap, toChain, toTap)
    escaper = axi4s_last_escaper(reset, clk, tap, escaped, esc, escEnd)
    prepender = axi4s_prepender(reset, clk, escaped, writes, writeHeader)
    # requests to the flash: writes and replay reads
    reads, req = Axi4sInterface(8), Axi4sInterface(8)
    req_merge = axi4s_merge(reset, clk, writes, reads, req)
    req_out = axi4s_connect(req, flashReq)
    # replies: while replaying, drop the leading 0 -> deescaper -> drop from the frame
    # that starts with FF -> skid buffer -> inject; else (write replies) dropped
    rep, chunk, data, deesc, replay, writeRep = [Axi4sInterface(8) for _ in range(6)]
    notReplaying = Signal(True)
    replaying = Signal(False)
    frameError = Signal(False)
    rep_in = axi4s_connect(flashRep, rep)
    rep_switch = axi4s_switch(reset, clk, rep, chunk, writeRep, replaying, notReplaying)
    write_rep_drop = axi4s_drop(writeRep)
    zero = Signal(intbv(0)[8:])
    pop_zero = axi4s_pop_head_until(reset, clk, chunk, data, zero)
    deescaper = axi4s_last_deescaper(reset, clk, data, deesc, frameError, esc, escEnd)
    inject_skidbuf = axi4s_skidbuf(reset, clk, replay, inject)
    replies_drop = axi4s_drop(replies)
    frameStart = Signal(True)                       # the next deescaped word starts a frame
    ended = Signal(False)                           # a frame started with FF
    drop = Signal(False)

    noFlash = Signal(False)
    recording = Signal(False)
    recBusy = Signal(False)                         # recording, or frames not yet written
    pointer = Signal(modbv(base)[32:])              # where the next escaped byte goes
    recLen = Signal(intbv(0)[32:])                  # pointer - base
    tapBusy = Signal(False)                         # a frame has started on tap
    framesIn = Signal(modbv(0)[4:])                 # frames copied to tap
    framesDone = Signal(modbv(0)[4:])               # write replies
    rState = Signal(t_Replay.R_BOOT)
    boot = Signal(intbv(0, min=0, max=4))
    skip1 = Signal(False)
    skip2 = Signal(False)
    readAddr = Signal(modbv(0)[32:])
    readIdx = Signal(intbv(0, min=0, max=8))
    readByte = Signal(intbv(0)[8:])                 # byte readIdx of the read request
    readsData = Signal(intbv(0)[8:])
    readsValid = Signal(False)
    readsLast = Signal(False)
    reqFirst = Signal(True)                         # the next word on req starts a request
    toMacroR = Signal(False)                        # copy of toMacro; VHDL cannot read out ports

    @always_comb
    def comb():
        toTap.next = recording and not excludedMask[chainIn.data]
        writeHeader.next = concat(intbv(0)[16:], pointer, intbv(WRITE)[8:])
        notReplaying.next = not replaying
        drop.next = ended or (frameStart and deesc.data == 0xFF)
        replay.valid.next = deesc.valid and not drop
        replay.data.next = deesc.data
        replay.last.next = deesc.last
        deesc.ready.next = replay.ready or drop
        recBusy.next = recording or tapBusy or tap.valid or framesIn != framesDone
        noFlash.next = flash_size == 0
        recLen.next = pointer - base
        reads.valid.next = readsValid
        reads.data.next = readsData
        reads.last.next = readsLast
        toMacro.next = toMacroR

    @always_comb
    def read_byte():
        # [1][readAddr][CHUNK], lowest byte first
        if readIdx == 0:
            readByte.next = READ
        elif readIdx == 1:
            readByte.next = readAddr[8:0]
        elif readIdx == 2:
            readByte.next = readAddr[16:8]
        elif readIdx == 3:
            readByte.next = readAddr[24:16]
        elif readIdx == 4:
            readByte.next = readAddr[32:24]
        elif readIdx == 5:
            readByte.next = CHUNK_LO
        else:
            readByte.next = CHUNK_HI

    @always_seq(clk.posedge, reset=reset)
    def logic():
        outReady.next = 0
        if tap.valid and tap.ready:
            tapBusy.next = not tap.last
            if tap.last:
                framesIn.next = framesIn + 1
        if writeRep.valid and writeRep.ready and writeRep.last:
            framesDone.next = framesDone + 1
        if escaped.valid and escaped.ready:
            pointer.next = pointer + 1
        # toMacro: from the first word of a request from the macro to the end of its reply
        if req.valid and req.ready:
            reqFirst.next = req.last
            if reqFirst:
                toMacroR.next = 1
        if rep.valid and rep.ready and rep.last:
            toMacroR.next = 0

        # ---- requests to the macro function
        if cState == t_Cmd.C_IDLE:
            if outValid:
                outReady.next = 1
                if nWords == 1 and outWords[bw:0] == 0xFF:
                    inWords.next[bw:0] = myFunctionId[bw:0]
                    txOne.next = 1
                    inValid.next = 1
                    cState.next = t_Cmd.C_BC_ID
                elif nWords == requestWords and not tooLong:
                    if outWords == CMD_RECORD and not recBusy and not replaying and not noFlash:
                        pointer.next = base
                        recording.next = 1
                    elif outWords == CMD_STOP:
                        recording.next = 0
                    cState.next = t_Cmd.C_STATUS

        elif cState == t_Cmd.C_BC_ID:
            if inReady:
                # id frame taken; send the id and the start address
                inWords.next[hww:0] = myFunctionId
                if noFlash:
                    inWords.next[2 * hww:hww] = 0
                else:
                    inWords.next[2 * hww:hww] = baseWord
                txOne.next = 0
                cState.next = t_Cmd.C_RESPOND

        elif cState == t_Cmd.C_STATUS:
            # a clock after the command, so the reply shows its effect
            inWords.next = concat(intbv(0)[30:], replaying, recBusy, recLen)
            inValid.next = 1
            cState.next = t_Cmd.C_RESPOND

        elif cState == t_Cmd.C_RESPOND:
            if inReady:
                inValid.next = 0
                cState.next = t_Cmd.C_IDLE

        # ---- replay
        if readsValid and reads.ready:
            readsValid.next = 0
        if deesc.valid and (replay.ready or drop):
            frameStart.next = deesc.last
            if drop:
                ended.next = 1

        if rState == t_Replay.R_BOOT:
            skip1.next = skip
            skip2.next = skip1
            if boot == 3:
                if flash_size != 0 and not skip2:
                    replaying.next = 1
                    readAddr.next = base
                    readIdx.next = 0
                    rState.next = t_Replay.R_REQ
                else:
                    rState.next = t_Replay.R_IDLE
            else:
                boot.next = boot + 1

        elif rState == t_Replay.R_REQ:
            if reads.ready or not readsValid:
                readsValid.next = 1
                readsData.next = readByte
                readsLast.next = readIdx == 6
                readIdx.next = readIdx + 1
                if readIdx == 6:
                    rState.next = t_Replay.R_WAIT

        elif rState == t_Replay.R_WAIT:
            # the chunk's reply; then the next chunk, unless a frame started with FF (if that
            # is seen only after the reply, one more chunk is read, and dropped)
            if rep.valid and rep.ready and rep.last:
                readIdx.next = 0
                readAddr.next = readAddr + CHUNK
                if ended:
                    rState.next = t_Replay.R_DRAIN
                else:
                    rState.next = t_Replay.R_REQ

        elif rState == t_Replay.R_DRAIN:
            # done when the deescaper and the skid buffer have passed on their words
            if not deesc.valid and not data.valid and not replay.valid:
                replaying.next = 0
                rState.next = t_Replay.R_IDLE

    return (i_unpacker, i_packer, rec_switch, escaper, prepender, req_merge, req_out, rep_in,
            rep_switch, write_rep_drop, pop_zero, deescaper, inject_skidbuf, replies_drop, comb, read_byte, logic)
