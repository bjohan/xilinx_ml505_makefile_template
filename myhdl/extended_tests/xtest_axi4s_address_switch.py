import random
import xtb
from component_axi4s_address_switch import axi4s_address_switch

# A frame whose first word is address goes to om without that word; a frame that is
# only the address is dropped. A frame that starts with all ones (broadcast) goes
# unchanged to both om and o. Others go unchanged to o. Frames may be one word long.
def frames_for(rnd, n, width, address):
    bc = (1 << width) - 1
    frames = []
    for f in xtb.random_frames(rnd, n, width=width, min_len=1):
        first = rnd.choice([address, address, bc, f[0]])
        frames.append([first] + f[1:])
    return frames

def route(frames, width, address):
    bc = (1 << width) - 1
    om = [f[1:] if f[0] == address else f for f in frames if f[0] == bc or (f[0] == address and len(f) > 1)]
    o = [f for f in frames if f[0] != address]
    return om, o

def run(seed, pattern, trace):
    rnd = random.Random(seed)
    width = rnd.choice([8, 8, 16])
    address = rnd.choice([0, 1, 5, (1 << width) - 2])
    frames = frames_for(rnd, 30, width, address)
    om, o = route(frames, width, address)
    xtb.run_ports("axi4s_address_switch", axi4s_address_switch,
                  lambda reset, clk, ins, outs: (reset, clk, ins[0], outs[0], address, outs[1]),
                  [frames], [om, o], pattern, seed, width, width, measure=("in", 0),
                  bubbles_per_frame=PER_FRAME, trace=trace, info="width=%d address=%X" % (width, address))

PER_FRAME = 2           # idle input cycles allowed per frame at full speed
if __name__ == "__main__":
    xtb.main("axi4s_address_switch", run)
