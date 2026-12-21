from myhdl import *
from interface_axi4s import Axi4sInterface
from component_function_stream import function_stream

def convert_function_stream(hdl):
    clk = Signal(False)
    reset = ResetSignal(False, active=1, isasync=False)
    i = Axi4sInterface(8)
    o = Axi4sInterface(8)
    function_stream_inst = function_stream(reset, clk, i, o)
    function_stream_inst.convert(hdl=hdl)

convert_function_stream(hdl='VHDL')
