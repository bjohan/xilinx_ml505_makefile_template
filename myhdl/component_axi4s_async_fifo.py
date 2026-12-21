from myhdl import *

from interface_axi4s import Axi4sInterface
from component_dpbram import dpbram
from component_axi4s_skidbuf import axi4s_skidbuf

# Moves a stream from clock clk_w to clock clk_r. depth: a power of two, at least 4.
# Each side counts its words in Gray code; the other side reads that count through
# two flip-flops, so only one bit changes per step and a count read mid-change is
# off by at most one. Each reset is synchronous to its own clock, and both must be
# applied together. The timing between the clocks must be ignored (TIG) for the
# first flip-flop of each pair (wInR1, rInW1).
@block
def axi4s_async_fifo(reset_w, clk_w, i, reset_r, clk_r, o, depth):
    abits = (depth - 1).bit_length()
    if depth < 4 or 2**abits != depth:
        raise ValueError("axi4s_async_fifo: depth must be a power of two, at least 4, got %d" % depth)
    bits = len(i.data)
    pbits = abits + 1               # counts have one bit more than the address

    # Write side, clock clk_w
    wBin = Signal(modbv(0)[pbits:])
    wBinNext = Signal(modbv(0)[pbits:])
    wGray = Signal(modbv(0)[pbits:])
    wGrayNext = Signal(modbv(0)[pbits:])
    rInW1 = Signal(modbv(0)[pbits:])    # read count, Gray, through two flip-flops
    rInW2 = Signal(modbv(0)[pbits:])
    full = Signal(False)
    fullNext = Signal(False)
    w = Signal(False)
    writeWord = Signal(intbv(0)[bits+1:])
    unusedA = Signal(intbv(0)[bits+1:])
    wAddr = Signal(modbv(0)[abits:])

    # Read side, clock clk_r
    rBin = Signal(modbv(0)[pbits:])
    rBinNext = Signal(modbv(0)[pbits:])
    rGray = Signal(modbv(0)[pbits:])
    rGrayNext = Signal(modbv(0)[pbits:])
    wInR1 = Signal(modbv(0)[pbits:])    # write count, Gray, through two flip-flops
    wInR2 = Signal(modbv(0)[pbits:])
    empty = Signal(True)
    r = Signal(False)
    readWord = Signal(intbv(0)[bits+1:])
    rAddr = Signal(modbv(0)[abits:])
    readValid = Signal(False)           # readWord holds the word read last cycle
    inSkid = Signal(intbv(0, min=0, max=3))
    room = Signal(False)
    u = Axi4sInterface(bits)
    ub = Axi4sInterface(bits)           # skid buffer output; VHDL cannot read out ports
    outTransfer = Signal(False)

    mem_inst = dpbram(clk_w, w, wAddr, writeWord, unusedA, clk_r, rAddr, readWord, depth)
    skid_inst = axi4s_skidbuf(reset_r, clk_r, u, ub)

    @always_comb
    def write_comb():
        w.next = i.valid and not full
        i.ready.next = not full
        writeWord.next[bits:0] = i.data
        writeWord.next[bits] = i.last
        wAddr.next = wBin[abits:0]
        if i.valid and not full:
            wBinNext.next = wBin + 1
        else:
            wBinNext.next = wBin

    @always_comb
    def write_gray():
        wGrayNext.next = (wBinNext >> 1) ^ wBinNext

    @always_comb
    def write_full():
        # Full: the next write count is the read count plus depth
        fullNext.next = wGrayNext == concat(~rInW2[pbits:pbits-2], rInW2[pbits-2:0])

    @always_seq(clk_w.posedge, reset=reset_w)
    def write_logic():
        wBin.next = wBinNext
        wGray.next = wGrayNext
        full.next = fullNext
        rInW1.next = rGray
        rInW2.next = rInW1

    @always_comb
    def read_comb():
        # Read only if the skid buffer (2 words) has room for the word next cycle
        outTransfer.next = ub.valid and ub.ready
        if inSkid == 0:
            room.next = True
        elif inSkid == 1:
            room.next = ub.ready or not readValid
        else:
            room.next = ub.ready and not readValid
        r.next = room and not empty
        rAddr.next = rBin[abits:0]
        if room and not empty:
            rBinNext.next = rBin + 1
        else:
            rBinNext.next = rBin

    @always_comb
    def read_gray():
        rGrayNext.next = (rBinNext >> 1) ^ rBinNext

    @always_comb
    def out_logic():
        u.data.next = readWord[bits:0]
        u.last.next = readWord[bits]
        u.valid.next = readValid
        o.data.next = ub.data
        o.last.next = ub.last
        o.valid.next = ub.valid
        ub.ready.next = o.ready

    @always_seq(clk_r.posedge, reset=reset_r)
    def read_logic():
        rBin.next = rBinNext
        rGray.next = rGrayNext
        empty.next = rGrayNext == wInR2
        wInR1.next = wGray
        wInR2.next = wInR1
        readValid.next = r
        if readValid and not outTransfer:
            inSkid.next = inSkid + 1
        elif outTransfer and not readValid:
            inSkid.next = inSkid - 1

    return (mem_inst, skid_inst, write_comb, write_gray, write_full, write_logic,
            read_comb, read_gray, out_logic, read_logic)
