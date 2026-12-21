import random
import xtb
from myhdl import block, instance, always, delay, Signal, ResetSignal, intbv, StopSimulation
from interface_axi4s import Axi4sInterface
from component_axi4s_gmii_tx import axi4s_gmii_tx

# Frames go out on txd while tx_en is high, with tx_en low at least gap cycles between
# them. Each cycle a frame pauses on the input is one cycle of tx_er; the other bytes
# are the frame. Frames are offered at once after each other, or after a random pause.
def run(seed, pattern, trace):
    rnd = random.Random(seed)
    gap = rnd.choice([1, 2, 12])
    frames = xtb.random_frames(rnd, 30, width=8, min_len=1, max_len=40)
    pauses = []             # input pause cycles inside each frame
    got, errors, gaps = [], [], []

    @block
    def bench():
        clk = Signal(False)
        reset = ResetSignal(1, active=1, isasync=False)
        i = Axi4sInterface(8)
        txd, tx_en, tx_er = Signal(intbv(0)[8:]), Signal(False), Signal(False)
        dut = axi4s_gmii_tx(reset, clk, i, txd, tx_en, tx_er, gap)

        @always(delay(5))
        def clkgen():
            clk.next = not clk

        @instance
        def source():
            for _ in range(3):
                yield clk.posedge
            reset.next = 0
            for f in frames:
                inside = 0
                if rnd.random() < pattern.gap_p:
                    for _ in range(rnd.randint(1, 4 * pattern.gap_max)):
                        yield clk.posedge
                for n, w in enumerate(f):
                    if n and rnd.random() < pattern.gap_p:
                        i.valid.next = 0
                        k = rnd.randint(1, pattern.gap_max)
                        inside += k
                        for _ in range(k):
                            yield clk.posedge
                    i.data.next, i.last.next, i.valid.next = w, n == len(f) - 1, 1
                    yield clk.posedge
                    while not i.ready:
                        yield clk.posedge
                i.valid.next = 0
                pauses.append(inside)
            for _ in range(gap + 5):
                yield clk.posedge
            raise StopSimulation()

        @instance
        def sink():
            cur, nerr, idle = None, 0, 0
            while True:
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
                    if tx_er:
                        errors.append(-1)       # tx_er without tx_en
                    if cur is not None:
                        got.append(cur)
                        errors.append(nerr)
                        cur = None
                    idle += 1
        return dut, clkgen, source, sink

    tb = bench()
    tb.config_sim(trace=trace)
    tb.run_sim(quiet=1)
    tb.quit_sim()
    name = "axi4s_gmii_tx %s seed=%d gap=%d" % (pattern, seed, gap)
    if got != frames:
        bad = next(n for n in range(len(frames)) if n >= len(got) or got[n] != frames[n])
        xtb.fail("%s: frame %d sent as %s, expected %s" % (name, bad, got[bad][:8] if bad < len(got) else None, frames[bad][:8]))
    if errors != pauses:
        bad = next(n for n in range(len(errors)) if errors[n] != pauses[n])
        xtb.fail("%s: frame %d has %d cycles of tx_er, expected %d" % (name, bad, errors[bad], pauses[bad]))
    if gaps and min(gaps) < gap:
        xtb.fail("%s: tx_en low only %d cycles between frames" % (name, min(gaps)))
    print("ok   %s  %d frames, shortest gap %d" % (name, len(got), min(gaps)))

if __name__ == "__main__":
    xtb.main("axi4s_gmii_tx", run)
