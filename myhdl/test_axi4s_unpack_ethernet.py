from myhdl import *
from interface_axi4s import Axi4sInterface, tbTransmitSequence, tbReceiveSequence
from component_axi4s_receive_ethernet import axi4s_receive_ethernet
from component_axi4s_unpack_ethernet import axi4s_unpack_ethernet
from component_axi4s_ethernet_valid_framer import axi4s_ethernet_valid_framer
import struct

test_data =     [0xA0, 0xA1, 0xA2, 0xA3, 0xB0, 0xB1, 0xB2, 0xB3, 0xC0, 0xC1, 0xC2, 0xC3, 0xaa, 0xbb, 0xcc]
read_data =     []
read_last =     []
read_delay =    []

test_valid=     [1,    0,    1,    1,    1,    0,    0,    1,    1,    1,    1,    0,    0,    0,    0]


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
    read_data+=rd[14:-4]
    read_last+=l[14:len(rd[:-4])]
    read_last[-1]=1
    read_delay+=d[14:-4]
    test_valid+=v
print(len(read_data), read_data)
print(len(read_last), read_last)
@block
def test_axi4s_unpack_ethernet():
    clk = Signal(False)
    reset = ResetSignal(0, active=1, isasync=False)
   
    rxdata = Signal(intbv(0)[8:])
    rx_dv = Signal(False)
    framed = Axi4sInterface(8)
    badFrame = Signal(False)
    framer_inst = axi4s_ethernet_valid_framer(reset, clk, rxdata, rx_dv, framed)

    valids = Axi4sInterface(8);
    payload = Axi4sInterface(8);

    dst = Signal(modbv(0)[48:])
    src = Signal(modbv(0)[48:])
    etherType = Signal(modbv(0)[16:])

    headerValid = Signal(True)
    headerReady = Signal(True)

    packetLength = Signal(intbv(0)[16:])
    axi4s_receive_ethernet_inst = axi4s_receive_ethernet(reset, clk, framed, valids, packetLength, badFrame)
    axi4s_unpack_ethernet_inst = axi4s_unpack_ethernet(reset, clk, valids, payload, dst, src, etherType, headerValid, headerReady)
    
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
        headerReady.next=1
        #payload.ready.next = 1
        #valids.ready.next = 1
        #print("done")
        yield tbReceiveSequence(clk, payload, read_data, read_last, read_delay);
        #for i in range(10):
        #    yield clk.posedge
        raise StopSimulation("Simulation ended successfully")

    @instance
    def write():
        yield reset.negedge
        for d, v in zip(test_data, test_valid):
            rx_dv.next = v
            rxdata.next = d
            yield clk.posedge

    return clkgen, framer_inst, gen_reset, monitor, axi4s_receive_ethernet_inst, axi4s_unpack_ethernet_inst, write, read



tb = test_axi4s_unpack_ethernet();
tb.config_sim(trace=True)
tb.run_sim();
