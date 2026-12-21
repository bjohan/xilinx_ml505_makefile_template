from myhdl import *
from interface_axi4s import Axi4sInterface
from component_ethernet_gmii_tx import ethernet_gmii_tx

def convert_ethernet_gmii_tx(hdl):
    clk = Signal(False)
    reset = ResetSignal(False, active=1, isasync=False)
    i = Axi4sInterface(8)
    txd = Signal(intbv(0)[8:])
    tx_en = Signal(False)
    tx_er = Signal(False)
    ethernet_gmii_tx_inst = ethernet_gmii_tx(reset, clk, i, txd, tx_en, tx_er)
    ethernet_gmii_tx_inst.convert(hdl=hdl)

convert_ethernet_gmii_tx(hdl='VHDL')
