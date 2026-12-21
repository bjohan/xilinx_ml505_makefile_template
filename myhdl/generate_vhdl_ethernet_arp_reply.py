from myhdl import *
from interface_axi4s import Axi4sInterface
from component_ethernet_arp_reply import ethernet_arp_reply

def convert_ethernet_arp_reply(hdl):
    clk = Signal(False)
    reset = ResetSignal(False, active=1, isasync=False)
    hdr = Signal(intbv(0)[8*44:])
    take, match, idle = Signal(False), Signal(False), Signal(False)
    o = Axi4sInterface(8)
    dst, mac = Signal(intbv(0)[48:]), Signal(intbv(0)[48:])
    ip = Signal(intbv(0)[32:])
    ethernet_arp_reply_inst = ethernet_arp_reply(reset, clk, hdr, take, match, idle, o, dst, mac, ip)
    ethernet_arp_reply_inst.convert(hdl=hdl)

convert_ethernet_arp_reply(hdl='VHDL')
