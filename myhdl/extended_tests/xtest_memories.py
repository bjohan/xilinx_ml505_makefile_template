import random, sys
import xtb
from myhdl import block, always, instance, delay, Signal, intbv, StopSimulation
from component_dpbram import dpbram
from component_dpram import dpram
from component_ram import ram

# Random reads and writes compared with a Python model.
#   dpbram: clocked read/write port a and read-only port b; both douts show the word
#           before a write to the same address.
#   dpram : clocked write, dout = mem[raddr] at once.
#   ram   : clocked write, dout = mem[addr] at once.
def run_one(kind, seed, ncycles=600):
    rnd = random.Random(seed)
    width = rnd.choice([1, 8, 9, 32])
    depth = rnd.choice([2, 16, 128])
    model = [0] * depth
    errors = []

    @block
    def tb():
        clk = Signal(False)
        reset = Signal(False)
        din_a = Signal(intbv(0)[width:])
        dout_a, dout_b = Signal(intbv(0)[width:]), Signal(intbv(0)[width:])
        addr_a = Signal(intbv(0, min=0, max=depth))
        addr_b = Signal(intbv(0, min=0, max=depth))
        wr_a = Signal(False)
        if kind == "dpbram":
            dut = dpbram(clk, wr_a, addr_a, din_a, dout_a, clk, addr_b, dout_b, depth)
        elif kind == "dpram":
            dut = dpram(reset, clk, din_a, addr_a, dout_a, addr_b, wr_a, depth)
        else:
            dut = ram(reset, clk, din_a, dout_a, addr_a, wr_a, depth)

        @always(delay(10))
        def clkgen():
            clk.next = not clk

        @instance
        def stim():
            want = None
            for c in range(ncycles):
                a, b = rnd.randrange(depth), rnd.randrange(depth)
                wa = rnd.random() < 0.4
                da = rnd.randrange(1 << width)
                addr_a.next, addr_b.next, wr_a.next, din_a.next = a, b, wa, da
                yield delay(1)
                if kind == "dpram" and int(dout_a) != model[b]:
                    errors.append("cycle %d: dout = %X, expected mem[%d] = %X" % (c, int(dout_a), b, model[b]))
                if kind == "ram" and int(dout_a) != model[a]:
                    errors.append("cycle %d: dout = %X, expected mem[%d] = %X" % (c, int(dout_a), a, model[a]))
                old_a, old_b = model[a], model[b]
                yield clk.posedge
                yield delay(1)
                if kind == "dpbram":
                    if int(dout_a) != old_a:
                        errors.append("cycle %d: dout_a = %X, expected mem[%d] = %X" % (c, int(dout_a), a, old_a))
                    if int(dout_b) != old_b:
                        errors.append("cycle %d: dout_b = %X, expected mem[%d] = %X" % (c, int(dout_b), b, old_b))
                if wa:
                    model[a] = da
                if errors:
                    break
            raise StopSimulation()
        return dut, clkgen, stim

    t = tb()
    t.run_sim(quiet=1)
    t.quit_sim()
    where = "%s seed=%d width=%d depth=%d" % (kind, seed, width, depth)
    if errors:
        xtb.fail("%s\n  %s" % (where, errors[0]))
    print("ok   %s" % where)

def run(seed, pattern, trace):
    for kind in ("dpbram", "dpram", "ram"):
        run_one(kind, seed)

if __name__ == "__main__":
    xtb.main("memories", run)
