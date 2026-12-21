# Shared harness for the extended stream tests.
#
# run_ports() sends frames into a block through random-gap sources (one per input),
# reads them through random-ready sinks (one per output), and checks:
#   - the received frames equal the expected frames (data, last, frame count)
#   - the output follows the stream rule: while valid and not ready,
#     valid, data and last must not change
#   - at full speed (inputs never pause, outputs always ready) the measured port
#     has at most the allowed number of empty cycles (bubbles)
# main() runs a test over fixed flow patterns and seeds, then fuzz runs.
import os, sys, random, argparse
# myhdl/ goes last, so a modified copy of a component on PYTHONPATH can replace it
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from myhdl import *
from interface_axi4s import Axi4sInterface


class Pattern:
    def __init__(self, name, gap_p=0.0, gap_max=1, ready_p=1.0, ready_run=1, initial_stall=0):
        self.name = name
        self.gap_p = gap_p                  # probability of a pause before an input word
        self.gap_max = gap_max              # longest input pause, in cycles
        self.ready_p = ready_p              # probability that the output is ready
        self.ready_run = ready_run          # longest run of one ready value, in cycles
        self.initial_stall = initial_stall  # cycles with ready low before reading starts

    def full_speed(self):
        return self.gap_p == 0 and self.ready_p == 1

    def __str__(self):
        return "%s(gap %.1f/%d, ready %.1f/%d, stall %d)" % (
            self.name, self.gap_p, self.gap_max, self.ready_p, self.ready_run, self.initial_stall)


PATTERNS = [
    Pattern("full_speed"),
    Pattern("input_pauses", gap_p=0.3, gap_max=3),
    Pattern("backpressure", ready_p=0.6, ready_run=3),
    Pattern("both", gap_p=0.3, gap_max=3, ready_p=0.6, ready_run=3),
    Pattern("fill_drain", initial_stall=300),
]


def fuzz_pattern(seed):
    r = random.Random(seed * 7919)
    return Pattern("fuzz",
                   gap_p=r.choice([0, 0, 0.1, 0.3, 0.6, 0.9]),
                   gap_max=r.choice([1, 3, 10]),
                   ready_p=r.choice([1, 1, 0.9, 0.5, 0.2]),
                   ready_run=r.choice([1, 3, 10]),
                   initial_stall=r.choice([0, 0, 0, 20, 300]))


def random_frames(rnd, n, width=8, min_len=1, max_len=20, special=()):
    """n frames of random words. Short frames and edge values are favoured."""
    top = (1 << width) - 1
    edge = [0, top] + list(special)
    frames = []
    for _ in range(n):
        r = rnd.random()
        if r < 0.15:
            length = min_len
        elif r < 0.25:
            length = min(min_len + 1, max_len)
        else:
            length = rnd.randint(min_len, max_len)
        frames.append([rnd.choice(edge) if rnd.random() < 0.2 else rnd.randint(0, top)
                       for _ in range(length)])
    return frames


class TestFailure(Exception):
    pass


def fail(msg):
    raise TestFailure(msg)


def _hex(frame, at=None):
    return ' '.join(("[%X]" if n == at else "%X") % w for n, w in enumerate(frame))


def _split(words, no_last):
    """Received (data, last) pairs -> (frames, words left without last)."""
    if no_last:
        return [[d for d, l in words]], []
    got, cur = [], []
    for d, l in words:
        cur.append(d)
        if l:
            got.append(cur)
            cur = []
    return got, cur


