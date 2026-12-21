import random
import xtb
from myhdl import block, always_comb, Signal, intbv, modbv, concat
from component_axi4s_unpack_ethernet import axi4s_unpack_ethernet

# The first 15 bytes (SFD, dst, src, ethertype) go to the header registers, lowest
# byte first; the rest of the frame goes on o. Output 0 is a register adapter for the
# header, output 1 the payload.
@block
def bench(reset, clk, i, h, o):
    sfd, etherType = Signal(modbv(0)[8:]), Signal(modbv(0)[16:])
    dst, src = Signal(modbv(0)[48:]), Signal(modbv(0)[48:])
    valid, ready = Signal(False), Signal(False)
    dut = axi4s_unpack_ethernet(reset, clk, i, o, sfd, dst, src, etherType, valid, ready)

    @always_comb
    def adapter():
        h.data.next = concat(etherType, src, dst, sfd)
        h.valid.next = valid
        h.last.next = 1
        ready.next = h.ready
    return dut, adapter

def run(seed, pattern, trace):
    rnd = random.Random(seed)
    frames = xtb.random_frames(rnd, 30, width=8, min_len=15, max_len=60)
    heads = [[int.from_bytes(bytes(f[:15]), 'little')] for f in frames]
    tails = [f[15:] for f in frames if len(f) > 15]
    xtb.run_ports("axi4s_unpack_ethernet", bench, lambda reset, clk, ins, outs: (reset, clk, ins[0], outs[0], outs[1]),
                  [frames], [heads, tails], pattern, seed, 8, [120, 8], measure=("in", 0),
                  bubbles_per_frame=PER_FRAME, trace=trace)

PER_FRAME = 3           # idle input cycles allowed per frame at full speed
if __name__ == "__main__":
    xtb.main("axi4s_unpack_ethernet", run)
