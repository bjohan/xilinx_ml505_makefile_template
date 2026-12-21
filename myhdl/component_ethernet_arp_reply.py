from myhdl import *

from interface_axi4s import Axi4sInterface
from component_axi4s_pack_arp import axi4s_pack_arp
from component_axi4s_prepender import axi4s_prepender

# Answers ARP requests for ip. hdr holds the first 44 bytes of a frame, byte n in bits
# 8n+7..8n. match: hdr is an ARP request (hardware type 1, protocol IPv4) for ip.
# On take, the requester's MAC and IP are latched and the reply goes out on o:
# ethertype, then the 28 ARP bytes, for pack_ethernet. dst holds the requester's MAC
# until the next take. idle: a new request can be taken. Fields are sent lowest
# byte first, so network-order values are byte-swapped below.
@block
def ethernet_arp_reply(reset, clk, hdr, take, match, idle, o, dst, mac, ip):
    # Fields of the reply that never change (not driven; constants)
    etherType = Signal(modbv(0x0608)[16:])      # 0x0806, ARP
    hardwareType = Signal(modbv(0x0100)[16:])   # 1, Ethernet
    protocolType = Signal(modbv(0x0008)[16:])   # 0x0800, IPv4
    hardwareSize = Signal(modbv(6)[8:])
    protocolSize = Signal(modbv(4)[8:])
    opcode = Signal(modbv(0x0200)[16:])         # 2, reply

    arp = Axi4sInterface(8)
    reqMac = Signal(modbv(0)[48:])
    reqIp = Signal(modbv(0)[32:])
    pending = Signal(False)         # the reply waits for the packer
    isMatch = Signal(False)         # copy of match; VHDL cannot read out ports
    packerReady = Signal(False)

    pack_inst = axi4s_pack_arp(reset, clk, arp, hardwareType, protocolType, hardwareSize, protocolSize,
                               opcode, mac, ip, reqMac, reqIp, pending, packerReady)
    type_inst = axi4s_prepender(reset, clk, arp, o, etherType)

    @always_comb
    def decide():
        isMatch.next = (hdr[112:96] == 0x0608 and     # ethertype 0x0806, ARP
                        hdr[128:112] == 0x0100 and    # hardware type 1, Ethernet
                        hdr[144:128] == 0x0008 and    # protocol 0x0800, IPv4
                        hdr[152:144] == 6 and hdr[160:152] == 4 and
                        hdr[176:160] == 0x0100 and    # opcode 1, request
                        hdr[336:304] == ip)           # target IP
        idle.next = packerReady and not pending
        dst.next = reqMac

    @always_comb
    def out_copy():
        match.next = isMatch

    @always_seq(clk.posedge, reset=reset)
    def logic():
        if pending and packerReady:
            pending.next = 0
        if take and isMatch:
            reqMac.next = hdr[224:176]              # sender MAC
            reqIp.next = hdr[256:224]               # sender IP
            pending.next = 1

    return pack_inst, type_inst, decide, out_copy, logic