def run_ports(name, dut_block, dut_args, inputs, outputs, pattern, seed, iwidth=8, owidth=8,
              measure=("out", 0), bubbles_per_frame=0, bubbles_fixed=0, on_word=None, check_word=None,
              no_last=False, flat_out=False, frame_gap=None, interleave=None, word_cycles=60, trace=False,
              info=""):
    """Run one simulation of dut_block(*dut_args(reset, clk, ins, outs)).

    inputs  : one list of frames per input port
    outputs : one list of expected frames per output port
    on_word(port, frame, word, last) is called before each input word is offered, and with
        frame=None when a port has sent everything; use it to drive side signals.
    check_word(port, frame, word) is called on each output transfer; return an error text or None.
    no_last : the ports have no last; each port is compared as one list of words.
    flat_out: the outputs are compared as one list of words each; their last is ignored.
    word_cycles: time allowed per word before the run counts as a timeout, in cycles.
    frame_gap: inputs never pause inside a frame and are idle at least frame_gap cycles
        between frames (longer when the pattern has pauses), as on a GMII receive bus.
    measure : the port the full-speed check counts bubbles on, ("in", n) or ("out", n).
    interleave: {output port: [frames of source 0, frames of source 1, ...]}; that output may
        interleave whole frames from the sources in any order, each source in its own order.
        res['order'] gets the source of each received frame.
    """
    nin, nout = len(inputs), len(outputs)
    iw = iwidth if isinstance(iwidth, list) else [iwidth] * nin
    ow = owidth if isinstance(owidth, list) else [owidth] * nout
    total = sum(len(f) for frames in outputs for f in frames)
    sent = sum(len(f) for frames in inputs for f in frames)
    limit = 2000 + pattern.initial_stall + word_cycles * (sent + total)
    res = dict(cycle=0, timeout=False, done=[False] * nin, violation=None, check=None,
               out=[[] for _ in range(nout)], ocyc=[[] for _ in range(nout)], icyc=[[] for _ in range(nin)])

    @block
    def tb():
        clk = Signal(False)
        reset = ResetSignal(1, active=1, isasync=False)
        ins = [Axi4sInterface(iw[n], withLast=not no_last) for n in range(nin)]
        outs = [Axi4sInterface(ow[n], withLast=not no_last) for n in range(nout)]
        dut = dut_block(*dut_args(reset, clk, ins, outs))
        # MyHDL reads the generator source, so .last is never written there literally
        ilast = [getattr(i, 'last', None) for i in ins]
        olast = [getattr(o, 'last', None) for o in outs]

        @always(delay(10))
        def clkgen():
            clk.next = not clk

        @instance
        def gen_reset():
            for _ in range(3):
                yield clk.posedge
            reset.next = 0

        @block
        def source(p):
            i = ins[p]
            rnd = random.Random(seed * 10 + p + 1)

            @instance
            def src():
                for _ in range(4):
                    yield clk.posedge
                for k, frame in enumerate(inputs[p]):
                    if frame_gap is not None and k > 0:
                        i.valid.next = 0
                        extra = rnd.randint(0, 4 * pattern.gap_max) if rnd.random() < pattern.gap_p else 0
                        for _ in range(frame_gap + extra):
                            yield clk.posedge
                    for n, word in enumerate(frame):
                        if frame_gap is None and rnd.random() < pattern.gap_p:
                            i.valid.next = 0
                            for _ in range(rnd.randint(1, pattern.gap_max)):
                                yield clk.posedge
                        if on_word:
                            on_word(p, k, n, n == len(frame) - 1)
                        i.data.next = word
                        if ilast[p] is not None:
                            ilast[p].next = n == len(frame) - 1
                        i.valid.next = 1
                        yield clk.posedge
                        while not i.ready:
                            yield clk.posedge
                i.valid.next = 0
                if on_word:
                    on_word(p, None, None, None)
                res['done'][p] = True
            return src

        @block
        def sink(p):
            o = outs[p]
            rnd = random.Random(seed * 10 + p + 6)

            @instance
            def snk():
                run, ready, c = 0, False, 0
                while True:
                    yield clk.posedge
                    c += 1
                    if c < 4 + pattern.initial_stall:
                        ready = False
                    elif run <= 0:
                        ready = rnd.random() < pattern.ready_p
                        run = rnd.randint(1, pattern.ready_run)
                    run -= 1
                    o.ready.next = ready
            return snk

        @instance
        def monitor():
            prev = [None] * nout
            after_all = 0
            while True:
                yield clk.posedge
                res['cycle'] += 1
                c = res['cycle']
                for p in range(nin):
                    if ins[p].valid and ins[p].ready:
                        res['icyc'][p].append(c)
                for p in range(nout):
                    o = outs[p]
                    v, r, d = bool(o.valid), bool(o.ready), int(o.data)
                    l = False if olast[p] is None else bool(olast[p])
                    pv = prev[p]
                    # Stream rule: a word offered but not taken must stay unchanged
                    if pv and pv[0] and not pv[1] and res['violation'] is None:
                        if not v:
                            res['violation'] = "output %d, cycle %d: valid dropped before the word %X was taken" % (p, c, pv[2])
                        elif d != pv[2] or l != pv[3]:
                            res['violation'] = "output %d, cycle %d: word changed from %X(last=%d) to %X(last=%d) while not ready" % (
                                p, c, pv[2], pv[3], d, l)
                    prev[p] = (v, r, d, l)
                    if v and r:
                        if check_word and res['check'] is None:
                            frames_done = sum(1 for _, ll in res['out'][p] if ll)
                            word = len(res['out'][p]) - sum(len(f) for f in _split(res['out'][p], False)[0])
                            err = check_word(p, frames_done, word)
                            if err:
                                res['check'] = "output %d, frame %d, word %d: %s" % (p, frames_done, word, err)
                        res['out'][p].append((d, l))
                        res['ocyc'][p].append(c)
                if all(res['done']) and sum(len(w) for w in res['out']) >= total:
                    after_all += 1      # keep reading a while to catch extra words
                    if after_all > 50 + 4 * pattern.ready_run:
                        raise StopSimulation()
                if c > limit:
                    res['timeout'] = True
                    raise StopSimulation()

        return [dut, clkgen, gen_reset, monitor] + [source(p) for p in range(nin)] + [sink(p) for p in range(nout)]

    t = tb()
    if trace:
        if os.path.exists("tb.vcd"):
            os.remove("tb.vcd")
        t.config_sim(trace=True)
    t.run_sim(quiet=1)
    t.quit_sim()
    vcd = ""
    if trace and os.path.exists("tb.vcd"):
        vcd = "%s_%s_%d.vcd" % (name, pattern.name, seed)
        os.replace("tb.vcd", vcd)

    where = "%s %s seed=%d%s" % (name, pattern, seed, (" " + info) if info else "")
    rerun = "rerun: python %s --pattern %s --seed %d --trace" % (os.path.basename(sys.argv[0]), pattern.name, seed)
    problems = []
    if res['violation']:
        problems.append("stream rule broken at " + res['violation'])
    if res['check']:
        problems.append(res['check'])
    for p in range(nout):
        expected = [[w for f in outputs[p] for w in f]] if no_last or flat_out else outputs[p]
        got, cur = _split(res['out'][p], no_last or flat_out)
        port = "output %d: " % p if nout > 1 else ""
        if cur:
            problems.append("%s%d words at the end without last: %s" % (port, len(cur), _hex(cur[:16])))
        if interleave and p in interleave:
            queues = [list(q) for q in interleave[p]]
            res['order'] = []
            for n, f in enumerate(got):
                m = next((k for k, q in enumerate(queues) if q and q[0] == f), None)
                if m is None:
                    heads = "\n".join("   next of input %d: %s" % (k, _hex(q[0][:12]) if q else "(none left)")
                                      for k, q in enumerate(queues))
                    problems.append("%sframe %d matches no input's next frame\n   got      : %s\n%s" % (
                        port, n, _hex(f[:12]), heads))
                    break
                queues[m].pop(0)
                res['order'].append(m)
            else:
                left = sum(len(q) for q in queues)
                if left:
                    problems.append("%s%d frames missing" % (port, left))
            continue
        for n in range(min(len(got), len(expected))):
            if got[n] != expected[n]:
                k = next((k for k in range(min(len(got[n]), len(expected[n]))) if got[n][k] != expected[n][k]),
                         min(len(got[n]), len(expected[n])))
                problems.append("%sframe %d differs at word %d\n   got      : %s\n   expected : %s" % (
                    port, n, k, _hex(got[n][:k + 12], k), _hex(expected[n][:k + 12], k)))
                break
        if len(got) != len(expected):
            problems.append("%sreceived %d frames, expected %d" % (port, len(got), len(expected)))
    if res['timeout']:
        problems.append("timeout after %d cycles: received %d of %d words" % (
            res['cycle'], sum(len(w) for w in res['out']), total))

    side, n = measure
    # Count from the end of the initial output stall; nothing can move before that
    cyc = [c for c in (res['icyc'][n] if side == "in" else res['ocyc'][n]) if c >= 4 + pattern.initial_stall]
    nframes = len(inputs[n]) if side == "in" else len(outputs[n])
    stats = ""
    if cyc:
        span = cyc[-1] - cyc[0] + 1
        bubbles = span - len(cyc)
        stats = "%s %d: %d words in %d cycles, %d bubbles" % (side, n, len(cyc), span, bubbles)
        if pattern.full_speed() and not problems:
            allowed = bubbles_per_frame * nframes + bubbles_fixed
            if bubbles > allowed:
                gaps = [b - a - 1 for a, b in zip(cyc, cyc[1:]) if b - a > 1]
                problems.append("full speed: %d bubbles on %sput %d, allowed %d (%g per frame + %d). "
                                "%d gaps, longest %d cycles" % (bubbles, side, n, allowed, bubbles_per_frame,
                                                                bubbles_fixed, len(gaps), max(gaps)))
    if problems:
        fail("%s\n  %s\n  %s%s" % (where, "\n  ".join(problems), rerun, ("\n  trace: " + vcd) if vcd else ""))
    print("ok   %-60s %3d frames  %s" % (where, sum(len(f) for f in outputs), stats))
    return res


