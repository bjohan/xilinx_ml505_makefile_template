import random
import struct
import xtb
from myhdl import *
from interface_axi4s import Axi4sInterface
from component_function_flash import function_flash, OP_RAW, OP_READ, OP_WRITE, OP_ERASE
from simutil_spi_flash import spi_flash_model, ID

# Random requests through a flash model of 32 MB (as the N25Q256) or 4 MB (as the
# M25P32): reads of 0 to 300 bytes and writes of 0 to 600 bytes across page, sector and
# (on the large flash) 16 MB edges, sector erases, raw read ID and status, the extended
# address register read back (always 0), raw with nothing to send, reads with data (often
# where was written), broadcasts, and short requests
# and unknown ops (no reply). Reads are compared with a reference of the flash; writes and
# erases answer [0][status, not busy]; of two reads sent at once, the second is taken only
# after the first is answered; the model sees no protocol error. The input pauses
# and the reader is sometimes slow.
SPOTS = [0, 0xF0, 0xFFF0, 0x10000, 0x3FFC00, 0xFFFF80, 0x1000000, 0x1FFF000]

def request(op, a=0, n=0, data=[]):
    return [op] + list(struct.pack("<IH", a, n)) + list(data)

def run(seed, pattern, trace):
    rnd = random.Random(seed)
    size = rnd.choice([1 << 25, 1 << 22])
    ref, mem, problems, transactions, replies = {}, {}, [], [], []
    counts = dict(read=0, write=0, erase=0)
    written = []
    times = dict(replyEnd=[], firstTaken=[])

    @block
    def bench():
        clk = Signal(False)
        reset = ResetSignal(1, active=1, isasync=False)
        i, o = Axi4sInterface(8), Axi4sInterface(8)
        sizeSig = Signal(intbv(size)[32:])
        sck, cs_n, mosi, miso = Signal(False), Signal(True), Signal(False), Signal(False)
        dut = function_flash(reset, clk, i, o, sizeSig, sck, cs_n, mosi, miso)
        flash = spi_flash_model(clk, sck, cs_n, mosi, miso, mem, size, problems, transactions,
                                busyClocks=rnd.choice([0, 50, 500]), eraseClocks=rnd.choice([10, 2000]))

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
                for _ in range(400000):
                    if i.ready:
                        break
                    yield clk.posedge
                else:
                    problems.append("word %d of %s not taken" % (n, bytes(f[:7]).hex()))
                    raise StopSimulation()
                i.valid.next = 0

        def fail(msg):
            problems.append(msg)
            raise StopSimulation()

        def ask(f, length, frames=1):
            n = len(replies)
            yield send(f)
            for _ in range(400000):
                if len(replies) >= n + frames:
                    break
                yield clk.posedge
            else:
                fail("no reply to %s" % bytes(f[:7]).hex())
            if frames == 1 and (len(replies[n]) != length or replies[n][0] != 0):
                fail("%s answered %s, expected %d bytes starting with 0" % (bytes(f[:7]).hex(), bytes(replies[n][:8]).hex(), length))

        def quiet(f):
            n = len(replies)
            yield send(f)
            for _ in range(2000):
                yield clk.posedge
            if len(replies) != n:
                fail("%s answered %s, expected nothing" % (bytes(f[:7]).hex(), replies[n][:8]))

        def expect(got, exp, what):
            if got != exp:
                fail("%s: got %s, expected %s" % (what, bytes(got[:8]).hex(), bytes(exp[:8]).hex()))

        def done(what):
            if replies[-1][1] & 1:
                fail("%s: busy in the reply %s" % (what, replies[-1]))

        def address(span):
            spots = [s for s in SPOTS if s + span + 300 < size]
            return max(0, rnd.choice(spots) + rnd.randint(-300, 300))

        @instance
        def control():
            for _ in range(3):
                yield clk.posedge
            reset.next = 0
            for _ in range(rnd.randint(10, 20)):
                r = rnd.random()
                if r < 0.05:
                    yield ask([0xFF], 0, 2)
                    expect(replies[-2] + replies[-1], [10] + list(struct.pack("<II", 10, size)), "broadcast")
                elif r < 0.1:
                    yield quiet(rnd.choice([[rnd.randrange(255)], request(OP_READ, 0, 4)[:rnd.randint(2, 6)],
                                            request(rnd.randint(4, 254), 0, 4, [1, 2, 3][:rnd.randint(0, 3)])]))
                elif r < 0.15:
                    yield ask(request(OP_RAW, rnd.randrange(1 << 32), 3, [0x9F]), 4)
                    expect(replies[-1][1:], ID, "raw read ID")
                    n = rnd.choice([0, 1, 2])
                    yield ask(request(OP_RAW, 0, n), n + 1)          # nothing to send
                elif r < 0.2:
                    yield ask(request(OP_RAW, 0, 1, [0x05]), 2)
                    expect([replies[-1][1] & 1], [0], "raw status")
                elif r < 0.45:
                    n = rnd.choice([0, 1, 2, rnd.randint(1, 300)])
                    a = address(n)
                    if written and rnd.random() < 0.6:
                        a = max(0, rnd.choice(written) + rnd.randint(-20, 300))
                    tail = [rnd.randrange(256) for _ in range(rnd.choice([0, 0, 0, 3]))]
                    yield ask(request(OP_READ, a, n, tail), n + 1)
                    expect(replies[-1][1:], [ref.get(a + k, 0xFF) for k in range(n)], "read %d at %X" % (n, a))
                    counts['read'] += 1
                elif r < 0.75:
                    data = [rnd.randrange(256) for _ in range(rnd.choice([0, 1, 5, 256, rnd.randint(1, 600)]))]
                    a = address(len(data))
                    yield ask(request(OP_WRITE, a, rnd.randrange(1 << 16), data), 2)
                    done("write %d at %X" % (len(data), a))
                    for k, d in enumerate(data):
                        ref[a + k] = ref.get(a + k, 0xFF) & d
                    written.append(a)
                    counts['write'] += 1
                elif r < 0.85:
                    a = address(0)
                    yield ask(request(OP_ERASE, a, rnd.randrange(1 << 16)), 2)
                    done("erase at %X" % a)
                    for p in range(a & ~0xFFFF, (a & ~0xFFFF) + 0x10000):
                        ref.pop(p, None)
                    counts['erase'] += 1
                elif r < 0.9:
                    # two reads at once: the second is taken only after the first is answered
                    a, b = address(16), address(16)
                    n, t = len(replies), len(times['firstTaken'])
                    yield send(request(OP_READ, a, 16))
                    yield send(request(OP_READ, b, 16))
                    for _ in range(400000):
                        if len(replies) >= n + 2:
                            break
                        yield clk.posedge
                    else:
                        fail("no replies to two reads at once")
                    expect(replies[n] + replies[n + 1], [0] + [ref.get(a + k, 0xFF) for k in range(16)] +
                           [0] + [ref.get(b + k, 0xFF) for k in range(16)], "two reads at %X and %X" % (a, b))
                    if times['firstTaken'][t + 1] <= times['replyEnd'][n]:
                        fail("the second of two reads was taken before the first was answered")
                elif size > 1 << 24:
                    yield ask(request(OP_RAW, 0, 1, [0xC8]), 2)
                    expect(replies[-1][1:], [0], "extended address register")
            for _ in range(40):         # cs_n rises after the reply
                yield clk.posedge
            got = {a: d for a, d in mem.items() if d != 0xFF}
            want = {a: d for a, d in ref.items() if d != 0xFF}
            if got != want:
                a = min(set(got.items()) ^ set(want.items()))[0]
                fail("the flash differs from the reference at %X: %02X, expected %02X" % (a, got.get(a, 0xFF), want.get(a, 0xFF)))
            raise StopSimulation()

        @instance
        def taken():
            first, k = True, 0
            while True:
                yield clk.posedge
                k += 1
                if i.valid and i.ready:
                    if first:
                        times['firstTaken'].append(k)
                    first = bool(i.last)
                if o.valid and o.ready and o.last:
                    times['replyEnd'].append(k)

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
                        replies.append(cur)
                        cur = []
        return dut, flash, clkgen, control, taken, read

    tb = bench()
    tb.config_sim(trace=trace)
    tb.run_sim(quiet=1)
    tb.quit_sim()
    name = "function_flash %s seed=%d size=%dMB" % (pattern, seed, size >> 20)
    if problems:
        xtb.fail("%s: %s" % (name, problems[0]))
    print("ok   %-70s %d reads, %d writes, %d erases" % (name, counts['read'], counts['write'], counts['erase']))

if __name__ == "__main__":
    xtb.main("function_flash", run)
