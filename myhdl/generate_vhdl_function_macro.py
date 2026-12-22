from myhdl import *
from interface_axi4s import Axi4sInterface
from component_function_macro import function_macro

def convert_function_macro(hdl):
    clk = Signal(False)
    reset = ResetSignal(False, active=1, isasync=False)
    i, o, chainIn, chainOut, inject, replies, flashReq, flashRep = [Axi4sInterface(8) for _ in range(8)]
    skip, toMacro = Signal(False), Signal(False)
    flash_size = Signal(intbv(0)[32:])
    function_macro_inst = function_macro(reset, clk, i, o, chainIn, chainOut, inject, replies, flashReq, flashRep, toMacro, flash_size, skip,
                                         [0x13, 0x0F, 0x11, 0xFF])
    function_macro_inst.convert(hdl=hdl)

convert_function_macro(hdl='VHDL')
