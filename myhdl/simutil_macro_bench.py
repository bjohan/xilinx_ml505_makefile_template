import struct
from myhdl import block, instance, always, delay, Signal, ResetSignal, intbv, StopSimulation
from interface_axi4s import Axi4sInterface
from component_axi4s_reply_merge import axi4s_reply_merge
from component_axi4s_address_branch import axi4s_address_branch
from component_axi4s_merge import axi4s_merge
from component_axi4s_switch import axi4s_switch
from component_function_macro import function_macro, ESC, END
from component_function_flash import function_flash, OP_RAW, OP_READ, OP_WRITE, OP_ERASE
from functions.interface import Escaper
from simutil_spi_flash import spi_flash_model

# A small application for testing the start-up macro: a client (UART or UDP) and the
# replayer share the chain through axi4s_reply_merge; the requests pass through the macro
# (which copies them while it records) to the chain; the chain has the macro at 13, a
# dummy function at 07 that logs its frames and answers each with [0], except frames
# starting with EE (its input is ready with probability dummy_ready), and the flash
# function at 0F with a flash model, shared with the macro as in the application: an
# axi4s_merge on its input, an axi4s_switch on its output (toMacro). Frames to other
# addresses come back unanswered. script(b) is the test: a generator using b; start and
# stop do what macro_tool.py does through the flash function.
MACRO, DUMMY, FLASH = 0x13, 0x07, 0x0F
SIZE = 1 << 25
BASE = 0x0F00000

