from myhdl import *
from interface_axi4s import Axi4sInterface
from component_axi4s_drop import axi4s_drop

def convert_axi4s_drop(hdl):
    i = Axi4sInterface(8)
    axi4s_drop_inst = axi4s_drop(i)
    axi4s_drop_inst.convert(hdl=hdl)

convert_axi4s_drop(hdl='VHDL')
