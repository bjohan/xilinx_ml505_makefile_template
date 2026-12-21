import random
import xtb
from component_axi4s_skidbuf import axi4s_skidbuf_no_last

# The skid buffer without last passes words through unchanged, one per cycle at full speed.
def run(seed, pattern, trace):
    rnd = random.Random(seed)
    width = rnd.choice([8, 8, 16, 32])
    frames = xtb.random_frames(rnd, 30, width=width)
    xtb.run_stream("axi4s_skidbuf_no_last", axi4s_skidbuf_no_last, lambda reset, clk, i, o: (reset, clk, i, o),
                   frames, frames, pattern, seed, width=width, no_last=True, trace=trace, info="width=%d" % width)

xtb.main("axi4s_skidbuf_no_last", run)
