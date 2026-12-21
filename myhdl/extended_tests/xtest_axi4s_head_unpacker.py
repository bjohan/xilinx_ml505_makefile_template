import random
import xtb
from myhdl import block, always_comb, Signal, intbv, concat
from component_axi4s_head_unpacker import axi4s_head_unpacker

# The head unpacker stores the first num words of a frame in out_regs, first word
# lowest, and sends the rest of the frame on tail_out. Output 0 is a register adapter
# (out_regs, words), output 1 is the tail.
WBITS = 16

@block
def bench(reset, clk, i, o, tail, num):
    out_regs = Signal(intbv(0)[len(i.data) * num:])
    out_valid, readyIn = Signal(False), Signal(False)
    words = Signal(intbv(0)[WBITS:])
    dut = axi4s_head_unpacker(reset, clk, i, tail, out_regs, out_valid, readyIn, words)

    @always_comb
    def adapter():
        o.data.next = concat(words, out_regs)
        o.valid.next = out_valid
        o.last.next = 1
        readyIn.next = o.ready
    return dut, adapter

def run(seed, pattern, trace):
    rnd = random.Random(seed)
    ww = rnd.choice([8, 8, 16])
    num = rnd.choice([1, 2, 3, 4, 8])
    frames = xtb.random_frames(rnd, 30, width=ww, max_len=2 * num + 6)
    heads = [[sum(w << (ww * k) for k, w in enumerate(f[:num])) | (len(f[:num]) << (ww * num))] for f in frames]
    tails = [f[num:] for f in frames if len(f) > num]
    xtb.run_ports("axi4s_head_unpacker", bench,
                  lambda reset, clk, ins, outs: (reset, clk, ins[0], outs[0], outs[1], num),
                  [frames], [heads, tails], pattern, seed, ww, [ww * num + WBITS, ww],
                  measure=("in", 0), bubbles_per_frame=PER_FRAME + num, trace=trace,
                  info="width=%d num=%d" % (ww, num))

PER_FRAME = 2           # idle input cycles allowed per frame at full speed, plus num
xtb.main("axi4s_head_unpacker", run)
