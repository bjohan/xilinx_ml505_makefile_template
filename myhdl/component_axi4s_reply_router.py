from myhdl import *

from interface_axi4s import Axi4sInterface
from component_axi4s_packet_fifo import axi4s_packet_fifo
from component_axi4s_merge import axi4s_merge
from component_axi4s_skidbuf import axi4s_skidbuf
from component_axi4s_switch import axi4s_switch

# Lets two clients, a and b, use one application. Requests from ia and ib are merged onto
# o; replies on r go to oa or ob, whichever sent the last request the application took.
# Each input has a FIFO of depth words, so only whole requests reach the application and
# one that is cut off doesn't block the other client. ia.ready and ib.ready are always
# high; a request that doesn't fit is dropped whole. Before the first request, replies go
# to oa. A reply must start at least 2 clocks after the first word of its request is taken.
@block
def axi4s_reply_router(reset, clk, ia, ib, o, r, oa, ob, depth):
    bits = len(o.data)
    storedA = Axi4sInterface(bits)
    storedB = Axi4sInterface(bits)
    taggedA = Axi4sInterface(bits+1)        # the top bit tells the client: 0 a, 1 b
    taggedB = Axi4sInterface(bits+1)
    merged = Axi4sInterface(bits+1)
    buffered = Axi4sInterface(bits+1)
    replies = Axi4sInterface(bits)
    discard = Signal(False)                 # not driven; never discards
    lengthA = Signal(modbv(0)[16:])
    lengthB = Signal(modbv(0)[16:])
    lastIsB = Signal(False)                 # the last request taken came from b
    toA = Signal(True)
    toB = Signal(False)                     # the reply goes to b; steady during a reply

    fifo_a_inst = axi4s_packet_fifo(reset, clk, ia, discard, storedA, lengthA, depth, dropWhenFull=True)
    fifo_b_inst = axi4s_packet_fifo(reset, clk, ib, discard, storedB, lengthB, depth, dropWhenFull=True)
    merge_inst = axi4s_merge(reset, clk, taggedA, taggedB, merged)
    skidbuf_inst = axi4s_skidbuf(reset, clk, merged, buffered)
    switch_inst = axi4s_switch(reset, clk, replies, oa, ob, toA, toB)

    @always_comb
    def tag():
        taggedA.data.next = concat(False, storedA.data)
        taggedA.valid.next = storedA.valid
        taggedA.last.next = storedA.last
        storedA.ready.next = taggedA.ready
        taggedB.data.next = concat(True, storedB.data)
        taggedB.valid.next = storedB.valid
        taggedB.last.next = storedB.last
        storedB.ready.next = taggedB.ready

    @always_comb
    def request_out():
        o.data.next = buffered.data[bits:]
        o.valid.next = buffered.valid
        o.last.next = buffered.last
        buffered.ready.next = o.ready

    @always_comb
    def reply_in():
        replies.data.next = r.data
        replies.valid.next = r.valid
        replies.last.next = r.last
        r.ready.next = replies.ready
        toA.next = not toB

    @always_seq(clk.posedge, reset=reset)
    def logic():
        if buffered.valid and o.ready:
            lastIsB.next = buffered.data[bits]
        if not replies.valid or (replies.ready and replies.last):
            toB.next = lastIsB

    return (fifo_a_inst, fifo_b_inst, merge_inst, skidbuf_inst, switch_inst, tag, request_out,
            reply_in, logic)
