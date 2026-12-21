from myhdl import *
from interface_axi4s import Axi4sInterface
from component_ethernet_udp_rx import ethernet_udp_rx

def convert_ethernet_udp_rx(hdl):
    clk = Signal(False)
    reset = ResetSignal(False, active=1, isasync=False)
    hdr = Signal(intbv(0)[8*44:])
    take, match = Signal(False), Signal(False)
    i, o = Axi4sInterface(8), Axi4sInterface(8)
    srcMac, mac = Signal(intbv(0)[48:]), Signal(intbv(0)[48:])
    srcIp, ip = Signal(intbv(0)[32:]), Signal(intbv(0)[32:])
    srcPort, udpPort = Signal(intbv(0)[16:]), Signal(intbv(0)[16:])
    ethernet_udp_rx_inst = ethernet_udp_rx(reset, clk, hdr, take, match, i, o, srcMac, srcIp, srcPort, mac, ip, udpPort)
    ethernet_udp_rx_inst.convert(hdl=hdl)

convert_ethernet_udp_rx(hdl='VHDL')
