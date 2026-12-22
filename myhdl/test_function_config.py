import struct
from myhdl import *
from interface_axi4s import Axi4sInterface, tbTransmitSequence
from component_function_config import function_config
from simutil_icap import icap_model, dna_model, swap, IDCODE, STAT, WBSTAR

# Through models of the port and DNA_PORT: a broadcast (id, usr_access, DNA), a read of
# IDCODE with 3 words of latency and one more word, DESYNC, a read of STAT, then a
# restart at 0x400000 (WBSTAR, IPROG). The output is sometimes not ready.
DNA, USR = 0x1D2C3B4A5968778, 0x5A1C3D7E
SYNC = [0xFFFFFFFF, 0xAA995566, 0x20000000]
DESYNC = [0x30008001, 0x0000000D, 0x20000000, 0x20000000]

def read_reg(reg):
    return SYNC + [0x28000001 | reg << 13, 0x20000000, 0x20000000]

def request(n, words):
    return list(struct.pack("<H", n)) + [b for w in words for b in struct.pack("<I", swap(w))]

@block
def test_function_config():
    clk = Signal(False)
    reset = ResetSignal(0, active=1, isasync=False)
    i, o = Axi4sInterface(8), Axi4sInterface(8)
    icap_clk, icap_cs_n, icap_rdwr_n = Signal(False), Signal(True), Signal(False)
    icap_i, icap_o = Signal(intbv(0)[32:]), Signal(intbv(0)[32:])
    dna_clk, dna_read, dna_shift, dna_dout = Signal(False), Signal(False), Signal(False), Signal(False)
    usr_access = Signal(intbv(USR)[32:])
    regs, reboots, problems, replies = {IDCODE: 0x03636093, STAT: 0x401079FC}, [], [], []
    dut = function_config(reset, clk, i, o, icap_clk, icap_cs_n, icap_rdwr_n, icap_i, icap_o,
                          dna_clk, dna_read, dna_shift, dna_dout, usr_access)
    icap = icap_model(icap_clk, icap_cs_n, icap_rdwr_n, icap_i, icap_o, regs, reboots, problems)
    dna = dna_model(dna_clk, dna_read, dna_shift, dna_dout, DNA)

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
    def gen_reset():
        reset.next = 1
        for n in range(3):
            yield clk.posedge
        reset.next = 0

    def check(cond, msg):
        if not cond:
            print(msg)
            quit(-1)

    def ask(f, answers=1):
        n = len(replies)
        yield tbTransmitSequence(clk, i, f, [int(k == len(f) - 1) for k in range(len(f))], [0] * len(f))
        while len(replies) < n + answers:
            yield clk.posedge

    def words(reply):
        return [swap(w) for w in struct.unpack("<%dI" % ((len(reply) - 1) // 4), bytes(reply[1:]))]

    @instance
    def control():
        yield reset.negedge
        yield ask([0xFF], 2)
        check(replies[0] == [8], "broadcast answered with %s, expected [8]" % replies[0])
        check(replies[1] == list(struct.pack("<IIII", 8, USR, DNA & 0xFFFFFFFF, DNA >> 32)),
              "then %s, expected id, usr_access and DNA" % [hex(b) for b in replies[1]])
        yield ask(request(5, read_reg(IDCODE)))
        check(replies[-1][0] == 0 and words(replies[-1]) == [0, 0, 0, 0x03636093, 0], "IDCODE read gave %s" % [hex(w) for w in words(replies[-1])])
        yield ask(request(0, DESYNC))
        check(replies[-1] == [0], "DESYNC gave %s" % replies[-1])
        yield ask(request(4, read_reg(STAT)))
        check(words(replies[-1])[3] == 0x401079FC, "STAT read gave %s" % [hex(w) for w in words(replies[-1])])
        yield ask(request(0, DESYNC))
        yield ask(request(0, SYNC + [0x30020001, 0x400000, 0x30008001, 0x0000000F, 0x20000000]))
        for n in range(100):
            yield clk.posedge
        check(reboots == [0x400000], "restarts: %s, expected one at 400000" % reboots)
        yield ask(request(0, [1, 2]) + [7, 7])      # a part word is dropped
        check(not problems, "port model: %s" % problems[:3])
        raise StopSimulation("Simulation ended successfully")

    @instance
    def read():
        cur, n = [], 0
        while True:
            n += 1
            o.ready.next = n % 5 != 0
            yield clk.posedge
            if o.valid and o.ready:
                cur.append(int(o.data))
                if o.last:
                    replies.append(cur)
                    cur = []

    return clkgen, gen_reset, monitor, dut, icap, dna, control, read

tb = test_function_config()
tb.config_sim(trace=True)
tb.run_sim()
