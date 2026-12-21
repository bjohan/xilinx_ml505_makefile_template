import random
import xtb
from myhdl import Signal, intbv
from component_axi4s_packet_fifo import axi4s_packet_fifo

# At full speed: idle output cycles allowed between stored frames, and cycles from
# storing the last word of a frame until its first word is out
MAX_IDLE = 0
MAX_LATENCY = 4

# Frames are stored until their last word. discard together with last drops the frame.
# length_out gives the length of the frame being read.
def run(seed, pattern, trace):
    rnd = random.Random(seed)
    width = rnd.choice([8, 8, 16])
    depth = rnd.choice([32, 64, 1024])
    frames = xtb.random_frames(rnd, 30, width=width)
    drop = [rnd.random() < 0.2 for _ in frames]
    kept = [f for f, d in zip(frames, drop) if not d]
    discard = Signal(False)
    length_out = Signal(intbv(0, min=0, max=depth))

    def on_word(port, frame, word, last):
        discard.next = frame is not None and last and drop[frame]

    def check_word(port, frame, word):
        if frame < len(kept) and int(length_out) != len(kept[frame]):
            return "length_out is %d, expected %d" % (int(length_out), len(kept[frame]))

    res = xtb.run_stream("axi4s_packet_fifo", axi4s_packet_fifo,
                         lambda reset, clk, i, o: (reset, clk, i, discard, o, length_out, depth),
                         frames, kept, pattern, seed, width=width, on_word=on_word, check_word=check_word,
                         bubbles_per_frame=10**6, trace=trace,     # gaps are checked below instead
                         info="width=%d depth=%d dropped=%d" % (width, depth, sum(drop)))
    if pattern.full_speed():
        # A frame can start once its last word is stored and the previous frame is out.
        # Count the cycles it starts late.
        icyc, ocyc = res['icyc'][0], res['ocyc'][0]
        ends, n = [], 0
        for f in frames:
            n += len(f)
            ends.append(icyc[n - 1])
        stored = [e for e, d in zip(ends, drop) if not d]
        late, n, prev_end = [], 0, 4 + pattern.initial_stall     # the sink is ready from cycle 5 + stall
        for k, f in enumerate(kept):
            start = ocyc[n]
            late.append(start - max(stored[k] + MAX_LATENCY, prev_end + 1 + MAX_IDLE))
            n += len(f)
            prev_end = ocyc[n - 1]
        if max(late) > 0:
            xtb.fail("axi4s_packet_fifo %s seed=%d: a frame started %d cycles late (allowed: %d idle cycles "
                     "after the previous frame, %d cycles after it is stored). Cycles late per frame: %s" % (
                     pattern, seed, max(late), MAX_IDLE, MAX_LATENCY, [max(0, x) for x in late]))

xtb.main("axi4s_packet_fifo", run)
