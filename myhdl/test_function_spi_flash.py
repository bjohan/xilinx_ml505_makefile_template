import struct
from myhdl import *
from interface_axi4s import Axi4sInterface, tbTransmitSequence
from component_function_spi_flash import function_spi_flash
from simutil_spi_flash import spi_flash_model, ID

# Through a flash model: a broadcast, read ID, write enable, page program of 5 bytes,
# status until not busy, read back, sector erase, read back. The output is sometimes
# not ready. Each request is answered with 0, then the bytes read.
SIZE = 1 << 25

def request(readCount, data):
    return list(struct.pack("<H", readCount)) + data

@block
def test_function_spi_flash():
    clk = Signal(False)
    reset = ResetSignal(0, active=1, isasync=False)
    i = Axi4sInterface(8)
    o = Axi4sInterface(8)
    size = Signal(intbv(SIZE)[32:])
    sck, cs_n, mosi, miso = Signal(False), Signal(True), Signal(False), Signal(False)
    mem, problems, transactions, replies = {}, [], [], []
    dut = function_spi_flash(reset, clk, i, o, size, sck, cs_n, mosi, miso)
    flash = spi_flash_model(clk, sck, cs_n, mosi, miso, mem, SIZE, problems, transactions)

    @always(delay(10))
    def clkgen():
        clk.next = not clk

    @instance
    def monitor():
        for n in range(60000):
            yield clk.posedge
        print("Simulation did not end successfully")
        quit(-1)

    @instance
    def gen_reset():
        reset.next = 1
        for n in range(3):
            yield clk.posedge
        reset.next = 0

    def check(cond, msg):
        if not cond:
            print(msg)
            quit(-1)

    def ask(readCount, data):
        f = request(readCount, data) if data is not None else [0xFF]
        n = len(replies)
        yield tbTransmitSequence(clk, i, f, [int(k == len(f) - 1) for k in range(len(f))], [0] * len(f))
        while len(replies) == n:
            yield clk.posedge

    @instance
    def control():
        yield reset.negedge
        yield ask(0, None)
        while len(replies) < 2:
            yield clk.posedge
        check(replies[0] == [7], "broadcast answered with %s, expected [7]" % replies[0])
        check(replies[1] == list(struct.pack("<II", 7, SIZE)), "then %s, expected id and size" % replies[1])
        yield ask(3, [0x9F])
        check(replies[-1] == [0] + ID, "read ID gave %s" % replies[-1])
        yield ask(0, [0x06])
        check(replies[-1] == [0], "write enable gave %s" % replies[-1])
        yield ask(0, [0x02, 0x01, 0x23, 0xFE, 1, 2, 3, 4, 5])
        check(replies[-1] == [0], "page program gave %s" % replies[-1])
        busy = 0
        while True:
            yield ask(1, [0x05])
            if not replies[-1][1] & 1:
                break
            busy += 1
        check(busy > 0, "the flash was never busy after page program")
        yield ask(6, [0x03, 0x01, 0x23, 0xFE])
        check(replies[-1] == [0, 1, 2, 0xFF, 0xFF, 0xFF, 0xFF], "read gave %s, expected the page to wrap" % replies[-1])
        yield ask(3, [0x03, 0x01, 0x23, 0x00])
        check(replies[-1] == [0, 3, 4, 5], "read at the page start gave %s" % replies[-1])
        yield ask(0, [0x06])
        yield ask(0, [0xD8, 0x01, 0x00, 0x00])
        while True:
            yield ask(1, [0x05])
            if not replies[-1][1] & 1:
                break
        yield ask(3, [0x03, 0x01, 0x23, 0x00])
        check(replies[-1] == [0, 0xFF, 0xFF, 0xFF], "after erase: %s" % replies[-1])
        check(not problems, "flash model: %s" % problems[:3])
        raise StopSimulation("Simulation ended successfully")

    @instance
    def read():
        cur, n = [], 0
        while True:
            n += 1
            o.ready.next = n % 7 != 0
            yield clk.posedge
            if o.valid and o.ready:
                cur.append(int(o.data))
                if o.last:
                    replies.append(cur)
                    cur = []

    return clkgen, gen_reset, monitor, dut, flash, control, read

tb = test_function_spi_flash()
tb.config_sim(trace=True)
tb.run_sim()
