import random
import xtb
from myhdl import Signal
from component_axi4s_last_deescaper import axi4s_last_deescaper
from functions.interface import Escaper
from xtest_axi4s_last_escaper import frames_with_codes, ESC, END

# The escaped frames arrive as one byte stream, as from the serial port (last only
# at the very end). The deescaper must give back the original frames, without frameError.
def run(seed, pattern, trace):
    rnd = random.Random(seed)
    frames = frames_with_codes(rnd, 30)
    stream = [b for f in frames for b in Escaper(ESC, END).generateEscapedrame(f)]
    frameError = Signal(False)

    def check_word(port, frame, word):
        if frameError:
            return "frameError is set on a valid stream"

    xtb.run_stream("axi4s_last_deescaper", axi4s_last_deescaper,
                   lambda reset, clk, i, o: (reset, clk, i, o, frameError, ESC, END),
                   [stream], frames, pattern, seed, width=8, measure=("in", 0),
                   check_word=check_word, bubbles_fixed=PER_ESCAPE * stream.count(ESC), trace=trace)

PER_ESCAPE = 2          # idle input cycles allowed per escape byte at full speed (it has up to 2)
if __name__ == "__main__":
    xtb.main("axi4s_last_deescaper", run)
