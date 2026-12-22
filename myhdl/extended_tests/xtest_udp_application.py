import random, struct
import xtb, xeth
import tb_ethernet as te
from myhdl import block, instance, always, always_comb, delay, concat, Signal, ResetSignal, intbv, modbv, StopSimulation
from interface_axi4s import Axi4sInterface
from component_ethernet_udp import ethernet_udp
from component_axi4s_reply_router import axi4s_reply_router
from component_application_test_str import application_test_str

# The AC701 design between GMII and the UART framing: ethernet_udp, the reply router and
# the functions. A PC enumerates over UDP and gets every function's broadcast answers. It
# captures the debug core at 3 (4095 frames of 15 bytes, faster than they can be sent)
# and gets every sample in order. In between, GPIO writes over UDP and over the UART side
# take turns, each answered to its sender, and a ping every 10000 clocks is answered.
MAC = [0x02, 0, 0, 0, 0, 1]
IP = [192, 168, 1, 10]
PORT = 4660
PC = [0x10, 0xFF, 0xE0, 0xDC, 0xD2, 0x23]
PC_IP = [192, 168, 1, 1]
GPI = 0x1A5A
SAMPLES = 4095

def words(*values):
    return list(struct.pack("<%dI" % len(values), *values))

ENUMERATION = [[0xFF], [1, 0xFF, 1], [1, 0xFF] + words(1, 16, 1024) + [0, 0], [3, 0xFF, 1], [3, 0xFF] + words(1, 4, 4096) + [0],
               [5, 0xFF, 2], [7, 0xFF, 3], [7, 0xFF] + words(3, (13 << 16) | 8), [9, 0xFF, 4],
               [9, 0xFF] + words(4, (2 << 16) | 16), [0x0B, 0xFF, 5], [0x0D, 0xFF, 6], [0x0F, 0xFF, 10], [0x0F, 0xFF] + words(10, 0),
               [0x11, 0xFF, 8], [0x11, 0xFF] + words(8, 0, 0, 0), [0x13, 0xFF, 9], [0x13, 0xFF] + words(9, 0)]

