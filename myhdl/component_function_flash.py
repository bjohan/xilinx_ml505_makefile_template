from myhdl import *
from functions.function_ids import functionId
from interface_axi4s import Axi4sInterface
from component_axi4s_head_unpacker import axi4s_head_unpacker
from component_axi4s_switch import axi4s_switch
from component_axi4s_drop import axi4s_drop
from component_function_spi_flash import function_spi_flash

t_State = enum('S_IDLE', 'S_DRAIN', 'S_NEXT', 'S_TX', 'S_PASS', 'S_WAIT')
t_Step = enum('T_WE', 'T_EXT', 'T_WE2', 'T_CMD', 'T_POLL', 'T_WE3', 'T_EXT0', 'T_STATUS', 'T_DONE')

OP_RAW, OP_READ, OP_WRITE, OP_ERASE = 0, 1, 2, 3
HEADER = 7

# SPI flash with logical operations. Request: op (8 bits), address (32), n (16), lowest
# byte first, then data:
#   0 raw:   the data is sent as one SPI transaction, then n bytes are read; reply [0][n bytes]
#   1 read:  n bytes from address; reply [0][n bytes]
#   2 write: the data, any length, from address; reply [0][status] when written
#   3 erase: the 64 KB sector at address; reply [0][status] when erased
# Broadcast [FF]: the function id, then the id and the flash size. Shorter requests and
# other ops are dropped without reply. Writes are split at page ends (write enable, page
# program 02, status 05 until not busy); reads are 13 with a 4-byte address when the
# flash is larger than 16 MB, else 03. Program and erase above 16 MB set the extended
# address register (C5) first and back to 0 after, so the FPGA can boot from the flash.
# A new request is taken only when the last one is done and answered, so a switch on o
# can send each reply to whoever sent its request.
# Inside: axi4s_head_unpacker splits off the request header; a sequencer sends the SPI
# transactions to function_spi_flash and passes the data on; an axi4s_switch sends the
# replies to o or, for write enable, program and status polls, to axi4s_drop.
@block
def function_flash(reset, clk, i, o, size, sck, cs_n, mosi, miso, csHigh=16):
    if len(i.data) != 8:
        raise ValueError("function_flash: the bus must be 8 bits wide, got %d" % len(i.data))

    # i -> gate (a new request only when idle) -> request header -> hdr, the rest -> tail
    gated, tail = Axi4sInterface(8), Axi4sInterface(8)
    inFrame = Signal(False)                         # a request has started on gated
    gateOpen = Signal(False)                        # gated may start a request
    hdr = Signal(intbv(0)[8 * HEADER:])
    hdrValid = Signal(False)
    hdrReady = Signal(False)
    words = Signal(intbv(0, min=0, max=HEADER + 1))
    hdrLast = Signal(False)                         # the header's last word ended the frame
    head = axi4s_head_unpacker(reset, clk, gated, tail, hdr, hdrValid, hdrReady, words)

    # SPI engine, and its replies to o or dropped
    engI, engO, dropped = Axi4sInterface(8), Axi4sInterface(8), Axi4sInterface(8)
    fwd = Signal(False)
    notFwd = Signal(True)
    engine = function_spi_flash(reset, clk, engI, engO, size, sck, cs_n, mosi, miso, csHigh,
                                fid=functionId['flash'])
    reply_switch = axi4s_switch(reset, clk, engO, o, dropped, fwd, notFwd)
    drop = axi4s_drop(dropped)

    state = Signal(t_State.S_IDLE)
    step = Signal(t_Step.T_DONE)
    op = Signal(intbv(0)[8:])
    addr = Signal(modbv(0)[32:])                    # moves on with the written bytes
    n = Signal(intbv(0)[16:])
    big = Signal(False)                             # larger than 16 MB
    hasTail = Signal(False)
    tailDone = Signal(False)                        # the request's data is all taken
    extSet = Signal(False)                          # the extended address register is not 0
    frames = Signal(False)                          # a second reply frame follows (broadcast)
    txIdx = Signal(intbv(0, min=0, max=8))
    txLen = Signal(intbv(0, min=0, max=8))          # index of the last header byte
    txMore = Signal(False)                          # the data follows the header
    txByte = Signal(intbv(0)[8:])
    # copies of the outputs to the engine
    engValid = Signal(False)
    engData = Signal(intbv(0)[8:])
    engLast = Signal(False)
    engFree = Signal(False)

    @always_comb
    def comb():
        hdrReady.next = state == t_State.S_IDLE
        notFwd.next = not fwd
        engFree.next = engI.ready or not engValid
        tail.ready.next = state == t_State.S_DRAIN or (state == t_State.S_PASS and engFree)
        big.next = size > 0x1000000
        gateOpen.next = inFrame or (state == t_State.S_IDLE and not hdrValid)
        gated.valid.next = i.valid and gateOpen
        gated.data.next = i.data
        gated.last.next = i.last
        i.ready.next = gated.ready and gateOpen

    @always_comb
    def tx_byte():
        # the header bytes of the transaction: [read count, 16 bits][command bytes]
        if step == t_Step.T_CMD and op == 0xFF:
            txByte.next = 0xFF                      # broadcast
        elif txIdx == 0:
            if step == t_Step.T_POLL or step == t_Step.T_STATUS:
                txByte.next = 1
            elif step == t_Step.T_CMD and (op == OP_RAW or op == OP_READ):
                txByte.next = n[8:0]
            else:
                txByte.next = 0
        elif txIdx == 1:
            if step == t_Step.T_CMD and (op == OP_RAW or op == OP_READ):
                txByte.next = n[16:8]
            else:
                txByte.next = 0
        elif txIdx == 2:
            if step == t_Step.T_POLL or step == t_Step.T_STATUS:
                txByte.next = 0x05
            elif step == t_Step.T_EXT or step == t_Step.T_EXT0:
                txByte.next = 0xC5
            elif step == t_Step.T_CMD:
                if op == OP_READ and big:
                    txByte.next = 0x13
                elif op == OP_READ:
                    txByte.next = 0x03
                elif op == OP_WRITE:
                    txByte.next = 0x02
                else:
                    txByte.next = 0xD8
            else:
                txByte.next = 0x06
        elif txIdx == 3:
            if step == t_Step.T_EXT0:
                txByte.next = 0
            elif step == t_Step.T_EXT or (op == OP_READ and big):
                txByte.next = addr[32:24]
            else:
                txByte.next = addr[24:16]
        elif txIdx == 4:
            if op == OP_READ and big:
                txByte.next = addr[24:16]
            else:
                txByte.next = addr[16:8]
        elif txIdx == 5:
            if op == OP_READ and big:
                txByte.next = addr[16:8]
            else:
                txByte.next = addr[8:0]
        else:
            txByte.next = addr[8:0]

    @always_comb
    def out_copy():
        engI.valid.next = engValid
        engI.data.next = engData
        engI.last.next = engLast

    @always_seq(clk.posedge, reset=reset)
    def logic():
        if engValid and engI.ready:
            engValid.next = 0
        if gated.valid and gated.ready:
            inFrame.next = not gated.last
        if gated.valid and state == t_State.S_IDLE and not hdrValid:
            # while the header comes in, the unpacker takes every word; the last one
            # before hdrValid is its 7th
            hdrLast.next = i.last

        if state == t_State.S_IDLE:
            if hdrValid:
                op.next = hdr[8:0]
                addr.next = hdr[40:8]
                n.next = hdr[56:40]
                hasTail.next = not hdrLast
                tailDone.next = hdrLast
                extSet.next = 0
                frames.next = 0
                if words == 1 and hdr[8:0] == 0xFF:
                    frames.next = 1
                    step.next = t_Step.T_CMD
                    state.next = t_State.S_NEXT
                elif words == HEADER:
                    if hdr[8:0] == OP_RAW:
                        step.next = t_Step.T_CMD
                        state.next = t_State.S_NEXT
                    elif hdr[8:0] == OP_WRITE:
                        step.next = t_Step.T_WE
                        if hdrLast:
                            step.next = t_Step.T_STATUS
                        state.next = t_State.S_NEXT
                    else:
                        if hdr[8:0] == OP_READ:
                            step.next = t_Step.T_CMD
                        elif hdr[8:0] == OP_ERASE:
                            step.next = t_Step.T_WE
                        else:
                            step.next = t_Step.T_DONE
                        state.next = t_State.S_DRAIN
                        if hdrLast:
                            state.next = t_State.S_NEXT

        elif state == t_State.S_DRAIN:
            # read, erase and unknown ops have no data; drop it
            if tail.valid and tail.last:
                state.next = t_State.S_NEXT

        elif state == t_State.S_NEXT:
            # start the step's transaction, or skip the step
            txIdx.next = 0
            txMore.next = 0
            fwd.next = 0
            state.next = t_State.S_TX
            if step == t_Step.T_WE:
                txLen.next = 2
                if addr[32:24] == 0:
                    step.next = t_Step.T_WE2
                    state.next = t_State.S_NEXT
            elif step == t_Step.T_EXT:
                txLen.next = 3
                extSet.next = 1
            elif step == t_Step.T_WE2:
                txLen.next = 2
            elif step == t_Step.T_CMD:
                if op == 0xFF:
                    txLen.next = 0
                    fwd.next = 1
                elif op == OP_RAW:
                    txLen.next = 1
                    txMore.next = hasTail
                    fwd.next = 1
                elif op == OP_READ:
                    txLen.next = 5
                    if big:
                        txLen.next = 6
                    fwd.next = 1
                else:
                    txLen.next = 5
                    txMore.next = op == OP_WRITE
            elif step == t_Step.T_POLL:
                txLen.next = 2
            elif step == t_Step.T_WE3:
                txLen.next = 2
                if not extSet:
                    step.next = t_Step.T_STATUS
                    state.next = t_State.S_NEXT
            elif step == t_Step.T_EXT0:
                txLen.next = 3
                extSet.next = 0
            elif step == t_Step.T_STATUS:
                txLen.next = 2
                fwd.next = 1
            else:
                state.next = t_State.S_IDLE

        elif state == t_State.S_TX:
            if engFree:
                engValid.next = 1
                engData.next = txByte
                engLast.next = txIdx == txLen and not txMore
                txIdx.next = txIdx + 1
                if txIdx == txLen:
                    state.next = t_State.S_WAIT
                    if txMore:
                        state.next = t_State.S_PASS

        elif state == t_State.S_PASS:
            # the request's data; a write ends the page program at the page end
            if engFree and tail.valid:
                engValid.next = 1
                engData.next = tail.data
                engLast.next = tail.last or (op == OP_WRITE and addr[8:0] == 255)
                addr.next = addr + 1
                if tail.last:
                    tailDone.next = 1
                if tail.last or (op == OP_WRITE and addr[8:0] == 255):
                    state.next = t_State.S_WAIT

        elif state == t_State.S_WAIT:
            # the reply; then the next step
            if engO.valid and engO.ready and engO.last:
                frames.next = 0
                if not frames:
                    state.next = t_State.S_NEXT
                    if step == t_Step.T_WE:
                        step.next = t_Step.T_EXT
                    elif step == t_Step.T_EXT:
                        step.next = t_Step.T_WE2
                    elif step == t_Step.T_WE2:
                        step.next = t_Step.T_CMD
                    elif step == t_Step.T_CMD:
                        if op == OP_WRITE or op == OP_ERASE:
                            step.next = t_Step.T_POLL
                        else:
                            step.next = t_Step.T_DONE
                    elif step == t_Step.T_POLL:
                        if engO.data[0]:
                            step.next = t_Step.T_POLL
                        elif op == OP_WRITE and not tailDone:
                            step.next = t_Step.T_WE
                        else:
                            step.next = t_Step.T_WE3
                    elif step == t_Step.T_WE3:
                        step.next = t_Step.T_EXT0
                    elif step == t_Step.T_EXT0:
                        step.next = t_Step.T_STATUS
                    else:
                        step.next = t_Step.T_DONE

    return head, engine, reply_switch, drop, comb, tx_byte, out_copy, logic
