from myhdl import *
from interface_axi4s import Axi4sInterface
from component_function_spi_flash import function_spi_flash

def convert_function_spi_flash(hdl):
    clk = Signal(False)
    reset = ResetSignal(False, active=1, isasync=False)
    i = Axi4sInterface(8)
    o = Axi4sInterface(8)
    size = Signal(intbv(0)[32:])
    sck, cs_n, mosi, miso = Signal(False), Signal(True), Signal(False), Signal(False)
    function_spi_flash_inst = function_spi_flash(reset, clk, i, o, size, sck, cs_n, mosi, miso)
    function_spi_flash_inst.convert(hdl=hdl)

convert_function_spi_flash(hdl='VHDL')
