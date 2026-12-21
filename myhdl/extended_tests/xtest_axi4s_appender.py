import random
import xtb
from myhdl import Signal, intbv
from component_axi4s_appender import axi4s_appender

# The appender adds app after every frame, lowest word first; last moves to the end.
def run(seed, pattern, trace):
    rnd = random.Random(seed)
    width = rnd.choice([8, 8, 16])
    napp = rnd.choice([1, 1, 2, 3, 4])
    app_words = [rnd.randint(0, (1 << width) - 1) for _ in range(napp)]
    app = Signal(intbv(sum(w << (width * n) for n, w in enumerate(app_words)))[width * napp:])
    frames = xtb.random_frames(rnd, 30, width=width)
    expected = [f + app_words for f in frames]
    xtb.run_stream("axi4s_appender", axi4s_appender, lambda reset, clk, i, o: (reset, clk, i, o, app),
                   frames, expected, pattern, seed, width=width, trace=trace,
                   info="width=%d app=%d words" % (width, napp))

xtb.main("axi4s_appender", run)
