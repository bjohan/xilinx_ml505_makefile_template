import random
import xtb
from component_axi4s_fifo import axi4s_fifo

# The FIFO passes frames through unchanged. Small depths make it run full.
def run(seed, pattern, trace):
    rnd = random.Random(seed)
    width = rnd.choice([8, 8, 16])
    depth = rnd.choice([4, 8, 16, 64, 1024])
    frames = xtb.random_frames(rnd, 30, width=width)
    xtb.run_stream("axi4s_fifo", axi4s_fifo,
                   lambda reset, clk, i, o: (reset, clk, i, o, depth),
                   frames, frames, pattern, seed, width=width,
                   bubbles_per_frame=0, bubbles_fixed=2, trace=trace,
                   info="width=%d depth=%d" % (width, depth))

xtb.main("axi4s_fifo", run)
