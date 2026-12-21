from myhdl import *
from interface_axi4s import Axi4sInterface, tbTransmitSequence

from component_mdio_interface import mdio_interface

PHY_READ_DATA = 0xA5C3

@block
def test_mdio_interface():
    reset = ResetSignal(0, active=1, isasync=False)
    clk = Signal(False)
    i = Signal(True)
    o = Signal(False)
    t = Signal(False)
    mdc = Signal(False)
    rw = Signal(False)
    phyAddr = Signal(modbv(14)[5:])
    regAddr = Signal(modbv(17)[5:])
    dataWrite = Signal(modbv(0x8001)[16:])
    dataOut = Signal(modbv(0x81)[16:])
    start = Signal(False)
    busy = Signal(False)
        
    mdio_interface_inst = mdio_interface(reset, clk, i, o, t, mdc, rw, phyAddr, regAddr, dataWrite, dataOut, start, busy, 5)

    received = []

    def check(what, got, expected):
        if got != expected:
            print(what, "does not match. Got", got, "expected", expected)
            quit(-1)

    @always(delay(10))
    def clkgen():
        clk.next = not clk

    @always(delay(10))
    def clkgen():
        clk.next = not clk

    @instance
    def monitor():
        for i in range(2000):
            yield clk.posedge
        print("Simulation did not end successfully")
        quit(-1)

    @instance
    def gen_reset():
        reset.next = 1
        for i in range(3):
            yield clk.posedge
        reset.next = 0
        yield clk.posedge

    @instance
    def phy():
        # Models a clause 22 PHY: samples on MDC rising edge, drives read data after it.
        # Appends [op, phyAddr, regAddr, ta, data] to received for each frame.
        while True:
            ones = 0
            while True:
                yield mdc.posedge
                bit = 1 if t else int(o)
                if bit == 0 and ones >= 32:
                    break
                ones = ones + 1 if bit else 0
            bits = []
            for k in range(13):
                yield mdc.posedge
                bits.append(1 if t else int(o))
            if bits[0] != 1:
                received.append(["bad start"])
                continue
            op = bits[1:3]
            frame = [op, int("".join(map(str, bits[3:8])), 2), int("".join(map(str, bits[8:13])), 2)]
            if op == [1, 0]:
                yield mdc.posedge
                i.next = 0
                for k in range(16):
                    yield mdc.posedge
                    i.next = (PHY_READ_DATA >> (15 - k)) & 1
                yield mdc.posedge
                i.next = 1
            else:
                bits = []
                for k in range(18):
                    yield mdc.posedge
                    bits.append(int(o))
                frame += [bits[0:2], int("".join(map(str, bits[2:])), 2)]
            received.append(frame)

    @instance
    def write():
        yield reset.negedge
        if busy:
            yield busy.negedge
        yield clk.posedge
        yield clk.posedge
        yield clk.posedge
        yield clk.posedge
        rw.next = 0
        start.next = 1
        yield clk.posedge
        start.next = 0
        yield busy.negedge
        check("Write frame", received, [[[0, 1], 14, 17, [1, 0], 0x8001]])
       
        yield clk.posedge
 
        rw.next = 1
        start.next = 1
        yield clk.posedge
        start.next = 0
        yield busy.negedge
        yield clk.posedge
        check("Read frame", received[1:], [[[1, 0], 14, 17]])
        check("Read data", hex(dataOut), hex(PHY_READ_DATA))
        
        yield clk.posedge
        yield clk.posedge
        raise StopSimulation("Simulation ended successfully")

    return clkgen, gen_reset, monitor, mdio_interface_inst, phy, write

tb = test_mdio_interface();
tb.config_sim(trace=True)
tb.run_sim();
