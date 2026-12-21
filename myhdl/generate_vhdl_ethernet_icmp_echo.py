from myhdl import *
from interface_axi4s import Axi4sInterface
from component_ethernet_icmp_echo import ethernet_icmp_echo

def convert_ethernet_icmp_echo(hdl):
    clk = Signal(False)
    reset = ResetSignal(False, active=1, isasync=False)
    hdr = Signal(intbv(0)[8*44:])
    take, match = Signal(False), Signal(False)
    i, o = Axi4sInterface(8), Axi4sInterface(8)
    dst, mac = Signal(intbv(0)[48:]), Signal(intbv(0)[48:])
    ip = Signal(intbv(0)[32:])
    ethernet_icmp_echo_inst = ethernet_icmp_echo(reset, clk, hdr, take, match, i, o, dst, mac, ip)
    ethernet_icmp_echo_inst.convert(hdl=hdl)

convert_ethernet_icmp_echo(hdl='VHDL')
