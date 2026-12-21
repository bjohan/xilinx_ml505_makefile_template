from myhdl import *

from interface_axi4s import Axi4sInterface
from component_ethernet_gmii_rx import ethernet_gmii_rx
from component_axi4s_head_unpacker import axi4s_head_unpacker
from component_ethernet_arp_reply import ethernet_arp_reply
from component_ethernet_icmp_echo import ethernet_icmp_echo
from component_axi4s_switch import axi4s_switch
from component_axi4s_drop import axi4s_drop
from component_axi4s_pack_ethernet import axi4s_pack_ethernet
from component_axi4s_merge import axi4s_merge
from component_ethernet_gmii_tx import ethernet_gmii_tx

# Answers ARP requests for ip and pings to ip, from mac, over GMII; other frames are
# dropped. The first 44 bytes of each frame go into a register; the rest is routed to
# the ping reply or dropped. goodFrame pulses for each frame received with a good FCS,
# badFrame for each dropped for a bad one.
@block
def ethernet_ping(reset_rx, clk_rx, rxd, rx_dv, reset, clk, txd, tx_en, tx_er, mac, ip, goodFrame, badFrame):
    received = Axi4sInterface(8)
    tail = Axi4sInterface(8)
    icmpTail = Axi4sInterface(8)
    dropTail = Axi4sInterface(8)
    arpOut = Axi4sInterface(8)
    icmpOut = Axi4sInterface(8)
    arpFrame = Axi4sInterface(8)
    icmpFrame = Axi4sInterface(8)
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
    arpPackValid = Signal(False)
    arpPackReady = Signal(False)
    icmpPackValid = Signal(False)
    icmpPackReady = Signal(False)

    rx_inst = ethernet_gmii_rx(reset_rx, clk_rx, rxd, rx_dv, reset, clk, received, packetLength, badFrame)
    head_inst = axi4s_head_unpacker(reset, clk, received, tail, hdr, hdrValid, hdrReady, hdrWords)
    arp_inst = ethernet_arp_reply(reset, clk, hdr, take, arpMatch, arpIdle, arpOut, arpDst, mac, ip)
    icmp_inst = ethernet_icmp_echo(reset, clk, hdr, take, icmpMatch, icmpTail, icmpOut, icmpDst, mac, ip)
    switch_inst = axi4s_switch(reset, clk, tail, icmpTail, dropTail, icmpMatch, notIcmp)
    drop_inst = axi4s_drop(dropTail)
    arp_pack_inst = axi4s_pack_ethernet(reset, clk, arpOut, arpFrame, arpDst, mac, arpPackValid, arpPackReady)
    icmp_pack_inst = axi4s_pack_ethernet(reset, clk, icmpOut, icmpFrame, icmpDst, mac, icmpPackValid, icmpPackReady)
    merge_inst = axi4s_merge(reset, clk, arpFrame, icmpFrame, frames)
    tx_inst = ethernet_gmii_tx(reset, clk, frames, txd, tx_en, tx_er)

    @always_comb
    def handshake():
        # An ARP request waits until the packer has sent the previous reply
        hdrReady.next = not arpMatch or arpIdle
        notIcmp.next = not icmpMatch

    @always_comb
    def taken():
        take.next = hdrValid and hdrReady
        goodFrame.next = received.valid and received.ready and received.last

    return (rx_inst, head_inst, arp_inst, icmp_inst, switch_inst, drop_inst,
            arp_pack_inst, icmp_pack_inst, merge_inst, tx_inst, handshake, taken)
