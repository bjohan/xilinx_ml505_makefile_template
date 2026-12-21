from myhdl import *
from interface_axi4s import Axi4sInterface, tbTransmitSequence, tbReceiveSequence
from component_function_gpio import function_gpio
#                   ident       write 0xA5 to bits 7:0   set bit 1 only     read
test_data_in =     [0xFFFFFFFF, 0xFF, 0xA5,              0x02, 0xFF,        0, 0]
test_last_in =     [1,          0,    1,                 0,    1,           0, 1]
test_delay_in =    [0,          0,    0,                 0,    0,           0, 0]

#                   function id, id and widths (gpi 4, gpo 8), then outputs and inputs (gpi = 0x9)
test_data_out =    [3,           3, 0x00040008,  0xA5, 0x9,  0xA7, 0x9,  0xA7, 0x9]
test_last_out =    [1,           0, 1,           0,    1,    0,    1,    0,    1]
test_delay_out =   [0,           0, 0,           0,    0,    0,    0,    0,    0]

@block
def test_function_gpio():
    clk = Signal(False)
    reset = ResetSignal(0, active=1, isasync=False)
    i = Axi4sInterface(32)
    o = Axi4sInterface(32)
    gpo = Signal(intbv(0)[8:])
    gpi = Signal(intbv(0x9)[4:])

    function_gpio_inst = function_gpio(reset, clk, i, o, gpo, gpi)

    @always(delay(10))
    def clkgen():
        clk.next = not clk

    @instance
    def monitor():
        for n in range(2000):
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
    def read():
        yield reset.negedge
        yield tbReceiveSequence(clk, o, test_data_out, test_last_out, test_delay_out)
        if gpo != 0xA7:
            print("gpo is %X, expected A7" % int(gpo))
            quit(-1)
        raise StopSimulation("Simulation ended successfully")

    @instance
    def write():
        yield reset.negedge
        yield tbTransmitSequence(clk, i, test_data_in, test_last_in, test_delay_in)

    return clkgen, gen_reset, monitor, function_gpio_inst, write, read

tb = test_function_gpio()
tb.config_sim(trace=True)
tb.run_sim()
