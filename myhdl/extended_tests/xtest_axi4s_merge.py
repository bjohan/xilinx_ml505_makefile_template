import random
import xtb
from component_axi4s_merge import axi4s_merge

# Whole frames from ia and ib are merged onto o; each input keeps its order.
# When both inputs always have frames, they are served in turn.
def run(seed, pattern, trace):
    rnd = random.Random(seed)
    width = rnd.choice([8, 8, 16])
    fa = xtb.random_frames(rnd, rnd.randint(1, 30), width=width)
    fb = xtb.random_frames(rnd, rnd.randint(1, 30), width=width)
    # The order check tells the inputs apart by content, so no frame may be on both
    while any(f in fa for f in fb):
        fb = [f if f not in fa else f + [rnd.randint(0, (1 << width) - 1)] for f in fb]
    res = xtb.run_ports("axi4s_merge", axi4s_merge,
                        lambda reset, clk, ins, outs: (reset, clk, ins[0], ins[1], outs[0]),
                        [fa, fb], [fa + fb], pattern, seed, width, width, interleave={0: [fa, fb]},
                        bubbles_per_frame=1, trace=trace, info="width=%d frames %d+%d" % (width, len(fa), len(fb)))
    if pattern.full_speed():
        both = 2 * min(len(fa), len(fb)) - 1         # frames served while both inputs still had frames
        order = res['order'][:both]
        if any(a == b for a, b in zip(order, order[1:])):
            xtb.fail("axi4s_merge %s seed=%d: inputs not served in turn while both had frames: %s" % (
                pattern, seed, ''.join("ab"[k] for k in res['order'])))

xtb.main("axi4s_merge", run)
