from myhdl import *

from interface_axi4s import Axi4sInterface
from component_axi4s_prepender import axi4s_prepender
from component_axi4s_truncate_to_length import axi4s_truncate_to_length

# Receives UDP to mac, ip and udpPort. hdr holds the first 44 bytes of a frame, byte n in
# bits 8n+7..8n. match: hdr is a UDP packet for us with at least one payload byte, in
# IPv4 without options, not a fragment. i: the rest of the frame after the 44 bytes.
# o: the payload, one frame per packet, without the Ethernet padding. srcMac, srcIp and
# srcPort hold the sender from take until the next take. The IPv4 and UDP checksums are
# not checked; the FCS covers the same bytes. Addresses and ports are lowest byte first,
# so network-order values are byte-swapped below.
@block
def ethernet_udp_rx(reset, clk, hdr, take, match, i, o, srcMac, srcIp, srcPort, mac, ip, udpPort):
    joined = Axi4sInterface(8)
    first = Signal(modbv(0)[16:])           # the 2 payload bytes in hdr
    udpLength = Signal(modbv(0)[16:])
    payloadLength = Signal(modbv(0)[16:])
    isMatch = Signal(False)                 # copy of match; VHDL cannot read out ports

    prepender_inst = axi4s_prepender(reset, clk, i, joined, first)
    truncate_inst = axi4s_truncate_to_length(reset, clk, joined, o, payloadLength)

    @always_comb
    def fields():
        first.next = hdr[352:336]
        udpLength.next = concat(hdr[312:304], hdr[320:312])

    @always_comb
    def decide():
        isMatch.next = (hdr[48:0] == mac and
                        hdr[112:96] == 0x0008 and     # ethertype 0x0800, IPv4
                        hdr[120:112] == 0x45 and      # version 4, header 20 bytes
                        hdr[166:160] == 0 and         # no more fragments,
                        hdr[176:168] == 0 and         # fragment offset 0
                        hdr[192:184] == 17 and        # protocol 17, UDP
                        hdr[272:240] == ip and        # destination IP
                        hdr[304:288] == udpPort and   # destination port
                        udpLength > 8)                # the UDP header is 8 bytes

    @always_comb
    def out_copy():
        match.next = isMatch

    @always_seq(clk.posedge, reset=reset)
    def logic():
        if take and isMatch:
            srcMac.next = hdr[96:48]
            srcIp.next = hdr[240:208]
            srcPort.next = hdr[288:272]
            payloadLength.next = udpLength - 8

    return prepender_inst, truncate_inst, fields, decide, out_copy, logic
