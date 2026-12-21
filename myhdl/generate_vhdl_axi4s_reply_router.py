from myhdl import *
from interface_axi4s import Axi4sInterface
from component_axi4s_reply_router import axi4s_reply_router

def convert_axi4s_reply_router(hdl):
    clk = Signal(False)
    reset = ResetSignal(False, active=1, isasync=False)
    ia, ib, o = Axi4sInterface(8), Axi4sInterface(8), Axi4sInterface(8)
    r, oa, ob = Axi4sInterface(8), Axi4sInterface(8), Axi4sInterface(8)
    axi4s_reply_router_inst = axi4s_reply_router(reset, clk, ia, ib, o, r, oa, ob, 2048)
    axi4s_reply_router_inst.convert(hdl=hdl)

convert_axi4s_reply_router(hdl='VHDL')
