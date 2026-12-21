import struct
from myhdl import *
from interface_axi4s import Axi4sInterface, tbTransmitSequence
from component_function_stream import function_stream

# A broadcast, a start with length 6 and gap 3, a stop after 3 frames, a status request
# and a start with length 2000 (sent as the longest, 1470). Each request is answered with
# the next frame number and the clocks since the start; the data frames are numbered
# and count 0, 1, 2 ...
def request(command, length=0, gap=0):
    return list(struct.pack("<III", command, length, gap))

def frame(no, length):
    return list(struct.pack("<I", no)) + [k & 0xFF for k in range(length - 4)]

@block
def test_function_stream():
    clk = Signal(False)
    reset = ResetSignal(0, active=1, isasync=False)
    i = Axi4sInterface(8)
    o = Axi4sInterface(8)
    dut = function_stream(reset, clk, i, o)
    replies, frames = [], []

    @always(delay(10))
    def clkgen():
        clk.next = not clk

    @instance
    def monitor():
        for n in range(6000):
            yield clk.posedge
        print("Simulation did not end successfully")
        quit(-1)

    @instance
    def gen_reset():
        reset.next = 1
        for n in range(3):
            yield clk.posedge
        reset.next = 0

    def send(f):
        yield tbTransmitSequence(clk, i, f, [int(n == len(f) - 1) for n in range(len(f))], [0] * len(f))

    def wait_for(n):
        while len(replies) < n:
            yield clk.posedge

    def check(cond, msg):
        if not cond:
            print(msg)
            quit(-1)

    @instance
    def control():
        yield reset.negedge
        yield send([0xFF])
        yield wait_for(1)
        check(replies[0] == [6], "broadcast answered with %s, expected [6]" % replies[0])
        yield send(request(1, 6, 3))
        yield wait_for(2)
        check(struct.unpack("<IQ", bytes(replies[1])) == (0, 0), "start answered with %s" % replies[1])
        while len(frames) < 3:
            yield clk.posedge
        yield send(request(0))
        yield wait_for(3)
        for n in range(50):
            yield clk.posedge
        yield send(request(2))
        yield wait_for(4)
        stopped, status = struct.unpack("<IQ", bytes(replies[2])), struct.unpack("<IQ", bytes(replies[3]))
        check(status[0] == len(frames), "status says %d frames, %d came" % (status[0], len(frames)))
        check(status[1] == stopped[1] and status[1] > 0, "the clocks went on after the stop: %s, %s" % (stopped, status))
        check(frames == [frame(n, 6) for n in range(len(frames))], "wrong frames: %s" % frames[:4])
        # Each frame of 6 words and 3 gap clocks: the clocks count the frames sent
        check(abs(status[1] - 11 * len(frames)) < 12, "%d clocks for %d frames" % (status[1], len(frames)))
        n0 = len(frames)
        yield send(request(1, 2000, 0))
        yield wait_for(5)
        while len(frames) < n0 + 2:
            yield clk.posedge
        check(frames[n0] == frame(n0, 1470), "a frame of %d bytes, expected 1470" % len(frames[n0]))
        raise StopSimulation("Simulation ended successfully")

    @instance
    def read():
        cur = []
        o.ready.next = 1
        while True:
            yield clk.posedge
            if o.valid and o.ready:
                cur.append(int(o.data))
                if o.last:
                    (frames if len(cur) == 6 or len(cur) == 1470 else replies).append(cur)
                    cur = []

    return clkgen, gen_reset, monitor, dut, control, read

tb = test_function_stream()
tb.config_sim(trace=True)
tb.run_sim()
