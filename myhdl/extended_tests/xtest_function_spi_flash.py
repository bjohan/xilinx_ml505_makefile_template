import random, struct
import xtb
from myhdl import block, instance, always, delay, Signal, ResetSignal, intbv, StopSimulation
from interface_axi4s import Axi4sInterface
from component_function_spi_flash import function_spi_flash
from simutil_spi_flash import spi_flash_model, ID

# Random transactions through the flash model, as the PC makes them: read ID, status,
# reads of 0 to 300 bytes across page and sector edges, page programs (write enable,
# program, status until not busy), sector erases, the extended address register,
# requests with nothing to send, broadcasts and 1-byte frames (dropped). Reads are
# compared with a reference of the flash; each request is one transaction of its bytes
# sent plus its read count, and the model sees no protocol error. The input pauses and
# the reader is sometimes slow.
SIZE = 1 << 25
SPOTS = [0, 0xF0, 0xFFF0, 0x10000, 0x1FFFF00, 0xFFFF80, 0x1000000]

def request(readCount, data):
    return list(struct.pack("<H", readCount)) + data

def run(seed, pattern, trace):
    rnd = random.Random(seed)
    ref, mem, problems, transactions, replies, wanted = {}, {}, [], [], [], []
    state = dict(ext=0)

    def addr3(a):
        return [(a >> 16) & 0xFF, (a >> 8) & 0xFF, a & 0xFF]

    @block
    def bench():
        clk = Signal(False)
        reset = ResetSignal(1, active=1, isasync=False)
        i, o = Axi4sInterface(8), Axi4sInterface(8)
        size = Signal(intbv(SIZE)[32:])
        sck, cs_n, mosi, miso = Signal(False), Signal(True), Signal(False), Signal(False)
        dut = function_spi_flash(reset, clk, i, o, size, sck, cs_n, mosi, miso)
        flash = spi_flash_model(clk, sck, cs_n, mosi, miso, mem, SIZE, problems, transactions,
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
                while not i.ready:
                    yield clk.posedge
                i.valid.next = 0

        def ask(readCount, data):
            n = len(replies)
            wanted.append(len(data) + readCount)
            yield send(request(readCount, data))
            for _ in range(100000):
                if len(replies) > n:
                    break
                yield clk.posedge
            else:
                problems.append("no reply to %s" % data[:4])
                raise StopSimulation()
            if len(replies[n]) != readCount + 1 or replies[n][0] != 0:
                problems.append("asked for %d bytes with %s, got %s" % (readCount, data[:4], replies[n][:8]))
                raise StopSimulation()

        def wait_ready():
            while True:
                yield ask(1, [0x05])
                if not replies[-1][1] & 1:
                    return

        def expect(got, exp, what):
            if got != exp:
                problems.append("%s: got %s, expected %s" % (what, got[:8], exp[:8]))
                raise StopSimulation()

        @instance
        def control():
            for _ in range(3):
                yield clk.posedge
            reset.next = 0
            for _ in range(14):
                r = rnd.random()
                a = (rnd.choice(SPOTS) + rnd.randint(-20, 300)) % SIZE
                if r < 0.08:
                    n = len(replies)
                    yield send([0xFF])
                    while len(replies) < n + 2:
                        yield clk.posedge
                    expect(replies[-2:], [[7], list(struct.pack("<II", 7, SIZE))], "broadcast")
                elif r < 0.12:
                    yield send([rnd.randrange(256)] if rnd.random() < 0.9 else [0xFE])
                elif r < 0.2:
                    yield ask(3, [0x9F])
                    expect(replies[-1][1:], ID, "read ID")
                elif r < 0.45:
                    n = rnd.choice([0, 1, 2, rnd.randint(1, 300)])
                    yield ask(n, [0x03] + addr3(a))
                    full = state['ext'] << 24 | (a & 0xFFFFFF)
                    expect(replies[-1][1:], [ref.get((full + k) % SIZE, 0xFF) for k in range(n)], "read %d at %X" % (n, full))
                elif r < 0.7:
                    data = [rnd.randrange(256) for _ in range(rnd.choice([1, 5, rnd.randint(1, 300)]))]
                    yield ask(0, [0x06])
                    yield ask(0, [0x02] + addr3(a) + data)
                    full = state['ext'] << 24 | (a & 0xFFFFFF)
                    for k, d in enumerate(data):
                        p = (full & ~0xFF) | ((full + k) & 0xFF)
                        ref[p] = ref.get(p, 0xFF) & d
                    yield wait_ready()
                elif r < 0.8:
                    yield ask(0, [0x06])
                    yield ask(0, [0xD8] + addr3(a))
                    base = (state['ext'] << 24 | (a & 0xFFFFFF)) & ~0xFFFF
                    for p in range(base, base + 0x10000):
                        ref.pop(p, None)
                    yield wait_ready()
                elif r < 0.9:
                    v = rnd.randrange(2)
                    yield ask(0, [0x06])
                    yield ask(0, [0xC5, v])
                    state['ext'] = v
                    yield ask(1, [0xC8])
                    expect(replies[-1][1:], [v], "extended address")
                else:
                    yield ask(rnd.choice([0, 3]), [])
            yield ask(1, [0x05])
            for _ in range(20):         # cs_n rises after the reply
                yield clk.posedge
            raise StopSimulation()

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
        return dut, flash, clkgen, control, read

    tb = bench()
    tb.config_sim(trace=trace)
    tb.run_sim(quiet=1)
    tb.quit_sim()
    name = "function_spi_flash %s seed=%d" % (pattern, seed)
    if problems:
        xtb.fail("%s: %s" % (name, problems[0]))
    if transactions != wanted:
        n = next((k for k, (t, w) in enumerate(zip(transactions, wanted)) if t != w), min(len(transactions), len(wanted)))
        xtb.fail("%s: %d transactions, %d expected; from number %d: %s, expected %s" %
                 (name, len(transactions), len(wanted), n, transactions[n:n + 4], wanted[n:n + 4]))
    print("ok   %-60s %3d transactions, %4d bytes not FF" % (name, len(wanted), len(ref)))

if __name__ == "__main__":
    xtb.main("function_spi_flash", run)
