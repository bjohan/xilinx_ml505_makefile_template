from myhdl import *

t_State = enum('S_IDLE', 'S_FRAME', 'S_GAP')

# Sends frames (preamble and SFD included) on GMII. tx_en stays low for at least gap
# cycles between frames. GMII cannot wait, so a frame must come without pauses; a
# pause inside a frame is sent with tx_er high, so the receiver drops the frame.
# The outputs are registers, so they can be placed in the IO blocks.
@block
def axi4s_gmii_tx(reset, clk, i, txd, tx_en, tx_er, gap=12):
    state = Signal(t_State.S_IDLE)
    count = Signal(intbv(0, min=0, max=gap+1))
    iReady = Signal(False)      # copies of the outputs; VHDL cannot read out ports
    transfer = Signal(False)
    txdR = Signal(intbv(0)[len(txd):])
    txEnR = Signal(False)
    txErR = Signal(False)

    @always_comb
    def comb():
        iReady.next = state != t_State.S_GAP
        transfer.next = i.valid and state != t_State.S_GAP

    @always_comb
    def out_copy():
        i.ready.next = iReady
        txd.next = txdR
        tx_en.next = txEnR
        tx_er.next = txErR

    @always_seq(clk.posedge, reset=reset)
    def logic():
        txdR.next = i.data
        txEnR.next = transfer or state == t_State.S_FRAME
        txErR.next = state == t_State.S_FRAME and not i.valid

        if state == t_State.S_IDLE or state == t_State.S_FRAME:
            if transfer:
                if i.last:
                    count.next = gap
                    state.next = t_State.S_GAP
                else:
                    state.next = t_State.S_FRAME

        elif state == t_State.S_GAP:
            if count == 1:
                state.next = t_State.S_IDLE
            else:
                count.next = count - 1

    return comb, out_copy, logic
