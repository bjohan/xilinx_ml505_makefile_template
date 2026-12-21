import random, struct
import xtb
from myhdl import block, instance, always, delay, Signal, ResetSignal, StopSimulation
from interface_axi4s import Axi4sInterface
from component_function_stream import function_stream

# Random starts (some while running, with a new length and gap), stops, status requests
# and broadcasts, with a reader that is sometimes slow. The data frames are numbered
# without gaps, count 0, 1, 2 ... and have a length that was asked for (at most 60 here).
# Each request gets one reply; after the last stop and a pause, the status gives the
# number of frames that came out. The output keeps the stream rule. Replies are 12 bytes,
# so no data frame here is.
def request(command, length=0, gap=0):
    return list(struct.pack("<III", command, length, gap))

def run(seed, pattern, trace):
    rnd = random.Random(seed)
    frames, replies, problems, asked = [], [], [], set()
    state = dict(done=False)

    @block
    def bench():
        clk = Signal(False)
        reset = ResetSignal(1, active=1, isasync=False)
        i, o = Axi4sInterface(8), Axi4sInterface(8)
        dut = function_stream(reset, clk, i, o, maxLength=60)

        @always(delay(5))
        def clkgen():
            clk.next = not clk

        def send(f):
            for n, w in enumerate(f):
                if rnd.random() < pattern.gap_p:
                    for _ in range(rnd.randint(1, pattern.gap_max)):
                        yield clk.posedge
                i.data.next, i.last.next, i.valid.next = w, n == len(f) - 1, 1
                yield clk.posedge
                while not i.ready:
                    yield clk.posedge
                i.valid.next = 0

        def answered(n):
            for _ in range(5000):
                if len(replies) >= n:
                    return
                yield clk.posedge
            problems.append("no reply to request %d" % n)
            raise StopSimulation()

        @instance
        def control():
            for _ in range(3):
                yield clk.posedge
            reset.next = 0
            count = 0
            for _ in range(12):
                r = rnd.random()
                if r < 0.1:
                    yield send([0xFF])
                elif r < 0.6:
                    length, gap = rnd.choice([0, 3, 4, 5, rnd.randint(13, 60), 61, 2000]), rnd.choice([0, 0, 1, 7, 30])
                    asked.add(min(max(length, 4), 60))
                    yield send(request(1, length, gap))
                elif r < 0.8:
                    yield send(request(0))
                else:
                    yield send(request(rnd.choice([2, 3, 0xFFFFFFFF])))
                if r >= 0.1:
                    count += 1
                    yield answered(count)
                for _ in range(rnd.choice([0, 10, 200])):
                    yield clk.posedge
            yield send(request(0))
            yield answered(count + 1)
            for _ in range(400):
                yield clk.posedge
            yield send(request(2))
            yield answered(count + 2)
            state['done'] = True

        @instance
        def read():
            cur, prev = [], None
            for _ in range(pattern.initial_stall):
                yield clk.posedge
            while True:
                o.ready.next = rnd.random() < pattern.ready_p
                yield clk.posedge
                now = (int(o.data), bool(o.last))
                if prev is not None and (not o.valid or now != prev):
                    problems.append("a word changed or went away before it was taken")
                prev = now if o.valid and not o.ready else None
                if o.valid and o.ready:
                    cur.append(now[0])
                    if now[1]:
                        if cur == [6]:
                            pass
                        elif len(cur) == 12:
                            replies.append(cur)
                        else:
                            frames.append(cur)
                        cur = []
                if state['done']:
                    raise StopSimulation()
        return dut, clkgen, control, read

    tb = bench()
    tb.config_sim(trace=trace)
    tb.run_sim(quiet=1)
    tb.quit_sim()
    name = "function_stream %s seed=%d" % (pattern, seed)
    if problems:
        xtb.fail("%s: %s" % (name, problems[0]))
    for n, f in enumerate(frames):
        expected = list(struct.pack("<I", n)) + [k & 0xFF for k in range(len(f) - 4)]
        if f != expected or len(f) not in asked:
            xtb.fail("%s: frame %d is %s (%d bytes; lengths asked: %s)" % (name, n, f[:8], len(f), sorted(asked)))
    final = struct.unpack("<IQ", bytes(replies[-1]))[0]
    if final != len(frames):
        xtb.fail("%s: the status says %d frames, %d came out" % (name, final, len(frames)))
    print("ok   %-60s %4d frames, %2d replies" % (name, len(frames), len(replies)))

if __name__ == "__main__":
    xtb.main("function_stream", run)
