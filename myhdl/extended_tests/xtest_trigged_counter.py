import random
import xtb
from myhdl import block, always, instance, delay, Signal, modbv, ResetSignal, StopSimulation
from component_trigged_counter import trigged_counter

# Random count pulses, more than 256 so the 8-bit counter wraps. One clock after a
# pulse is counted, output shows the number of pulses so far, modulo 256.
def run(seed, pattern, trace):
    rnd = random.Random(seed)
    p = rnd.choice([0.1, 0.5, 1.0])
    errors = []

    @block
    def tb():
        reset = ResetSignal(1, active=1, isasync=False)
        clk, count = Signal(False), Signal(False)
        output = Signal(modbv(0)[8:])
        dut = trigged_counter(reset, clk, count, output)

        @always(delay(10))
        def clkgen():
            clk.next = not clk

        @instance
        def stim():
            for _ in range(3):
                yield clk.posedge
            reset.next = 0
            for cyc in range(1500):
                count.next = rnd.random() < p
                yield clk.posedge
            raise StopSimulation()

        @instance
        def check():
            yield reset.negedge
            counted, expected = 0, 0   # pulses counted so far; output expected after the next edge
            while True:
                c = bool(count)
                yield clk.posedge
                yield delay(1)
                if int(output) != expected % 256:
                    errors.append("output %d, expected %d" % (int(output), expected % 256))
                    raise StopSimulation()
                counted += c
                expected = counted

        return dut, clkgen, stim, check

    t = tb()
    t.run_sim(quiet=1)
    t.quit_sim()
    where = "trigged_counter seed=%d p=%.1f" % (seed, p)
    if errors:
        xtb.fail("%s: %s" % (where, errors[0]))
    print("ok   %s" % where)

if __name__ == "__main__":
    xtb.main("trigged_counter", run)
