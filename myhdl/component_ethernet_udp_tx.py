from myhdl import *

from interface_axi4s import Axi4sInterface
from component_axi4s_packet_fifo import axi4s_packet_fifo
from component_axi4s_prepender import axi4s_prepender

# Sends each frame on i as a UDP packet from ip and srcPort to dstIp and dstPort. o:
# ethertype, IPv4 header, UDP header and payload, for pack_ethernet. A frame is sent when
# all of it is stored; the longest is 1472 bytes. The UDP checksum is 0, not used. dstIp
# and dstPort must be set 2 clocks before the frame's last word arrives. Addresses and
# ports are lowest byte first, so network-order values are byte-swapped below.
@block
def ethernet_udp_tx(reset, clk, i, o, ip, srcPort, dstIp, dstPort):
    stored = Axi4sInterface(8)
    discard = Signal(False)                 # not driven; never discards
    length = Signal(modbv(0)[16:])          # payload bytes of the frame in stored
    udpLength = Signal(modbv(0)[16:])
    totalLength = Signal(modbv(0)[16:])
    addressSum = Signal(modbv(0)[19:])
    addressFold = Signal(modbv(0)[17:])
    fixedSum = Signal(modbv(0)[16:])
    headerSum = Signal(modbv(0)[17:])
    checksum = Signal(modbv(0)[16:])
    header = Signal(modbv(0)[8*30:])

    fifo_inst = axi4s_packet_fifo(reset, clk, i, discard, stored, length, 2048)
    prepender_inst = axi4s_prepender(reset, clk, stored, o, header)

    @always_comb
    def lengths():
        udpLength.next = length + 8
        totalLength.next = length + 28

    # The IPv4 checksum: the ones' complement sum of the header's 16-bit words, inverted.
    # The sum doesn't depend on the byte order, so the words are added byte-swapped.
    @always_comb
    def fold_address():
        addressFold.next = addressSum[16:0] + addressSum[19:16]

    @always_seq(clk.posedge, reset=reset)
    def fixed():
        # 0x0045 + 0x0040 + 0x1140: version, don't fragment, TTL 64 and protocol 17
        addressSum.next = 0x11C5 + ip[16:0] + ip[32:16] + dstIp[16:0] + dstIp[32:16]
        fixedSum.next = addressFold[16:0] + addressFold[16]

    @always_comb
    def add_length():
        headerSum.next = fixedSum + concat(totalLength[8:0], totalLength[16:8])

    @always_comb
    def fold_length():
        checksum.next = ~(headerSum[16:0] + headerSum[16])

    @always_comb
    def build():
        header.next[16:0] = 0x0008                  # ethertype 0x0800
        header.next[32:16] = 0x0045                 # version 4, header 20 bytes
        header.next[48:32] = concat(totalLength[8:0], totalLength[16:8])
        header.next[64:48] = 0                      # identification
        header.next[80:64] = 0x0040                 # don't fragment
        header.next[96:80] = 0x1140                 # TTL 64, protocol 17
        header.next[112:96] = checksum
        header.next[144:112] = ip
        header.next[176:144] = dstIp
        header.next[192:176] = srcPort
        header.next[208:192] = dstPort
        header.next[224:208] = concat(udpLength[8:0], udpLength[16:8])
        header.next[240:224] = 0                    # no UDP checksum

    return fifo_inst, prepender_inst, lengths, fold_address, fixed, add_length, fold_length, build
