from myhdl import *
from interface_axi4s import Axi4sInterface
from component_ethernet_udp_tx import ethernet_udp_tx

def convert_ethernet_udp_tx(hdl):
    clk = Signal(False)
    reset = ResetSignal(False, active=1, isasync=False)
    i, o = Axi4sInterface(8), Axi4sInterface(8)
    ip, dstIp = Signal(intbv(0)[32:]), Signal(intbv(0)[32:])
    srcPort, dstPort = Signal(intbv(0)[16:]), Signal(intbv(0)[16:])
    ethernet_udp_tx_inst = ethernet_udp_tx(reset, clk, i, o, ip, srcPort, dstIp, dstPort)
    ethernet_udp_tx_inst.convert(hdl=hdl)

convert_ethernet_udp_tx(hdl='VHDL')
