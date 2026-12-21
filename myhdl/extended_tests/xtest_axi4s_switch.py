import random
import xtb
from myhdl import Signal
from component_axi4s_switch import axi4s_switch

# Each frame goes to oa, ob or both, chosen by toA/toB when the frame starts.
def run(seed, pattern, trace):
    rnd = random.Random(seed)
    width = rnd.choice([8, 8, 16])
    frames = xtb.random_frames(rnd, 30, width=width)
    route = [rnd.choice("AAABBBX") for _ in frames]     # A, B or X: both
    toA, toB = Signal(False), Signal(False)

    def on_word(port, frame, word, last):
        if frame is not None and word == 0:
            toA.next = route[frame] in "AX"
            toB.next = route[frame] in "BX"

    xtb.run_ports("axi4s_switch", axi4s_switch,
                  lambda reset, clk, ins, outs: (reset, clk, ins[0], outs[0], outs[1], toA, toB),
                  [frames], [[f for f, r in zip(frames, route) if r in "AX"], [f for f, r in zip(frames, route) if r in "BX"]],
                  pattern, seed, width, width, measure=("in", 0), bubbles_per_frame=0,
                  on_word=on_word, trace=trace, info="width=%d" % width)

xtb.main("axi4s_switch", run)
