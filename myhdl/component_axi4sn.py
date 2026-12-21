from myhdl import *
from interface_axi4s import Axi4sInterface
from component_axi4s_skidbuf import axi4s_skidbuf

# Splits each wide word into nWide narrow words, lowest bits first. last goes
# on the last narrow word. A skid buffer on the output keeps full speed.
@block
def axi4sn(reset, clk, i, o, nWide=4):
    w = len(o.data)
    u = Axi4sInterface(w)
    currentWord = Signal(intbv(0, min=0, max=nWide))    # narrow word to send next
    lastWord = Signal(False)
    shifted = Signal(intbv(0)[len(i.data):])           # i.data with the word to send lowest
    i_skidbuf = axi4s_skidbuf(reset, clk, u, o)

    @always_comb
    def split():
        lastWord.next = currentWord == nWide-1
        shifted.next = i.data >> (currentWord*w)

    @always_comb
    def out_word():
        u.data.next = shifted[w:]
        u.valid.next = i.valid
        u.last.next = i.last and currentWord == nWide-1
        # The wide word is taken with its last narrow word
        i.ready.next = u.ready and currentWord == nWide-1

    @always_seq(clk.posedge, reset=reset)
    def logic():
        if i.valid and u.ready:
            if lastWord:
                currentWord.next = 0
            else:
                currentWord.next = currentWord+1

    return logic, split, out_word, i_skidbuf
