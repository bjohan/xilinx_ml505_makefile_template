from myhdl import *
from interface_axi4s import Axi4sInterface


from component_axi4s_ethernet_layer import axi4s_ethernet_layer

def convert_axi4s_ethernet_layer(hdl):
    clk = Signal(False)
    reset = ResetSignal(False, active=1, isasync=False)

    i = Axi4sInterface(8)

    payload = Axi4sInterface(8);

    axi4s_ethernet_layer_inst = axi4s_ethernet_layer(reset, clk, i, payload)

    axi4s_ethernet_layer_inst.convert(hdl=hdl);


convert_axi4s_ethernet_layer(hdl='VHDL')
