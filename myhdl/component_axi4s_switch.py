from myhdl import *

t_Route = enum('NONE', 'A', 'B', 'BOTH')

# Sends each frame to oa, ob or both, chosen by toA/toB when its first word arrives
# (both set: both outputs; neither: wait). The first word is routed in the cycle it
# arrives, so frames pass at full speed. When both get the frame, a word is taken
# from i when both outputs have taken it; each output gets it once.
@block
def axi4s_switch(reset, clk, i, oa, ob, toA, toB):

    state = Signal(t_Route.NONE)    # route of the frame in progress; NONE between frames
    route = Signal(t_Route.NONE)    # route of the word on i
    doneA = Signal(False)           # oa has taken the current word (route BOTH)
    doneB = Signal(False)           # ob has taken the current word (route BOTH)
    iReady = Signal(False)          # copies of out ports; VHDL cannot read them
    aValid = Signal(False)
    bValid = Signal(False)
    transfer = Signal(False)

    @always_comb
    def decide():
        if state != t_Route.NONE:
            route.next = state
        elif not i.valid:
            route.next = t_Route.NONE
        elif toA and toB:
            route.next = t_Route.BOTH
        elif toA:
            route.next = t_Route.A
        elif toB:
            route.next = t_Route.B
        else:
            route.next = t_Route.NONE

    @always_comb
    def mux():
        if route == t_Route.A:
            aValid.next = i.valid
            bValid.next = 0
            iReady.next = oa.ready
        elif route == t_Route.B:
            aValid.next = 0
            bValid.next = i.valid
            iReady.next = ob.ready
        elif route == t_Route.BOTH:
            aValid.next = i.valid and not doneA
            bValid.next = i.valid and not doneB
            iReady.next = (doneA or oa.ready) and (doneB or ob.ready)
        else:
            aValid.next = 0
            bValid.next = 0
            iReady.next = 0

    @always_comb
    def out_copy():
        oa.data.next = i.data
        oa.last.next = i.last
        oa.valid.next = aValid
        ob.data.next = i.data
        ob.last.next = i.last
        ob.valid.next = bValid
        i.ready.next = iReady
        transfer.next = i.valid and iReady

    @always_seq(clk.posedge, reset=reset)
    def logic():
        if transfer:
            doneA.next = 0
            doneB.next = 0
            if i.last:
                state.next = t_Route.NONE
            else:
                state.next = route
        else:
            if aValid and oa.ready:
                doneA.next = 1
            if bValid and ob.ready:
                doneB.next = 1

    return decide, mux, out_copy, logic
