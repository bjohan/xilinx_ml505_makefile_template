from myhdl import *
from interface_axi4s import Axi4sInterface, tbTransmitSequence, tbReceiveSequence
from component_axi4s_pop_head_until import axi4s_pop_head_until

#         preamble and SFD                         no preamble  no SFD    SFD last   data equal to the SFD
frames = [[0x55]*7 + [0xD5, 1, 2, 3],              [0xD5, 9],   [0x55]*2, [0x55, 0xD5], [0xD5, 0xD5, 7]]
inclusive_out = [[1, 2, 3],                        [9],                               [0xD5, 7]]
exclusive_out = [[0xD5, 1, 2, 3],                  [0xD5, 9],             [0xD5],     [0xD5, 0xD5, 7]]

def flatten(frames, delay):
    data = [w for f in frames for w in f]
    last = [int(n == len(f) - 1) for f in frames for n in range(len(f))]
    return data, last, [delay * (n % 3 == 1) for n in range(len(data))]

# The output waits 5 cycles before the first word of each frame, while the head of
# the next input frame is offered: the head must still be taken at once.
def read_delays(frames):
    return [5 if n == 0 else 2 * (n % 3 == 1) for f in frames for n in range(len(f))]

def head_positions(frames, inclusive):
    pos, k = set(), 0
    for f in frames:
        h = f.index(0xD5) + (1 if inclusive else 0) if 0xD5 in f else len(f)
        pos.update(range(k, k + h))
        k += len(f)
    return pos

@block
def test_axi4s_pop_head_until():
    clk = Signal(False)
    reset = ResetSignal(0, active=1, isasync=False)
    ia, oa, ib, ob = Axi4sInterface(8), Axi4sInterface(8), Axi4sInterface(8), Axi4sInterface(8)
    match = Signal(intbv(0xD5)[8:])
    done = [False, False]
    inclusive_inst = axi4s_pop_head_until(reset, clk, ia, oa, match, inclusive=True)
    exclusive_inst = axi4s_pop_head_until(reset, clk, ib, ob, match, inclusive=False)

    @always(delay(10))
    def clkgen():
        clk.next = not clk

    @instance
    def monitor():
        for n in range(500):
            yield clk.posedge
            if done[0] and done[1]:
                raise StopSimulation("Simulation ended successfully")
        print("Simulation did not end successfully")
        quit(-1)

    @instance
    def gen_reset():
        reset.next = 1
        for n in range(3):
            yield clk.posedge
        reset.next = 0
        yield clk.posedge

    @instance
    def write_a():
        yield reset.negedge
        yield tbTransmitSequence(clk, ia, *flatten(frames, 1))

    @instance
    def write_b():
        yield reset.negedge
        yield tbTransmitSequence(clk, ib, *flatten(frames, 1))

    @instance
    def read_a():
        yield reset.negedge
        data, last, _ = flatten(inclusive_out, 0)
        yield tbReceiveSequence(clk, oa, data, last, read_delays(inclusive_out))
        done[0] = True

    @instance
    def read_b():
        yield reset.negedge
        data, last, _ = flatten(exclusive_out, 0)
        yield tbReceiveSequence(clk, ob, data, last, read_delays(exclusive_out))
        done[1] = True

    @instance
    def no_stall_in_head():
        heads = [head_positions(frames, True), head_positions(frames, False)]
        taken = [0, 0]
        while True:
            yield clk.posedge
            for k, bus in enumerate((ia, ib)):
                if bus.valid and not bus.ready and taken[k] in heads[k]:
                    print("The input waited on word %d of the head" % taken[k])
                    quit(-1)
                if bus.valid and bus.ready:
                    taken[k] += 1

    return clkgen, monitor, gen_reset, inclusive_inst, exclusive_inst, write_a, write_b, read_a, read_b, no_stall_in_head

tb = test_axi4s_pop_head_until()
tb.config_sim(trace=True)
tb.run_sim()
