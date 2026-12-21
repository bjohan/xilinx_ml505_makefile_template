import random
import xtb
from myhdl import block, always_comb, Signal, modbv, concat
from component_axi4s_unpack_arp import axi4s_unpack_arp
from xtest_axi4s_pack_arp import SIZES

# The first 28 bytes go to the ARP field registers, lowest byte first; the rest of
# the frame goes on o. Output 0 is a register adapter for the fields, output 1 the rest.
@block
def bench(reset, clk, i, h, o):
    fields = [Signal(modbv(0)[8 * n:]) for n in SIZES]
    valid, ready = Signal(False), Signal(False)
    dut = axi4s_unpack_arp(reset, clk, i, o, *fields, valid, ready)
    f0, f1, f2, f3, f4, f5, f6, f7, f8 = fields

    @always_comb
    def adapter():
        h.data.next = concat(f8, f7, f6, f5, f4, f3, f2, f1, f0)
        h.valid.next = valid
        h.last.next = 1
        ready.next = h.ready
    return dut, adapter

def run(seed, pattern, trace):
    rnd = random.Random(seed)
    frames = xtb.random_frames(rnd, 30, width=8, min_len=28, max_len=60)
    heads = [[int.from_bytes(bytes(f[:28]), 'little')] for f in frames]
    tails = [f[28:] for f in frames if len(f) > 28]
    xtb.run_ports("axi4s_unpack_arp", bench, lambda reset, clk, ins, outs: (reset, clk, ins[0], outs[0], outs[1]),
                  [frames], [heads, tails], pattern, seed, 8, [224, 8], measure=("in", 0),
                  bubbles_per_frame=PER_FRAME, trace=trace)

PER_FRAME = 3
if __name__ == "__main__":
    xtb.main("axi4s_unpack_arp", run)
