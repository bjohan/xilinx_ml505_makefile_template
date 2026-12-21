from myhdl import *
from component_axi4s_unpacker import axi4s_unpacker
from component_axi4s_packer import axi4s_packer
from functions.function_ids import functionId
t_State = enum('S_IDLE', 'S_BC_ID', 'S_READ', 'S_RESPOND')

# General purpose outputs gpo and inputs gpi, 1 to 32 bits each.
# Request: two 32-bit words, mask and value. Outputs whose mask bit is 1 take the value
# bit; the others keep their value, so mask 0 only reads.
# Reply: two 32-bit words, the outputs and the inputs. gpi passes a two-flop synchronizer.
# Broadcast reply: the function id, then the id and the widths (gpo in bits 15:0, gpi in 31:16).
# Other frames are dropped without reply.
@block
def function_gpio(reset, clk, i, o, gpo, gpi):
    bw = len(i.data) #bus width
    hww = 32 #Header word width
    nOut = len(gpo)
    nIn = len(gpi)
    if not (1 <= nOut <= hww and 1 <= nIn <= hww):
        raise ValueError("function_gpio: gpo and gpi must be 1 to %d bits wide, got %d and %d" % (hww, nOut, nIn))
    if hww % bw:
        raise ValueError("function_gpio: bus width %d does not divide %d" % (bw, hww))
    myFunctionId = Signal(intbv(functionId['gpio'])[hww:])
    widths = Signal(intbv((nIn << 16) | nOut)[hww:])
    requestWords = 2*hww//bw

    state = Signal(t_State.S_IDLE)
    outWords = Signal(intbv(0)[2*hww:])
    outValid = Signal(False)
    outReady = Signal(False)
    nWords = Signal(intbv(0, min=0, max=requestWords+1))
    tooLong = Signal(False)

    inWords = Signal(intbv(0)[2*hww:])
    inValid = Signal(False)
    inReady = Signal(False)
    txOne = Signal(False)

    gpoR = Signal(intbv(0)[nOut:])  # copy of gpo; VHDL cannot read out ports
    gpiM = Signal(intbv(0)[nIn:])   # first synchronizer stage
    gpiS = Signal(intbv(0)[nIn:])

    i_unpacker = axi4s_unpacker(reset, clk, i, outWords, outValid, outReady, nWords, tooLong)
    i_packer = axi4s_packer(reset, clk, o, inWords, inValid, inReady, txOne)

    @always_comb
    def out_copy():
        gpo.next = gpoR

    @always_seq(clk.posedge, reset=reset)
    def logic():
        gpiM.next = gpi
        gpiS.next = gpiM
        outReady.next = 0

        if state == t_State.S_IDLE:
            if outValid:
                outReady.next = 1
                if nWords == 1 and outWords[bw:0] == modbv(-1)[bw:]:
                    inWords.next[bw:0] = myFunctionId[bw:0]
                    txOne.next = 1
                    inValid.next = 1
                    state.next = t_State.S_BC_ID
                elif nWords == requestWords and not tooLong:
                    gpoR.next = (gpoR & ~outWords[nOut:0]) | (outWords[hww+nOut:hww] & outWords[nOut:0])
                    state.next = t_State.S_READ

        elif state == t_State.S_BC_ID:
            if inReady:
                # id frame taken; send id and widths
                inWords.next[hww:0] = myFunctionId
                inWords.next[2*hww:hww] = widths
                txOne.next = 0
                state.next = t_State.S_RESPOND

        elif state == t_State.S_READ:
            inWords.next[hww:0] = gpoR
            inWords.next[2*hww:hww] = gpiS
            inValid.next = 1
            state.next = t_State.S_RESPOND

        elif state == t_State.S_RESPOND:
            if inReady:
                inValid.next = 0
                state.next = t_State.S_IDLE

    return logic, out_copy, i_unpacker, i_packer
