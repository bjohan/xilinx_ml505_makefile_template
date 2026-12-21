import random
import xtb
from myhdl import Signal, intbv
from component_axi4s_truncate_to_length import axi4s_truncate_to_length

# Frames longer than maximum_length are cut to maximum_length; the rest is dropped.
def run(seed, pattern, trace):
    rnd = random.Random(seed)
    width = rnd.choice([8, 8, 16])
    maximum = rnd.choice([1, 2, 5, 10, 20, 25])
    frames = xtb.random_frames(rnd, 30, width=width)
    expected = [f[:maximum] for f in frames]
    dropped = sum(len(f) - len(e) for f, e in zip(frames, expected))
    xtb.run_stream("axi4s_truncate_to_length", axi4s_truncate_to_length,
                   lambda reset, clk, i, o: (reset, clk, i, o, Signal(intbv(maximum)[32:])),
                   frames, expected, pattern, seed, width=width, trace=trace,
                   bubbles_fixed=dropped,      # the output is idle while dropped words are read
                   info="width=%d maximum=%d" % (width, maximum))

xtb.main("axi4s_truncate_to_length", run)
