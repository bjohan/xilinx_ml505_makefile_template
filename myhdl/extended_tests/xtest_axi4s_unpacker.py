import random
import xtb
from myhdl import block, always_comb, Signal, intbv, concat
from component_axi4s_unpacker import axi4s_unpacker

# The unpacker stores the first num words of a frame in out_regs, first word lowest,
# sets words to their count and tooLong if the frame had more. A register adapter
# turns out_regs, words, tooLong and out_valid into a one-word output stream.
WBITS = 16

@block
def bench(reset, clk, i, o, num):
    out_regs = Signal(intbv(0)[len(i.data) * num:])
    out_valid, readyIn, tooLong = Signal(False), Signal(False), Signal(False)
    words = Signal(intbv(0)[WBITS:])
    dut = axi4s_unpacker(reset, clk, i, out_regs, out_valid, readyIn, words, tooLong)

    @always_comb
    def adapter():
        o.data.next = concat(tooLong, words, out_regs)
        o.valid.next = out_valid
        o.last.next = 1
        readyIn.next = o.ready
    return dut, adapter

def expect(f, ww, num):
    head = f[:num]
    regs = sum(w << (ww * k) for k, w in enumerate(head))
    return [regs | (len(head) << (ww * num)) | ((len(f) > num) << (ww * num + WBITS))]

def run(seed, pattern, trace):
    rnd = random.Random(seed)
    ww = rnd.choice([8, 8, 16])
    num = rnd.choice([1, 2, 3, 4, 8])
    frames = xtb.random_frames(rnd, 30, width=ww, max_len=2 * num + 2)
    xtb.run_ports("axi4s_unpacker", bench, lambda reset, clk, ins, outs: (reset, clk, ins[0], outs[0], num),
                  [frames], [[expect(f, ww, num) for f in frames]], pattern, seed, ww, ww * num + WBITS + 1,
                  measure=("in", 0), bubbles_per_frame=PER_FRAME + num, trace=trace,
                  info="width=%d num=%d" % (ww, num))

PER_FRAME = 2           # idle input cycles allowed per frame at full speed, plus num
xtb.main("axi4s_unpacker", run)
