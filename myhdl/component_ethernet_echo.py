from myhdl import *

from interface_axi4s import Axi4sInterface
from component_ethernet_gmii_rx import ethernet_gmii_rx
from component_axi4s_unpack_ethernet import axi4s_unpack_ethernet
from component_axi4s_prepender import axi4s_prepender
from component_axi4s_pack_ethernet import axi4s_pack_ethernet
from component_ethernet_gmii_tx import ethernet_gmii_tx

# Sends every good frame back to its sender, from mac. A first test of the GMII
# paths. goodFrame pulses for each frame received with a good FCS, badFrame for each
# dropped. pack_ethernet takes the addresses with the first payload word, while
# unpack_ethernet still holds them.
@block
def ethernet_echo(reset_rx, clk_rx, rxd, rx_dv, reset, clk, txd, tx_en, tx_er, mac, goodFrame, badFrame):
    received = Axi4sInterface(8)
    payload = Axi4sInterface(8)
    typed = Axi4sInterface(8)
    reply = Axi4sInterface(8)
    packetLength = Signal(intbv(0)[16:])
    dst = Signal(modbv(0)[48:])
    src = Signal(modbv(0)[48:])
    etherType = Signal(modbv(0)[16:])
    headerValid = Signal(False)
    headerReady = Signal(True)      # not driven; the header is always taken
    packValid = Signal(False)
    packReady = Signal(False)

    rx_inst = ethernet_gmii_rx(reset_rx, clk_rx, rxd, rx_dv, reset, clk, received, packetLength, badFrame)
    unpack_inst = axi4s_unpack_ethernet(reset, clk, received, payload, dst, src, etherType, headerValid, headerReady)
    type_inst = axi4s_prepender(reset, clk, payload, typed, etherType)
    pack_inst = axi4s_pack_ethernet(reset, clk, typed, reply, src, mac, packValid, packReady)
    tx_inst = ethernet_gmii_tx(reset, clk, reply, txd, tx_en, tx_er)

    @always_comb
    def count():
        goodFrame.next = received.valid and received.ready and received.last

    return rx_inst, unpack_inst, type_inst, pack_inst, tx_inst, count
