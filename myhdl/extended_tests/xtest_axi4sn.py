import random
import xtb
from component_axi4sn import axi4sn

# axi4sn splits each wide word into nWide narrow words, lowest bits first.
# last goes on the last narrow word of the frame.
def run(seed, pattern, trace):
    rnd = random.Random(seed)
    width = rnd.choice([8, 8, 16])
    nwide = 4 if seed < 1000 else rnd.choice([2, 4, 8])
    frames = xtb.random_frames(rnd, 30, width=width * nwide, max_len=8)
    mask = (1 << width) - 1
    expected = [[(w >> (width * k)) & mask for w in f for k in range(nwide)] for f in frames]
    xtb.run_stream("axi4sn", axi4sn, lambda reset, clk, i, o: (reset, clk, i, o, nwide),
                   frames, expected, pattern, seed, width=width * nwide, owidth=width,
                   trace=trace, info="width=%d nWide=%d" % (width, nwide))

xtb.main("axi4sn", run)
