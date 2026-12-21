from myhdl import *
from interface_axi4s import Axi4sInterface
from component_ethernet_udp import ethernet_udp
import tb_ethernet as te

# On GMII: an ARP request for our IP, a ping to us, a UDP packet of 4 bytes to port 4660,
# one to port 4661, an ARP request for another IP and a second ping. The UDP requests are
# connected to the replies. Out come the ARP reply, the first echo reply, the UDP payload
# sent back and the second echo reply, with preamble and FCS, and nothing else.
MAC = [0x02, 0, 0, 0, 0, 1]
IP = [192, 168, 1, 10]
PC = [0x10, 0xFF, 0xE0, 0xDC, 0xD2, 0x23]
PC_IP = [192, 168, 1, 1]
PORT = 4660
frames = [te.arp(te.BROADCAST, PC, 1, PC, PC_IP, [0] * 6, IP),
          te.ping(MAC, PC, PC_IP, IP, 0x0BAD, 1, list(range(56))),
          te.udp(MAC, PC, PC_IP, IP, 50001, PORT, [1, 2, 3, 4]),
          te.udp(MAC, PC, PC_IP, IP, 50001, PORT + 1, [5, 6, 7, 8]),
          te.arp(te.BROADCAST, PC, 1, PC, PC_IP, [0] * 6, [192, 168, 1, 11]),
          te.ping(MAC, PC, PC_IP, IP, 0x0BAD, 2, list(range(100)))]
replies = [te.arp_reply_to(frames[0], MAC, IP), te.echo_reply_to(frames[1], MAC),
           te.udp(PC, MAC, IP, PC_IP, PORT, 50001, [1, 2, 3, 4], ident=0), te.echo_reply_to(frames[5], MAC)]

@block
def test_ethernet_udp():
    clk_rx, clk = Signal(False), Signal(False)
    reset_rx = ResetSignal(1, active=1, isasync=False)
    reset = ResetSignal(1, active=1, isasync=False)
    rxd, txd = Signal(intbv(0)[8:]), Signal(intbv(0)[8:])
    rx_dv, tx_en, tx_er = Signal(False), Signal(False), Signal(False)
    mac, ip = Signal(intbv(te.reg(MAC))[48:]), Signal(intbv(te.reg(IP))[32:])
    udpPort = Signal(intbv(te.reg([PORT >> 8, PORT & 0xFF]))[16:])
    loop = Axi4sInterface(8)
    goodFrame, badFrame = Signal(False), Signal(False)
    dut = ethernet_udp(reset_rx, clk_rx, rxd, rx_dv, reset, clk, txd, tx_en, tx_er, mac, ip, udpPort, loop, loop, goodFrame, badFrame)
    got = []

    @always(delay(501))
    def clkgen():
        clk.next = not clk

    @always(delay(500))
    def clkgen_rx():
        clk_rx.next = not clk_rx

    @instance
    def monitor():
        for n in range(3000):
            yield clk.posedge
        print("Simulation did not end successfully; %d of %d replies" % (len(got), len(replies)))
        quit(-1)

    @instance
    def write():
        for n in range(3):
            yield clk_rx.posedge
        reset_rx.next = 0
        for n in range(5):
            yield clk_rx.posedge
        for f in frames:
            for w in te.with_preamble(f + te.fcs(f)):
                rxd.next, rx_dv.next = w, 1
                yield clk_rx.posedge
            rx_dv.next = 0
            for n in range(12):
                yield clk_rx.posedge

    @instance
    def read():
        for n in range(3):
            yield clk.posedge
        reset.next = 0
        cur = []
        while len(got) < len(replies):
            yield clk.posedge
            if tx_er:
                print("tx_er is high")
                quit(-1)
            if tx_en:
                cur.append(int(txd))
            elif cur:
                got.append(cur)
                cur = []
        for n, (g, e) in enumerate(zip(got, replies)):
            if g[:8] != te.with_preamble([])[:8] or te.fcs(g[8:-4]) != g[-4:]:
                print("reply %d has a wrong preamble or FCS" % n)
                quit(-1)
            if not te.same_reply(g[8:-4], e):
                k = next((j for j in range(min(len(g) - 12, len(e))) if g[8 + j] != e[j]), min(len(g) - 12, len(e)))
                print("reply %d differs at byte %d: got %s, expected %s" % (n, k, g[8 + k:14 + k], e[k:k + 6]))
                quit(-1)
        for n in range(300):
            yield clk.posedge
            if tx_en:
                print("an extra frame was sent")
                quit(-1)
        raise StopSimulation("Simulation ended successfully")

    return dut, clkgen, clkgen_rx, monitor, write, read

tb = test_ethernet_udp()
tb.config_sim(trace=True)
tb.run_sim()
