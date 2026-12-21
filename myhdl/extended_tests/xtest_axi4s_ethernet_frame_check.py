import random
import xtb, xeth
from myhdl import Signal, intbv
from component_axi4s_ethernet_frame_check import axi4s_ethernet_frame_check

# Frames pass unchanged. With the last word out, valid tells if the FCS was right and
# frameLength is the frame length without SFD and FCS. The input comes from the PHY,
# so it is only tested with the output always ready.
# Frames come 1 cycle apart, so 1 idle cycle per frame is expected.
def run(seed, pattern, trace):
    if pattern.ready_p < 1 or pattern.initial_stall:
        print("skip %s: the frame check cannot be stalled" % pattern)
        return
    rnd = random.Random(seed)
    bad = [rnd.random() < 0.3 for _ in range(20)]
    frames = [xeth.random_frame(rnd, 0, 100, b) for b in bad]
    valid, frameLength = Signal(False), Signal(intbv(0)[16:])

    def check_word(port, frame, word):
        if word == len(frames[frame]) - 1:
            if bool(valid) == bad[frame]:
                return "valid is %d for a frame with %s FCS" % (bool(valid), "a bad" if bad[frame] else "a good")
            if int(frameLength) != len(frames[frame]) - 5:
                return "frameLength is %d, expected %d" % (int(frameLength), len(frames[frame]) - 5)

    xtb.run_stream("axi4s_ethernet_frame_check", axi4s_ethernet_frame_check,
                   lambda reset, clk, i, o: (reset, clk, i, o, valid, frameLength),
                   frames, frames, pattern, seed, frame_gap=1, bubbles_per_frame=1, check_word=check_word, trace=trace)

if __name__ == "__main__":
    xtb.main("axi4s_ethernet_frame_check", run)
