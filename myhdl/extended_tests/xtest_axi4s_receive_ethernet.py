import random
import xtb, xeth
from myhdl import block, Signal, intbv
from component_axi4s_receive_ethernet import axi4s_receive_ethernet

# GMII frames (SFD .. FCS) with good and bad FCS arrive 12 cycles apart. Good frames
# come out as SFD and frame without FCS; bad frames are dropped.
@block
def bench(reset, clk, i, o):
    rxdata, rx_dv = Signal(intbv(0)[8:]), Signal(False)
    packetLength = Signal(intbv(0)[16:])
    return xeth.gmii(i, rxdata, rx_dv), axi4s_receive_ethernet(reset, clk, rxdata, rx_dv, o, packetLength)

def run(seed, pattern, trace):
    rnd = random.Random(seed)
    bad = [rnd.random() < 0.3 for _ in range(20)]
    frames = [xeth.random_frame(rnd, 46, 120, b) for b in bad]
    good = [f[:-4] for f, b in zip(frames, bad) if not b]
    xtb.run_stream("axi4s_receive_ethernet", bench, lambda reset, clk, i, o: (reset, clk, i, o),
                   frames, good, pattern, seed, frame_gap=12, measure=("in", 0), bubbles_per_frame=12,
                   trace=trace, info="bad=%d" % sum(bad))

if __name__ == "__main__":
    xtb.main("axi4s_receive_ethernet", run)
