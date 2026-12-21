from myhdl import *
from interface_axi4s import Axi4sInterface
from component_function_gpio import function_gpio

def convert_function_gpio(hdl):
    clk = Signal(False)
    reset = ResetSignal(False, active=1, isasync=False)
    i = Axi4sInterface(8)
    o = Axi4sInterface(8)
    gpo = Signal(intbv(0)[8:])
    gpi = Signal(intbv(0)[4:])
    function_gpio_inst = function_gpio(reset, clk, i, o, gpo, gpi)
    function_gpio_inst.convert(hdl=hdl)

convert_function_gpio(hdl='VHDL')
