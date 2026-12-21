from myhdl import *

t_State = enum('S_HUNT', 'S_PASS')

# Drops the words of a frame up to the first word equal to match, then passes the
# rest of the frame. inclusive: the matching word is dropped too. A frame that ends
# before a match, or with it when inclusive, is dropped whole. Never stalls the input
# while hunting; after the match, words pass straight through.
@block
def axi4s_pop_head_until(reset, clk, i, o, match, inclusive=True):
    state = Signal(t_State.S_HUNT)
    found = Signal(False)       # hunting, and i holds the matching word
    passing = Signal(False)     # i is connected to o
    iReady = Signal(False)      # copy of i.ready; VHDL cannot read out ports

    @always_comb
    def decide():
        found.next = state == t_State.S_HUNT and i.valid and i.data == match
        if state == t_State.S_PASS:
            passing.next = 1
        elif inclusive:
            passing.next = 0
        else:
            passing.next = found

    @always_comb
    def mux():
        o.data.next = i.data
        o.last.next = i.last
        if passing:
            o.valid.next = i.valid
            iReady.next = o.ready
        else:
            o.valid.next = 0
            iReady.next = 1
        i.ready.next = iReady

    @always_seq(clk.posedge, reset=reset)
    def logic():
        if i.valid and iReady:
            if i.last:
                state.next = t_State.S_HUNT
            elif found:
                state.next = t_State.S_PASS

    return decide, mux, logic
