from myhdl import *
from interface_axi4s import Axi4sInterface
from component_axi4s_pop_head_until import axi4s_pop_head_until

def convert_axi4s_pop_head_until(hdl):
    clk = Signal(False)
    reset = ResetSignal(False, active=1, isasync=False)
    i = Axi4sInterface(8)
    o = Axi4sInterface(8)
    match = Signal(intbv(0xD5)[8:])
    axi4s_pop_head_until_inst = axi4s_pop_head_until(reset, clk, i, o, match)
    axi4s_pop_head_until_inst.convert(hdl=hdl)

convert_axi4s_pop_head_until(hdl='VHDL')
