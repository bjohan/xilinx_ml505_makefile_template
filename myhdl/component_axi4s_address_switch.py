from myhdl import *

t_Route = enum('NONE', 'O', 'M', 'BOTH', 'DROP')

# Routes frames by their first word: address goes to om without that word (a frame that
# is only the address is dropped), all ones (broadcast) goes unchanged to both om and o,
# anything else goes unchanged to o. The first word is routed in the cycle it arrives,
# so frames pass at full speed. A broadcast word is taken from i when both outputs have
# taken it; each output gets it once.
@block
def axi4s_address_switch(reset, clk,
        i, om, address, o):

    state = Signal(t_Route.NONE)    # route of the frame in progress; NONE between frames
    route = Signal(t_Route.NONE)    # route of the word on i
    doneO = Signal(False)           # o has taken the current broadcast word
    doneM = Signal(False)           # om has taken the current broadcast word
    iReady = Signal(False)          # copy of i.ready; VHDL cannot read out ports
    oValid = Signal(False)          # copies of o.valid and om.valid
    omValid = Signal(False)
    transfer = Signal(False)

    @always_comb
    def decide():
        if state != t_Route.NONE:
            route.next = state
        elif not i.valid:
            route.next = t_Route.NONE
        elif i.data == address:
            route.next = t_Route.DROP
        elif i.data == i.data.max-1:
            route.next = t_Route.BOTH
        else:
            route.next = t_Route.O

    @always_comb
    def mux():
        if route == t_Route.O:
            oValid.next = i.valid
            omValid.next = 0
            iReady.next = o.ready
        elif route == t_Route.M:
            oValid.next = 0
            omValid.next = i.valid
            iReady.next = om.ready
        elif route == t_Route.BOTH:
            oValid.next = i.valid and not doneO
            omValid.next = i.valid and not doneM
            iReady.next = (doneO or o.ready) and (doneM or om.ready)
        elif route == t_Route.DROP:
            oValid.next = 0
            omValid.next = 0
            iReady.next = 1
        else:
            oValid.next = 0
            omValid.next = 0
            iReady.next = 0

    @always_comb
    def out_copy():
        o.data.next = i.data
        o.last.next = i.last
        o.valid.next = oValid
        om.data.next = i.data
        om.last.next = i.last
        om.valid.next = omValid
        i.ready.next = iReady
        transfer.next = i.valid and iReady

    @always_seq(clk.posedge, reset=reset)
    def logic():
        if transfer:
            doneO.next = 0
            doneM.next = 0
            if i.last:
                state.next = t_Route.NONE
            elif route == t_Route.DROP:
                state.next = t_Route.M
            else:
                state.next = route
        else:
            if oValid and o.ready:
                doneO.next = 1
            if omValid and om.ready:
                doneM.next = 1

    return decide, mux, out_copy, logic
