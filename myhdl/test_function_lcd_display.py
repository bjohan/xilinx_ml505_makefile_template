import struct
from myhdl import *
from interface_axi4s import Axi4sInterface, tbTransmitSequence, tbReceiveSequence
from component_function_lcd_display import function_lcd_display

CLK_FREQ = 4e6                          # 1 us = 4 cycles, so the waits stay short
T_NIBBLE, T_BYTE, T_LONG = 4, 200, 8000

#             ident  "Hi" as data        clear          nibble 3       control only
frames_in = [[0xFF], [0x01, 0x48, 0x69], [0x00, 0x01], [0x02, 0x30], [0x00]]
geometry = (2 << 16) | 16
frames_out = [[4], list(struct.pack("<II", 4, geometry))] + \
             [list(struct.pack("<II", n, geometry)) for n in [2, 1, 1, 0]]
# (rs, nibble) on each falling edge of E, and the wait in cycles before the next byte
lcd_expected = [(1, 4), (1, 8), (1, 6), (1, 9), (0, 0), (0, 1), (0, 3)]
wait_after = {1: T_BYTE, 3: T_BYTE, 5: T_LONG}  # index of the last nibble of a byte: wait

def flatten(frames):
    data = [w for f in frames for w in f]
    last = [int(n == len(f) - 1) for f in frames for n in range(len(f))]
    return data, last, [0] * len(data)

@block
def test_function_lcd_display():
    clk = Signal(False)
    reset = ResetSignal(0, active=1, isasync=False)
    i = Axi4sInterface(8)
    o = Axi4sInterface(8)
    lcd_data = Signal(intbv(0)[4:])
    lcd_e = Signal(False)
    lcd_rs = Signal(False)

    function_lcd_display_inst = function_lcd_display(reset, clk, i, o, lcd_data, lcd_e, lcd_rs, clkFreq=CLK_FREQ)
    seen = []

    @always(delay(10))
    def clkgen():
        clk.next = not clk

    @instance
    def monitor():
        for n in range(20000):
            yield clk.posedge
        print("Simulation did not end successfully")
        quit(-1)

    @instance
    def lcd_bus():
        # Checks setup, E high, hold and the wait after each byte, in cycles
        cycle, changed, rose, fell = 0, 0, None, None
        prev = (0, 0, 0)
        while True:
            yield clk.posedge
            cycle += 1
            now = (int(lcd_data), int(lcd_rs), int(lcd_e))
            if now[:2] != prev[:2]:
                if fell is not None and cycle - fell < T_NIBBLE:
                    print("Data or RS changed %d cycles after E fell, expected %d" % (cycle - fell, T_NIBBLE))
                    quit(-1)
                if now[2]:
                    print("Data or RS changed while E was high")
                    quit(-1)
                changed = cycle
            if now[2] and not prev[2]:
                if cycle - changed < T_NIBBLE:
                    print("E rose %d cycles after data, expected %d" % (cycle - changed, T_NIBBLE))
                    quit(-1)
                wait = wait_after.get(len(seen) - 1, T_NIBBLE)
                if fell is not None and cycle - fell < wait:
                    print("E rose %d cycles after the last write, expected %d" % (cycle - fell, wait))
                    quit(-1)
                rose = cycle
            if prev[2] and not now[2]:
                if cycle - rose < T_NIBBLE:
                    print("E was high %d cycles, expected %d" % (cycle - rose, T_NIBBLE))
                    quit(-1)
                seen.append((prev[1], prev[0]))
                fell = cycle
            prev = now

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
        yield tbReceiveSequence(clk, o, *flatten(frames_out))
        if seen != lcd_expected:
            print("LCD writes (rs, nibble) %s, expected %s" % (seen, lcd_expected))
            quit(-1)
        raise StopSimulation("Simulation ended successfully")

    @instance
    def write():
        yield reset.negedge
        yield tbTransmitSequence(clk, i, *flatten(frames_in))

    return clkgen, gen_reset, monitor, lcd_bus, function_lcd_display_inst, write, read

tb = test_function_lcd_display()
tb.config_sim(trace=True)
tb.run_sim()
