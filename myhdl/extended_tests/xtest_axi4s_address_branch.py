import random
import xtb
from component_axi4s_address_branch import axi4s_address_branch
from xtest_axi4s_address_switch import frames_for, route

# Inputs: from the previous branch, from the function, from the next branch.
# Outputs: to the previous branch, to the function, to the next branch.
# From previous: addressed frames go to the function without the address, broadcast
# frames to both, others to the next branch. To previous: frames from the next
# branch unchanged, and function frames with funcaddr and all ones prepended.
def run(seed, pattern, trace):
    rnd = random.Random(seed)
    width = 8
    funcaddr = rnd.choice([1, 3, 5, 0x7F])
    fprev = frames_for(rnd, 30, width, funcaddr)
    to_func, to_next = route(fprev, width, funcaddr)
    ffunc = xtb.random_frames(rnd, rnd.randint(1, 20), width=width)
    fnext = xtb.random_frames(rnd, rnd.randint(1, 20), width=width)
    func_out = [[funcaddr, 0xFF] + f for f in ffunc]
    while any(f in func_out for f in fnext):
        fnext = [f + [rnd.randint(0, 255)] if f in func_out else f for f in fnext]
    xtb.run_ports("axi4s_address_branch", axi4s_address_branch,
                  lambda reset, clk, ins, outs: (reset, clk, ins[0], outs[0], outs[1], ins[1], funcaddr,
                                                 ins[2], outs[2]),
                  [fprev, ffunc, fnext], [fnext + func_out, to_func, to_next], pattern, seed, width, width,
                  interleave={0: [fnext, func_out]}, measure=("in", 0), bubbles_per_frame=PER_FRAME,
                  trace=trace, info="funcaddr=%X" % funcaddr)

PER_FRAME = 2           # idle input cycles allowed per frame from the previous branch at full speed
if __name__ == "__main__":
    xtb.main("axi4s_address_branch", run)
