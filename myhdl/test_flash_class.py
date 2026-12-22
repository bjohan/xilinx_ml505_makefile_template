import queue
import threading
from myhdl import *
from interface_axi4s import Axi4sInterface
from component_function_flash import function_flash
from simutil_spi_flash import spi_flash_model, ID
from functions.flash import Flash

# The PC's Flash class (functions/flash.py) against function_flash and a 32 MB flash
# model, simulated in a thread: setup from the broadcast; the ID; 3000 bytes written
# across a sector and 16 MB, read back and in the model; one sector erased, its
# neighbour kept; a lost read reply is sent again (one retry); a range outside the flash
# is refused. The flash model sees no protocol error.
SIZE = 1 << 25

class Writer:
    def __init__(self):
        self.q = queue.Queue()
    def writeFrame(self, frame):
        self.q.put(list(frame[1:]))            # without the address

writer = Writer()
flash = Flash(b'\x0f', writer)
flash.timeout = 20                              # the simulation is slow
mem, problems, transactions = {}, [], []
state = dict(stop=False, lose=None, got=0)

@block
def test_flash_class():
    clk = Signal(False)
    reset = ResetSignal(1, active=1, isasync=False)
    i, o = Axi4sInterface(8), Axi4sInterface(8)
    size = Signal(intbv(SIZE)[32:])
    sck, cs_n, mosi, miso = Signal(False), Signal(True), Signal(False), Signal(False)
    dut = function_flash(reset, clk, i, o, size, sck, cs_n, mosi, miso)
    model = spi_flash_model(clk, sck, cs_n, mosi, miso, mem, SIZE, problems, transactions)

    @always(delay(5))
    def clkgen():
        clk.next = not clk

    @instance
    def send():
        for _ in range(3):
            yield clk.posedge
        reset.next = 0
        while not state['stop']:
            try:
                f = writer.q.get_nowait()
            except queue.Empty:
                yield clk.posedge
                continue
            for k, w in enumerate(f):
                i.data.next, i.last.next, i.valid.next = w, k == len(f) - 1, 1
                yield clk.posedge
                while not i.ready:
                    yield clk.posedge
                i.valid.next = 0
        raise StopSimulation()

    @instance
    def receive():
        cur = []
        o.ready.next = 1
        while True:
            yield clk.posedge
            if o.valid and o.ready:
                cur.append(int(o.data))
                if o.last:
                    state['got'] += 1
                    if state['got'] != state['lose']:
                        flash.put(bytes(cur))
                    cur = []
    return dut, model, clkgen, send, receive

def check(cond, msg):
    if not cond:
        raise AssertionError(msg)

def test():
    writer.writeFrame(b'\x0f\xff')
    flash.q.get(timeout=20)
    flash.setup(flash.q.get(timeout=20))
    check(flash.size == SIZE, "size %d" % flash.size)
    check(list(flash.id()) == ID, "ID %s" % flash.id().hex())
    a = 0xFFF800
    data = bytes((k * 13 + 5) % 256 for k in range(3000))
    flash.write(a, data)
    check(bytes(mem.get(a + k, 0xFF) for k in range(len(data))) == data, "the model differs after the write")
    check(flash.read(a, len(data)) == data, "read back differs")
    flash.erase(0x1000000)
    check(flash.read(0x1000000, 16) == b'\xff' * 16, "not erased")
    check(flash.read(0xFFFFF0, 16) == data[0x7F0:0x800], "the sector before was erased too")
    flash.timeout = 5
    state['lose'] = state['got'] + 2            # the second reply of the next group
    check(flash.read(a, 2048) == data[:2048], "read with a lost reply differs")
    check(flash.retries == 1, "%d retries, expected 1" % flash.retries)
    try:
        flash.read(SIZE - 4, 8)
        check(False, "a read past the end was sent")
    except ValueError:
        pass
    check(not problems, "flash model: %s" % problems[:3])

result = []
def run():
    try:
        test()
        result.append(None)
    except Exception as e:
        result.append(repr(e))
    state['stop'] = True

t = threading.Thread(target=run)
t.start()
tb = test_flash_class()
tb.config_sim(trace=True)
tb.run_sim(quiet=1)
t.join()
if result != [None]:
    print(result[0] if result else "no result")
    quit(-1)
print("Simulation ended successfully")
