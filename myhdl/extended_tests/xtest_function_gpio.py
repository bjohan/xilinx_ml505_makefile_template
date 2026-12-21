import random, struct
import xtb
from myhdl import block, Signal, intbv
from component_function_gpio import function_gpio

# End to end, as the PC uses it (functions/gpio.py): a broadcast, then requests
# [mask, value] answered with [outputs, inputs], compared with a model.
# Frames of the wrong length are dropped without reply.
@block
def bench(reset, clk, i, o, nOut, nIn, gpiValue):
    gpo = Signal(intbv(0)[nOut:])
    gpi = Signal(intbv(gpiValue)[nIn:])
    return function_gpio(reset, clk, i, o, gpo, gpi)

def run(seed, pattern, trace):
    rnd = random.Random(seed)
    nOut, nIn = rnd.choice([1, 8, 13, 32]), rnd.choice([1, 4, 32])
    gpiValue = rnd.randrange(1 << nIn)
    inputs = [[0xFF]]
    expected = [[3], list(struct.pack("<II", 3, (nIn << 16) | nOut))]
    out = 0
    for _ in range(8):
        if rnd.random() < 0.2:
            inputs.append([rnd.randrange(255) for _ in range(rnd.choice([2, 7, 9, 12]))])
            continue
        mask = rnd.choice([0, (1 << nOut) - 1, rnd.randrange(1 << 32)])
        value = rnd.randrange(1 << 32)
        inputs.append(list(struct.pack("<II", mask, value)))
        m = mask & ((1 << nOut) - 1)
        out = (out & ~m) | (value & m)
        expected.append(list(struct.pack("<II", out, gpiValue)))
    xtb.run_stream("function_gpio", bench, lambda reset, clk, i, o: (reset, clk, i, o, nOut, nIn, gpiValue),
                   inputs, expected, pattern, seed, bubbles_fixed=10**6, word_cycles=200, trace=trace,
                   info="gpo %d bits, gpi %d bits" % (nOut, nIn))

if __name__ == "__main__":
    xtb.main("function_gpio", run)
