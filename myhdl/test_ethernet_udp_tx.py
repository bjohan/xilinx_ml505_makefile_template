from myhdl import *
from interface_axi4s import Axi4sInterface, tbTransmitSequence
from component_ethernet_udp_tx import ethernet_udp_tx
import tb_ethernet as te

# Payloads of 1, 16, 300, 1472 and 2 bytes to five receivers. Each comes out as ethertype,
# IPv4 header, UDP header and payload. The addresses are chosen so that the checksum
# carries in different ways; with the last one, adding the carries carries again.
IP = [192, 168, 1, 10]
PORT = 4660
# Makes the sum of the fixed words and the addresses 0x1FFFF, byte-swapped as in the block
CARRY = 0x1FFFF - 0x11C5 - te.reg(IP[:2]) - te.reg(IP[2:]) - 0xFFFF
cases = [([0xFF], [192, 168, 1, 1], 50001),
         (list(range(16)), [255, 255, 255, 255], 1),
         ([n % 251 for n in range(300)], [0, 0, 0, 1], 65535),
         ([n % 253 for n in range(1472)], [10, 1, 254, 77], 258),
         ([1, 2], [255, 255, CARRY & 0xFF, CARRY >> 8], 50001)]
expected = [te.udp([0] * 6, [0] * 6, IP, dst_ip, PORT, port, data, ident=0)[12:42 + len(data)]
            for data, dst_ip, port in cases]

@block
def test_ethernet_udp_tx():
    clk = Signal(False)
    reset = ResetSignal(1, active=1, isasync=False)
    i, o = Axi4sInterface(8), Axi4sInterface(8)
    ip, dstIp = Signal(intbv(te.reg(IP))[32:]), Signal(intbv(0)[32:])
    srcPort = Signal(intbv(te.reg([PORT >> 8, PORT & 0xFF]))[16:])
    dstPort = Signal(intbv(0)[16:])
    received = Signal(intbv(0)[8:])
    dut = ethernet_udp_tx(reset, clk, i, o, ip, srcPort, dstIp, dstPort)

    @always(delay(10))
    def clkgen():
        clk.next = not clk

    @instance
    def monitor():
        for n in range(6000):
            yield clk.posedge
        print("Simulation did not end successfully")
        quit(-1)

    @instance
    def write():
        for n in range(3):
            yield clk.posedge
        reset.next = 0
        for k, (data, dst_ip, port) in enumerate(cases):
            dstIp.next = te.reg(dst_ip)
            dstPort.next = te.reg([port >> 8, port & 0xFF])
            yield clk.posedge
            yield tbTransmitSequence(clk, i, data, [int(n == len(data) - 1) for n in range(len(data))],
                                     [int(n == 0) for n in range(len(data))])
            while received != k + 1:
                yield clk.posedge

    @instance
    def read():
        cur, cycle = [], 0
        yield reset.negedge
        while received < len(expected):
            o.ready.next = cycle % 7 != 1
            cycle += 1
            yield clk.posedge
            if o.valid and o.ready:
                cur.append(int(o.data))
                if o.last:
                    e = expected[received]
                    if cur != e:
                        k = next((j for j in range(min(len(cur), len(e))) if cur[j] != e[j]), min(len(cur), len(e)))
                        print("packet %d (%d bytes, expected %d) differs at byte %d: got %s, expected %s" % (
                            received, len(cur), len(e), k, cur[k:k + 6], e[k:k + 6]))
                        quit(-1)
                    received.next = received + 1
                    cur = []
                    yield clk.posedge
        raise StopSimulation("Simulation ended successfully")

    return dut, clkgen, monitor, write, read

tb = test_ethernet_udp_tx()
tb.config_sim(trace=True)
tb.run_sim()
