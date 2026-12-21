import random, struct
import xtb
from myhdl import block, instance, Signal, intbv
from component_function_xadc import function_xadc

# End to end, as the PC uses it (functions/xadc.py): a broadcast, then register reads
# and writes [data 31:16, write 7, address 6:0] answered with the data read or written.
# A model of the DRP answers after 1 to 8 clocks, except at addresses 70-7F, which
# never answer and must give bit 8 set. Frames of the wrong length are dropped.
DEAD = range(0x70, 0x80)

def word(reg, data, write=0, noReady=0):
    return list(struct.pack("<I", reg | write << 7 | noReady << 8 | data << 16))

@block
def drp_model(clk, drp_addr, drp_di, drp_do, drp_en, drp_we, drp_rdy, regs, seed, problems):
    rnd = random.Random(seed)

    @instance
    def drp():
        while True:
            yield clk.posedge
            if drp_en:
                addr, we, di = int(drp_addr), bool(drp_we), int(drp_di)
                if addr in DEAD:
                    continue
                for _ in range(rnd.randint(0, 7)):
                    yield clk.posedge
                    if drp_en:
                        problems.append("DEN again before DRDY")
                if we:
                    regs[addr] = di
                drp_do.next = regs.get(addr, 0)
                drp_rdy.next = 1
                yield clk.posedge
                if drp_en:
                    problems.append("DEN again before DRDY")
                drp_rdy.next = 0
                drp_do.next = 0
    return drp

@block
def bench(reset, clk, i, o, regs, seed, problems):
    drp_addr, drp_di, drp_do = Signal(intbv(0)[7:]), Signal(intbv(0)[16:]), Signal(intbv(0)[16:])
    drp_en, drp_we, drp_rdy = Signal(False), Signal(False), Signal(False)
    return (function_xadc(reset, clk, i, o, drp_addr, drp_di, drp_do, drp_en, drp_we, drp_rdy),
            drp_model(clk, drp_addr, drp_di, drp_do, drp_en, drp_we, drp_rdy, regs, seed, problems))

def run(seed, pattern, trace):
    rnd = random.Random(seed)
    regs = {a: rnd.getrandbits(16) for a in range(0x70)}
    model = dict(regs)
    inputs, expected = [[0xFF]], [[5]]
    for _ in range(10):
        r = rnd.random()
        if r < 0.1:
            inputs.append([rnd.randrange(256) for _ in range(rnd.choice([1, 2, 3, 5, 8]))])
            if inputs[-1] == [0xFF]:
                expected.append([5])
            continue
        reg = rnd.choice(list(DEAD)) if r < 0.2 else rnd.randrange(0x70)
        write, value = rnd.random() < 0.4, rnd.getrandbits(16)
        inputs.append(word(reg, value, write))
        if reg in DEAD:
            expected.append(word(reg, value if write else 0, write, 1))
        elif write:
            model[reg] = value
            expected.append(word(reg, value, 1))
        else:
            expected.append(word(reg, model[reg]))
    problems = []
    xtb.run_stream("function_xadc", bench, lambda reset, clk, i, o: (reset, clk, i, o, regs, seed, problems),
                   inputs, expected, pattern, seed, bubbles_fixed=10**6, word_cycles=100, trace=trace)
    if problems:
        xtb.fail("function_xadc seed=%d: DRP: %s" % (seed, problems[0]))
    if regs != model:
        bad = sorted(a for a in model if regs.get(a) != model[a])
        xtb.fail("function_xadc seed=%d: registers %s differ from the model" % (seed, ' '.join("%X" % a for a in bad[:8])))

if __name__ == "__main__":
    xtb.main("function_xadc", run)
