import random
import xtb
from component_axi4sw import axi4sw

# axi4sw packs nWide narrow words into one wide word, first word in the lowest bits.
# Frames are a whole number of wide words; last comes from the last narrow word.
def run(seed, pattern, trace):
    rnd = random.Random(seed)
    width = rnd.choice([8, 8, 16])
    nwide = 4 if seed < 1000 else rnd.choice([2, 4, 8])
    groups = xtb.random_frames(rnd, 30, width=width, max_len=8)
    frames = [[rnd.randint(0, (1 << width) - 1) for _ in range(nwide * len(g))] for g in groups]
    expected = [[sum(w << (width * k) for k, w in enumerate(f[n:n + nwide])) for n in range(0, len(f), nwide)]
                for f in frames]
    xtb.run_stream("axi4sw", axi4sw, lambda reset, clk, i, o: (reset, clk, i, o, nwide),
                   frames, expected, pattern, seed, width=width, owidth=width * nwide,
                   measure=("in", 0), trace=trace, info="width=%d nWide=%d" % (width, nwide))

xtb.main("axi4sw", run)
