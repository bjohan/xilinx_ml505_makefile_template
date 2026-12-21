from myhdl import *
from interface_axi4s import Axi4sInterface, tbTransmitSequence
from component_ethernet_udp_rx import ethernet_udp_rx
import tb_ethernet as te

# UDP packets to us with 1, 2, 3, 18 and 100 payload bytes, and ten that are not for us
# or not usable. Only the payloads of the first kind come out, without the padding.
MAC = [0x02, 0, 0, 0, 0, 1]
IP = [192, 168, 1, 10]
PORT = 4660
PC = [0x10, 0xFF, 0xE0, 0xDC, 0xD2, 0x23]
PC_IP = [192, 168, 1, 1]

def changed(frame, at, value):
    return frame[:at] + [value] + frame[at + 1:]

good = te.udp(MAC, PC, PC_IP, IP, 50001, PORT, list(range(40)))
cases = [("1 byte", te.udp(MAC, PC, PC_IP, IP, 50001, PORT, [0xFF]), [0xFF]),
         ("2 bytes", te.udp(MAC, PC, PC_IP, IP, 50002, PORT, [1, 2]), [1, 2]),
         ("other port", te.udp(MAC, PC, PC_IP, IP, 50001, PORT + 1, [1, 2, 3]), None),
         ("other IP", te.udp(MAC, PC, PC_IP, [192, 168, 1, 11], 50001, PORT, [1, 2, 3]), None),
         ("other MAC", te.udp([0x02, 0, 0, 0, 0, 2], PC, PC_IP, IP, 50001, PORT, [1, 2, 3]), None),
         ("3 bytes", te.udp(MAC, [2, 4, 6, 8, 10, 12], [192, 168, 1, 77], IP, 258, PORT, [7, 8, 9]), [7, 8, 9]),
         ("no payload", te.udp(MAC, PC, PC_IP, IP, 50001, PORT, []), None),
         ("ping", te.ping(MAC, PC, PC_IP, IP, 1, 1, list(range(56))), None),
         ("other ethertype", changed(good, 13, 0x06), None),
         ("IP options", changed(good, 14, 0x46), None),
         ("first fragment", changed(good, 20, 0x20), None),
         ("fragment offset 1", changed(good, 21, 0x01), None),
         ("TCP", changed(good, 23, 6), None),
         ("18 bytes", te.udp(MAC, PC, PC_IP, IP, 50001, PORT, list(range(18))), list(range(18))),
         ("100 bytes", te.udp(MAC, PC, PC_IP, IP, 50001, PORT, list(range(100))), list(range(100)))]
expected = [payload for name, frame, payload in cases if payload is not None]

@block
def test_ethernet_udp_rx():
    clk = Signal(False)
    reset = ResetSignal(1, active=1, isasync=False)
    hdr = Signal(intbv(0)[8 * 44:])
    take, match = Signal(False), Signal(False)
    i, o = Axi4sInterface(8), Axi4sInterface(8)
    srcMac, srcIp, srcPort = Signal(intbv(0)[48:]), Signal(intbv(0)[32:]), Signal(intbv(0)[16:])
    mac, ip = Signal(intbv(te.reg(MAC))[48:]), Signal(intbv(te.reg(IP))[32:])
    udpPort = Signal(intbv(te.reg([PORT >> 8, PORT & 0xFF]))[16:])
    dut = ethernet_udp_rx(reset, clk, hdr, take, match, i, o, srcMac, srcIp, srcPort, mac, ip, udpPort)

    @always(delay(10))
    def clkgen():
        clk.next = not clk

    @instance
    def monitor():
        for n in range(3000):
            yield clk.posedge
        print("Simulation did not end successfully")
        quit(-1)

    @instance
    def write():
        for n in range(3):
            yield clk.posedge
        reset.next = 0
        for name, frame, payload in cases:
            hdr.next = te.reg(frame[:44])
            yield clk.posedge
            if bool(match) != (payload is not None):
                print("%s: match is %d, expected %d" % (name, match, payload is not None))
                quit(-1)
            take.next = 1
            yield clk.posedge
            take.next = 0
            yield clk.posedge
            sender = [int(srcMac), int(srcIp), int(srcPort)]
            if payload is not None:
                if sender != [te.reg(frame[6:12]), te.reg(frame[26:30]), te.reg(frame[34:36])]:
                    print("%s: wrong sender, MAC %012X IP %08X port %04X" % (name, sender[0], sender[1], sender[2]))
                    quit(-1)
                previous = sender
                rest = frame[44:]
                yield tbTransmitSequence(clk, i, rest, [int(n == len(rest) - 1) for n in range(len(rest))],
                                         [n % 5 == 2 for n in range(len(rest))])
            elif sender != previous:
                print("%s: the sender changed without a match" % name)
                quit(-1)

    @instance
    def read():
        got, cur, cycle = [], [], 0
        yield reset.negedge
        while len(got) < len(expected):
            o.ready.next = cycle % 4 != 1
            cycle += 1
            yield clk.posedge
            if o.valid and o.ready:
                cur.append(int(o.data))
                if o.last:
                    if cur != expected[len(got)]:
                        print("payload %d is %s, expected %s" % (len(got), cur, expected[len(got)]))
                        quit(-1)
                    got.append(cur)
                    cur = []
        raise StopSimulation("Simulation ended successfully")

    return dut, clkgen, monitor, write, read

tb = test_ethernet_udp_rx()
tb.config_sim(trace=True)
tb.run_sim()
