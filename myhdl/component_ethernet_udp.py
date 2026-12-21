from myhdl import *

from interface_axi4s import Axi4sInterface
from component_ethernet_gmii_rx import ethernet_gmii_rx
from component_axi4s_skidbuf import axi4s_skidbuf
from component_axi4s_head_unpacker import axi4s_head_unpacker
from component_ethernet_arp_reply import ethernet_arp_reply
from component_ethernet_icmp_echo import ethernet_icmp_echo
from component_ethernet_udp_rx import ethernet_udp_rx
from component_ethernet_udp_tx import ethernet_udp_tx
from component_axi4s_switch import axi4s_switch
from component_axi4s_drop import axi4s_drop
from component_axi4s_pack_ethernet import axi4s_pack_ethernet
from component_axi4s_merge import axi4s_merge
from component_ethernet_gmii_tx import ethernet_gmii_tx

# UDP over GMII, from mac and ip; also answers ARP requests for ip and pings. The payload
# of each UDP packet to udpPort comes out on requests, one frame per packet. Each frame
# on replies is sent as a UDP packet to whoever sent the last request. Other frames are
# dropped. The first 44 bytes of each frame go into a register; the rest is routed to
# the ping reply or requests, or dropped. While requests waits, so do ARP and ping. They
# also wait while a UDP packet is sent, so a flood at line rate can fill the receive FIFO;
# frames that don't fit are dropped whole.
# goodFrame pulses for each frame received with a good FCS, badFrame for each dropped
# for a bad one.
@block
def ethernet_udp(reset_rx, clk_rx, rxd, rx_dv, reset, clk, txd, tx_en, tx_er, mac, ip, udpPort, requests, replies, goodFrame, badFrame):
    received = Axi4sInterface(8)
    buffered = Axi4sInterface(8)
    tail = Axi4sInterface(8)
    icmpTail = Axi4sInterface(8)
    otherTail = Axi4sInterface(8)
    udpTail = Axi4sInterface(8)
    dropTail = Axi4sInterface(8)
    arpOut = Axi4sInterface(8)
    icmpOut = Axi4sInterface(8)
    udpOut = Axi4sInterface(8)
    udpOutBuffered = Axi4sInterface(8)
    arpFrame = Axi4sInterface(8)
    icmpFrame = Axi4sInterface(8)
    udpFrame = Axi4sInterface(8)
    answers = Axi4sInterface(8)
    frames = Axi4sInterface(8)
    packetLength = Signal(intbv(0)[16:])
    hdr = Signal(modbv(0)[8*44:])
    hdrValid = Signal(False)
    hdrReady = Signal(False)
    hdrWords = Signal(intbv(0)[16:])
    take = Signal(False)
    arpMatch = Signal(False)
    arpIdle = Signal(False)
    arpDst = Signal(modbv(0)[48:])
    icmpMatch = Signal(False)
    notIcmp = Signal(False)
    icmpDst = Signal(modbv(0)[48:])
    udpMatch = Signal(False)
    notUdp = Signal(False)
    udpDst = Signal(modbv(0)[48:])
    udpDstIp = Signal(modbv(0)[32:])
    udpDstPort = Signal(modbv(0)[16:])
    arpPackValid = Signal(False)
    arpPackReady = Signal(False)
    icmpPackValid = Signal(False)
    icmpPackReady = Signal(False)
    udpPackValid = Signal(False)
    udpPackReady = Signal(False)

    rx_inst = ethernet_gmii_rx(reset_rx, clk_rx, rxd, rx_dv, reset, clk, received, packetLength, badFrame)
    # Registers that keep long paths between the blocks out of timing
    skidbuf_inst = axi4s_skidbuf(reset, clk, received, buffered)
    udp_skidbuf_inst = axi4s_skidbuf(reset, clk, udpOut, udpOutBuffered)
    head_inst = axi4s_head_unpacker(reset, clk, buffered, tail, hdr, hdrValid, hdrReady, hdrWords)
    arp_inst = ethernet_arp_reply(reset, clk, hdr, take, arpMatch, arpIdle, arpOut, arpDst, mac, ip)
    icmp_inst = ethernet_icmp_echo(reset, clk, hdr, take, icmpMatch, icmpTail, icmpOut, icmpDst, mac, ip)
    udp_rx_inst = ethernet_udp_rx(reset, clk, hdr, take, udpMatch, udpTail, requests, udpDst, udpDstIp, udpDstPort, mac, ip, udpPort)
    udp_tx_inst = ethernet_udp_tx(reset, clk, replies, udpOut, ip, udpPort, udpDstIp, udpDstPort)
    icmp_switch_inst = axi4s_switch(reset, clk, tail, icmpTail, otherTail, icmpMatch, notIcmp)
    udp_switch_inst = axi4s_switch(reset, clk, otherTail, udpTail, dropTail, udpMatch, notUdp)
    drop_inst = axi4s_drop(dropTail)
    arp_pack_inst = axi4s_pack_ethernet(reset, clk, arpOut, arpFrame, arpDst, mac, arpPackValid, arpPackReady)
    icmp_pack_inst = axi4s_pack_ethernet(reset, clk, icmpOut, icmpFrame, icmpDst, mac, icmpPackValid, icmpPackReady)
    udp_pack_inst = axi4s_pack_ethernet(reset, clk, udpOutBuffered, udpFrame, udpDst, mac, udpPackValid, udpPackReady)
    answers_merge_inst = axi4s_merge(reset, clk, arpFrame, icmpFrame, answers)
    frames_merge_inst = axi4s_merge(reset, clk, answers, udpFrame, frames)
    tx_inst = ethernet_gmii_tx(reset, clk, frames, txd, tx_en, tx_er)

    @always_comb
    def handshake():
        # An ARP request waits until the packer has sent the previous reply
        hdrReady.next = not arpMatch or arpIdle
        notIcmp.next = not icmpMatch
        notUdp.next = not udpMatch

    @always_comb
    def taken():
        take.next = hdrValid and hdrReady
        goodFrame.next = received.valid and received.ready and received.last

    return (rx_inst, skidbuf_inst, udp_skidbuf_inst, head_inst, arp_inst, icmp_inst, udp_rx_inst, udp_tx_inst,
            icmp_switch_inst, udp_switch_inst, drop_inst, arp_pack_inst, icmp_pack_inst, udp_pack_inst,
            answers_merge_inst, frames_merge_inst, tx_inst, handshake, taken)
