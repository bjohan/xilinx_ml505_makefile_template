from myhdl import *

# Block RAM with a read/write port a and a read-only port b, each with its own clock.
# (XST needs a shared variable for two write ports, which MyHDL cannot generate.)
@block
def dpbram(clk_a, wr_a, addr_a, din_a, dout_a, clk_b, addr_b, dout_b, size):
    mem = [Signal(intbv(0)[len(din_a):]) for i in range(size)]

    @always(clk_a.posedge)
    def dpram_a():
        if wr_a:
            mem[addr_a].next = din_a
        dout_a.next = mem[addr_a]

    @always(clk_b.posedge)
    def dpram_b():
        dout_b.next = mem[addr_b]


    return dpram_a, dpram_b

