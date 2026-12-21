from myhdl import *
from interface_axi4s import Axi4sInterface, tbTransmitSequence, tbReceiveSequence
from component_ethernet_icmp_echo import ethernet_icmp_echo
import tb_ethernet as te

# Pings to us (56 and 3 data bytes), to another IP and to another MAC, a UDP packet and
# an ICMP echo reply. The two pings to us are answered: the IPv4 header with the
# addresses swapped, ICMP type 0 and the checksum updated, then the rest of the frame.
# The tails of the others are not sent.
# The last ping's identifier makes its checksum 0xF800 or more, so the update carries.
MAC = [0x02, 0, 0, 0, 0, 1]
IP = [192, 168, 1, 10]
PC = [0x10, 0xFF, 0xE0, 0xDC, 0xD2, 0x23]
PC_IP = [192, 168, 1, 1]
frames = [te.ping(MAC, PC, PC_IP, IP, 0x0BAD, 1, list(range(56))),
          te.ping(MAC, PC, PC_IP, [192, 168, 1, 11], 0x0BAD, 2, list(range(56))),
          te.ping([0x02, 0, 0, 0, 0, 2], PC, PC_IP, IP, 0x0BAD, 3, list(range(56))),
          te.ipv4(MAC, PC, PC_IP, IP, 17, [0x12, 0x34, 0x12, 0x34, 0, 12, 0, 0, 1, 2, 3, 4]),
          te.ipv4(MAC, PC, PC_IP, IP, 1, te.icmp(0, 0x0BAD, 4, [9] * 8)),
          te.ping(MAC, PC, PC_IP, IP, next(n for n in range(0x10000) if te.icmp(8, n, 5, [1, 2, 3])[2] >= 0xF8), 5, [1, 2, 3])]
should_match = [True, False, False, False, False, True]
replies = [te.echo_reply_to(f, MAC)[12:] for f, m in zip(frames, should_match) if m]

@block
def test_ethernet_icmp_echo():
    clk = Signal(False)
    reset = ResetSignal(1, active=1, isasync=False)
    hdr = Signal(intbv(0)[8 * 44:])
    take, match = Signal(False), Signal(False)
    i, o = Axi4sInterface(8), Axi4sInterface(8)
    dst = Signal(intbv(0)[48:])
    mac, ip = Signal(intbv(te.reg(MAC))[48:]), Signal(intbv(te.reg(IP))[32:])
    dut = ethernet_icmp_echo(reset, clk, hdr, take, match, i, o, dst, mac, ip)
    got = []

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
        for k, (f, m) in enumerate(zip(frames, should_match)):
            hdr.next = te.reg(f[:44])
            yield clk.posedge
            if bool(match) != m:
                print("match is %d for frame %d, expected %d" % (match, k, m))
                quit(-1)
            take.next = 1
            yield clk.posedge
            take.next = 0
            if m:
                rest = f[44:]
                yield tbTransmitSequence(clk, i, rest, [int(n == len(rest) - 1) for n in range(len(rest))],
                                         [n % 5 == 2 for n in range(len(rest))])
                if int(dst) != te.reg(f[6:12]):
                    print("dst is %012X, expected the requester's MAC" % int(dst))
                    quit(-1)
            yield clk.posedge

    @instance
    def read():
        cur, cycle = [], 0
        yield reset.negedge
        while len(got) < len(replies):
            o.ready.next = cycle % 4 != 1
            cycle += 1
            yield clk.posedge
            if o.valid and o.ready:
                cur.append(int(o.data))
                if o.last:
                    got.append(cur)
                    cur = []
        for n, (g, e) in enumerate(zip(got, replies)):
            if not te.same_reply([0] * 12 + g, [0] * 12 + e):
                k = next(j for j in range(min(len(g), len(e))) if g[j] != e[j])
                print("reply %d differs at byte %d: got %s, expected %s" % (n, k + 12, g[k:k + 6], e[k:k + 6]))
                quit(-1)
        raise StopSimulation("Simulation ended successfully")

    return dut, clkgen, monitor, write, read

tb = test_ethernet_icmp_echo()
tb.config_sim(trace=True)
tb.run_sim()
