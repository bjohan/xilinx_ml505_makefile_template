import random
import xtb
from myhdl import block, always_comb, Signal, intbv
from component_axi4s_packer import axi4s_packer

# The packer sends the num words of in_regs as one frame, lowest word first,
# or only the lowest word when txOne is set. A register adapter turns in_regs,
# in_valid and txOne into a one-word input stream: data = txOne, in_regs.
@block
def bench(reset, clk, i, o, num):
    in_regs = Signal(intbv(0)[len(o.data) * num:])
    in_valid, in_ready, txOne = Signal(False), Signal(False), Signal(False)
    dut = axi4s_packer(reset, clk, o, in_regs, in_valid, in_ready, txOne)

    @always_comb
    def adapter():
        in_regs.next = i.data[len(in_regs):]
        txOne.next = i.data[len(in_regs)]
        in_valid.next = i.valid
        i.ready.next = in_ready
    return dut, adapter

def run(seed, pattern, trace):
    rnd = random.Random(seed)
    ww = rnd.choice([8, 8, 16])
    num = rnd.choice([1, 2, 3, 4, 8])
    items, expected = [], []
    for _ in range(30):
        words = [rnd.choice([0, (1 << ww) - 1, rnd.randint(0, (1 << ww) - 1)]) for _ in range(num)]
        one = rnd.random() < 0.2
        items.append([sum(w << (ww * k) for k, w in enumerate(words)) | (one << (ww * num))])
        expected.append(words[:1] if one else words)
    xtb.run_ports("axi4s_packer", bench, lambda reset, clk, ins, outs: (reset, clk, ins[0], outs[0], num),
                  [items], [expected], pattern, seed, ww * num + 1, ww,
                  bubbles_per_frame=PER_FRAME, trace=trace, info="width=%d num=%d" % (ww, num))

PER_FRAME = 1           # idle output cycles allowed between frames at full speed
xtb.main("axi4s_packer", run)
