from myhdl import *
from interface_axi4s import Axi4sInterface, tbTransmitSequence, tbReceiveSequence
from component_axi4s_receive_ethernet import axi4s_receive_ethernet
from component_axi4s_unpack_ethernet import axi4s_unpack_ethernet
from component_axi4s_unpack_arp import axi4s_unpack_arp
from component_axi4s_pack_arp import axi4s_pack_arp
from component_axi4s_pack_ethernet import axi4s_pack_ethernet
from component_axi4s_prepender import axi4s_prepender
from component_axi4s_ethernet_valid_framer import axi4s_ethernet_valid_framer
import struct

test_data =     []
read_data =     []
read_last =     []
read_delay =    []

test_valid=     []


def load_binary_ethernet_file(fn):
    test_data = [1]
    read_data = [1]
    read_last = [1]
    read_delay = [1]

    test_valid= [1]
    tbdat = open(fn, 'rb')
    dat = tbdat.read()
    dvPrev = 0
    for i in range(len(dat)>>1):
        a = struct.unpack("H", dat[i*2:i*2+2])[0]
        valid = (a & 0x80) >> 7
        data = a >> 8
        if valid and not dvPrev and data == 0xD5:
            valid = 0           # the SFD is stripped before these components
        dvPrev = (a & 0x80) >> 7
        test_data.append(data)
        if test_valid[-1] == 1 and valid == 0:
            read_last[-1]=1
        if valid:                   # one read entry per valid byte
            read_data.append(data)
            read_delay.append(0)
            read_last.append(0)
        test_valid.append(valid)
    return test_data[1:], read_data[1:], read_last[1:], read_delay[1:], test_valid[1:]



for i in range(1):
    td, rd, l, d, v = load_binary_ethernet_file("tbdata/arp_request.bin")
    print("Length of test data", len(rd))
    test_data+=td
    read_data+=rd
    read_last+=l
    read_delay+=d
    test_valid+=v

@block
def test_axi4s_pack_ethernet():
    clk = Signal(False)
    reset = ResetSignal(0, active=1, isasync=False)
   
    rxdata = Signal(intbv(0)[8:])
    rx_dv = Signal(False)
    framed = Axi4sInterface(8)
    badFrame = Signal(False)
    framer_inst = axi4s_ethernet_valid_framer(reset, clk, rxdata, rx_dv, framed)

    valids = Axi4sInterface(8);
    ethernetPayload = Axi4sInterface(8);
    arpPayload = Axi4sInterface(8);
    ethernetTypeAndPayload = Axi4sInterface(8);
    arpGenerated= Axi4sInterface(8);
    ethernetGenerated= Axi4sInterface(8);


    #Ethernet frame signals
    dst = Signal(modbv(0)[48:])
    src = Signal(modbv(0)[48:])
    etherType = Signal(modbv(0)[16:])

    ethernetHeaderValid = Signal(True)
    ethernetHeaderReady = Signal(True)


    packetLength = Signal(intbv(0)[16:])
    axi4s_receive_ethernet_inst = axi4s_receive_ethernet(reset, clk, framed, valids, packetLength, badFrame)
    axi4s_unpack_ethernet_inst = axi4s_unpack_ethernet(reset, clk, valids, ethernetPayload, dst, src, etherType, ethernetHeaderValid, ethernetHeaderReady)
    
    # pack_ethernet expects the ethertype at the head of the stream, as axi4s_ethernet_layer outputs it
    axi4s_prepender_inst = axi4s_prepender(reset, clk, ethernetPayload, ethernetTypeAndPayload, etherType)
    axi4s_pack_ethernet_inst = axi4s_pack_ethernet(reset, clk, ethernetTypeAndPayload, ethernetGenerated, dst, src, ethernetHeaderValid, ethernetHeaderReady)

    @always(delay(10))
    def clkgen():
        if clk:
            clk.next = 0
        else:
            clk.next = 1

    @instance
    def monitor():
        for i in range(300):
            yield clk.posedge
        print("Simulation did not end successfully")
        yield clk.posedge
        yield clk.posedge
        yield clk.posedge
        yield clk.posedge
        quit(-1)

    @instance
    def gen_reset():
        reset.next = 1
        for i in range(3):
            yield clk.posedge
        reset.next = 0
        yield clk.posedge

    @instance
    def read():
        yield reset.negedge
        arpPayload.ready.next = 1
        yield clk.posedge
        yield tbReceiveSequence(clk, ethernetGenerated, read_data, read_last, read_delay)
        print("Read correct packet")
        raise StopSimulation("Simulation ended successfully")
        #ethernetGenerated.ready.next = 1

    @instance
    def write():
        yield reset.negedge
        for d, v in zip(test_data, test_valid):
            rx_dv.next = v
            rxdata.next = d
            yield clk.posedge

    return clkgen, framer_inst, gen_reset, monitor, axi4s_receive_ethernet_inst, axi4s_unpack_ethernet_inst, axi4s_pack_ethernet_inst, axi4s_prepender_inst, write, read



tb = test_axi4s_pack_ethernet();
tb.config_sim(trace=True)
tb.run_sim();
