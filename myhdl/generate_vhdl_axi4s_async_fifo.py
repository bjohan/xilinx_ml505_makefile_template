from myhdl import *
from interface_axi4s import Axi4sInterface
from component_axi4s_async_fifo import axi4s_async_fifo

def convert_axi4s_async_fifo(hdl):
    clk_w = Signal(False)
    reset_w = ResetSignal(False, active=1, isasync=False)
    clk_r = Signal(False)
    reset_r = ResetSignal(False, active=1, isasync=False)
    i = Axi4sInterface(8)
    o = Axi4sInterface(8)
    axi4s_async_fifo_inst = axi4s_async_fifo(reset_w, clk_w, i, reset_r, clk_r, o, 64)
    axi4s_async_fifo_inst.convert(hdl=hdl)

convert_axi4s_async_fifo(hdl='VHDL')
