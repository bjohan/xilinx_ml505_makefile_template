from myhdl import *
from interface_axi4s import Axi4sInterface, tbReceiveSequence
from component_ethernet_arp_reply import ethernet_arp_reply
import tb_ethernet as te

# Four frames: an ARP request for our IP, one for another IP, an ARP reply, and a
# request for our IP from another sender. Only the two requests for our IP are
# answered, each with ethertype + 28 ARP bytes, and dst holds the requester's MAC.
MAC = [0x02, 0, 0, 0, 0, 1]
IP = [192, 168, 1, 10]
PC = [0x10, 0xFF, 0xE0, 0xDC, 0xD2, 0x23]
PC2 = [0x00, 0x11, 0x22, 0x33, 0x44, 0x55]
frames = [te.arp(te.BROADCAST, PC, 1, PC, [192, 168, 1, 1], [0] * 6, IP),
          te.arp(te.BROADCAST, PC, 1, PC, [192, 168, 1, 1], [0] * 6, [192, 168, 1, 11]),
          te.arp(MAC, PC, 2, PC, [192, 168, 1, 1], MAC, IP),
          te.arp(te.BROADCAST, PC2, 1, PC2, [192, 168, 1, 2], [0] * 6, IP)]
should_match = [True, False, False, True]
replies = [te.arp_reply_to(f, MAC, IP)[12:42] for f, m in zip(frames, should_match) if m]
read_data = [w for r in replies for w in r]
read_last = [int(n == len(r) - 1) for r in replies for n in range(len(r))]
read_delay = [2 * (n % 7 == 3) for n in range(len(read_data))]

@block
def test_ethernet_arp_reply():
    clk = Signal(False)
    reset = ResetSignal(1, active=1, isasync=False)
    hdr = Signal(intbv(0)[8 * 44:])
    take, match, idle = Signal(False), Signal(False), Signal(False)
    o = Axi4sInterface(8)
    dst = Signal(intbv(0)[48:])
    mac, ip = Signal(intbv(te.reg(MAC))[48:]), Signal(intbv(te.reg(IP))[32:])
    dut = ethernet_arp_reply(reset, clk, hdr, take, match, idle, o, dst, mac, ip)

    @always(delay(10))
    def clkgen():
        clk.next = not clk

    @instance
    def monitor():
        for n in range(1000):
            yield clk.posedge
        print("Simulation did not end successfully")
        quit(-1)

    @instance
    def write():
        for n in range(3):
            yield clk.posedge
        reset.next = 0
        for f, m in zip(frames, should_match):
            hdr.next = te.reg(f[:44])
            yield clk.posedge
            while not idle:
                yield clk.posedge
            if bool(match) != m:
                print("match is %d for frame %d, expected %d" % (match, frames.index(f), m))
                quit(-1)
            take.next = 1
            yield clk.posedge
            take.next = 0
            yield clk.posedge
            if m and int(dst) != te.reg(f[22:28]):
                print("dst is %012X, expected the requester's MAC %012X" % (int(dst), te.reg(f[22:28])))
                quit(-1)

    @instance
    def read():
        yield reset.negedge
        yield tbReceiveSequence(clk, o, read_data, read_last, read_delay)
        for n in range(50):
            yield clk.posedge
            if o.valid:
                print("an extra word came out")
                quit(-1)
        raise StopSimulation("Simulation ended successfully")

    return dut, clkgen, monitor, write, read

tb = test_ethernet_arp_reply()
tb.config_sim(trace=True)
tb.run_sim()
