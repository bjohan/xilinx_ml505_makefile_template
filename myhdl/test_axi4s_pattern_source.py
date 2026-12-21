from myhdl import *
from interface_axi4s import Axi4sInterface, tbReceiveSequence
from component_axi4s_pattern_source import axi4s_pattern_source

# length 6, gap 3: frames 0 and 1 with the output always ready, then length 2 (counts
# as 4) read with pauses. run goes low during the third frame, which still ends.
def frame(no, length):
    return [(no >> (8 * k)) & 0xFF for k in range(4)] + [k & 0xFF for k in range(length - 4)]

expected = [frame(0, 6), frame(1, 6), frame(2, 4)]
read_data = [w for f in expected for w in f]
read_last = [int(n == len(f) - 1) for f in expected for n in range(len(f))]
read_delay = [0] * 12 + [1, 0, 2, 0]

@block
def test_axi4s_pattern_source():
    clk = Signal(False)
    reset = ResetSignal(0, active=1, isasync=False)
    o = Axi4sInterface(8)
    run = Signal(False)
    length = Signal(intbv(6)[16:])
    gap = Signal(intbv(3)[16:])
    sent = Signal(intbv(0)[32:])
    axi4s_pattern_source_inst = axi4s_pattern_source(reset, clk, o, run, length, gap, sent)

    @always(delay(10))
    def clkgen():
        clk.next = not clk

    @instance
    def monitor():
        for n in range(300):
            yield clk.posedge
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
    def control():
        yield reset.negedge
        run.next = 1
        while sent != 2:
            yield clk.posedge
        length.next = 2
        yield o.valid.posedge
        run.next = 0

    @instance
    def read():
        yield reset.negedge
        yield tbReceiveSequence(clk, o, read_data, read_last, read_delay)
        for n in range(20):
            yield clk.posedge
            if o.valid:
                print("A frame was sent after run went low")
                quit(-1)
        if sent != 3:
            print("sent is", int(sent), "expected 3")
            quit(-1)
        raise StopSimulation("Simulation ended successfully")

    return clkgen, monitor, gen_reset, axi4s_pattern_source_inst, control, read

tb = test_axi4s_pattern_source()
tb.config_sim(trace=True)
tb.run_sim()
