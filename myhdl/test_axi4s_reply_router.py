from myhdl import *
from interface_axi4s import Axi4sInterface, tbTransmitSequence
from component_axi4s_reply_router import axi4s_reply_router

# The application here answers each request with its words + 1, three times. a and b take
# turns; then both send at once, and each must get its own replies. Last, a sends a
# request without last, which must not block b.
fromA, fromB = [[1, 2, 3], [4], [5, 6]], [[0x81], [0x82, 0x83], [0x84, 0x85, 0x86, 0x87], [0x88]]
order = [['b'], ['a'], ['b'], ['a'], ['a', 'b'], ['cut off a', 'b']]

def answers(requests):
    return [[w + 1 for w in f] for f in requests for n in range(3)]

@block
def test_axi4s_reply_router():
    clk = Signal(False)
    reset = ResetSignal(1, active=1, isasync=False)
    ia, ib, o = Axi4sInterface(8), Axi4sInterface(8), Axi4sInterface(8)
    r, oa, ob = Axi4sInterface(8), Axi4sInterface(8), Axi4sInterface(8)
    dut = axi4s_reply_router(reset, clk, ia, ib, o, r, oa, ob, 64)
    gotA, gotB = [], []

    @always(delay(10))
    def clkgen():
        clk.next = not clk

    @instance
    def monitor():
        for n in range(3000):
            yield clk.posedge
        print("Simulation did not end successfully: a got %s, b got %s" % (gotA, gotB))
        quit(-1)

    @instance
    def clients():
        a, b = list(fromA), list(fromB)
        for n in range(3):
            yield clk.posedge
        reset.next = 0
        yield clk.posedge
        sent = 0
        for clients in order:
            for who in clients:
                if who == 'cut off a':
                    yield tbTransmitSequence(clk, ia, [9, 9], [0, 0], [0, 0])
                    continue
                bus, f = (ia, a.pop(0)) if who == 'a' else (ib, b.pop(0))
                yield tbTransmitSequence(clk, bus, f, [int(n == len(f) - 1) for n in range(len(f))], [0] * len(f))
                sent += 1
            while len(gotA) + len(gotB) < 3 * sent:
                yield clk.posedge
        if gotA != answers(fromA) or gotB != answers(fromB):
            print("a got %s, expected %s\nb got %s, expected %s" % (gotA, answers(fromA), gotB, answers(fromB)))
            quit(-1)
        raise StopSimulation("Simulation ended successfully")

    @instance
    def application():
        while True:
            f = []
            o.ready.next = 1
            while True:
                yield clk.posedge
                if o.valid and o.ready:
                    f.append(int(o.data) + 1)
                    if o.last:
                        break
            o.ready.next = 0
            yield clk.posedge
            for n in range(3):
                yield tbTransmitSequence(clk, r, f, [int(n == len(f) - 1) for n in range(len(f))], [0] * len(f))

    @instance
    def read():
        curA, curB, cycle = [], [], 0
        while True:
            oa.ready.next = cycle % 3 != 1
            ob.ready.next = cycle % 4 != 1
            cycle += 1
            yield clk.posedge
            for bus, cur, got in ((oa, curA, gotA), (ob, curB, gotB)):
                if bus.valid and bus.ready:
                    cur.append(int(bus.data))
                    if bus.last:
                        got.append(list(cur))
                        cur.clear()

    return dut, clkgen, monitor, clients, application, read

tb = test_axi4s_reply_router()
tb.config_sim(trace=True)
tb.run_sim()
