import random
import xtb
from myhdl import block, always, instance, delay, Signal, modbv, ResetSignal, StopSimulation
from component_mdio_interface import mdio_interface

# Random reads and writes of random PHY registers, against a clause 22 PHY model
# with a register file: a write must land in the addressed register, a read must
# return it. The PHY samples on MDC rising edges and drives read data after them.
@block
def phy(mdc, o, t, i, regs, frames):
    """Clause 22 PHY with a register file regs {(phy, reg): value}. Samples on MDC rising
    edges, drives read data after them. Appends ("read"|"write", phy, reg) to frames."""
    @instance
    def model():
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
            pa = int("".join(map(str, bits[3:8])), 2)
            ra = int("".join(map(str, bits[8:13])), 2)
            if bits[0] != 1:
                frames.append(("bad start",))
            elif bits[1:3] == [1, 0]:
                value = regs.get((pa, ra), 0xDEAD)
                yield mdc.posedge
                i.next = 0
                for k in range(16):
                    yield mdc.posedge
                    i.next = (value >> (15 - k)) & 1
                yield mdc.posedge
                i.next = 1
                frames.append(("read", pa, ra))
            elif bits[1:3] == [0, 1]:
                b = []
                for k in range(18):
                    yield mdc.posedge
                    b.append(int(o))
                if b[0:2] != [1, 0]:
                    frames.append(("bad turnaround", b[0:2]))
                regs[(pa, ra)] = int("".join(map(str, b[2:])), 2)
                frames.append(("write", pa, ra))
            else:
                frames.append(("bad op", bits[1:3]))
    return model


def run_one(seed):
    rnd = random.Random(seed)
    baudDivHalf = rnd.choice([1, 2, 5, 13])
    regs = {}
    ops = [(rnd.random() < 0.5, rnd.randint(0, 31), rnd.randint(0, 31), rnd.randint(0, 0xFFFF)) for _ in range(12)]
    errors = []

    @block
    def tb():
        reset = ResetSignal(1, active=1, isasync=False)
        clk = Signal(False)
        i, o, t, mdc = Signal(True), Signal(False), Signal(False), Signal(False)
        rw, start, busy = Signal(False), Signal(False), Signal(False)
        phyAddr, regAddr = Signal(modbv(0)[5:]), Signal(modbv(0)[5:])
        dataWrite, dataRead = Signal(modbv(0)[16:]), Signal(modbv(0)[16:])
        dut = mdio_interface(reset, clk, i, o, t, mdc, rw, phyAddr, regAddr, dataWrite, dataRead, start, busy,
                             baudDivHalf)
        frames = []

        @always(delay(10))
        def clkgen():
            clk.next = not clk

        phy_inst = phy(mdc, o, t, i, regs, frames)

        @instance
        def master():
            for _ in range(4):
                yield clk.posedge
            reset.next = 0
            for n, (rd, pa, ra, value) in enumerate(ops):
                for _ in range(rnd.randint(1, 5)):
                    yield clk.posedge
                want = regs.get((pa, ra), 0xDEAD)
                rw.next, phyAddr.next, regAddr.next, dataWrite.next = rd, pa, ra, value
                start.next = 1
                yield clk.posedge
                start.next = 0
                yield clk.posedge
                if not busy:
                    errors.append("op %d: busy did not go high" % n)
                    break
                yield busy.negedge
                for _ in range(4 * (baudDivHalf + 1)):
                    yield clk.posedge
                kind = "read" if rd else "write"
                if not frames or frames[-1] != (kind, pa, ra):
                    errors.append("op %d (%s phy %d reg %d): the PHY saw %s" % (
                        n, kind, pa, ra, frames[-1] if frames else "nothing"))
                    break
                if rd and int(dataRead) != want:
                    errors.append("op %d: read phy %d reg %d gave %04X, expected %04X" % (n, pa, ra, int(dataRead), want))
                    break
                if not rd and regs.get((pa, ra)) != value:
                    errors.append("op %d: wrote %04X to phy %d reg %d, the PHY got %04X" % (
                        n, value, pa, ra, regs.get((pa, ra))))
                    break
            raise StopSimulation()

        @instance
        def watchdog():
            for _ in range(20000 * (baudDivHalf + 1)):
                yield clk.posedge
            errors.append("timeout")
            raise StopSimulation()

        return dut, clkgen, phy_inst, master, watchdog

    t = tb()
    t.run_sim(quiet=1)
    t.quit_sim()
    where = "mdio_interface seed=%d baudDivHalf=%d" % (seed, baudDivHalf)
    if errors:
        xtb.fail("%s: %s" % (where, errors[0]))
    print("ok   %s" % where)

def run(seed, pattern, trace):
    run_one(seed)

if __name__ == "__main__":
    xtb.main("mdio_interface", run)
