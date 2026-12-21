import random
import xtb
from component_axi4s_skidbuf import axi4s_skidbuf

# The skid buffer passes frames through unchanged, one word per cycle at full speed.
def run(seed, pattern, trace):
    rnd = random.Random(seed)
    width = rnd.choice([8, 8, 16, 32])
    frames = xtb.random_frames(rnd, 30, width=width)
    xtb.run_stream("axi4s_skidbuf", axi4s_skidbuf,
                   lambda reset, clk, i, o: (reset, clk, i, o),
                   frames, frames, pattern, seed, width=width,
                   bubbles_per_frame=0, trace=trace, info="width=%d" % width)

xtb.main("axi4s_skidbuf", run)
