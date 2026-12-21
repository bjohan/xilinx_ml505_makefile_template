import random, struct
import xtb
from myhdl import block, Signal, modbv
from component_application_test_str import application_test_str
from xtest_mdio_interface import phy
from xtest_function_mdio_interface import word

# The whole application as the PC sees it (functions/interface.py). Debug cores sit
# at addresses 1 and 3, the MDIO interface at 5. The PC sends a broadcast [FF], MDIO
# commands to [5, ...] and a frame to an unknown address. Every function answers the
# broadcast with [address, FF, function id] (the debug cores also with their sizes),
# commands are answered as [5, FF, answer], and the broadcast and the unknown frame
# come back unchanged. Answers from different sources may interleave.
@block
def bench(reset, clk, i, o, regs, frames):
    mdio_in, mdio_out, mdio_t, mdc = Signal(True), Signal(False), Signal(False), Signal(False)
    debug0 = Signal(modbv(0x1234)[16:])
    return (application_test_str(reset, clk, i, o, mdio_in, mdio_out, mdio_t, mdc, debug0),
            phy(mdc, mdio_out, mdio_t, mdio_in, regs, frames))

def run(seed, pattern, trace):
    rnd = random.Random(seed)
    regs, frames, model = {}, [], {}
    inputs = [[0xFF]]
    mdio = [[5, 0xFF, 2]]
    for _ in range(3):
        pa, ra = rnd.randint(0, 31), rnd.choice([0, 1, 4])
        if rnd.random() < 0.5:
            v = rnd.randint(0, 0xFFFF)
            model[(pa, ra)] = v
            cmd = word(0, pa, ra, v)
            answer = cmd
        else:
            cmd = word(1, pa, ra, 0)
            answer = word(1, pa, ra, model.get((pa, ra), 0xDEAD))
        inputs.append([5] + list(struct.pack("<I", cmd)))
        mdio.append([5, 0xFF] + list(struct.pack("<I", answer)))
    inputs.append([7, 0x42, 0x43])
    debug0 = [[1, 0xFF, 1], [1, 0xFF] + list(struct.pack("<III", 1, 16, 1024)) + [0, 0]]
    debug1 = [[3, 0xFF, 1], [3, 0xFF] + list(struct.pack("<III", 1, 4, 4096)) + [0]]
    echo = [[0xFF], [7, 0x42, 0x43]]
    xtb.run_stream("application_test_str", bench, lambda reset, clk, i, o: (reset, clk, i, o, regs, frames),
                   inputs, debug0 + debug1 + mdio + echo, pattern, seed, interleave={0: [debug0, debug1, mdio, echo]},
                   bubbles_fixed=10**6, word_cycles=1500, trace=trace)

if __name__ == "__main__":
    xtb.main("application_test_str", run)
