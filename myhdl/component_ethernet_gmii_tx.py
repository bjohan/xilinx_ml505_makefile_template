from myhdl import *

from interface_axi4s import Axi4sInterface
from component_axi4s_prepender import axi4s_prepender
from component_axi4s_packet_fifo import axi4s_packet_fifo
from component_axi4s_gmii_tx import axi4s_gmii_tx

# Sends frames, destination MAC to FCS, on GMII: adds the preamble and SFD, and holds
# each frame until all of it is in, since GMII cannot pause inside a frame. Frames up
# to 2040 bytes.
@block
def ethernet_gmii_tx(reset, clk, i, txd, tx_en, tx_er):
    withPreamble = Axi4sInterface(8)
    buffered = Axi4sInterface(8)
    preamble = Signal(intbv(0xD555555555555555)[64:])  # not driven; 7 x 0x55, then D5
    discard = Signal(False)                             # not driven; never discards
    length = Signal(intbv(0)[16:])

    prepender_inst = axi4s_prepender(reset, clk, i, withPreamble, preamble)
    fifo_inst = axi4s_packet_fifo(reset, clk, withPreamble, discard, buffered, length, 2048)
    gmii_inst = axi4s_gmii_tx(reset, clk, buffered, txd, tx_en, tx_er)

    return prepender_inst, fifo_inst, gmii_inst
