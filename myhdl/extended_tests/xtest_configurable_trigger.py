import random
import xtb
from myhdl import block, always, instance, delay, Signal, modbv, ResetSignal, StopSimulation
from component_configurable_trigger import configurable_trigger

# trigged is combinational: high when every bit set in care has dataIn equal to compare
# (care 0 triggers always). Each cycle gets random compare and care, and a dataIn that
# equals compare except for random flipped bits, inside or outside care, so both
# outcomes are common. trigged is checked in the same cycle.
CYCLES = 400

def run(seed, pattern, trace):
    rnd = random.Random(seed)
    width = rnd.choice([1, 4, 16, 73])
    full = (1 << width) - 1
    errors = []

    @block
    def tb():
        reset = ResetSignal(1, active=1, isasync=False)
        clk = Signal(False)
        dataIn, compare, care = Signal(modbv(0)[width:]), Signal(modbv(0)[width:]), Signal(modbv(0)[width:])
        trigged = Signal(False)
        dut = configurable_trigger(reset, clk, dataIn, compare, care, trigged)

        @always(delay(10))
        def clkgen():
            clk.next = not clk

        @instance
        def stim():
            for _ in range(3):
                yield clk.posedge
            reset.next = 0
            for cyc in range(CYCLES):
                c = rnd.randint(0, full)
                m = rnd.choice([0, full, rnd.randint(0, full)])
                flips = 0
                for _ in range(rnd.choice([0, 0, 1, 2])):
                    flips |= 1 << rnd.randrange(width)
                d = c ^ flips
                compare.next, care.next, dataIn.next = c, m, d
                yield clk.posedge
                yield delay(1)
                want = ((d ^ c) & m) == 0
                if bool(trigged) != want:
                    errors.append("cycle %d: trigged is %s, expected %s (dataIn %X, compare %X, care %X)" % (
                        cyc, bool(trigged), want, d, c, m))
                    raise StopSimulation()
            raise StopSimulation()

        return dut, clkgen, stim

    t = tb()
    if trace:
        t.config_sim(trace=True)
    t.run_sim(quiet=1)
    t.quit_sim()
    where = "configurable_trigger seed=%d width=%d" % (seed, width)
    if errors:
        xtb.fail("%s: %s" % (where, errors[0]))
    print("ok   %s" % where)

if __name__ == "__main__":
    xtb.main("configurable_trigger", run)
