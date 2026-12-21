from myhdl import *
from component_ethernet_echo import ethernet_echo
import random, struct, zlib

# Two frames arrive on GMII, the first with a bad FCS. The good one goes back to its
# sender, from our MAC, with the same ethertype and payload and a new FCS.
MAC = 0x020000000001
PEER = [0x00, 0x11, 0x22, 0x33, 0x44, 0x55]

def fcs(data):
    return list(struct.pack('<I', zlib.crc32(bytes(data))))

rnd = random.Random(2)
payloads = [[rnd.randint(0, 255) for _ in range(n)] for n in (46, 52)]
bodies = [[0xFF] * 6 + PEER + [0x08, 0x06] + p for p in payloads]
fcss = [fcs(b) for b in bodies]
fcss[0][0] ^= 1
gmii_in = [[0x55] * 7 + [0xD5] + b + f for b, f in zip(bodies, fcss)]
reply = PEER + list(MAC.to_bytes(6, 'big')) + [0x08, 0x06] + payloads[1]
expected = [0x55] * 7 + [0xD5] + reply + fcs(reply)

@block
def test_ethernet_echo():
    clk_rx, clk = Signal(False), Signal(False)
    reset_rx = ResetSignal(1, active=1, isasync=False)
    reset = ResetSignal(1, active=1, isasync=False)
    rxd, txd = Signal(intbv(0)[8:]), Signal(intbv(0)[8:])
    rx_dv, tx_en, tx_er = Signal(False), Signal(False), Signal(False)
    # MAC addresses are sent lowest byte first, so the register holds them byte-swapped
    mac = Signal(intbv(int.from_bytes(MAC.to_bytes(6, 'big'), 'little'))[48:])
    goodFrame, badFrame = Signal(False), Signal(False)
    counts = [0, 0]
    dut = ethernet_echo(reset_rx, clk_rx, rxd, rx_dv, reset, clk, txd, tx_en, tx_er, mac, goodFrame, badFrame)

    @always(delay(501))
    def clkgen():
        clk.next = not clk

    @always(delay(500))
    def clkgen_rx():
        clk_rx.next = not clk_rx

    @instance
    def monitor():
        for n in range(2000):
            yield clk.posedge
        print("Simulation did not end successfully")
        quit(-1)

    @instance
    def count():
        while True:
            yield clk.posedge
            counts[0] += int(goodFrame)
            counts[1] += int(badFrame)

    @instance
    def write():
        for n in range(3):
            yield clk_rx.posedge
        reset_rx.next = 0
        for n in range(5):
            yield clk_rx.posedge
        for f in gmii_in:
            for w in f:
                rxd.next, rx_dv.next = w, 1
                yield clk_rx.posedge
            rx_dv.next = 0
            for n in range(12):
                yield clk_rx.posedge

    @instance
    def read():
        for n in range(3):
            yield clk.posedge
        reset.next = 0
        got = []
        while not tx_en:
            yield clk.posedge
        while tx_en:
            if tx_er:
                print("tx_er is high")
                quit(-1)
            got.append(int(txd))
            yield clk.posedge
        if got != expected:
            n = next(k for k in range(len(expected)) if k >= len(got) or got[k] != expected[k])
            print("the reply differs at byte %d: got %s, expected %s" % (n, got[n:n + 8], expected[n:n + 8]))
            quit(-1)
        for n in range(200):
            yield clk.posedge
            if tx_en:
                print("a second frame was sent")
                quit(-1)
        if counts != [1, 1]:
            print("goodFrame pulsed %d times and badFrame %d times, expected once each" % tuple(counts))
            quit(-1)
        raise StopSimulation("Simulation ended successfully")

    return dut, clkgen, clkgen_rx, monitor, count, write, read

tb = test_ethernet_echo()
tb.config_sim(trace=True)
tb.run_sim()
