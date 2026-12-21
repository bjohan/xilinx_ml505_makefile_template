import random
import xtb
from myhdl import block, always, instance, delay, Signal, intbv, StopSimulation, ResetSignal
from interface_axi4s import Axi4sInterface
from component_rs232tx import rs232tx
from component_rs232rx import rs232rx

# 1. Loopback: bytes into rs232tx come out of rs232rx in order (rx has no last).
#    rx cannot be stalled: a byte that finds the skid buffer full is lost, so the
#    loopback is only checked with output pauses shorter than a byte time.
# 2. rs232rx alone: a Python-made serial line with -3%..+3% baud error and random idle
#    time between bytes must give the same bytes.
@block
def loopback(reset, clk, i, o, baudDiv):
    txd = Signal(True)
    return rs232tx(reset, clk, i, txd, baudDiv), rs232rx(reset, clk, o, txd, baudDiv)

def run_loopback(seed, pattern, trace):
    rnd = random.Random(seed)
    baudDiv = rnd.choice([7, 8, 16, 33])      # 3 and 4 fail: a few cycles of fixed delay matter there
    data = [[rnd.randint(0, 255) for _ in range(rnd.randint(1, 8))] for _ in range(8)]
    xtb.run_stream("rs232 loopback", loopback, lambda reset, clk, i, o: (reset, clk, i, o, baudDiv),
                   data, data, pattern, seed, flat_out=True, bubbles_fixed=10**6, trace=trace,
                   word_cycles=12 * (baudDiv + 1),
                   info="baudDiv=%d" % baudDiv)

def run_rx(seed):
    rnd = random.Random(seed)
    baudDiv = rnd.choice([32, 64, 108])      # the FPGA uses 1085
    err = rnd.uniform(-0.03, 0.03)
    bit = (baudDiv + 1) * (1 + err)              # bit time of the sender, in clock cycles
    data = [rnd.randint(0, 255) for _ in range(40)]
    got = []

    @block
    def tb():
        clk = Signal(False)
        reset = ResetSignal(1, active=1, isasync=False)
        rxd = Signal(True)
        o = Axi4sInterface(8)
        dut = rs232rx(reset, clk, o, rxd, baudDiv)

        @always(delay(10))
        def clkgen():
            clk.next = not clk

        @instance
        def line():                               # times in ns, 20 ns per cycle
            yield delay(100)
            reset.next = 0
            yield delay(rnd.randint(100, 1000))
            for b in data:
                for level in [0] + [(b >> k) & 1 for k in range(8)] + [1]:
                    rxd.next = level
                    yield delay(int(bit * 20))
                yield delay(int(rnd.choice([0, 0, rnd.uniform(0, 3)]) * bit * 20))
            yield delay(int(bit * 20 * 3))
            raise StopSimulation()

        @instance
        def sink():
            o.ready.next = 1
            while True:
                yield clk.posedge
                if o.valid and o.ready:
                    got.append(int(o.data))
        return dut, clkgen, line, sink

    t = tb()
    t.run_sim(quiet=1)
    t.quit_sim()
    where = "rs232rx seed=%d baudDiv=%d baud error %+.1f%%" % (seed, baudDiv, err * 100)
    if got != data:
        k = next((k for k in range(min(len(got), len(data))) if got[k] != data[k]), min(len(got), len(data)))
        xtb.fail("%s: received %d of %d bytes, first difference at byte %d\n   got      : %s\n   expected : %s" % (
            where, len(got), len(data), k, xtb._hex(got[k:k + 8]), xtb._hex(data[k:k + 8])))
    print("ok   %s" % where)

def run(seed, pattern, trace):
    if pattern.ready_run > 3 or pattern.initial_stall:
        print("skip loopback %s: rx cannot be stalled for a byte time" % pattern)
    else:
        run_loopback(seed, pattern, trace)
    run_rx(seed)

if __name__ == "__main__":
    xtb.main("rs232", run)
