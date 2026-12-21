from myhdl import *
from interface_axi4s import Axi4sInterface
from component_axi4s_skidbuf import axi4s_skidbuf

# Packs nWide narrow words into one wide word, first word in the lowest bits.
# last comes from the last narrow word. A skid buffer on the output keeps full speed.
@block
def axi4sw(reset, clk, i, o, nWide=4):
    w = len(i.data)
    W = len(o.data)
    u = Axi4sInterface(W)
    acc = Signal(intbv(0)[W:])                          # narrow words shift in from the top
    currentWord = Signal(intbv(0, min=0, max=nWide))    # narrow word to receive next
    lastWord = Signal(False)
    readyIn = Signal(False)
    u_valid = Signal(False)
    i_skidbuf = axi4s_skidbuf(reset, clk, u, o)

    @always_comb
    def comb():
        lastWord.next = currentWord == nWide-1
        # The last narrow word needs room in u, the others can always be taken
        readyIn.next = not (currentWord == nWide-1) or not u_valid or u.ready
        i.ready.next = readyIn
        u.valid.next = u_valid

    @always_seq(clk.posedge, reset=reset)
    def logic():
        if u_valid and u.ready:
            u_valid.next = 0
        if i.valid and readyIn:
            acc.next = concat(i.data, acc[W:w])
            if lastWord:
                u.data.next = concat(i.data, acc[W:w])
                u.last.next = i.last
                u_valid.next = 1
                currentWord.next = 0
            else:
                currentWord.next = currentWord+1

    return logic, comb, i_skidbuf
