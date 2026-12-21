from myhdl import *
from interface_axi4s import Axi4sInterface, tbReceiveSequence
from component_axi4s_receive_ethernet import axi4s_receive_ethernet
from component_axi4s_unpack_ethernet import axi4s_unpack_ethernet
from component_axi4s_unpack_arp import axi4s_unpack_arp
from component_axi4s_ethernet_valid_framer import axi4s_ethernet_valid_framer
import struct

def load_phy_capture(fn):
    # Each 16-bit word is one PHY byte: data in the high byte, rx_dv in bit 7
    dat = open(fn, 'rb').read()
    words = struct.unpack("<%dH" % (len(dat)//2), dat)
    return [w >> 8 for w in words], [(w >> 7) & 1 for w in words]

# Noise, then a captured broadcast ARP request
capture_data, capture_dv = load_phy_capture("tbdata/arp_request.bin")
capture_dv[capture_dv.index(1)] = 0     # the SFD is stripped before these components
test_data =  [0xA0, 0xA1, 0xA2, 0xA3, 0xB0, 0xB1, 0xB2, 0xB3, 0xC0, 0xC1, 0xC2, 0xC3, 0xaa, 0xbb, 0xcc] + capture_data
test_valid = [1,    0,    1,    1,    1,    0,    0,    1,    1,    1,    1,    0,    0,    0,    0   ] + capture_dv

def swap(value, nbytes):
    # The unpacked fields hold the first received byte in the lowest bits
    return int.from_bytes(value.to_bytes(nbytes, 'big'), 'little')

@block
def test_axi4s_unpack_arp():
    clk = Signal(False)
    reset = ResetSignal(0, active=1, isasync=False)
    rxdata = Signal(intbv(0)[8:])
    rx_dv = Signal(False)
    framed = Axi4sInterface(8)
    badFrame = Signal(False)
    framer_inst = axi4s_ethernet_valid_framer(reset, clk, rxdata, rx_dv, framed)
    packetLength = Signal(intbv(0)[16:])

    receivedFrames = Axi4sInterface(8)
    ethernetPayload = Axi4sInterface(8)
    arpPayload = Axi4sInterface(8)

    #Ethernet frame signals
    dst = Signal(modbv(0)[48:])
    src = Signal(modbv(0)[48:])
    etherType = Signal(modbv(0)[16:])
    ethernetHeaderValid = Signal(True)
    ethernetHeaderReady = Signal(True)

    #ARP frame signals
    hardware_type = Signal(modbv(0)[16:])
    protocol_type = Signal(modbv(0)[16:])
    hardware_size = Signal(modbv(0)[8:])
    protocol_size = Signal(modbv(0)[8:])
    opcode = Signal(modbv(0)[16:])
    sender_mac = Signal(modbv(0)[48:])
    sender_ip = Signal(modbv(0)[32:])
    target_mac = Signal(modbv(0)[48:])
    target_ip = Signal(modbv(0)[32:])
    arpHeaderValid = Signal(True)
    arpHeaderReady = Signal(True)

    axi4s_receive_ethernet_inst = axi4s_receive_ethernet(reset, clk,
        framed, receivedFrames,
        packetLength, badFrame)
    axi4s_unpack_ethernet_inst = axi4s_unpack_ethernet(reset, clk,
        receivedFrames, ethernetPayload,
        dst, src, etherType,
        ethernetHeaderValid, ethernetHeaderReady)
    axi4s_unpack_arp_inst = axi4s_unpack_arp(reset, clk,
        ethernetPayload, arpPayload,
        hardware_type, protocol_type, hardware_size, protocol_size, opcode,
        sender_mac, sender_ip, target_mac, target_ip,
        arpHeaderValid, arpHeaderReady)

    @always(delay(10))
    def clkgen():
        clk.next = not clk

    @instance
    def monitor():
        for i in range(300):
            yield clk.posedge
        print("Simulation did not end successfully")
        quit(-1)

    @instance
    def gen_reset():
        reset.next = 1
        for i in range(3):
            yield clk.posedge
        reset.next = 0

    @instance
    def write():
        yield reset.negedge
        for d, v in zip(test_data, test_valid):
            rx_dv.next = v
            rxdata.next = d
            yield clk.posedge

    @instance
    def read():
        yield reset.negedge
        # ARP request in tbdata/arp_request.bin, in network byte order
        expected = [("hardware_type", hardware_type, swap(0x0001, 2)),
                    ("protocol_type", protocol_type, swap(0x0800, 2)),
                    ("hardware_size", hardware_size, 6),
                    ("protocol_size", protocol_size, 4),
                    ("opcode", opcode, swap(0x0001, 2)),
                    ("sender_mac", sender_mac, swap(0x00044BE54077, 6)),
                    ("sender_ip", sender_ip, swap(0xAC150003, 4)),
                    ("target_mac", target_mac, 0),
                    ("target_ip", target_ip, swap(0xAC150A05, 4))]
        while not (arpHeaderValid and arpHeaderReady):
            yield clk.posedge
        for name, field, value in expected:
            if field != value:
                print("ARP header field", name, "does not match. Got", hex(field), "expected", hex(value))
                quit(-1)
        # The rest of the ethernet payload is 18 bytes of padding
        yield tbReceiveSequence(clk, arpPayload, [0]*18, [0]*17+[1], [0]*18)
        raise StopSimulation("Simulation ended successfully")

    return (clkgen, framer_inst, monitor, gen_reset, write, read,
            axi4s_receive_ethernet_inst, axi4s_unpack_ethernet_inst, axi4s_unpack_arp_inst)

tb = test_axi4s_unpack_arp()
tb.config_sim(trace=True)
tb.run_sim()
