from myhdl import *
from functions.function_ids import functionId

t_State = enum('S_INIT', 'S_IDLE', 'S_COUNT', 'S_WRITE', 'S_HEADER', 'S_READ', 'S_GAP', 'S_BROADCAST')

# SPI master for a flash (or another SPI device), mode 0, one bit per 4 clocks. A
# request runs one transaction: a read count (16 bits, lowest byte first), then the bytes
# to send. cs_n goes low, the bytes are sent, the read count is clocked in with mosi low,
# and cs_n goes high. Reply: a 0 byte when the bytes are sent, then the bytes read. sck
# pauses while the input or the output waits. cs_n stays high csHigh clocks between
# transactions. After reset, sck makes 4 cycles with cs_n high (UG470: the first edges
# through STARTUPE2 are lost).
# Broadcast reply: the function id, then the id and size, 32 bits each. size is the
# flash size in bytes; 0 when no flash is connected. fid: the function id (function_flash
# uses this as its SPI engine).
@block
def function_spi_flash(reset, clk, i, o, size, sck, cs_n, mosi, miso, csHigh=16, fid=functionId['spi_flash']):
    if len(i.data) != 8:
        raise ValueError("function_spi_flash: the bus must be 8 bits wide, got %d" % len(i.data))
    myFunctionId = Signal(intbv(fid)[32:])
    state = Signal(t_State.S_INIT)
    info = Signal(intbv(0)[64:])                    # broadcast reply: id, size, lowest byte first
    readCount = Signal(intbv(0)[16:])
    lastIn = Signal(False)                          # the byte being sent is the last
    nBits = Signal(intbv(0, min=0, max=9))          # bits left of the byte; 0: none
    phase = Signal(modbv(0)[2:])                    # quarter of the bit: 0 set mosi, 1 sck up, 2 sample, 3 sck down
    shiftOut = Signal(modbv(0)[8:])
    shiftIn = Signal(intbv(0)[8:])
    count = Signal(intbv(0, min=0, max=max(csHigh, 16) + 1))
    iReady = Signal(False)
    oValid = Signal(False)                          # copies of the outputs; VHDL cannot read out ports
    oData = Signal(intbv(0)[8:])
    oLast = Signal(False)
    sckR = Signal(False)
    csR = Signal(True)
    mosiR = Signal(False)
    oFree = Signal(False)                           # the output register can take a byte

    @always_comb
    def comb():
        oFree.next = o.ready or not oValid
        iReady.next = (state == t_State.S_IDLE or state == t_State.S_COUNT or
                       (state == t_State.S_WRITE and nBits == 0))

    @always_comb
    def out_copy():
        i.ready.next = iReady
        o.valid.next = oValid
        o.data.next = oData
        o.last.next = oLast
        sck.next = sckR
        cs_n.next = csR
        mosi.next = mosiR

    @always_seq(clk.posedge, reset=reset)
    def logic():
        if oValid and o.ready:
            oValid.next = 0

        if state == t_State.S_INIT:
            sckR.next = count[1]
            if count == 15:
                sckR.next = 0
                count.next = 0
                state.next = t_State.S_IDLE
            else:
                count.next = count + 1

        elif state == t_State.S_IDLE:
            if i.valid:
                if i.last:
                    if i.data == 0xFF:
                        info.next = concat(size, myFunctionId)
                        count.next = 0
                        state.next = t_State.S_BROADCAST
                else:
                    readCount.next[8:0] = i.data
                    state.next = t_State.S_COUNT

        elif state == t_State.S_COUNT:
            if i.valid:
                readCount.next[16:8] = i.data
                csR.next = 0
                if i.last:
                    state.next = t_State.S_HEADER
                else:
                    state.next = t_State.S_WRITE

        elif state == t_State.S_WRITE:
            if nBits == 0:
                if i.valid:
                    shiftOut.next = i.data
                    lastIn.next = i.last
                    nBits.next = 8
            else:
                phase.next = phase + 1
                if phase == 0:
                    mosiR.next = shiftOut[7]
                elif phase == 1:
                    sckR.next = 1
                elif phase == 3:
                    sckR.next = 0
                    shiftOut.next = shiftOut << 1
                    nBits.next = nBits - 1
                    if nBits == 1 and lastIn:
                        state.next = t_State.S_HEADER

        elif state == t_State.S_HEADER:
            mosiR.next = 0
            if oFree:
                oValid.next = 1
                oData.next = 0
                if readCount == 0:
                    oLast.next = 1
                    csR.next = 1
                    count.next = 0
                    state.next = t_State.S_GAP
                else:
                    oLast.next = 0
                    nBits.next = 8
                    state.next = t_State.S_READ

        elif state == t_State.S_READ:
            if nBits == 0:
                csR.next = 1
                count.next = 0
                state.next = t_State.S_GAP
            elif phase == 3:
                # the byte is complete when the last bit is in; wait there for the output
                if nBits != 1 or oFree:
                    phase.next = 0
                    sckR.next = 0
                    nBits.next = nBits - 1
                    if nBits == 1:
                        oValid.next = 1
                        oData.next = shiftIn
                        oLast.next = readCount == 1
                        readCount.next = readCount - 1
                        if readCount != 1:
                            nBits.next = 8
            else:
                phase.next = phase + 1
                if phase == 1:
                    sckR.next = 1
                elif phase == 2:
                    shiftIn.next = concat(shiftIn[7:0], miso)

        elif state == t_State.S_GAP:
            if count == csHigh - 1:
                state.next = t_State.S_IDLE
            else:
                count.next = count + 1

        elif state == t_State.S_BROADCAST:
            # [id], then [id, size]
            if oFree:
                oValid.next = 1
                if count == 0:
                    oData.next = myFunctionId[8:0]
                    oLast.next = 1
                else:
                    oData.next = info[8:0]
                    info.next = info >> 8
                    oLast.next = count == 8
                if count == 8:
                    state.next = t_State.S_IDLE
                else:
                    count.next = count + 1

    return comb, out_copy, logic
