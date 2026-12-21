from myhdl import *
from component_ethernet_echo import ethernet_echo

def convert_ethernet_echo(hdl):
    clk_rx = Signal(False)
    reset_rx = ResetSignal(False, active=1, isasync=False)
    clk = Signal(False)
    reset = ResetSignal(False, active=1, isasync=False)
    rxd = Signal(intbv(0)[8:])
    rx_dv = Signal(False)
    txd = Signal(intbv(0)[8:])
    tx_en = Signal(False)
    tx_er = Signal(False)
    mac = Signal(intbv(0)[48:])
    goodFrame = Signal(False)
    badFrame = Signal(False)
    ethernet_echo_inst = ethernet_echo(reset_rx, clk_rx, rxd, rx_dv, reset, clk, txd, tx_en, tx_er, mac, goodFrame, badFrame)
    ethernet_echo_inst.convert(hdl=hdl)

convert_ethernet_echo(hdl='VHDL')
