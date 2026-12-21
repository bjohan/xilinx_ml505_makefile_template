import random
import xtb
from myhdl import Signal, intbv
from component_axi4s_pop_head_until import axi4s_pop_head_until

# Each frame is a head of 0-10 words other than match, maybe match, then data that may
# hold match again. Out comes what follows the first match (with it when not
# inclusive); frames with nothing after the match, or without one, are dropped.
# Hunting never stalls the input; after the match words pass straight through.
def model(f, m, inclusive):
    if m not in f:
        return None
    k = f.index(m)
    if k == len(f) - 1 and inclusive:
        return None
    return f[k + 1:] if inclusive else f[k:]

def run(seed, pattern, trace):
    rnd = random.Random(seed)
    m = rnd.randrange(256)
    inclusive = rnd.random() < 0.7
    other = [v for v in range(256) if v != m]
    frames = []
    for _ in range(30):
        head = [rnd.choice(other) for _ in range(rnd.randint(0, 10))]
        sync = [m] if rnd.random() < 0.85 else []
        data = [rnd.randrange(256) if rnd.random() < 0.9 else m for _ in range(rnd.randint(0, 12))]
        frames.append(head + sync + data or [rnd.choice(other)])
    expected = [e for e in (model(f, m, inclusive) for f in frames) if e]
    match = Signal(intbv(m)[8:])
    xtb.run_stream("axi4s_pop_head_until", axi4s_pop_head_until,
                   lambda reset, clk, i, o: (reset, clk, i, o, match, inclusive),
                   frames, expected, pattern, seed, measure=("in", 0), bubbles_per_frame=0, trace=trace,
                   info="match=%02X inclusive=%d" % (m, inclusive))

if __name__ == "__main__":
    xtb.main("axi4s_pop_head_until", run)
