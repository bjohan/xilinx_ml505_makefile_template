import random
import xtb
from myhdl import Signal, intbv
from component_axi4s_pad_to_length import axi4s_pad_to_length

# Frames shorter than minimum_length are padded with pad up to minimum_length.
def run(seed, pattern, trace):
    rnd = random.Random(seed)
    width = rnd.choice([8, 8, 16])
    minimum = rnd.choice([1, 2, 5, 10, 20, 25])
    pad_value = rnd.randint(0, (1 << width) - 1)
    pad = Signal(intbv(pad_value)[width:])
    frames = xtb.random_frames(rnd, 30, width=width)
    expected = [f + [pad_value] * max(0, minimum - len(f)) for f in frames]
    xtb.run_stream("axi4s_pad_to_length", axi4s_pad_to_length,
                   lambda reset, clk, i, o: (reset, clk, i, o, minimum, pad),
                   frames, expected, pattern, seed, width=width, trace=trace,
                   info="width=%d minimum=%d" % (width, minimum))

xtb.main("axi4s_pad_to_length", run)
