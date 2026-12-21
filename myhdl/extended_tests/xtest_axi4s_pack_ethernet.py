import random
import xtb, xeth
from myhdl import Signal, intbv
from component_axi4s_pack_ethernet import axi4s_pack_ethernet

# The input is ethertype and payload. Out comes SFD, dst, src (lowest byte first),
# ethertype, payload padded with zeros to 46 bytes, and the FCS.
def run(seed, pattern, trace):
    rnd = random.Random(seed)
    dst_v, src_v = rnd.randint(0, (1 << 48) - 1), rnd.randint(0, (1 << 48) - 1)
    sfd, dst, src = Signal(intbv(xeth.SFD)[8:]), Signal(intbv(dst_v)[48:]), Signal(intbv(src_v)[48:])
    valid, ready = Signal(False), Signal(False)
    frames = [[rnd.randint(0, 255) for _ in range(2 + rnd.choice([1, 10, 45, 46, 47, rnd.randint(1, 120)]))]
              for _ in range(20)]
    expected = []
    for f in frames:
        body = xeth.le(dst_v, 6) + xeth.le(src_v, 6) + f[:2] + f[2:] + [0] * max(0, 46 - len(f[2:]))
        expected.append([xeth.SFD] + body + xeth.fcs(body))
    xtb.run_stream("axi4s_pack_ethernet", axi4s_pack_ethernet,
                   lambda reset, clk, i, o: (reset, clk, i, o, sfd, dst, src, valid, ready),
                   frames, expected, pattern, seed, bubbles_per_frame=PER_FRAME, trace=trace)

PER_FRAME = 4           # idle output cycles allowed per frame at full speed
if __name__ == "__main__":
    xtb.main("axi4s_pack_ethernet", run)
