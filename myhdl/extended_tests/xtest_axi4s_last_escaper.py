import random
import xtb
from component_axi4s_last_escaper import axi4s_last_escaper
from functions.interface import Escaper

# Each frame is escaped as the PC expects (functions/interface.py): esc is doubled
# and esc end goes before the last byte. The output is a byte stream for the serial
# port, so its last is not checked.
ESC, END = 0xC0, 0x03

def frames_with_codes(rnd, n):
    pick = lambda: rnd.choice([ESC, ESC, END, END, 0x00, 0xFF, rnd.randint(0, 255)])
    return [[pick() for _ in range(rnd.choice([1, 1, 2, 3, rnd.randint(1, 20)]))] for _ in range(n)]

def run(seed, pattern, trace):
    rnd = random.Random(seed)
    frames = frames_with_codes(rnd, 30)
    expected = [list(Escaper(ESC, END).generateEscapedrame(f)) for f in frames]
    xtb.run_stream("axi4s_last_escaper", axi4s_last_escaper,
                   lambda reset, clk, i, o: (reset, clk, i, o, ESC, END),
                   frames, expected, pattern, seed, width=8, flat_out=True, bubbles_per_frame=PER_FRAME, trace=trace)

PER_FRAME = 1           # idle output cycles allowed per frame at full speed (it has 1)
if __name__ == "__main__":
    xtb.main("axi4s_last_escaper", run)
