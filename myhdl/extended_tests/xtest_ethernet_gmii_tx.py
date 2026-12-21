import random
import xtb, xeth
from myhdl import block, instance, always, delay, Signal, ResetSignal, intbv, StopSimulation
from interface_axi4s import Axi4sInterface
from component_ethernet_gmii_tx import ethernet_gmii_tx

# Frames written with pauses go out on GMII whole, in order, after the preamble and
# SFD, with tx_er low and at least 12 idle cycles between them. Written at full speed,
# a frame goes out at most one cycle after both the gap and its own last word allow.
def run(seed, pattern, trace):
    rnd = random.Random(seed)
    frames = xtb.random_frames(rnd, 15, width=8, min_len=1, max_len=rnd.choice([40, 300, 1600]))
    out, idles, problems = [], [], []

    @block
    def bench():
        clk = Signal(False)
        reset = ResetSignal(1, active=1, isasync=False)
        i = Axi4sInterface(8)
        txd, tx_en, tx_er = Signal(intbv(0)[8:]), Signal(False), Signal(False)
        dut = ethernet_gmii_tx(reset, clk, i, txd, tx_en, tx_er)

        @always(delay(500))
        def clkgen():
            clk.next = not clk

        @instance
        def source():
            for _ in range(4):
                yield clk.posedge
            reset.next = 0
            for _ in range(pattern.initial_stall):
                yield clk.posedge
            for f in frames:
                for n, w in enumerate(f):
                    if rnd.random() < pattern.gap_p:
                        i.valid.next = 0
                        for _ in range(rnd.randint(1, pattern.gap_max)):
                            yield clk.posedge
                    i.data.next, i.last.next, i.valid.next = w, n == len(f) - 1, 1
                    yield clk.posedge
                    while not i.ready:
                        yield clk.posedge
            i.valid.next = 0

        @instance
        def sink():
            yield xeth.gmii_receive(clk, txd, tx_en, tx_er, out, idles, problems)

        @instance
        def stop():
            for _ in range(40 * sum(len(f) + 20 for f in frames)):
                yield clk.posedge
                if len(out) == len(frames):
                    raise StopSimulation()
            raise StopSimulation()
        return dut, clkgen, source, sink, stop

    tb = bench()
    tb.config_sim(trace=trace)
    tb.run_sim(quiet=1)
    tb.quit_sim()
    name = "ethernet_gmii_tx %s seed=%d" % (pattern, seed)
    if problems:
        xtb.fail("%s: %s" % (name, problems[0]))
    expected = [xeth.with_preamble(f) for f in frames]
    if out != expected:
        bad = next(n for n in range(len(expected)) if n >= len(out) or out[n] != expected[n])
        xtb.fail("%s: frame %d went out as %s, expected %s" % (name, bad, out[bad][:12] if bad < len(out) else None, expected[bad][:12]))
    gaps = idles[1:]
    if min(gaps) < 12:
        xtb.fail("%s: only %d idle cycles between frames" % (name, min(gaps)))
    if pattern.gap_p == 0 and not pattern.initial_stall:
        for n, g in enumerate(gaps):
            if g > max(12, len(frames[n + 1]) - len(frames[n])) + 1:
                xtb.fail("%s: %d idle cycles before frame %d of %d words, after one of %d, written at full speed"
                         % (name, g, n + 1, len(frames[n + 1]), len(frames[n])))
    print("ok   %s  idle cycles between frames %d to %d" % (name, min(gaps), max(gaps)))

if __name__ == "__main__":
    xtb.main("ethernet_gmii_tx", run)
