from myhdl import *
from interface_axi4s import Axi4sInterface
from component_function_macro import function_macro

def convert_function_macro(hdl):
    clk = Signal(False)
    reset = ResetSignal(False, active=1, isasync=False)
    i, o, tap, inject, replies, si, so = [Axi4sInterface(8) for _ in range(7)]
    skip, rec = Signal(False), Signal(False)
    flash_size = Signal(intbv(0)[32:])
    function_macro_inst = function_macro(reset, clk, i, o, tap, inject, replies, si, so, flash_size, skip, rec,
                                         [0x13, 0x0F, 0x11, 0xFF])
    function_macro_inst.convert(hdl=hdl)

convert_function_macro(hdl='VHDL')
