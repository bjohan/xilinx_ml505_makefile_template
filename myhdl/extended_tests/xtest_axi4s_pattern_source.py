import random
import xtb
from myhdl import block, instance, always, delay, Signal, ResetSignal, intbv, StopSimulation
from interface_axi4s import Axi4sInterface
from component_axi4s_pattern_source import axi4s_pattern_source

# run is high for a random time, with length and gap changed now and then. Each frame
# must be its number (4 bytes, lowest first) then bytes counting from 0, as long as
# length was between the previous frame and this one; sent must count the frames.
# At full speed a frame is sent without pauses, and at least 2 idle cycles follow it.
def frame(no, length):
    length = max(length, 4)
    return [(no >> (8 * k)) & 0xFF for k in range(4)] + [k & 0xFF for k in range(length - 4)]

def run(seed, pattern, trace):
    rnd = random.Random(seed)
    got, spans, idle_after, problems = [], [], [], []
    lengths = []            # length in each cycle

    @block
    def bench():
        clk = Signal(False)
        reset = ResetSignal(1, active=1, isasync=False)
        o = Axi4sInterface(8)
        run_s = Signal(False)
        length = Signal(intbv(rnd.randint(0, 40))[16:])
        gap = Signal(intbv(rnd.choice([0, 0, 1, 5]))[16:])
        sent = Signal(intbv(0)[32:])
        dut = axi4s_pattern_source(reset, clk, o, run_s, length, gap, sent)

        @always(delay(5))
        def clkgen():
            clk.next = not clk

        @instance
        def control():
            for _ in range(3):
                yield clk.posedge
            reset.next = 0
            run_s.next = 1
            for _ in range(rnd.randint(300, 900)):
                yield clk.posedge
                lengths.append(int(length))
                if rnd.random() < 0.01:
                    length.next = rnd.randint(0, 300)
                if rnd.random() < 0.01:
                    gap.next = rnd.choice([0, 1, 3])
            run_s.next = 0
            for _ in range(600):
                yield clk.posedge
                lengths.append(int(length))
            if int(sent) != len(got):
                problems.append("sent is %d, %d frames came out" % (int(sent), len(got)))
            raise StopSimulation()

        @instance
        def sink():
            cur, idle, prev_end = [], 0, 0
            for _ in range(3 + pattern.initial_stall):
                yield clk.posedge
            while True:
                o.ready.next = rnd.random() < pattern.ready_p
                yield clk.posedge
                if o.valid and o.ready:
                    if not cur:
                        if got:
                            idle_after.append(idle)
                        spans.append((prev_end, len(lengths)))
                    cur.append(int(o.data))
                    idle = 0
                    if o.last:
                        got.append(cur)
                        cur = []
                        prev_end = max(0, len(lengths) - 1)
                elif not cur:
                    idle += 1
                elif pattern.full_speed() and not pattern.initial_stall:
                    problems.append("a pause inside frame %d at full speed" % len(got))
        return dut, clkgen, control, sink

    tb = bench()
    tb.config_sim(trace=trace)
    tb.run_sim(quiet=1)
    tb.quit_sim()
    name = "axi4s_pattern_source %s seed=%d" % (pattern, seed)
    if problems:
        xtb.fail("%s: %s" % (name, problems[0]))
    if not got:
        xtb.fail("%s: no frames came out" % name)
    for no, (f, (a, b)) in enumerate(zip(got, spans)):
        if f != frame(no, len(f)) or len(f) < 4:
            xtb.fail("%s: frame %d is %s, expected %s" % (name, no, f[:10], frame(no, len(f))[:10]))
        allowed = {max(4, v) for v in lengths[max(0, a - 2):b + 1]}
        if len(f) not in allowed:
            xtb.fail("%s: frame %d has %d bytes, length was %s" % (name, no, len(f), sorted(allowed)))
    if idle_after and min(idle_after) < 2:
        xtb.fail("%s: only %d idle cycles after a frame" % (name, min(idle_after)))
    print("ok   %s  %d frames" % (name, len(got)))

if __name__ == "__main__":
    xtb.main("axi4s_pattern_source", run)
