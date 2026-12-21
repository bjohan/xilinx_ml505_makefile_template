import random
import xtb
from myhdl import block, always, instance, delay, Signal, intbv, ResetSignal, StopSimulation
from component_dpbram_fifo import dpbram_fifo

# Random writes and reads against a queue model, checked every cycle. The fifo holds
# depth-1 words. A write is taken when we and ready_o, a read when re and valid_o.
# dout is the BRAM read port, one cycle behind: in the cycle after edge e it shows the
# head the queue had after edge e-1, so a word read at edge e is on dout right after it.
# newData marks the cycle in which dout first shows a new head (after a write into an
# empty fifo, or a read that leaves a word).
CYCLES = 600

def run(seed, pattern, trace):
    rnd = random.Random(seed)
    width = rnd.choice([1, 8, 16])
    depth = rnd.choice([2, 3, 4, 5, 16, 33])
    p_we = 1.0 - pattern.gap_p
    p_re = pattern.ready_p
    errors = []

    @block
    def tb():
        reset = ResetSignal(1, active=1, isasync=False)
        clk = Signal(False)
        din, dout = Signal(intbv(0)[width:]), Signal(intbv(0)[width:])
        we, re = Signal(False), Signal(False)
        ready_o, valid_o, empty_o, newData = Signal(False), Signal(False), Signal(False), Signal(False)
        dut = dpbram_fifo(reset, clk, din, we, ready_o, dout, re, valid_o, empty_o, newData, depth)

        @always(delay(10))
        def clkgen():
            clk.next = not clk

        @instance
        def stim():
            for _ in range(3):
                yield clk.posedge
            reset.next = 0
            yield clk.posedge
            yield delay(1)
            q = []
            qs = [[], [], []]           # queue after the last three edges, newest last
            pops = [False, False, False]
            log = []                    # recent operations, for error messages
            we_run = re_run = 0
            cur_we = cur_re = False
            for cyc in range(CYCLES):
                # Check outputs against the model state after the edge just passed
                def check(what, got, want):
                    if got != want and not errors:
                        errors.append("cycle %d: %s is %s, expected %s (queue %s; last ops: %s)" % (
                            cyc, what, got, want, q[:6], "; ".join(log[-6:])))
                check("ready_o", bool(ready_o), len(q) < depth - 1)
                check("valid_o", bool(valid_o), len(q) > 0)
                check("empty_o", bool(empty_o), len(q) == 0)
                if qs[-2]:
                    check("dout", int(dout), qs[-2][0])
                check("newData", bool(newData), bool(qs[-2]) and (pops[-2] or not qs[-3]))
                if errors:
                    raise StopSimulation()
                # New inputs, held for random runs as in the stream patterns
                if we_run == 0:
                    cur_we = rnd.random() < p_we
                    we_run = rnd.randint(1, pattern.gap_max)
                if re_run == 0:
                    cur_re = rnd.random() < p_re and cyc >= pattern.initial_stall
                    re_run = rnd.randint(1, pattern.ready_run)
                we_run -= 1
                re_run -= 1
                value = rnd.randint(0, (1 << width) - 1)
                we.next, re.next, din.next = cur_we, cur_re, value
                yield clk.posedge
                wrote = cur_we and len(q) < depth - 1
                read = cur_re and len(q) > 0
                popped = q.pop(0) if read else None
                if wrote:
                    q.append(value)
                log.append("%s%s" % ("w%X " % value if wrote else "", "r%X" % popped if read else ""))
                qs = qs[1:] + [list(q)]
                pops = pops[1:] + [read]
                yield delay(1)
            raise StopSimulation()

        return dut, clkgen, stim

    t = tb()
    if trace:
        t.config_sim(trace=True)
    t.run_sim(quiet=1)
    t.quit_sim()
    where = "dpbram_fifo %s seed=%d width=%d depth=%d" % (pattern, seed, width, depth)
    if errors:
        xtb.fail("%s: %s\n  rerun: python xtest_dpbram_fifo.py --pattern %s --seed %d --trace" % (
            where, errors[0], pattern.name, seed))
    print("ok   %s" % where)

if __name__ == "__main__":
    xtb.main("dpbram_fifo", run)
