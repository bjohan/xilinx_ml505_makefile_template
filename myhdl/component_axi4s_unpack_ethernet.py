from myhdl import *

from interface_axi4s import Axi4sInterface
from component_axi4s_head_unpacker import axi4s_head_unpacker
from component_axi4s_prepender import axi4s_prepender

@block
def axi4s_unpack_ethernet(reset, clk, i, o, dst, src, etherType, valid, ready):
  
    etherTyper = Signal(modbv(0)[16:]) 
    numWords = Signal(intbv(0)[16:])
    header = Signal(modbv(0)[8*(2*6+2):])

    axi4s_head_unpacker_inst = axi4s_head_unpacker(reset, clk, i, o, header, valid, ready, numWords)

    @always_comb
    def comb():
        dst.next = header[48:0]
        src.next = header[96:48]
        etherType.next = header[112:96]
        etherTyper.next = header[112:96]

    return comb, axi4s_head_unpacker_inst
