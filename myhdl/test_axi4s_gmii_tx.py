from myhdl import *
from interface_axi4s import Axi4sInterface, tbTransmitSequence
from component_axi4s_gmii_tx import axi4s_gmii_tx

# Three frames offered back to back. The third pauses for 2 cycles after its second
# word, which must go out as 2 cycles of tx_er. Between frames tx_en is low 12 cycles.
frames = [[0x55, 0xD5, 1, 2, 3], [0x55, 0xD5, 4], [0x55, 0xD5, 5, 6]]
test_data = [w for f in frames for w in f]
test_last = [int(n == len(f) - 1) for f in frames for n in range(len(f))]
test_delay = [0] * len(test_data)
test_delay[len(frames[0]) + len(frames[1]) + 2] = 2

@block
def test_axi4s_gmii_tx():
    clk = Signal(False)
    reset = ResetSignal(0, active=1, isasync=False)
    i = Axi4sInterface(8)
    txd = Signal(intbv(0)[8:])
    tx_en = Signal(False)
    tx_er = Signal(False)
    axi4s_gmii_tx_inst = axi4s_gmii_tx(reset, clk, i, txd, tx_en, tx_er)

    @always(delay(10))
    def clkgen():
        clk.next = not clk

    @instance
    def gen_reset():
        reset.next = 1
        for n in range(3):
            yield clk.posedge
        reset.next = 0
        yield clk.posedge

    @instance
    def write():
        yield reset.negedge
        yield tbTransmitSequence(clk, i, test_data, test_last, test_delay)

    @instance
    def check():
        got, errors, gaps, cur, idle = [], [], [], None, 0
        for n in range(200):
            yield clk.posedge
            if tx_en:
                if cur is None:
                    cur, nerr = [], 0
                    if got:
                        gaps.append(idle)
                if tx_er:
                    nerr += 1
                else:
                    cur.append(int(txd))
                idle = 0
            else:
                if cur is not None:
                    got.append(cur)
                    errors.append(nerr)
                    cur = None
                idle += 1
        if got != frames:
            print("Frames sent", got, "expected", frames)
            quit(-1)
        if errors != [0, 0, 2]:
            print("tx_er cycles per frame", errors, "expected [0, 0, 2]")
            quit(-1)
        if min(gaps) < 12:
            print("Gaps between frames", gaps, "shorter than 12")
            quit(-1)
        raise StopSimulation("Simulation ended successfully")

    return clkgen, gen_reset, axi4s_gmii_tx_inst, write, check

tb = test_axi4s_gmii_tx()
tb.config_sim(trace=True)
tb.run_sim()
