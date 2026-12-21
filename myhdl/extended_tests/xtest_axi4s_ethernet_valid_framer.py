import random
import xtb, xeth
from myhdl import block, Signal, intbv
from component_axi4s_ethernet_valid_framer import axi4s_ethernet_valid_framer

# rx_dv high marks a frame; the framer sends its bytes with last on the final one.
# The PHY cannot be stalled, so the output is only tested always ready.
# Frames come 1 cycle apart, so 1 idle cycle per frame is expected.
@block
def bench(reset, clk, i, o):
    rxdata, rx_dv = Signal(intbv(0)[8:]), Signal(False)
    return xeth.gmii(i, rxdata, rx_dv), axi4s_ethernet_valid_framer(reset, clk, rxdata, rx_dv, o)

def run(seed, pattern, trace):
    if pattern.ready_p < 1 or pattern.initial_stall:
        print("skip %s: the framer cannot be stalled" % pattern)
        return
    rnd = random.Random(seed)
    frames = xtb.random_frames(rnd, 30, width=8, max_len=40)
    xtb.run_stream("axi4s_ethernet_valid_framer", bench, lambda reset, clk, i, o: (reset, clk, i, o),
                   frames, frames, pattern, seed, frame_gap=1, bubbles_per_frame=1, trace=trace)

if __name__ == "__main__":
    xtb.main("axi4s_ethernet_valid_framer", run)
