from myhdl import *
from interface_axi4s import Axi4sInterface
from component_axi4s_connect import axi4s_connect
from component_axi4s_merge import axi4s_merge
from component_axi4s_switch import axi4s_switch

# Lets two senders, a (requests a, replies ar) and r (requests r, replies rr), share one
# receiver (requests o, replies c): the chain shared by the clients and the start-up
# macro's replayer, or the flash function shared by the chain and the macro's storage.
# Whole requests are merged; each reply goes to the sender of the last request taken.
# A reply must start at least 2 clocks after the first word of its request is taken.
@block
def axi4s_reply_merge(reset, clk, a, ar, r, rr, o, c):
    bits = len(o.data)
    ai = Axi4sInterface(bits)               # copies of a, r and c; VHDL cannot read their
    ri = Axi4sInterface(bits)               # out ports
    ci = Axi4sInterface(bits)
    lastIsR = Signal(False)                 # the last request taken came from r
    toR = Signal(False)                     # the reply goes to rr; steady during a reply
    toA = Signal(True)

    a_inst = axi4s_connect(a, ai)
    r_inst = axi4s_connect(r, ri)
    c_inst = axi4s_connect(c, ci)
    merge_inst = axi4s_merge(reset, clk, ai, ri, o)
    switch_inst = axi4s_switch(reset, clk, ci, ar, rr, toA, toR)

    @always_comb
    def route():
        toA.next = not toR

    @always_seq(clk.posedge, reset=reset)
    def logic():
        if ai.valid and ai.ready:
            lastIsR.next = 0
        elif ri.valid and ri.ready:
            lastIsR.next = 1
        if not ci.valid or (ci.ready and ci.last):
            toR.next = lastIsR

    return a_inst, r_inst, c_inst, merge_inst, switch_inst, route, logic
