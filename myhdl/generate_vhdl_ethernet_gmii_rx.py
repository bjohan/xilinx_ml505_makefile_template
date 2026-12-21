from myhdl import *
from interface_axi4s import Axi4sInterface
from component_ethernet_gmii_rx import ethernet_gmii_rx

def convert_ethernet_gmii_rx(hdl):
    clk_rx = Signal(False)
    reset_rx = ResetSignal(False, active=1, isasync=False)
    clk = Signal(False)
    reset = ResetSignal(False, active=1, isasync=False)
    rxd = Signal(intbv(0)[8:])
    rx_dv = Signal(False)
    o = Axi4sInterface(8)
    packetLength = Signal(intbv(0)[16:])
    badFrame = Signal(False)
    ethernet_gmii_rx_inst = ethernet_gmii_rx(reset_rx, clk_rx, rxd, rx_dv, reset, clk, o, packetLength, badFrame)
    ethernet_gmii_rx_inst.convert(hdl=hdl)

convert_ethernet_gmii_rx(hdl='VHDL')
