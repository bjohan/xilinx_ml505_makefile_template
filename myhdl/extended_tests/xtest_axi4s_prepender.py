import random
import xtb
from myhdl import Signal, intbv
from component_axi4s_prepender import axi4s_prepender

# The prepender puts prep in front of every frame, lowest word first.
def run(seed, pattern, trace):
    rnd = random.Random(seed)
    width = rnd.choice([8, 8, 16])
    nprep = rnd.choice([1, 1, 2, 3, 4])
    prep_words = [rnd.randint(0, (1 << width) - 1) for _ in range(nprep)]
    prep_value = sum(w << (width * n) for n, w in enumerate(prep_words))
    frames = xtb.random_frames(rnd, 30, width=width)
    expected = [prep_words + f for f in frames]
    xtb.run_stream("axi4s_prepender", axi4s_prepender,
                   lambda reset, clk, i, o: (reset, clk, i, o, Signal(intbv(prep_value)[width * nprep:])),
                   frames, expected, pattern, seed, width=width,
                   bubbles_per_frame=1, trace=trace, info="width=%d prep=%d words" % (width, nprep))

xtb.main("axi4s_prepender", run)
