import struct
from myhdl import *
from interface_axi4s import Axi4sInterface, tbTransmitSequence
from component_function_flash import function_flash, OP_RAW, OP_READ, OP_WRITE, OP_ERASE
from simutil_spi_flash import spi_flash_model, ID

# Through a flash model, as the N25Q256 (32 MB) and as the M25P32 (4 MB): a broadcast;
# raw read ID, and raw with nothing to send; writes across pages, and across 16 MB on the
# large flash, read back, also from near the end; the extended address register is 0 after; a sector erase, with
# the next sector kept; a read of 0 bytes; a write with no data; a short request, an
# unknown op and a read with data (all dropped, the read answered). On the small flash no
# transaction uses C5. Input gaps, and the output is sometimes not ready. The flash model
# sees no protocol error.

def request(op, a=0, n=0, data=[]):
    return [op] + list(struct.pack("<IH", a, n)) + list(data)

def pattern(n, seed):
    return [(k * 7 + seed) % 251 for k in range(n)]

@block
def test_function_flash(size, results):
    clk = Signal(False)
    reset = ResetSignal(0, active=1, isasync=False)
    i = Axi4sInterface(8)
    o = Axi4sInterface(8)
    sizeSig = Signal(intbv(size)[32:])
    sck, cs_n, mosi, miso = Signal(False), Signal(True), Signal(False), Signal(False)
    mem, problems, transactions, replies, spi = {}, [], [], [], []
    dut = function_flash(reset, clk, i, o, sizeSig, sck, cs_n, mosi, miso)
    flash = spi_flash_model(clk, sck, cs_n, mosi, miso, mem, size, problems, transactions)
    big = size > 1 << 24

    @always(delay(10))
    def clkgen():
        clk.next = not clk

    @instance
    def monitor():
        for k in range(3000000):
            yield clk.posedge
        results.append("%d bytes: the simulation did not end" % size)
        raise StopSimulation()

    @instance
    def gen_reset():
        reset.next = 1
        for k in range(3):
            yield clk.posedge
        reset.next = 0

    def check(cond, msg):
        if not cond:
            results.append("%d bytes: %s" % (size, msg))
            raise StopSimulation()

    def send(f):
        yield tbTransmitSequence(clk, i, f, [int(k == len(f) - 1) for k in range(len(f))],
                                 [(k * 5) % 3 == 0 for k in range(len(f))])

    def ask(f, frames=1):
        n = len(replies)
        yield send(f)
        for k in range(1000000):
            if len(replies) >= n + frames:
                break
            yield clk.posedge
        check(len(replies) >= n + frames, "no reply to %s" % bytes(f[:8]).hex())

    def quiet(f, clocks=3000):
        n = len(replies)
        yield send(f)
        for k in range(clocks):
            yield clk.posedge
        check(len(replies) == n, "%s answered %s, expected nothing" % (bytes(f[:8]).hex(), replies[n:]))

    def written(a, data):
        return all(mem.get(a + k, 0xFF) == d for k, d in enumerate(data))

    @instance
    def control():
        yield reset.negedge
        for k in range(20):
            yield clk.posedge
        yield ask([0xFF], 2)
        check(replies[-2:] == [[10], list(struct.pack("<II", 10, size))], "broadcast answered %s" % replies[-2:])
        yield ask(request(OP_RAW, 0x12345678, 3, [0x9F]))
        check(replies[-1] == [0] + ID, "raw read ID gave %s" % replies[-1])
        yield ask(request(OP_RAW, 0, 2))
        check(len(replies[-1]) == 3 and replies[-1][0] == 0, "raw with nothing to send gave %s" % replies[-1])

        tests = [(0x02FF00, 600, 1)]
        if big:
            tests.append((0xFFFF40, 700, 2))
        for a, n, seed in tests:
            data = pattern(n, seed)
            yield ask(request(OP_WRITE, a, 0, data))
            check(len(replies[-1]) == 2 and replies[-1][0] == 0 and not replies[-1][1] & 1,
                  "write %d at %X gave %s" % (n, a, replies[-1]))
            check(written(a, data), "write %d at %X: the flash differs" % (n, a))
            check(mem.get(a - 1, 0xFF) == 0xFF and mem.get(a + n, 0xFF) == 0xFF, "write at %X: bytes around it changed" % a)
            yield ask(request(OP_READ, a, n))
            check(replies[-1] == [0] + data, "read %d at %X differs" % (n, a))
            yield ask(request(OP_READ, a + n - 20, 16))
            check(replies[-1] == [0] + data[-20:-4], "read 16 at %X differs" % (a + n - 20))
        if big:
            yield ask(request(OP_RAW, 0, 1, [0xC8]))
            check(replies[-1] == [0, 0], "extended address register after the writes: %s" % replies[-1])
        else:
            check(not any(t and t[0] == 0xC5 for t in spi), "C5 sent to the small flash")

        a = tests[-1][0] + tests[-1][1] & ~0xFFFF   # the sector with the end of the last write
        yield ask(request(OP_ERASE, a))
        check(len(replies[-1]) == 2 and replies[-1][0] == 0 and not replies[-1][1] & 1, "erase gave %s" % replies[-1])
        yield ask(request(OP_READ, a, 16))
        check(replies[-1] == [0] + [0xFF] * 16, "after erase: %s" % replies[-1])
        yield ask(request(OP_READ, a - 16, 16))
        check(replies[-1][1:] != [0xFF] * 16, "erase at %X also erased the sector before" % a)
        if big:
            yield ask(request(OP_RAW, 0, 1, [0xC8]))
            check(replies[-1] == [0, 0], "extended address register after the erase: %s" % replies[-1])

        yield ask(request(OP_READ, 0x02FF00, 0))
        check(replies[-1] == [0], "read of 0 bytes gave %s" % replies[-1])
        yield ask(request(OP_WRITE, 0x050000))
        check(len(replies[-1]) == 2 and replies[-1][0] == 0, "write with no data gave %s" % replies[-1])
        yield quiet([OP_READ, 1, 2])
        yield quiet(request(9, 0x02FF00, 4, [1, 2, 3]))
        yield ask(request(OP_READ, 0x02FF00, 4, [1, 2, 3]))
        check(replies[-1] == [0] + pattern(4, 1), "read with data gave %s" % replies[-1])
        yield ask(request(OP_RAW, 0, 3, [0x9F]))
        check(replies[-1] == [0] + ID, "raw read ID at the end gave %s" % replies[-1])
        check(not problems, "flash model: %s" % problems[:3])
        results.append(None)
        raise StopSimulation()

    @instance
    def read():
        cur, k = [], 0
        while True:
            k += 1
            o.ready.next = k % 7 != 0
            yield clk.posedge
            if o.valid and o.ready:
                cur.append(int(o.data))
                if o.last:
                    replies.append(cur)
                    cur = []

    @instance
    def sniff():
        # the bytes of each SPI transaction
        cur, bits, byte, prev = None, 0, 0, 0
        while True:
            yield clk.posedge
            if cs_n:
                if cur is not None:
                    spi.append(cur)
                cur = None
            else:
                if cur is None:
                    cur, bits, byte = [], 0, 0
                if sck and not prev:
                    byte = byte << 1 | int(mosi)
                    bits += 1
                    if bits == 8:
                        cur.append(byte)
                        bits, byte = 0, 0
            prev = int(sck)

    return clkgen, gen_reset, monitor, dut, flash, control, read, sniff

for size in [1 << 25, 1 << 22]:
    results = []
    tb = test_function_flash(size, results)
    tb.config_sim(trace=True)
    tb.run_sim(quiet=1)
    tb.quit_sim()
    if not results or results[0]:
        print(results[0] if results else "%d bytes: no result" % size)
        quit(-1)
print("Simulation ended successfully")
