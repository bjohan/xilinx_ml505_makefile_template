from myhdl import *
from interface_axi4s import Axi4sInterface

t_Owner = enum('NONE', 'A', 'B')

# Merges whole frames from ia and ib onto o. A new frame can start the cycle
# after the previous one ends. When both inputs have a frame, they take turns.
@block
def axi4s_merge(reset, clk, ia, ib, o):

    owner = Signal(t_Owner.NONE)    # input that has offered a word of the current frame
    lastA = Signal(False)           # the last frame came from A
    selA = Signal(False)            # o is connected to ia, else to ib
    oValid = Signal(False)          # copies of o.valid and o.last; VHDL cannot read out ports
    oLast = Signal(False)

    @always_comb
    def arbitrate():
        if owner == t_Owner.A:
            selA.next = True
        elif owner == t_Owner.B:
            selA.next = False
        else:
            # Free: take A if only A has a word, or both have and B went last
            selA.next = ia.valid and not (ib.valid and lastA)

    @always_comb
    def mux_logic():
        if selA:
            oValid.next = ia.valid
            o.data.next = ia.data
            oLast.next = ia.last
            ia.ready.next = o.ready
            ib.ready.next = 0
        else:
            oValid.next = ib.valid
            o.data.next = ib.data
            oLast.next = ib.last
            ia.ready.next = 0
            ib.ready.next = o.ready

    @always_comb
    def out_copy():
        o.valid.next = oValid
        o.last.next = oLast

    @always_seq(clk.posedge, reset=reset)
    def logic():
        # Keep the input once it has offered a word, until its last word is taken
        if oValid:
            if o.ready and oLast:
                owner.next = t_Owner.NONE
                lastA.next = selA
            elif selA:
                owner.next = t_Owner.A
            else:
                owner.next = t_Owner.B

    return logic, arbitrate, mux_logic, out_copy
