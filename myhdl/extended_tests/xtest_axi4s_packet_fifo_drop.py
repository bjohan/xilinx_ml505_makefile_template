import random
import xtb
from myhdl import block, instance, always, delay, Signal, ResetSignal, intbv, StopSimulation
from interface_axi4s import Axi4sInterface
from component_axi4s_packet_fifo import axi4s_packet_fifo

# dropWhenFull: the source never waits (i.ready must stay high). Frames come out
# whole and in order, or not at all: the output is the input with some frames left
# out. Frames longer than the FIFO never come out. With the output always ready from
# the start and frames shorter than half the FIFO, none are dropped.
def run(seed, pattern, trace):
    rnd = random.Random(seed)
    depth = rnd.choice([32, 64])
    frames = xtb.random_frames(rnd, 40, width=8, min_len=1, max_len=depth + 10)
    always_ready = pattern.full_speed() and not pattern.initial_stall
    if always_ready:
        frames = [f[:depth // 2 - 1] for f in frames]
    out, problems = [], []

    @block
    def bench():
        clk = Signal(False)
        reset = ResetSignal(1, active=1, isasync=False)
        i, o = Axi4sInterface(8), Axi4sInterface(8)
        discard = Signal(False)
        length_out = Signal(intbv(0, min=0, max=depth))
        dut = axi4s_packet_fifo(reset, clk, i, discard, o, length_out, depth, dropWhenFull=True)

        @always(delay(5))
        def clkgen():
            clk.next = not clk

        @instance
        def source():
            for _ in range(3):
                yield clk.posedge
            reset.next = 0
            for f in frames:
                for n, w in enumerate(f):
                    if rnd.random() < pattern.gap_p:
                        i.valid.next = 0
                        for _ in range(rnd.randint(1, pattern.gap_max)):
                            yield clk.posedge
                    i.data.next, i.last.next, i.valid.next = w, n == len(f) - 1, 1
                    yield clk.posedge
                    if not i.ready:
                        problems.append("i.ready is low")
                i.valid.next = 0
                yield clk.posedge       # the frame check gives one idle cycle per frame
            for _ in range(2000):
                yield clk.posedge
            raise StopSimulation()

        @instance
        def sink():
            cur = []
            for _ in range(3 + pattern.initial_stall):
                yield clk.posedge
            while True:
                o.ready.next = rnd.random() < pattern.ready_p
                yield clk.posedge
                if o.valid and o.ready:
                    cur.append(int(o.data))
                    if o.last:
                        out.append(cur)
                        cur = []
        return dut, clkgen, source, sink

    tb = bench()
    tb.config_sim(trace=trace)
    tb.run_sim(quiet=1)
    tb.quit_sim()
    name = "axi4s_packet_fifo_drop %s seed=%d depth=%d" % (pattern, seed, depth)
    if problems:
        xtb.fail("%s: %s" % (name, problems[0]))
    k = 0
    for n, f in enumerate(out):
        while k < len(frames) and frames[k] != f:
            k += 1
        if k == len(frames):
            xtb.fail("%s: output frame %d is not an input frame in order: %s" % (name, n, f[:8]))
        if len(f) > depth:
            xtb.fail("%s: a frame of %d words came out of a FIFO of %d" % (name, len(f), depth))
        k += 1
    if always_ready and len(out) != len(frames):
        xtb.fail("%s: %d of %d frames came out at full speed" % (name, len(out), len(frames)))
    print("ok   %s  %d of %d frames out" % (name, len(out), len(frames)))

if __name__ == "__main__":
    xtb.main("axi4s_packet_fifo_drop", run)
