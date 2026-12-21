from myhdl import *

from component_axi4s_prepender import axi4s_prepender

# Answers pings to ip. hdr holds the first 44 bytes of a frame, byte n in bits
# 8n+7..8n. match: hdr is an ICMP echo request to mac and ip, in IPv4 without
# options. i: the rest of the frame after the 44 bytes. o: the reply for
# pack_ethernet: ethertype, the IPv4 header with source and destination swapped (its
# checksum stays valid), ICMP type 0 with the checksum updated (RFC 1624), then i.
# dst holds the requester's MAC from take until the next take. Fields are sent lowest
# byte first, so network-order values are byte-swapped below.
@block
def ethernet_icmp_echo(reset, clk, hdr, take, match, i, o, dst, mac, ip):
    reply = Signal(modbv(0)[8*32:])
    reqMac = Signal(modbv(0)[48:])
    checksum = Signal(modbv(0)[16:])
    sum17 = Signal(modbv(0)[17:])
    isMatch = Signal(False)         # copy of match; VHDL cannot read out ports

    prepender_inst = axi4s_prepender(reset, clk, i, o, reply)

    @always_comb
    def decide():
        isMatch.next = (hdr[48:0] == mac and
                        hdr[112:96] == 0x0008 and     # ethertype 0x0800, IPv4
                        hdr[120:112] == 0x45 and      # version 4, header 20 bytes
                        hdr[192:184] == 1 and         # protocol 1, ICMP
                        hdr[272:240] == ip and        # destination IP
                        hdr[280:272] == 8 and         # echo request
                        hdr[288:280] == 0)
        dst.next = reqMac

    @always_comb
    def add():
        # Type 8 -> 0 lowers the first ICMP word by 0x0800, so the checksum rises by
        # 0x0800, ones' complement. The checksum is sent high byte first.
        sum17.next = concat(hdr[296:288], hdr[304:296]) + 0x0800

    @always_comb
    def fold():
        checksum.next = sum17[16:0] + sum17[16]

    @always_comb
    def out_copy():
        match.next = isMatch

    @always_comb
    def build():
        reply.next[112:0] = hdr[208:96]             # ethertype up to the IP checksum
        reply.next[144:112] = hdr[272:240]          # source: the request's destination
        reply.next[176:144] = hdr[240:208]          # destination: the request's source
        reply.next[184:176] = 0                     # echo reply
        reply.next[192:184] = hdr[288:280]          # code
        reply.next[200:192] = checksum[16:8]
        reply.next[208:200] = checksum[8:0]
        reply.next[256:208] = hdr[352:304]          # identifier, sequence, 2 data bytes

    @always_seq(clk.posedge, reset=reset)
    def logic():
        if take and isMatch:
            reqMac.next = hdr[96:48]                # source MAC

    return prepender_inst, decide, out_copy, add, fold, build, logic
