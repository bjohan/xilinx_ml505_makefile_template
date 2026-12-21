from myhdl import *
from interface_axi4s import Axi4sInterface
from component_function_xadc import function_xadc

def convert_function_xadc(hdl):
    clk = Signal(False)
    reset = ResetSignal(False, active=1, isasync=False)
    i = Axi4sInterface(8)
    o = Axi4sInterface(8)
    drp_addr = Signal(intbv(0)[7:])
    drp_di = Signal(intbv(0)[16:])
    drp_do = Signal(intbv(0)[16:])
    drp_en = Signal(False)
    drp_we = Signal(False)
    drp_rdy = Signal(False)
    function_xadc_inst = function_xadc(reset, clk, i, o, drp_addr, drp_di, drp_do, drp_en, drp_we, drp_rdy)
    function_xadc_inst.convert(hdl=hdl)

convert_function_xadc(hdl='VHDL')
