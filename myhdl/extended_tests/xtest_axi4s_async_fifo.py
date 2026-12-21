import random
import xtb
from myhdl import block, instance, always, delay, Signal, ResetSignal, StopSimulation
from interface_axi4s import Axi4sInterface
from component_axi4s_async_fifo import axi4s_async_fifo

# Frames go from one clock to another and come out unchanged. The clocks are equal
# but drifting apart (as a PHY clock and ours), or one is up to 3 times faster.
# With both sides at full speed and the write clock not faster, the input never waits
# after the first word.
def run(seed, pattern, trace):
    rnd = random.Random(seed)
    depth = rnd.choice([4, 8, 16, 64])
    tw = 1000
    tr = rnd.choice([1001, 999, 1000, 1500, 3000, 700, 333])
    frames = xtb.random_frames(rnd, 30, width=8, min_len=1, max_len=40)
    got, waits = [], [0]

    @block
    def bench():
        clk_w, clk_r = Signal(False), Signal(False)
        reset_w = ResetSignal(1, active=1, isasync=False)
        reset_r = ResetSignal(1, active=1, isasync=False)
        i, o = Axi4sInterface(8), Axi4sInterface(8)
        dut = axi4s_async_fifo(reset_w, clk_w, i, reset_r, clk_r, o, depth)

        @always(delay(tw // 2))
        def clkgen_w():
            clk_w.next = not clk_w

        @instance
        def clkgen_r():
            yield delay(rnd.randint(0, tr))     # random phase
            while True:
                clk_r.next = not clk_r
                yield delay(tr // 2)

        @instance
        def source():
            for _ in range(4):
                yield clk_w.posedge
            reset_w.next = 0
            for _ in range(8):
                yield clk_w.posedge
            first = True
            for f in frames:
                for n, w in enumerate(f):
                    if rnd.random() < pattern.gap_p:
                        i.valid.next = 0
                        for _ in range(rnd.randint(1, pattern.gap_max)):
                            yield clk_w.posedge
                    i.data.next, i.last.next, i.valid.next = w, n == len(f) - 1, 1
                    yield clk_w.posedge
                    while not i.ready:
                        if not first:
                            waits[0] += 1
                        yield clk_w.posedge
                    first = False
            i.valid.next = 0

        @instance
        def sink():
            cur = []
            for _ in range(4):
                yield clk_r.posedge
            reset_r.next = 0
            for _ in range(8 + pattern.initial_stall):
                yield clk_r.posedge
            limit = 200 * sum(len(f) for f in frames)
            for _ in range(limit):
                o.ready.next = rnd.random() < pattern.ready_p
                yield clk_r.posedge
                if o.valid and o.ready:
                    cur.append(int(o.data))
                    if o.last:
                        got.append(cur)
                        cur = []
                        if len(got) == len(frames):
                            raise StopSimulation()
            raise StopSimulation()
        return dut, clkgen_w, clkgen_r, source, sink

    tb = bench()
    tb.config_sim(trace=trace)
    tb.run_sim(quiet=1)
    tb.quit_sim()
    name = "axi4s_async_fifo %s seed=%d depth=%d periods %d/%d" % (pattern, seed, depth, tw, tr)
    if got != frames:
        bad = next(n for n in range(len(frames)) if n >= len(got) or got[n] != frames[n])
        xtb.fail("%s: frame %d came out as %s, expected %s" % (name, bad, got[bad][:10] if bad < len(got) else None, frames[bad][:10]))
    if pattern.full_speed() and not pattern.initial_stall and tr <= tw and depth >= 8 and waits[0]:
        xtb.fail("%s: the input waited %d cycles" % (name, waits[0]))
    print("ok   %s  input waited %d cycles" % (name, waits[0]))

if __name__ == "__main__":
    xtb.main("axi4s_async_fifo", run)