class Bench:
    def __init__(self, rnd, pattern, dummy_ready=1.0):
        self.rnd, self.pattern, self.dummy_ready = rnd, pattern, dummy_ready
        self.mem, self.problems, self.transactions = {}, [], []
        self.dummy, self.replies = [], []
        self.failure = None
        self.clocks, self.active = 0, 0       # clocks run, and the last with flash or replay traffic

    def check(self, cond, msg):
        if not cond and self.failure is None:
            self.failure = msg
        if not cond:
            raise StopSimulation()

    @block
    def bench(self, script):
        b = self
        rnd = self.rnd
        clk = Signal(False)
        reset = ResetSignal(1, active=1, isasync=False)
        self.clk, self.reset = clk, reset
        skip = Signal(False)
        self.skip = skip
        ci, co, inject, rep, routed, chainReq, chainRep = [Axi4sInterface(8) for _ in range(7)]
        mi, mo, n1i, n1o, di, do, n2i, n2o, fci, fco, through = [Axi4sInterface(8) for _ in range(11)]
        si, so, ffi, ffo = [Axi4sInterface(8) for _ in range(4)]
        toMacro, toChain = Signal(False), Signal(True)
        self.ci = ci
        size = Signal(intbv(SIZE)[32:])
        sck, cs_n, mosi, miso = Signal(False), Signal(True), Signal(False), Signal(False)
        insts = [
            axi4s_reply_merge(reset, clk, ci, co, inject, rep, routed, chainRep),
            axi4s_address_branch(reset, clk, chainReq, chainRep, mi, mo, MACRO, n1i, n1o),
            function_macro(reset, clk, mi, mo, routed, chainReq, inject, rep, si, so, toMacro, size, skip,
                           [MACRO, FLASH, 0x11], BASE),
            axi4s_address_branch(reset, clk, n1o, n1i, di, do, DUMMY, n2i, n2o),
            axi4s_address_branch(reset, clk, n2o, n2i, fci, fco, FLASH, through, through),
            axi4s_merge(reset, clk, fci, si, ffi),
            function_flash(reset, clk, ffi, ffo, size, sck, cs_n, mosi, miso),
            axi4s_switch(reset, clk, ffo, fco, so, toChain, toMacro),
            spi_flash_model(clk, sck, cs_n, mosi, miso, self.mem, SIZE, self.problems, self.transactions,
                            busyClocks=rnd.choice([0, 100, 400]), eraseClocks=rnd.choice([50, 3000])),
        ]

        @always(delay(5))
        def clkgen():
            clk.next = not clk

        @instance
        def route():
            while True:
                yield toMacro
                toChain.next = not toMacro

        @instance
        def activity():
            while True:
                yield clk.posedge
                b.clocks += 1
                if si.valid or so.valid or inject.valid or reset:
                    b.active = b.clocks

        @instance
        def dummy():
            cur, pending = [], 0
            while True:
                di.ready.next = rnd.random() < b.dummy_ready
                yield clk.posedge
                if do.valid and do.ready:
                    do.valid.next = 0
                if di.valid and di.ready:
                    cur.append(int(di.data))
                    if di.last:
                        b.dummy.append(cur)
                        pending += cur[0] != 0xEE
                        cur = []
                if pending and (not do.valid or do.ready):
                    do.valid.next, do.data.next, do.last.next = 1, 0, 1
                    pending -= 1

        @instance
        def client():
            cur, prev = [], None
            for _ in range(b.pattern.initial_stall):
                yield clk.posedge
            while True:
                co.ready.next = rnd.random() < b.pattern.ready_p
                yield clk.posedge
                if co.valid and co.ready:
                    cur.append(int(co.data))
                    if co.last:
                        b.replies.append(cur)
                        cur = []

        @instance
        def control():
            for _ in range(3):
                yield clk.posedge
            reset.next = 0
            yield script(b)
            for _ in range(50):
                yield clk.posedge
            raise StopSimulation()

        return insts, clkgen, route, activity, dummy, client, control

    # helpers for scripts; each is a generator
    def send(self, f):
        for n, w in enumerate(f):
            if self.rnd.random() < self.pattern.gap_p:
                for _ in range(self.rnd.randint(1, self.pattern.gap_max)):
                    yield self.clk.posedge
            self.ci.data.next, self.ci.last.next, self.ci.valid.next = w, n == len(f) - 1, 1
            yield self.clk.posedge
            while not self.ci.ready:
                yield self.clk.posedge
            self.ci.valid.next = 0

    def ask(self, f, expect=None, answers=1, limit=400000):
        n = len(self.replies)
        yield self.send(f)
        for _ in range(limit):
            if len(self.replies) >= n + answers:
                break
            yield self.clk.posedge
        self.check(len(self.replies) >= n + answers, "no reply to %s within %d clocks" % (bytes(f[:8]).hex(), limit))
        if expect is not None:
            self.check(self.replies[-1] == expect, "%s answered %s, expected %s" % (bytes(f[:8]).hex(), bytes(self.replies[-1][:16]).hex(), bytes(expect[:16]).hex()))

    def wait(self, n):
        for _ in range(n):
            yield self.clk.posedge

    def status(self, cmd=0):
        """Sends cmd to the macro (0 only asks); its reply goes to last_status."""
        yield self.ask([MACRO] + list(struct.pack("<I", cmd)))
        r = self.replies[-1]
        self.check(len(r) == 10 and r[:2] == [MACRO, 0xFF], "macro command %d answered %s" % (cmd, bytes(r).hex()))
        nbytes, flags = struct.unpack("<II", bytes(r[2:10]))
        self.last_status = dict(recording=flags & 1, replaying=flags >> 1 & 1, bytes=nbytes)

    def flash(self, op, a=0, n=0, data=[]):
        """A request to the flash function, as the PC makes it; the reply without [F, FF, 0]
        goes to flash_rx."""
        yield self.ask([FLASH] + list(struct.pack("<BIH", op, a, n)) + list(data))
        r = self.replies[-1]
        length = n if op in (OP_READ, OP_RAW) else 1
        self.check(len(r) == 3 + length and r[:3] == [FLASH, 0xFF, 0], "flash op %d at %X answered %s" % (op, a, bytes(r[:8]).hex()))
        self.flash_rx = r[3:]

    def erase(self, sectors=1):
        for s in range(sectors):
            yield self.flash(OP_ERASE, BASE + s * 0x10000)

    def start(self, sectors=1):
        """As macro_tool.py start: erase, record."""
        yield self.erase(sectors)
        yield self.status(1)
        self.check(self.last_status['recording'] == 1, "start: not recording: %s" % self.last_status)

    def stop(self):
        """As macro_tool.py stop: stop, wait until the last frame is written."""
        yield self.status(2)
        while self.last_status['recording']:
            yield self.status()

    def until_replayed(self, quiet=1000, limit=4000000):
        # A status request during a replay could take a replayed frame's reply, so wait
        # until the macro has neither used the flash nor sent a frame for a while, then ask.
        start = self.clocks
        while self.clocks - self.active <= quiet:
            self.check(self.clocks - start < limit, "still replaying after %d clocks" % limit)
            yield self.wait(100)
        yield self.status()
        self.check(not self.last_status['replaying'], "still replaying after %d quiet clocks: %s" %
                   (quiet, self.last_status))

    def restart(self, skip):
        self.skip.next = skip
        self.reset.next = 1
        yield self.wait(3)
        self.reset.next = 0
        yield self.wait(20)
        self.skip.next = 0

    def expected_flash(self, frames):
        """The flash from BASE as the macro should have written it for these frames."""
        return self.stream(frames)

    @staticmethod
    def stream(frames):
        """The frames as the macro stores them: escaped, as on the UART."""
        return b''.join(Escaper(ESC, END).generateEscapedrame(bytes(f)) for f in frames)

    def flash_bytes(self, n):
        return bytes(self.mem.get(BASE + k, 0xFF) for k in range(n))
