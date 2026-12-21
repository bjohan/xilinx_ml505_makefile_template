from myhdl import *
from interface_axi4s import Axi4sInterface, tbTransmitSequence, tbReceiveSequence
from component_axi4s_async_fifo import axi4s_async_fifo

# Write clock period 20, read clock period 26, depth 4: frames with pauses on both
# sides, and a fill (the reader starts late) that must not lose or repeat a word.
test_data =  list(range(0x10, 0x30))
test_last =  [int(n % 5 == 4) for n in range(len(test_data))]
test_delay_in =  [0, 0, 3, 0, 0, 1, 0, 0, 0, 0] + [0] * 22
test_delay_out = [12, 0, 0, 0, 2, 0, 0, 0, 0, 0] + [0, 1] * 11

@block
def test_axi4s_async_fifo():
    clk_w = Signal(False)
    clk_r = Signal(False)
    reset_w = ResetSignal(0, active=1, isasync=False)
    reset_r = ResetSignal(0, active=1, isasync=False)
    i = Axi4sInterface(8)
    o = Axi4sInterface(8)
    axi4s_async_fifo_inst = axi4s_async_fifo(reset_w, clk_w, i, reset_r, clk_r, o, 4)

    @always(delay(10))
    def clkgen_w():
        clk_w.next = not clk_w

    @always(delay(13))
    def clkgen_r():
        clk_r.next = not clk_r

    @instance
    def monitor():
        for n in range(400):
            yield clk_r.posedge
        print("Simulation did not end successfully")
        quit(-1)

    @instance
    def gen_reset():
        reset_w.next = 1
        reset_r.next = 1
        for n in range(3):
            yield clk_r.posedge
        reset_w.next = 0
        reset_r.next = 0

    @instance
    def read():
        yield reset_r.negedge
        yield tbReceiveSequence(clk_r, o, test_data, test_last, test_delay_out)
        raise StopSimulation("Simulation ended successfully")

    @instance
    def write():
        yield reset_w.negedge
        yield clk_w.posedge
        yield tbTransmitSequence(clk_w, i, test_data, test_last, test_delay_in)

    return clkgen_w, clkgen_r, monitor, gen_reset, axi4s_async_fifo_inst, read, write

tb = test_axi4s_async_fifo()
tb.config_sim(trace=True)
tb.run_sim()
