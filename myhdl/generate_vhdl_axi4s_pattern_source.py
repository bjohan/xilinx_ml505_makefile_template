from myhdl import *
from interface_axi4s import Axi4sInterface
from component_axi4s_pattern_source import axi4s_pattern_source

def convert_axi4s_pattern_source(hdl):
    clk = Signal(False)
    reset = ResetSignal(False, active=1, isasync=False)
    o = Axi4sInterface(8)
    run = Signal(False)
    length = Signal(intbv(0)[16:])
    gap = Signal(intbv(0)[16:])
    sent = Signal(intbv(0)[32:])
    axi4s_pattern_source_inst = axi4s_pattern_source(reset, clk, o, run, length, gap, sent)
    axi4s_pattern_source_inst.convert(hdl=hdl)

convert_axi4s_pattern_source(hdl='VHDL')
