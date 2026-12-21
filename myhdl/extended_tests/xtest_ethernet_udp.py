import random
import xtb, xeth
import tb_ethernet as te
from myhdl import block, instance, always, delay, Signal, ResetSignal, intbv, StopSimulation
from interface_axi4s import Axi4sInterface
from component_ethernet_udp import ethernet_udp

# A random mix on GMII: ARP requests for our IP (sometimes several in a row) and for
# others, ARP replies, pings to us of random sizes, pings to other addresses, UDP to our
# port and to others, other ethertypes and frames with a bad FCS. The UDP requests are
# connected to the replies, so each UDP packet to us is sent back; all come from one PC.
# After each the line is idle for its length, as the answers behind it wait that long. The PHY clock is 0.1% slower, equal or
# 0.1% faster than ours. Half the runs also have a burst: a ping of 1472 bytes, then
# three ARP requests right after it, so ARP and echo replies meet at the merge. Each
# ARP request for us, ping to us and UDP packet to us is answered once, each kind in
# order; nothing else is sent.
MAC = [0x02, 0, 0, 0, 0, 1]
IP = [192, 168, 1, 10]
PORT = 4660
PC = [0x10, 0xFF, 0xE0, 0xDC, 0xD2, 0x23]
PC_IP = [192, 168, 1, 1]

def random_frame(rnd):
    peer = [rnd.randint(0, 255) & 0xFE] + [rnd.randint(0, 255) for _ in range(5)]
    peer_ip = [192, 168, 1, rnd.randint(1, 254)]
    other_ip = [192, 168, 1, rnd.choice([11, 9, 100])]
    kind = rnd.choice(['arp', 'arp', 'arp_other', 'arp_reply', 'ping', 'ping', 'ping',
                       'ping_other_ip', 'ping_other_mac', 'udp', 'udp', 'udp', 'udp_other', 'other'])
    if kind == 'arp':
        return te.arp(te.BROADCAST, peer, 1, peer, peer_ip, [0] * 6, IP), 'arp'
    if kind == 'arp_other':
        return te.arp(te.BROADCAST, peer, 1, peer, peer_ip, [0] * 6, other_ip), None
    if kind == 'arp_reply':
        return te.arp(MAC, peer, 2, peer, peer_ip, MAC, IP), None
    size = rnd.choice([0, 1, 56, rnd.randint(0, 300), rnd.randint(1000, 1472)])
    data = [rnd.randint(0, 255) for _ in range(size)]
    ident, seq = rnd.randint(0, 0xFFFF), rnd.randint(0, 0xFFFF)
    if kind == 'ping':
        return te.ping(MAC, peer, peer_ip, IP, ident, seq, data), 'ping'
    if kind == 'ping_other_ip':
        return te.ping(MAC, peer, peer_ip, other_ip, ident, seq, data), None
    if kind == 'ping_other_mac':
        return te.ping(peer, peer, peer_ip, IP, ident, seq, data), None
    if kind == 'udp':
        return te.udp(MAC, PC, PC_IP, IP, 50001, PORT, data or [0xFF]), 'udp'
    if kind == 'udp_other':
        return te.udp(MAC, peer, peer_ip, IP, 50001, PORT ^ (1 << rnd.randint(0, 15)), data), None
    return MAC + peer + [0x88, 0xB5] + [rnd.randint(0, 255) for _ in range(46 + size % 100)], None

