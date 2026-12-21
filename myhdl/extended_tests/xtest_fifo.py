import random
import xtb
from myhdl import block, always_comb
from component_fifo import fifo

# fifo shows its oldest word on dout while valid_o is high; re takes it. A thin
# adapter makes it a stream: we = i.valid, i.ready = ready_o, o.valid = valid_o, re = o.ready.
# last is not stored, so the words are compared as one list. It holds depth-1 words,
# so depth 2 runs at half speed; full speed is only checked for depth 4 and up.
@block
def bench(reset, clk, i, o, depth):
    dut = fifo(reset, clk, i.data, i.valid, i.ready, o.data, o.ready, o.valid, depth)
    return dut

def run(seed, pattern, trace):
    rnd = random.Random(seed)
    width = rnd.choice([1, 8, 16, 32])
    depth = rnd.choice([2, 4, 16, 64])
    frames = xtb.random_frames(rnd, 30, width=width)
    xtb.run_stream("fifo", bench, lambda reset, clk, i, o: (reset, clk, i, o, depth),
                   frames, frames, pattern, seed, width=width, no_last=True, trace=trace,
                   bubbles_fixed=10**6 if depth == 2 else 0,
                   info="width=%d depth=%d" % (width, depth))

if __name__ == "__main__":
    xtb.main("fifo", run)
