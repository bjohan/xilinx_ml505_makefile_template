import random, struct
import xtb
from myhdl import block, always_seq, Signal, modbv
from component_function_debug_core import function_debug_core

# End to end, as the PC uses it (functions/debug_core.py): a broadcast, then the
# reference word, care mask and arm commands. debug is a free-running 16-bit counter,
# so after the first value that matches the trigger under the care mask, the core must
# send depth-1 frames with consecutive values:
# [width, depth-1, index] as 32-bit words, then the sample, lowest byte first.
TRIGGER = 6000

@block
def bench(reset, clk, i, o, depth):
    debug = Signal(modbv(0)[16:])

    @always_seq(clk.posedge, reset=reset)
    def counter():
        debug.next = debug + 1
    return counter, function_debug_core(reset, clk, i, o, debug, depth)

def command(code, arg, payload):
    return list(struct.pack("<III", code, arg, 0)) + list(payload)

def run(seed, pattern, trace):
    rnd = random.Random(seed)
    depth = rnd.choice([4, 16, 64])
    mask = rnd.choice([0xFFFF, 0xFFF0, 0xFF00])
    # The first counter value after arming (well before 3000) that matches under the mask
    start = next(v for v in range(3000, 1 << 17) if (v & mask) == (TRIGGER & mask))
    inputs = [[0xFF],
              command(1, 0, struct.pack("<H", TRIGGER)),
              command(2, 0, struct.pack("<H", mask)),
              command(3, 1, b"\0\0")]
    # The second broadcast response is padded to the 14-byte command size; the PC reads 12
    expected = [[1], list(struct.pack("<III", 1, 16, depth)) + [0, 0]]
    expected += [list(struct.pack("<IIIH", 16, depth - 1, k, (start + k) & 0xFFFF)) for k in range(depth - 1)]
    xtb.run_stream("function_debug_core", bench, lambda reset, clk, i, o: (reset, clk, i, o, depth),
                   inputs, expected, pattern, seed, bubbles_fixed=10**6, word_cycles=200, trace=trace,
                   info="depth=%d mask=%04X" % (depth, mask))

if __name__ == "__main__":
    xtb.main("function_debug_core", run)
