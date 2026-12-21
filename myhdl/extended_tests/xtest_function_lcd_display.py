import random, struct
import xtb
from myhdl import block, always, instance, Signal, intbv
from component_function_lcd_display import function_lcd_display

# End to end, as the PC uses it (functions/lcd_display.py): a broadcast, then frames
# [control, bytes...] answered with [bytes written, geometry]. A model of the display
# bus records RS and the nibble on each falling edge of E and checks the timing:
# setup, E high and hold at least 1 us, at least 50 us between bytes, 2 ms after a
# clear or home command.
CLK_FREQ = 2e6                          # 1 us = 2 cycles, so the waits stay short
T_NIBBLE, T_BYTE, T_LONG = 2, 100, 4000

@block
def lcd_bus(clk, lcd_data, lcd_e, lcd_rs, seen, problems):
    @instance
    def watch():
        cycle, changed, rose, fell, wait = 0, 0, 0, None, 0
        prev = (0, 0, 0)
        while True:
            yield clk.posedge
            cycle += 1
            now = (int(lcd_data), int(lcd_rs), int(lcd_e))
            if now[:2] != prev[:2]:
                if now[2]:
                    problems.append("cycle %d: data or RS changed while E was high" % cycle)
                elif fell is not None and cycle - fell < T_NIBBLE:
                    problems.append("cycle %d: data or RS changed %d cycles after E fell" % (cycle, cycle - fell))
                changed = cycle
            if now[2] and not prev[2]:
                if cycle - changed < T_NIBBLE:
                    problems.append("cycle %d: E rose %d cycles after data" % (cycle, cycle - changed))
                if fell is not None and cycle - fell < wait:
                    problems.append("cycle %d: E rose %d cycles after write %d, expected %d" % (cycle, cycle - fell, len(seen) - 1, wait))
                rose = cycle
            if prev[2] and not now[2]:
                if cycle - rose < T_NIBBLE:
                    problems.append("cycle %d: E high %d cycles" % (cycle, cycle - rose))
                seen.append((prev[1], prev[0]))
                fell = cycle
                wait = waits[len(seen) - 1] if len(seen) - 1 < len(waits) else 0
            prev = now
    return watch

waits = []  # cycles needed after each nibble before the next E, set by run()

@block
def bench(reset, clk, i, o, cols, rows, seen, problems):
    lcd_data = Signal(intbv(0)[4:])
    lcd_e, lcd_rs = Signal(False), Signal(False)
    return (function_lcd_display(reset, clk, i, o, lcd_data, lcd_e, lcd_rs, clkFreq=CLK_FREQ, cols=cols, rows=rows),
            lcd_bus(clk, lcd_data, lcd_e, lcd_rs, seen, problems))

def run(seed, pattern, trace):
    rnd = random.Random(seed)
    cols, rows = rnd.choice([8, 16, 20, 40]), rnd.choice([1, 2, 4])
    geometry = (rows << 16) | cols
    inputs = [[0xFF]]
    expected = [[4], list(struct.pack("<II", 4, geometry))]
    nibbles = []
    del waits[:]
    for _ in range(8):
        r = rnd.random()
        if r < 0.1:
            inputs.append([0xFF])
            expected += [[4], list(struct.pack("<II", 4, geometry))]
            continue
        ctrl = rnd.randrange(4)
        if r < 0.2:
            data = []
        elif r < 0.3:
            ctrl, data = 0, [rnd.choice([1, 2, 3])]
        else:
            data = [rnd.randrange(256) for _ in range(rnd.randint(1, 10))]
        inputs.append([ctrl] + data)
        expected.append(list(struct.pack("<II", len(data), geometry)))
        rs, nibble_only = ctrl & 1, ctrl >> 1
        for b in data:
            nibbles.append((rs, b >> 4))
            waits.append(T_NIBBLE)
            if not nibble_only:
                nibbles.append((rs, b & 0xF))
                waits.append(T_NIBBLE)
            waits[-1] = T_LONG if not rs and not nibble_only and b < 4 else T_BYTE
    seen, problems = [], []
    xtb.run_stream("function_lcd_display", bench, lambda reset, clk, i, o: (reset, clk, i, o, cols, rows, seen, problems),
                   inputs, expected, pattern, seed, bubbles_fixed=10**6, word_cycles=600, trace=trace,
                   info="%dx%d" % (cols, rows))
    if problems:
        xtb.fail("function_lcd_display seed=%d: display bus: %s" % (seed, "; ".join(problems[:3])))
    if seen != nibbles:
        k = next((k for k in range(min(len(seen), len(nibbles))) if seen[k] != nibbles[k]), min(len(seen), len(nibbles)))
        xtb.fail("function_lcd_display seed=%d: display write %d (rs, nibble) is %s, expected %s; %d writes, expected %d" % (
            seed, k, seen[k] if k < len(seen) else None, nibbles[k] if k < len(nibbles) else None, len(seen), len(nibbles)))

if __name__ == "__main__":
    xtb.main("function_lcd_display", run)
