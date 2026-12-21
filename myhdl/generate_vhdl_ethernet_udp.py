from myhdl import *
from interface_axi4s import Axi4sInterface
from component_ethernet_udp import ethernet_udp

def convert_ethernet_udp(hdl):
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
    ip = Signal(intbv(0)[32:])
    udpPort = Signal(intbv(0)[16:])
    requests = Axi4sInterface(8)
    replies = Axi4sInterface(8)
    goodFrame = Signal(False)
    badFrame = Signal(False)
    ethernet_udp_inst = ethernet_udp(reset_rx, clk_rx, rxd, rx_dv, reset, clk, txd, tx_en, tx_er, mac, ip, udpPort, requests, replies, goodFrame, badFrame)
    ethernet_udp_inst.convert(hdl=hdl)

convert_ethernet_udp(hdl='VHDL')
