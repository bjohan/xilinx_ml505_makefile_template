from myhdl import *
from interface_axi4s import Axi4sInterface, tbTransmitSequence, tbReceiveSequence
from component_axi4s_packet_fifo import axi4s_packet_fifo

# dropWhenFull, depth 16, the output waits until all frames are sent: A fits, B does
# not fit after A, C fits, D is longer than the FIFO. Then E is sent to the empty FIFO.
def frame(first, n):
    return [first + k for k in range(n)], [0] * (n - 1) + [1]

A, B, C, D, E = frame(0x10, 6), frame(0x20, 12), frame(0x40, 4), frame(0x60, 20), frame(0x90, 5)
first_data, first_last = A[0] + B[0] + C[0] + D[0], A[1] + B[1] + C[1] + D[1]
read_data, read_last = A[0] + C[0] + E[0], A[1] + C[1] + E[1]

@block
def test_axi4s_packet_fifo_drop():
    clk = Signal(False)
    reset = ResetSignal(0, active=1, isasync=False)
    i = Axi4sInterface(8)
    o = Axi4sInterface(8)
    discard = Signal(False)
    frameLength = Signal(modbv(0)[16:])
    sentFirst = Signal(False)
    axi4s_packet_fifo_inst = axi4s_packet_fifo(reset, clk, i, discard, o, frameLength, 16, dropWhenFull=True)

    @always(delay(10))
    def clkgen():
        clk.next = not clk

    @instance
    def monitor():
        for n in range(400):
            yield clk.posedge
            if i.valid and not i.ready:
                print("i.ready is low with dropWhenFull")
                quit(-1)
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
    def read():
        yield reset.negedge
        yield sentFirst.posedge
        yield tbReceiveSequence(clk, o, read_data, read_last, [0] * len(read_data))
        raise StopSimulation("Simulation ended successfully")

    @instance
    def write():
        yield reset.negedge
        yield tbTransmitSequence(clk, i, first_data, first_last, [0] * len(first_data))
        sentFirst.next = 1
        for n in range(30):
            yield clk.posedge
        yield tbTransmitSequence(clk, i, E[0], E[1], [0] * len(E[0]))

    return clkgen, gen_reset, monitor, axi4s_packet_fifo_inst, write, read

tb = test_axi4s_packet_fifo_drop()
tb.config_sim(trace=True)
tb.run_sim()
