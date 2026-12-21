from myhdl import *

from interface_axi4s import Axi4sInterface
from component_dpbram_fifo import dpbram_fifo
from component_axi4s_skidbuf import axi4s_skidbuf

@block
def axi4s_fifo(reset, clk, i, o, depth):
    fifo_din = Signal(intbv(0)[len(i.data)+1:])
    fifo_dout = Signal(intbv(0)[len(i.data)+1:])

    u = Axi4sInterface(len(i.data))
    ub = Axi4sInterface(len(i.data))                # skid buffer output; VHDL cannot read out ports
    empty = Signal(False)
    fifo_read = Signal(False)
    fifo_valid = Signal(False)
    newData = Signal(False)
    readValid = Signal(False)                       # fifo_dout holds the word read last cycle
    inSkid = Signal(intbv(0, min=0, max=3))         # words held by the skid buffer
    outTransfer = Signal(False)
    i_fifo = dpbram_fifo(reset, clk, fifo_din, i.valid, i.ready, fifo_dout, fifo_read, fifo_valid, empty, newData, depth) 
    i_skidbuf = axi4s_skidbuf(reset, clk, u, ub)

    @always_comb
    def out_reg():
        fifo_din.next[len(i.data)] = i.last
        fifo_din.next[len(i.data):0] = i.data
        u.data.next = fifo_dout[len(u.data):0]
        u.last.next = fifo_dout[len(u.data)]
        u.valid.next = readValid
        outTransfer.next = ub.valid and ub.ready
        o.data.next = ub.data
        o.last.next = ub.last
        o.valid.next = ub.valid
        ub.ready.next = o.ready

    @always_comb
    def read():
        # Read only if the skid buffer (2 words) has room for the word next cycle
        if inSkid == 0:
            fifo_read.next = fifo_valid
        elif inSkid == 1:
            fifo_read.next = fifo_valid and (outTransfer or not readValid)
        else:
            fifo_read.next = fifo_valid and outTransfer and not readValid

    @always_seq(clk.posedge, reset=reset)
    def logic():
        readValid.next = fifo_read and fifo_valid
        if readValid and not outTransfer:
            inSkid.next = inSkid + 1
        elif outTransfer and not readValid:
            inSkid.next = inSkid - 1

    return logic, out_reg, read, i_fifo, i_skidbuf
