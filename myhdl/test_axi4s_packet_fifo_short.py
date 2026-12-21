from myhdl import *
from interface_axi4s import Axi4sInterface, tbTransmitSequence, tbReceiveSequence
from component_axi4s_packet_fifo import axi4s_packet_fifo

# 200 frames of 1 word fit in a FIFO of 256 words. The output waits until all are sent;
# then every frame must come out, with length 1.
nFrames = 200
test_data = [k for k in range(nFrames)]
test_last = [1] * nFrames

@block
def test_axi4s_packet_fifo_short():
    clk = Signal(False)
    reset = ResetSignal(0, active=1, isasync=False)
    i = Axi4sInterface(8)
    o = Axi4sInterface(8)
    discard = Signal(False)
    frameLength = Signal(modbv(0)[16:])
    allSent = Signal(False)
    received = Signal(intbv(0)[16:])
    axi4s_packet_fifo_inst = axi4s_packet_fifo(reset, clk, i, discard, o, frameLength, 256)

    @always(delay(10))
    def clkgen():
        clk.next = not clk

    @instance
    def monitor():
        for n in range(1000):
            yield clk.posedge
            if o.valid and o.ready:
                received.next = received + 1
                if frameLength != 1:
                    print("Frame %d has length %d, expected 1" % (received, frameLength))
                    quit(-1)
        print("Simulation did not end successfully: %d of %d frames came out" % (received, nFrames))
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
        yield allSent.posedge
        yield tbReceiveSequence(clk, o, test_data, test_last, [0] * nFrames)
        raise StopSimulation("Simulation ended successfully")

    @instance
    def write():
        yield reset.negedge
        yield tbTransmitSequence(clk, i, test_data, test_last, [0] * nFrames)
        allSent.next = 1

    return clkgen, gen_reset, monitor, axi4s_packet_fifo_inst, write, read

tb = test_axi4s_packet_fifo_short()
tb.config_sim(trace=True)
tb.run_sim()
