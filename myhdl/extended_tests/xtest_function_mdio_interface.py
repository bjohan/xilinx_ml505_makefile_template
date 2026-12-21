import random, struct
import xtb
from myhdl import block, Signal
from component_function_mdio_interface import function_mdio_interface
from xtest_mdio_interface import phy

# End to end, as the PC uses it (functions/mdio_interface.py): a broadcast, then
# register writes and reads as 32-bit commands [read, phy<<1, reg<<6, data<<16]. Each
# command is answered with the same word; a read answer holds the register value.
@block
def bench(reset, clk, i, o, regs, frames):
    mdio_in, mdio_out, mdio_t, mdc = Signal(True), Signal(False), Signal(False), Signal(False)
    return (function_mdio_interface(reset, clk, i, o, mdio_in, mdio_out, mdio_t, mdc),
            phy(mdc, mdio_out, mdio_t, mdio_in, regs, frames))

def word(read, pa, ra, data):
    return read | (pa << 1) | (ra << 6) | (data << 16)

def run(seed, pattern, trace):
    rnd = random.Random(seed)
    regs, frames, model = {}, [], {}
    inputs, expected = [[0xFF]], [[2]]
    for _ in range(6):
        pa, ra = rnd.randint(0, 31), rnd.choice([0, 1, 4, 31])
        if rnd.random() < 0.5:
            v = rnd.randint(0, 0xFFFF)
            model[(pa, ra)] = v
            inputs.append(list(struct.pack("<I", word(0, pa, ra, v))))
            expected.append(inputs[-1])
        else:
            inputs.append(list(struct.pack("<I", word(1, pa, ra, 0))))
            expected.append(list(struct.pack("<I", word(1, pa, ra, model.get((pa, ra), 0xDEAD)))))
    xtb.run_stream("function_mdio_interface", bench, lambda reset, clk, i, o: (reset, clk, i, o, regs, frames),
                   inputs, expected, pattern, seed, bubbles_fixed=10**6, word_cycles=1000, trace=trace)

if __name__ == "__main__":
    xtb.main("function_mdio_interface", run)
