from myhdl import *
from interface_axi4s import Axi4sInterface, tbTransmitSequence
from component_axi4s_drop import axi4s_drop

# Every word is taken in the cycle it is offered
test_data =  [1, 2, 3, 4, 5, 6, 7, 8]
test_last =  [0, 0, 1, 1, 0, 0, 0, 1]
test_delay = [0, 0, 0, 3, 0, 1, 0, 0]

@block
def test_axi4s_drop():
    clk = Signal(False)
    reset = ResetSignal(0, active=1, isasync=False)
    i = Axi4sInterface(8)
    taken = [0]
    axi4s_drop_inst = axi4s_drop(i)

    @always(delay(10))
    def clkgen():
        clk.next = not clk

    @instance
    def check():
        for n in range(100):
            yield clk.posedge
            if i.valid:
                if not i.ready:
                    print("i.ready is low")
                    quit(-1)
                taken[0] += 1
        print("Simulation did not end successfully")
        quit(-1)

    @instance
    def write():
        yield tbTransmitSequence(clk, i, test_data, test_last, test_delay)
        yield clk.posedge
        if taken[0] != len(test_data):
            print("%d words taken, expected %d" % (taken[0], len(test_data)))
            quit(-1)
        raise StopSimulation("Simulation ended successfully")

    return clkgen, check, axi4s_drop_inst, write

tb = test_axi4s_drop()
tb.config_sim(trace=True)
tb.run_sim()
