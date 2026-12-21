from myhdl import *
from interface_axi4s import Axi4sInterface
from component_function_lcd_display import function_lcd_display

def convert_function_lcd_display(hdl):
    clk = Signal(False)
    reset = ResetSignal(False, active=1, isasync=False)
    i = Axi4sInterface(8)
    o = Axi4sInterface(8)
    lcd_data = Signal(intbv(0)[4:])
    lcd_e = Signal(False)
    lcd_rs = Signal(False)
    function_lcd_display_inst = function_lcd_display(reset, clk, i, o, lcd_data, lcd_e, lcd_rs)
    function_lcd_display_inst.convert(hdl=hdl)

convert_function_lcd_display(hdl='VHDL')
