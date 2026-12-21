from myhdl import *

from interface_axi4s import Axi4sInterface
from component_axi4s_ethernet_valid_framer import axi4s_ethernet_valid_framer
from component_axi4s_async_fifo import axi4s_async_fifo
from component_axi4s_pop_head_until import axi4s_pop_head_until
from component_axi4s_receive_ethernet import axi4s_receive_ethernet

# Receives GMII in the PHY's clock domain (clk_rx) and gives frames, destination MAC
# to payload, in ours (clk). The preamble and SFD are stripped, frames with a bad FCS
# are dropped (badFrame pulses), and the FCS is removed. GMII cannot wait: the small
# FIFO only takes up the difference between the clocks, and everything after it
# always takes a word.
@block
def ethernet_gmii_rx(reset_rx, clk_rx, rxd, rx_dv, reset, clk, o, packetLength, badFrame):
    framed = Axi4sInterface(8)
    synced = Axi4sInterface(8)
    stripped = Axi4sInterface(8)
    sfd = Signal(intbv(0xD5)[8:])   # not driven; a constant

    framer_inst = axi4s_ethernet_valid_framer(reset_rx, clk_rx, rxd, rx_dv, framed)
    fifo_inst = axi4s_async_fifo(reset_rx, clk_rx, framed, reset, clk, synced, 16)
    pop_inst = axi4s_pop_head_until(reset, clk, synced, stripped, sfd, inclusive=True)
    receive_inst = axi4s_receive_ethernet(reset, clk, stripped, o, packetLength, badFrame)

    return framer_inst, fifo_inst, pop_inst, receive_inst
