import random
import xtb
from myhdl import block, instance, always, delay, Signal, ResetSignal, intbv, StopSimulation
from interface_axi4s import Axi4sInterface
from component_axi4s_reply_router import axi4s_reply_router

# Two clients send at any time. The application answers each request with 0 to 3 copies of
# it, often back to back. In half the runs it takes a new request only when it has
# answered the last one; then every client gets exactly its own replies. In the others it
# takes requests while it answers, as a chain of functions does; then each reply goes to
# the client whose request was taken last when the reply starts. Each request reaches the
# application whole, each client's in order, and the outputs keep the stream rule.
def run(seed, pattern, trace):
    rnd = random.Random(seed)
    serial = seed % 2 == 0
    # the first word tells the client (bit 7) and numbers the request
    requests = [[[(c << 7) | n] + f for n, f in enumerate(xtb.random_frames(rnd, 30, max_len=5))] for c in (0, 1)]
    taken, pending, problems = [], [], []
    takes = [(0, 0)]        # cycle and client of each request's first word, as the application takes it
    replies = []            # cycle the reply started, the frame
    got = []                # client, the frame, in the order they came out
    state = dict(cycle=0, clients_done=0, answering=False)

    @block
    def bench():
        clk = Signal(False)
        reset = ResetSignal(1, active=1, isasync=False)
        ins = [Axi4sInterface(8), Axi4sInterface(8)]
        outs = [Axi4sInterface(8), Axi4sInterface(8)]
        lasts = [outs[0].last, outs[1].last]
        o, r = Axi4sInterface(8), Axi4sInterface(8)
        dut = axi4s_reply_router(reset, clk, ins[0], ins[1], o, r, outs[0], outs[1], 256)

        @always(delay(5))
        def clkgen():
            clk.next = not clk

        @instance
        def gen_reset():
            for _ in range(3):
                yield clk.posedge
            reset.next = 0

        def send(bus, f):
            for n, w in enumerate(f):
                if rnd.random() < pattern.gap_p:
                    for _ in range(rnd.randint(1, pattern.gap_max)):
                        yield clk.posedge
                bus.data.next, bus.last.next, bus.valid.next = w, n == len(f) - 1, 1
                if bus is r and n == 0:
                    replies.append((state['cycle'] + 1, f))
                yield clk.posedge
                while not bus.ready:
                    yield clk.posedge
                bus.valid.next = 0

        @block
        def client(c):
            @instance
            def cli():
                for _ in range(5):
                    yield clk.posedge
                for f in requests[c]:
                    yield send(ins[c], f)
                    for _ in range(rnd.choice([0, 0, 5, 20, 60])):
                        yield clk.posedge
                state['clients_done'] += 1
            return cli

        @instance
        def take():
            f = []
            while True:
                o.ready.next = rnd.random() < 0.8 and not (serial and (pending or state['answering']))
                yield clk.posedge
                if o.valid and o.ready:
                    if not f:
                        takes.append((state['cycle'], int(o.data) >> 7))
                    f.append(int(o.data))
                    if o.last:
                        taken.append(f)
                        pending.append(f)
                        f = []

        @instance
        def answer():
            while True:
                if not pending:
                    yield clk.posedge
                    continue
                state['answering'] = True
                f = pending.pop(0)
                if rnd.random() < 0.7 or serial:
                    yield clk.posedge
                    yield clk.posedge
                for _ in range(rnd.randint(0, 3)):
                    yield send(r, f)
                state['answering'] = False

        @block
        def sink(c):
            bus, last = outs[c], lasts[c]
            @instance
            def snk():
                cur, prev = [], None
                for _ in range(pattern.initial_stall):
                    yield clk.posedge
                while True:
                    bus.ready.next = rnd.random() < pattern.ready_p
                    yield clk.posedge
                    now = (int(bus.data), bool(last))
                    if prev is not None and (not bus.valid or now != prev):
                        problems.append("client %d: a word changed or went away before it was taken" % c)
                    prev = now if bus.valid and not bus.ready else None
                    if bus.valid and bus.ready:
                        cur.append(now[0])
                        if now[1]:
                            got.append((c, cur))
                            cur = []
            return snk

        @instance
        def count():
            while True:
                yield clk.posedge
                state['cycle'] += 1

        @instance
        def control():
            for n in range(60000):
                yield clk.posedge
                if problems:
                    break
                if state['clients_done'] == 2 and len(taken) == 60 and not pending and not state['answering']:
                    for _ in range(200):
                        yield clk.posedge
                    raise StopSimulation()
            problems.append("timeout: %d of 60 requests taken, %d of %d replies received" % (len(taken), len(got), len(replies)))
            raise StopSimulation()

        return (dut, clkgen, gen_reset, client(0), client(1), take, answer, sink(0), sink(1), count, control)

    tb = bench()
    tb.config_sim(trace=trace)
    tb.run_sim(quiet=1)
    tb.quit_sim()
    name = "axi4s_reply_router %s seed=%d %s" % (pattern, seed, "serial" if serial else "overlapping")
    if problems:
        xtb.fail("%s: %s" % (name, problems[0]))
    for c in (0, 1):
        if [f for f in taken if f[0] >> 7 == c] != requests[c]:
            xtb.fail("%s: the requests of client %d did not all reach the application whole and in order" % (name, c))
    if len(got) != len(replies):
        xtb.fail("%s: %d replies came out, expected %d" % (name, len(got), len(replies)))
    for n, ((start, f), (c, g)) in enumerate(zip(replies, got)):
        if f != g:
            xtb.fail("%s: reply %d is %s, expected %s" % (name, n, g, f))
        if serial:
            allowed = {f[0] >> 7}
        else:   # a request taken within 3 clocks before the start may or may not count yet
            allowed = {[t for t in takes if t[0] <= start - 3][-1][1]} | {k for t, k in takes if start - 3 < t <= start}
        if c not in allowed:
            xtb.fail("%s: reply %d, started in cycle %d, went to client %d, expected %d" % (name, n, start, c, min(allowed)))
    print("ok   %s  %d replies, %d to client 1" % (name, len(got), sum(c for c, f in got)))

xtb.main("axi4s_reply_router", run)