def run_stream(name, dut_block, dut_args, frames, expected, pattern, seed, width=8, owidth=None, **kw):
    """One input and one output: dut_block(*dut_args(reset, clk, i, o))."""
    return run_ports(name, dut_block, lambda reset, clk, ins, outs: dut_args(reset, clk, ins[0], outs[0]),
                     [frames], [expected], pattern, seed, width, owidth or width, **kw)


def main(name, run_one, default_seeds=3, default_fuzz=8):
    """Run run_one(seed, pattern, trace) over the patterns, then fuzz runs."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=default_seeds, help="seeds per fixed pattern")
    ap.add_argument("--fuzz", type=int, default=default_fuzz, help="number of fuzz runs")
    ap.add_argument("--first", type=int, default=1, help="first seed")
    ap.add_argument("--pattern", help="run only this pattern (with --seed)")
    ap.add_argument("--seed", type=int, help="run only this seed")
    ap.add_argument("--trace", action="store_true", help="write a VCD (use with --seed)")
    ap.add_argument("--stop", action="store_true", help="stop at the first failure")
    a = ap.parse_args()
    if a.seed is not None:
        pats = [fuzz_pattern(a.seed)] if a.pattern == "fuzz" else \
               [p for p in PATTERNS if a.pattern in (None, p.name)]
        runs = [(a.seed, p) for p in pats]
    else:
        runs = [(seed, p) for p in PATTERNS for seed in range(a.first, a.first + a.seeds)]
        runs += [(seed, fuzz_pattern(seed)) for seed in range(1000 + a.first, 1000 + a.first + a.fuzz)]
    failures = 0
    for seed, p in runs:
        try:
            run_one(seed, p, a.trace)
        except TestFailure as e:
            failures += 1
            print("FAIL:", e)
            if a.stop:
                break
    if failures:
        print("FAIL: %s, %d of %d runs failed" % (name, failures, len(runs)))
        quit(-1)
    print("PASS: %s, %d runs" % (name, len(runs)))
