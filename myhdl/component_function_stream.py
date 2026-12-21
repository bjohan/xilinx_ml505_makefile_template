from myhdl import *
from interface_axi4s import Axi4sInterface
from component_axi4s_unpacker import axi4s_unpacker
from component_axi4s_packer import axi4s_packer
from component_axi4s_pattern_source import axi4s_pattern_source
from component_axi4s_merge import axi4s_merge
from functions.function_ids import functionId
t_State = enum('S_IDLE', 'S_REPLY', 'S_RESPOND')

# Test data at full speed, to measure links (axi4s_pattern_source).
# Request: three 32-bit words: command, length, gap. Command 1 starts frames of length data
# bytes (4 to maxLength), each followed by gap idle clocks; 0 stops after the frame in
# progress; others only ask.
# Reply to each request: three 32-bit words: the number of the next frame, then the clocks
# since the last start, 64 bits, counted until the stop.
# Data frame: its 32-bit number, then bytes counting 0, 1, 2 ... The data frames and the
# replies take turns on o.
# Broadcast reply: the function id. Other frames are dropped without reply.
@block
def function_stream(reset, clk, i, o, maxLength=1470):
    bw = len(i.data) #bus width
    hww = 32 #Header word width
    if bw != 8:
        raise ValueError("function_stream: the bus must be 8 bits wide, got %d" % bw)
    if not 4 <= maxLength < 1 << 16:
        raise ValueError("function_stream: maxLength must be 4 to 65535, got %d" % maxLength)
    myFunctionId = Signal(intbv(functionId['stream'])[hww:])
    requestWords = 3*hww//bw

    state = Signal(t_State.S_IDLE)
    outWords = Signal(intbv(0)[3*hww:])
    outValid = Signal(False)
    outReady = Signal(False)
    nWords = Signal(intbv(0, min=0, max=requestWords+1))
    tooLong = Signal(False)

    inWords = Signal(intbv(0)[3*hww:])
    inValid = Signal(False)
    inReady = Signal(False)
    txOne = Signal(False)

    replies = Axi4sInterface(bw)
    data = Axi4sInterface(bw)
    run = Signal(False)
    length = Signal(intbv(4)[16:])
    gap = Signal(intbv(0)[hww:])
    sent = Signal(intbv(0)[hww:])
    clocks = Signal(modbv(0)[64:])

    i_unpacker = axi4s_unpacker(reset, clk, i, outWords, outValid, outReady, nWords, tooLong)
    i_packer = axi4s_packer(reset, clk, replies, inWords, inValid, inReady, txOne)
    i_source = axi4s_pattern_source(reset, clk, data, run, length, gap, sent)
    i_merge = axi4s_merge(reset, clk, replies, data, o)

    @always_seq(clk.posedge, reset=reset)
    def logic():
        outReady.next = 0
        if run:
            clocks.next = clocks + 1

        if state == t_State.S_IDLE:
            if outValid:
                outReady.next = 1
                if nWords == 1 and outWords[bw:0] == modbv(-1)[bw:]:
                    inWords.next[bw:0] = myFunctionId[bw:0]
                    txOne.next = 1
                    inValid.next = 1
                    state.next = t_State.S_RESPOND
                elif nWords == requestWords and not tooLong:
                    if outWords[hww:0] == 1:
                        run.next = 1
                        clocks.next = 0
                        if outWords[2*hww:hww] > maxLength:
                            length.next = maxLength
                        else:
                            length.next = outWords[hww+16:hww]
                        gap.next = outWords[3*hww:2*hww]
                    elif outWords[hww:0] == 0:
                        run.next = 0
                    state.next = t_State.S_REPLY

        elif state == t_State.S_REPLY:
            inWords.next = concat(clocks, sent)
            txOne.next = 0
            inValid.next = 1
            state.next = t_State.S_RESPOND

        elif state == t_State.S_RESPOND:
            if inReady:
                inValid.next = 0
                state.next = t_State.S_IDLE

    return logic, i_unpacker, i_packer, i_source, i_merge
