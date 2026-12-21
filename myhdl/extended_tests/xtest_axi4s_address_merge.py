import random
import xtb
from component_axi4s_address_merge import axi4s_address_merge

# Frames from through pass unchanged; frames from merge get address prepended.
# Whole frames are interleaved; each input keeps its order.
def run(seed, pattern, trace):
    rnd = random.Random(seed)
    width = rnd.choice([8, 8, 16])
    address = rnd.randint(0, (1 << width) - 2)
    ft = xtb.random_frames(rnd, rnd.randint(1, 30), width=width)
    fm = xtb.random_frames(rnd, rnd.randint(1, 30), width=width)
    fm_out = [[address] + f for f in fm]
    while any(f in fm_out for f in ft):        # the order check tells inputs apart by content
        ft = [f + [rnd.randint(0, (1 << width) - 1)] if f in fm_out else f for f in ft]
    xtb.run_ports("axi4s_address_merge", axi4s_address_merge,
                  lambda reset, clk, ins, outs: (reset, clk, ins[0], ins[1], address, outs[0]),
                  [ft, fm], [ft + fm_out], pattern, seed, width, width, interleave={0: [ft, fm_out]},
                  bubbles_per_frame=PER_FRAME, trace=trace,
                  info="width=%d frames %d+%d" % (width, len(ft), len(fm)))

PER_FRAME = 2           # idle output cycles allowed per frame at full speed
if __name__ == "__main__":
    xtb.main("axi4s_address_merge", run)
