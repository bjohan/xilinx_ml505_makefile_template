import struct
from myhdl import *
from interface_axi4s import Axi4sInterface, tbTransmitSequence, tbReceiveSequence
from component_function_xadc import function_xadc

def word(reg, data, write=0, noReady=0):
    return list(struct.pack("<I", reg | write << 7 | noReady << 8 | data << 16))

#            ident   read 00          write 41 = 2000        read 41          wrong length  read 7F (no DRDY)
frames_in = [[0xFF], word(0x00, 0), word(0x41, 0x2000, 1), word(0x41, 0), [1, 2, 3],   word(0x7F, 0x1234)]
frames_out = [[5],   word(0x00, 0xABC0), word(0x41, 0x2000, 1), word(0x41, 0x2000), word(0x7F, 0, 0, 1)]
DRP_ACCESSES = 4    # one DEN per request, also for the one that gets no DRDY

def flatten(frames):
    data = [w for f in frames for w in f]
    last = [int(n == len(f) - 1) for f in frames for n in range(len(f))]
    return data, last, [0] * len(data)

@block
def test_function_xadc():
    clk = Signal(False)
    reset = ResetSignal(0, active=1, isasync=False)
    i = Axi4sInterface(8)
    o = Axi4sInterface(8)
    drp_addr = Signal(intbv(0)[7:])
    drp_di = Signal(intbv(0)[16:])
    drp_do = Signal(intbv(0)[16:])
    drp_en = Signal(False)
    drp_we = Signal(False)
    drp_rdy = Signal(False)

    function_xadc_inst = function_xadc(reset, clk, i, o, drp_addr, drp_di, drp_do, drp_en, drp_we, drp_rdy)
    accesses = []

    @always(delay(10))
    def clkgen():
        clk.next = not clk

    @instance
    def monitor():
        for n in range(3000):
            yield clk.posedge
        print("Simulation did not end successfully")
        quit(-1)

    @instance
    def drp():
        # Register file that answers DRDY 3 clocks after DEN, except at 7F
        regs = {0x00: 0xABC0}
        while True:
            yield clk.posedge
            if drp_en:
                addr, we, di = int(drp_addr), bool(drp_we), int(drp_di)
                accesses.append(addr)
                if addr == 0x7F:
                    continue
                for n in range(3):
                    yield clk.posedge
                    if drp_en:
                        print("DEN again before DRDY")
                        quit(-1)
                if we:
                    regs[addr] = di
                drp_do.next = regs.get(addr, 0)
                drp_rdy.next = 1
                yield clk.posedge
                drp_rdy.next = 0
                drp_do.next = 0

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
        if len(accesses) != DRP_ACCESSES:
            print("%d DRP accesses, expected %d" % (len(accesses), DRP_ACCESSES))
            quit(-1)
        raise StopSimulation("Simulation ended successfully")

    @instance
    def write():
        yield reset.negedge
        yield tbTransmitSequence(clk, i, *flatten(frames_in))

    return clkgen, gen_reset, monitor, drp, function_xadc_inst, write, read

tb = test_function_xadc()
tb.config_sim(trace=True)
tb.run_sim()