def run(seed, pattern, trace):
    rnd = random.Random(seed)
    tc = 2000
    trx = rnd.choice([1998, 2000, 2002])
    mix = [random_frame(rnd) for _ in range(16)]
    burst = set()
    if rnd.random() < 0.5:
        at = rnd.randint(0, len(mix))
        peers = [[0x02, 0x10, 0, 0, 0, n] for n in range(4)]
        mix[at:at] = [(te.ping(MAC, peers[0], [192, 168, 1, 20], IP, 1, 1, [7] * 1472), 'ping')] + \
                     [(te.arp(te.BROADCAST, p, 1, p, [192, 168, 1, 20 + n], [0] * 6, IP), 'arp')
                      for n, p in enumerate(peers[1:], 1)]
        burst = set(range(at, at + 4))
    bad = [rnd.random() < 0.15 and n not in burst for n in range(len(mix))]
    wire = []
    for (f, kind), b in zip(mix, bad):
        c = te.fcs(f)
        if b:
            c[rnd.randint(0, 3)] ^= 1 << rnd.randint(0, 7)
        wire.append(te.with_preamble(f + c, rnd.randint(1, 7)))
    arp_replies = [te.arp_reply_to(f, MAC, IP) for (f, kind), b in zip(mix, bad) if kind == 'arp' and not b]
    echo_replies = [te.echo_reply_to(f, MAC) for (f, kind), b in zip(mix, bad) if kind == 'ping' and not b]
    udp_replies = []
    for (f, kind), b in zip(mix, bad):
        if kind == 'udp' and not b:
            length = (f[38] << 8 | f[39]) - 8
            udp_replies.append(te.udp(PC, MAC, IP, PC_IP, PORT, 50001, f[42:42 + length], ident=0))
    out, idles, problems, counts, done = [], [], [], [0, 0], [False]

    sent = [0]

    def idle():
        f, kind = mix[sent[0]]
        after = len(f) if kind == 'udp' else 0
        sent[0] += 1
        if sent[0] - 1 in burst or rnd.random() < 0.3:
            return 12 + after    # back to back
        return 12 + after + (rnd.randint(1, pattern.gap_max) if rnd.random() < pattern.gap_p else 0)

    @block
    def bench():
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

        @always(delay(tc // 2))
        def clkgen():
            clk.next = not clk

        @instance
        def clkgen_rx():
            yield delay(rnd.randint(0, trx))     # random phase
            while True:
                clk_rx.next = not clk_rx
                yield delay(trx // 2)

        @instance
        def source():
            for _ in range(4):
                yield clk_rx.posedge
            reset_rx.next = 0
            for _ in range(8):
                yield clk_rx.posedge
            yield xeth.gmii_send(clk_rx, rxd, rx_dv, wire, idle)
            for _ in range(8000):
                yield clk_rx.posedge
            done[0] = True

        @instance
        def sink():
            yield xeth.gmii_receive(clk, txd, tx_en, tx_er, out, idles, problems)

        @instance
        def control():
            for _ in range(4):
                yield clk.posedge
            reset.next = 0
            while not done[0]:
                yield clk.posedge
                counts[0] += int(goodFrame)
                counts[1] += int(badFrame)
            raise StopSimulation()
        return dut, clkgen, clkgen_rx, source, sink, control

    tb = bench()
    tb.config_sim(trace=trace)
    tb.run_sim(quiet=1)
    tb.quit_sim()
    name = "ethernet_udp %s seed=%d periods %d/%d" % (pattern, seed, tc, trx)
    if problems:
        xtb.fail("%s: %s" % (name, problems[0]))
    got_arp, got_echo, got_udp = [], [], []
    for n, g in enumerate(out):
        body = g[8:-4]
        if g[:8] != te.with_preamble([]) or te.fcs(body) != g[-4:]:
            xtb.fail("%s: reply %d has a wrong preamble or FCS" % (name, n))
        (got_arp if body[12:14] == [0x08, 0x06] else got_udp if body[23] == 17 else got_echo).append(body)
    for kind, got, expected in (("ARP", got_arp, arp_replies), ("echo", got_echo, echo_replies),
                                ("UDP", got_udp, udp_replies)):
        if len(got) != len(expected):
            xtb.fail("%s: %d %s replies, expected %d" % (name, len(got), kind, len(expected)))
        for n, (g, e) in enumerate(zip(got, expected)):
            if not te.same_reply(g, e):
                k = next((j for j in range(min(len(g), len(e))) if g[j] != e[j]), min(len(g), len(e)))
                xtb.fail("%s: %s reply %d differs at byte %d: got %s, expected %s" % (name, kind, n, k, g[k:k + 6], e[k:k + 6]))
    if counts != [len(mix) - sum(bad), sum(bad)]:
        xtb.fail("%s: goodFrame pulsed %d times and badFrame %d, for %d good and %d bad frames"
                 % (name, counts[0], counts[1], len(mix) - sum(bad), sum(bad)))
    print("ok   %s  %d ARP, %d echo and %d UDP replies" % (name, len(got_arp), len(got_echo), len(got_udp)))

if __name__ == "__main__":
    xtb.main("ethernet_udp", run)
