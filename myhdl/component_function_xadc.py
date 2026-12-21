from myhdl import *
from component_axi4s_unpacker import axi4s_unpacker
from component_axi4s_packer import axi4s_packer
from functions.function_ids import functionId
t_State = enum('S_IDLE', 'S_DRP', 'S_REPLY', 'S_RESPOND')

# Register access to an XADC (7 series) or SYSMON (Virtex-5) through its DRP port;
# the primitive is instantiated in the top level.
# Request: one 32-bit word, data in 31:16, write in bit 7, the register address in 6:0.
# Reply: the same word with the data read, or the data written. Bit 8 is set when the
# DRP did not answer within 64 clocks.
# Broadcast reply: the function id. Other frames are dropped without reply.
@block
def function_xadc(reset, clk, i, o, drp_addr, drp_di, drp_do, drp_en, drp_we, drp_rdy):
    bw = len(i.data) #bus width
    hww = 32 #Header word width
    if hww % bw:
        raise ValueError("function_xadc: bus width %d does not divide %d" % (bw, hww))
    if len(drp_addr) != 7 or len(drp_di) != 16 or len(drp_do) != 16:
        raise ValueError("function_xadc: the DRP needs 7 address and 16 data bits, got %d, %d and %d" % (
            len(drp_addr), len(drp_di), len(drp_do)))
    myFunctionId = Signal(intbv(functionId['xadc'])[hww:])
    requestWords = hww//bw

    state = Signal(t_State.S_IDLE)
    outWords = Signal(intbv(0)[hww:])
    outValid = Signal(False)
    outReady = Signal(False)
    nWords = Signal(intbv(0, min=0, max=requestWords+1))
    tooLong = Signal(False)

    inWords = Signal(intbv(0)[hww:])
    inValid = Signal(False)
    inReady = Signal(False)
    txOne = Signal(False)

    timer = Signal(intbv(0, min=0, max=64))
    data = Signal(intbv(0)[16:])
    noReady = Signal(False)

    drpAddrR = Signal(intbv(0)[7:])  # copies of the outputs; VHDL cannot read out ports
    drpDiR = Signal(intbv(0)[16:])
    drpEnR = Signal(False)
    drpWeR = Signal(False)

    i_unpacker = axi4s_unpacker(reset, clk, i, outWords, outValid, outReady, nWords, tooLong)
    i_packer = axi4s_packer(reset, clk, o, inWords, inValid, inReady, txOne)

    @always_comb
    def out_copy():
        drp_addr.next = drpAddrR
        drp_di.next = drpDiR
        drp_en.next = drpEnR
        drp_we.next = drpWeR

    @always_seq(clk.posedge, reset=reset)
    def logic():
        outReady.next = 0
        drpEnR.next = 0

        if state == t_State.S_IDLE:
            if outValid:
                outReady.next = 1
                if nWords == 1 and outWords[bw:0] == modbv(-1)[bw:]:
                    inWords.next[bw:0] = myFunctionId[bw:0]
                    txOne.next = 1
                    inValid.next = 1
                    state.next = t_State.S_RESPOND
                elif nWords == requestWords and not tooLong:
                    drpAddrR.next = outWords[7:0]
                    drpWeR.next = outWords[7]
                    drpDiR.next = outWords[32:16]
                    drpEnR.next = 1
                    timer.next = 63
                    state.next = t_State.S_DRP

        elif state == t_State.S_DRP:
            if drp_rdy:
                if drpWeR:
                    data.next = drpDiR
                else:
                    data.next = drp_do
                noReady.next = 0
                state.next = t_State.S_REPLY
            elif timer == 0:
                if drpWeR:
                    data.next = drpDiR
                else:
                    data.next = 0
                noReady.next = 1
                state.next = t_State.S_REPLY
            else:
                timer.next = timer - 1

        elif state == t_State.S_REPLY:
            inWords.next = concat(data, intbv(0)[7:], noReady, drpWeR, drpAddrR)
            txOne.next = 0
            inValid.next = 1
            state.next = t_State.S_RESPOND

        elif state == t_State.S_RESPOND:
            if inReady:
                inValid.next = 0
                state.next = t_State.S_IDLE

    return logic, out_copy, i_unpacker, i_packer