def run(seed, pattern, trace):
    rnd = random.Random(seed)
    name = "udp_application seed=%d" % seed
    wire, on_wire, uart, idles, problems = [], [], [], [], []
    udp, pongs, pings = [], [], []

    @block
    def bench():
        clk_rx, clk = Signal(False), Signal(False)
        reset_rx, reset = ResetSignal(1, active=1, isasync=False), ResetSignal(1, active=1, isasync=False)
        rxd, txd = Signal(intbv(0)[8:]), Signal(intbv(0)[8:])
        rx_dv, tx_en, tx_er = Signal(False), Signal(False), Signal(False)
        mac, ip = Signal(intbv(te.reg(MAC))[48:]), Signal(intbv(te.reg(IP))[32:])
        udpPort = Signal(intbv(te.reg([PORT >> 8, PORT & 0xFF]))[16:])
        goodFrame, badFrame = Signal(False), Signal(False)
        udpRequests, udpReplies, uartRequests, uartReplies, requests, replies = [Axi4sInterface(8) for _ in range(6)]
        mdio_in, mdio_out, mdio_t, mdc = Signal(True), Signal(False), Signal(False), Signal(False)
        debug0, gpo, gpi = Signal(modbv(0)[16:]), Signal(intbv(0)[8:]), Signal(intbv(GPI)[13:])
        lcd_data, lcd_e, lcd_rs = Signal(intbv(0)[4:]), Signal(False), Signal(False)
        drp_addr, drp_di, drp_do = Signal(intbv(0)[7:]), Signal(intbv(0)[16:]), Signal(intbv(0)[16:])
        drp_en, drp_we, drp_rdy = Signal(False), Signal(False), Signal(False)
        flash_size = Signal(intbv(0)[32:])
        flash_sck, flash_cs_n, flash_mosi, flash_miso = Signal(False), Signal(True), Signal(False), Signal(False)
        icap_clk, icap_cs_n, icap_rdwr_n = Signal(False), Signal(True), Signal(False)
        icap_i, icap_o = Signal(intbv(0)[32:]), Signal(intbv(0)[32:])
        dna_clk, dna_read, dna_shift, dna_dout = Signal(False), Signal(False), Signal(False), Signal(False)
        usr_access = Signal(intbv(0)[32:])
        macro_skip = Signal(False)
        eth_inst = ethernet_udp(reset_rx, clk_rx, rxd, rx_dv, reset, clk, txd, tx_en, tx_er, mac, ip, udpPort,
                                udpRequests, udpReplies, goodFrame, badFrame)
        router_inst = axi4s_reply_router(reset, clk, uartRequests, udpRequests, requests, replies, uartReplies, udpReplies, 2048)
        app_inst = application_test_str(reset, clk, requests, replies, mdio_in, mdio_out, mdio_t, mdc, debug0, gpo, gpi,
                                        lcd_data, lcd_e, lcd_rs, drp_addr, drp_di, drp_do, drp_en, drp_we, drp_rdy,
                                        flash_size, flash_sck, flash_cs_n, flash_mosi, flash_miso,
                                        icap_clk, icap_cs_n, icap_rdwr_n, icap_i, icap_o, dna_clk, dna_read, dna_shift, dna_dout, usr_access,
                                        macro_skip)

        @always(delay(1000))
        def clkgen():
            clk.next = not clk

        @always(delay(1001))
        def clkgen_rx():
            clk_rx.next = not clk_rx

        @instance
        def line():
            """Sends what is in wire, and a ping every 10000 clocks."""
            for _ in range(5):
                yield clk_rx.posedge
            reset_rx.next = 0
            reset.next = 0
            for _ in range(10):
                yield clk_rx.posedge
            cycle = 0
            while True:
                cycle += 1
                if wire:
                    f = wire.pop(0)
                elif cycle > 10000 * (len(pings) + 1):
                    f = te.ping(MAC, PC, PC_IP, IP, 7, len(pings), [rnd.randint(0, 255) for _ in range(56)])
                    pings.append(f)
                else:
                    yield clk_rx.posedge
                    continue
                yield xeth.gmii_send(clk_rx, rxd, rx_dv, [te.with_preamble(f + te.fcs(f))], lambda: 12)

        @instance
        def sort():
            """Sorts the frames the design sent into UDP payloads and echo replies."""
            while True:
                yield clk.posedge
                while on_wire:
                    g = on_wire.pop(0)
                    body = g[8:-4]
                    if g[:8] != te.with_preamble([]) or te.fcs(body) != g[-4:]:
                        problems.append("a frame has a wrong preamble or FCS")
                    if body[23] == 1:
                        pongs.append(body)
                        continue
                    n = (body[38] << 8 | body[39]) - 8
                    if body != te.udp(PC, MAC, IP, PC_IP, PORT, 50001, body[42:42 + n], ident=0):
                        problems.append("wrong UDP headers: %s" % body[:42])
                    udp.append(body[42:42 + n])

        @instance
        def receive():
            yield xeth.gmii_receive(clk, txd, tx_en, tx_er, on_wire, idles, problems)

        @instance
        def uart_receive():
            cur = []
            while True:
                uartReplies.ready.next = rnd.random() < 0.1
                yield clk.posedge
                if uartReplies.valid and uartReplies.ready:
                    cur.append(int(uartReplies.data))
                    if uartReplies.last:
                        uart.append(cur)
                        cur = []

        def send_udp(payload):
            wire.append(te.udp(MAC, PC, PC_IP, IP, 50001, PORT, payload))

        def send_uart(payload):
            for n, w in enumerate(payload):
                uartRequests.data.next, uartRequests.last.next, uartRequests.valid.next = w, n == len(payload) - 1, 1
                yield clk.posedge
                uartRequests.valid.next = 0
                for _ in range(rnd.randint(0, 20)):
                    yield clk.posedge

        def wait(got, n, what, limit=20000):
            for _ in range(limit):
                if len(got) >= n:
                    return
                yield clk.posedge
            problems.append("%s: %d of %d answers" % (what, len(got), n))
            raise StopSimulation()

        def expect(got, frames, what):
            if got != frames:
                problems.append("%s: got %s, expected %s" % (what, got[:3], frames[:3]))
                raise StopSimulation()
            got.clear()

        def gpio_turns(turns, outputs):
            for _ in range(turns):
                value = rnd.randint(0, 255)
                over_udp = rnd.random() < 0.5
                got = udp if over_udp else uart
                if over_udp:
                    send_udp([7] + words(0xFF, value))
                else:
                    yield send_uart([7] + words(0xFF, value))
                yield wait(got, 1, "GPIO over %s" % ("UDP" if over_udp else "the UART"))
                expect(got, [[7, 0xFF] + words(value, GPI)], "GPIO over %s" % ("UDP" if over_udp else "the UART"))

        @instance
        def pc():
            while reset:
                yield clk.posedge
            send_udp([0xFF])
            yield wait(udp, len(ENUMERATION), "enumeration")
            expect(sorted(udp), sorted(ENUMERATION), "enumeration")
            udp.clear()
            yield gpio_turns(8, 0)
            # MDIO is idle, so the reference and care mask 0 trigger at once
            for command in ([1, 0, 0], [2, 0, 0], [3, 1, 0]):
                send_udp([3] + words(*command) + [0])
            yield wait(udp, SAMPLES, "debug capture", 84 * SAMPLES + 20000)
            header = [f[:14] for f in udp]
            expect(header, [[3, 0xFF] + words(4, SAMPLES, n) for n in range(SAMPLES)], "debug capture")
            udp.clear()
            yield gpio_turns(8, 0)
            for _ in range(3000):
                yield clk.posedge
            if udp or uart:
                problems.append("extra answers: UDP %s, UART %s" % (udp[:3], uart[:3]))
            raise StopSimulation()

        @always_comb
        def loop_debug():
            debug0.next = concat(intbv(0)[8:], gpo)

        return (eth_inst, router_inst, app_inst, clkgen, clkgen_rx, line, sort, receive, uart_receive, pc, loop_debug)

    tb = bench()
    tb.config_sim(trace=trace)
    tb.run_sim(quiet=1)
    tb.quit_sim()
    if problems:
        xtb.fail("%s: %s" % (name, problems[0]))
    expected = [te.echo_reply_to(f, MAC) for f in pings]
    if len(pongs) != len(expected) or not all(te.same_reply(g, e) for g, e in zip(pongs, expected)):
        xtb.fail("%s: %d of %d pings answered, or wrong" % (name, len(pongs), len(expected)))
    print("ok   %s  %d pings, shortest gap %d" % (name, len(pongs), min(idles[1:])))

if __name__ == "__main__":
    # One long scenario; the flow patterns of the harness don't apply
    for seed in range(1, 2):
        run(seed, None, False)
    print("PASS: udp_application, 1 run")
