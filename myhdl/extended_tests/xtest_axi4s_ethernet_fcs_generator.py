import random
import xtb, xeth
from myhdl import Signal, modbv
from component_axi4s_ethernet_fcs_generator import axi4s_ethernet_fcs_generator

# Frames (SFD first) pass unchanged; fcs is the CRC of each frame after the SFD.
# The component says it needs frames of 64 bytes or more, so only those are sent.
def run(seed, pattern, trace):
    rnd = random.Random(seed)
    frames = [[xeth.SFD] + [rnd.randint(0, 255) for _ in range(rnd.randint(64, 150))] for _ in range(20)]
    fcs = Signal(modbv(0)[32:])

    def check_word(port, frame, word):
        if word == len(frames[frame]) - 1:
            want = int.from_bytes(bytes(xeth.fcs(frames[frame][1:])), 'little')
            if int(fcs) != want:
                return "fcs is %08X, expected %08X" % (int(fcs), want)

    xtb.run_stream("axi4s_ethernet_fcs_generator", axi4s_ethernet_fcs_generator,
                   lambda reset, clk, i, o: (reset, clk, i, o, fcs),
                   frames, frames, pattern, seed, check_word=check_word, bubbles_per_frame=PER_FRAME, trace=trace)

PER_FRAME = 0
if __name__ == "__main__":
    xtb.main("axi4s_ethernet_fcs_generator", run)
