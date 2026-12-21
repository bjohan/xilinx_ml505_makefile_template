from myhdl import *
from interface_axi4s import Axi4sInterface, tbTransmitSequence
from component_ethernet_gmii_tx import ethernet_gmii_tx

# Two frames, the first written with pauses, the second right after it. Each goes out
# whole after 7 x 0x55 and D5, with at least 12 idle cycles between them and tx_er low.
frames = [list(range(1, 65)), list(range(100, 170))]
write_data = [w for f in frames for w in f]
write_last = [int(n == len(f) - 1) for f in frames for n in range(len(f))]
write_delay = [2 * (n % 9 == 3) for n in range(len(frames[0]))] + [0] * len(frames[1])
expected = [[0x55] * 7 + [0xD5] + f for f in frames]

@block
def test_ethernet_gmii_tx():
    clk = Signal(False)
    reset = ResetSignal(1, active=1, isasync=False)
    i = Axi4sInterface(8)
    txd = Signal(intbv(0)[8:])
    tx_en, tx_er = Signal(False), Signal(False)
    dut = ethernet_gmii_tx(reset, clk, i, txd, tx_en, tx_er)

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
        yield tbTransmitSequence(clk, i, write_data, write_last, write_delay)

    @instance
    def read():
        got, cur, idle = [], [], 99
        while len(got) < len(expected):
            yield clk.posedge
            if tx_er:
                print("tx_er is high")
                quit(-1)
            if tx_en:
                if not cur and idle < 12:
                    print("only %d idle cycles before frame %d" % (idle, len(got)))
                    quit(-1)
                cur.append(int(txd))
                idle = 0
            else:
                if cur:
                    got.append(cur)
                    cur = []
                idle += 1
        for n, (g, e) in enumerate(zip(got, expected)):
            if g != e:
                print("frame %d: got %s, expected %s" % (n, g[:12], e[:12]))
                quit(-1)
        raise StopSimulation("Simulation ended successfully")

    return dut, clkgen, monitor, write, read

tb = test_ethernet_gmii_tx()
tb.config_sim(trace=True)
tb.run_sim()
