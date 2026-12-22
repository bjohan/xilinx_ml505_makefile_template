import random, struct
import xtb
from myhdl import block, instance, always, delay, Signal, ResetSignal, intbv, StopSimulation
from interface_axi4s import Axi4sInterface
from component_function_config import function_config
from simutil_icap import icap_model, dna_model, swap, IDCODE, STAT, BOOTSTS, WBSTAR

# Random requests as the PC makes them, through models of the port (a random read
# latency per run) and DNA_PORT: register reads asking for extra words, WBSTAR writes,
# restarts (WBSTAR, then IPROG; the model restarts 8 port clocks after IPROG), DESYNC,
# broadcasts, requests with a part word or nothing to write, and 1-byte frames.
# Each register read gives the latency in 0 words, the value, then 0 words. Every whole
# word reaches the port once, in order, with its bits as sent; the port sees rdwr_n
# change only with cs_n high. The input pauses and the reader is sometimes slow.
SYNC = [0xFFFFFFFF, 0xAA995566, 0x20000000]
DESYNC = [0x30008001, 0x0000000D, 0x20000000, 0x20000000]

def request(n, words, extra=[]):
    return list(struct.pack("<H", n)) + [b for w in words for b in struct.pack("<I", swap(w))] + extra

def run(seed, pattern, trace):
    rnd = random.Random(seed)
    latency = rnd.choice([0, 1, 3, 5])
    dna_value, usr = rnd.getrandbits(57), rnd.getrandbits(32)
    regs = {IDCODE: 0x03636093, STAT: rnd.getrandbits(32), BOOTSTS: rnd.getrandbits(32)}
    reboots, problems, replies, written, sent = [], [], [], [], []

    @block
    def bench():
        clk = Signal(False)
        reset = ResetSignal(1, active=1, isasync=False)
        i, o = Axi4sInterface(8), Axi4sInterface(8)
        icap_clk, icap_cs_n, icap_rdwr_n = Signal(False), Signal(True), Signal(False)
        icap_i, icap_o = Signal(intbv(0)[32:]), Signal(intbv(0)[32:])
        dna_clk, dna_read, dna_shift, dna_dout = Signal(False), Signal(False), Signal(False), Signal(False)
        usr_access = Signal(intbv(usr)[32:])
        dut = function_config(reset, clk, i, o, icap_clk, icap_cs_n, icap_rdwr_n, icap_i, icap_o,
                              dna_clk, dna_read, dna_shift, dna_dout, usr_access)
        icap = icap_model(icap_clk, icap_cs_n, icap_rdwr_n, icap_i, icap_o, regs, reboots, problems, latency, written)
        dna = dna_model(dna_clk, dna_read, dna_shift, dna_dout, dna_value)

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

        def ask(n, words, extra=[], answers=1):
            k = len(replies)
            sent.extend(words)
            yield send(request(n, words, extra) if n is not None else extra)
            for _ in range(20000):
                if len(replies) >= k + answers:
                    return
                yield clk.posedge
            problems.append("no reply to %s" % [hex(w) for w in words[:4]])
            raise StopSimulation()

        def expect(got, exp, what):
            if got != exp:
                cut = lambda v: v[:12] if isinstance(v, list) else v
                problems.append("%s: got %s, expected %s" % (what, cut(got), cut(exp)))
                raise StopSimulation()

        def words(reply):
            return [swap(w) for w in struct.unpack("<%dI" % ((len(reply) - 1) // 4), bytes(reply[1:]))]

        @instance
        def control():
            for _ in range(3):
                yield clk.posedge
            reset.next = 0
            for _ in range(10):
                r = rnd.random()
                if r < 0.1:
                    yield ask(None, [], [0xFF], 2)
                    expect(replies[-2:], [[8], list(struct.pack("<IIII", 8, usr, dna_value & 0xFFFFFFFF, dna_value >> 32))], "broadcast")
                elif r < 0.5:
                    reg, extra = rnd.choice([IDCODE, STAT, BOOTSTS, WBSTAR]), rnd.choice([0, 0, 2])
                    yield ask(latency + 1 + extra, SYNC + [0x28000001 | reg << 13, 0x20000000, 0x20000000])
                    expect(len(replies[-1]), 1 + 4 * (latency + 1 + extra), "length of the reply to a read of register %d" % reg)
                    expect(words(replies[-1]), [0] * latency + [regs.get(reg, 0)] + [0] * extra, "read of register %d" % reg)
                    yield ask(0, DESYNC)
                    expect(replies[-1], [0], "DESYNC")
                elif r < 0.6:
                    v = rnd.getrandbits(32)
                    yield ask(0, SYNC + [0x30020001, v] + DESYNC)
                    expect(replies[-1], [0], "WBSTAR write")
                    expect(regs.get(WBSTAR), v, "WBSTAR")
                elif r < 0.7:
                    v, n = rnd.getrandbits(32), len(reboots)
                    yield ask(0, SYNC + [0x30020001, v, 0x30008001, 0x0000000F, 0x20000000])
                    expect(replies[-1], [0], "restart request")
                    for _ in range(100):
                        yield clk.posedge
                    expect(reboots[n:], [v], "restarts after the restart request")
                elif r < 0.8:
                    yield ask(0, [rnd.getrandbits(32)], [rnd.randrange(256) for _ in range(rnd.randint(1, 3))])
                    expect(replies[-1], [0], "a part word")
                elif r < 0.9:
                    yield ask(rnd.choice([0, 2]), [])
                    expect(len(replies[-1]), 1 + 4 * (len(replies[-1]) // 4), "nothing to write")
                else:
                    yield send([rnd.randrange(254)])
            for _ in range(20):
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
        return dut, icap, dna, clkgen, control, read

    tb = bench()
    tb.config_sim(trace=trace)
    tb.run_sim(quiet=1)
    tb.quit_sim()
    name = "function_config %s seed=%d" % (pattern, seed)
    if problems:
        xtb.fail("%s: %s" % (name, problems[0]))
    if written != sent:
        n = next((k for k, (a, b) in enumerate(zip(written, sent)) if a != b), min(len(written), len(sent)))
        xtb.fail("%s: the port got %d words, %d were sent; from number %d: %s, expected %s" %
                 (name, len(written), len(sent), n, [hex(w) for w in written[n:n + 3]], [hex(w) for w in sent[n:n + 3]]))
    print("ok   %-60s latency %d, %3d words written" % (name, latency, len(written)))

if __name__ == "__main__":
    xtb.main("function_config", run)
