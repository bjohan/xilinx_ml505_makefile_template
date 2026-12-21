from myhdl import *
from interface_axi4s import Axi4sInterface, tbReceiveSequence
from component_ethernet_gmii_rx import ethernet_gmii_rx
import random, struct, zlib

# Three frames on GMII with preamble and SFD, the second with a bad FCS. The PHY clock
# is a little slower than ours. The good frames come out without preamble and FCS.
rnd = random.Random(1)
bodies = [[rnd.randint(0, 255) for _ in range(14 + n)] for n in (46, 50, 47)]
fcss = [list(struct.pack('<I', zlib.crc32(bytes(b)))) for b in bodies]
fcss[1][2] ^= 0x10
gmii = [[0x55] * 7 + [0xD5] + b + f for b, f in zip(bodies, fcss)]
expected = [bodies[0], bodies[2]]
read_data = [w for b in expected for w in b]
read_last = [int(n == len(b) - 1) for b in expected for n in range(len(b))]
read_delay = [3 * (n % 17 == 5) for n in range(len(read_data))]

@block
def test_ethernet_gmii_rx():
    clk_rx, clk = Signal(False), Signal(False)
    reset_rx = ResetSignal(1, active=1, isasync=False)
    reset = ResetSignal(1, active=1, isasync=False)
    rxd = Signal(intbv(0)[8:])
    rx_dv = Signal(False)
    o = Axi4sInterface(8)
    packetLength = Signal(intbv(0)[16:])
    badFrame = Signal(False)
    bad = [0]
    dut = ethernet_gmii_rx(reset_rx, clk_rx, rxd, rx_dv, reset, clk, o, packetLength, badFrame)

    @always(delay(500))
    def clkgen():
        clk.next = not clk

    @always(delay(503))
    def clkgen_rx():
        clk_rx.next = not clk_rx

    @instance
    def monitor():
        for i in range(1000):
            yield clk.posedge
        print("Simulation did not end successfully")
        quit(-1)

    @instance
    def count_bad():
        while True:
            yield clk.posedge
            if badFrame:
                bad[0] += 1

    @instance
    def write():
        for i in range(3):
            yield clk_rx.posedge
        reset_rx.next = 0
        for i in range(5):
            yield clk_rx.posedge
        for f in gmii:
            for w in f:
                rxd.next, rx_dv.next = w, 1
                yield clk_rx.posedge
            rx_dv.next = 0
            for i in range(12):
                yield clk_rx.posedge

    @instance
    def read():
        for i in range(3):
            yield clk.posedge
        reset.next = 0
        yield tbReceiveSequence(clk, o, read_data, read_last, read_delay)
        for i in range(20):
            yield clk.posedge
        if bad[0] != 1:
            print("badFrame pulsed %d times, expected once" % bad[0])
            quit(-1)
        raise StopSimulation("Simulation ended successfully")

    return dut, clkgen, clkgen_rx, monitor, count_bad, write, read

tb = test_ethernet_gmii_rx()
tb.config_sim(trace=True)
tb.run_sim()
