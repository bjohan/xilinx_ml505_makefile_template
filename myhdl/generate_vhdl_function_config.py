from myhdl import *
from interface_axi4s import Axi4sInterface
from component_function_config import function_config

def convert_function_config(hdl):
    clk = Signal(False)
    reset = ResetSignal(False, active=1, isasync=False)
    i = Axi4sInterface(8)
    o = Axi4sInterface(8)
    icap_clk, icap_cs_n, icap_rdwr_n = Signal(False), Signal(True), Signal(False)
    icap_i, icap_o = Signal(intbv(0)[32:]), Signal(intbv(0)[32:])
    dna_clk, dna_read, dna_shift, dna_dout = Signal(False), Signal(False), Signal(False), Signal(False)
    usr_access = Signal(intbv(0)[32:])
    function_config_inst = function_config(reset, clk, i, o, icap_clk, icap_cs_n, icap_rdwr_n, icap_i, icap_o,
                                           dna_clk, dna_read, dna_shift, dna_dout, usr_access)
    function_config_inst.convert(hdl=hdl)

convert_function_config(hdl='VHDL')
