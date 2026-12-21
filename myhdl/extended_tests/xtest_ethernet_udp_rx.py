import random
import xtb
import tb_ethernet as te
from myhdl import block, always_comb, Signal, intbv
from interface_axi4s import Axi4sInterface
from component_axi4s_head_unpacker import axi4s_head_unpacker
from component_axi4s_switch import axi4s_switch
from component_axi4s_drop import axi4s_drop
from component_ethernet_udp_rx import ethernet_udp_rx

# Whole frames go through the header unpacker, as in the design: UDP to us with 1 to 1472
# payload bytes, mixed with frames that differ from that in one way. Only the payloads
# for us come out, and the sender outputs are right during each of them.
MAC = [0x02, 0, 0, 0, 0, 1]
IP = [192, 168, 1, 10]
PORT = 4660

@block
def receiver(reset, clk, i, o, srcMac, srcIp, srcPort):
    tail, ours, others = Axi4sInterface(8), Axi4sInterface(8), Axi4sInterface(8)
    hdr = Signal(intbv(0)[8 * 44:])
    hdrValid, take, match, noMatch = [Signal(False) for _ in range(4)]
    hdrReady = Signal(True)
    words = Signal(intbv(0)[16:])
    mac, ip = Signal(intbv(te.reg(MAC))[48:]), Signal(intbv(te.reg(IP))[32:])
    udpPort = Signal(intbv(te.reg([PORT >> 8, PORT & 0xFF]))[16:])
    head_inst = axi4s_head_unpacker(reset, clk, i, tail, hdr, hdrValid, hdrReady, words)
    switch_inst = axi4s_switch(reset, clk, tail, ours, others, match, noMatch)
    drop_inst = axi4s_drop(others)
    rx_inst = ethernet_udp_rx(reset, clk, hdr, take, match, ours, o, srcMac, srcIp, srcPort, mac, ip, udpPort)

    @always_comb
    def comb():
        take.next = hdrValid and hdrReady
        noMatch.next = not match
    return head_inst, switch_inst, drop_inst, rx_inst, comb

def random_frame(rnd):
    """A frame, and its payload if it is for us."""
    peer = [rnd.randint(0, 255) & 0xFE] + [rnd.randint(0, 255) for _ in range(5)]
    peer_ip = [rnd.randint(0, 255) for _ in range(4)]
    size = rnd.choice([1, 2, 3, 4, 17, 18, 19, rnd.randint(1, 60), rnd.randint(1, 60), rnd.randint(1, 1472)])
    data = [rnd.randint(0, 255) for _ in range(size)]
    frame = te.udp(MAC, peer, peer_ip, IP, rnd.randint(0, 0xFFFF), PORT, data)
    if rnd.random() < 0.6:
        return frame, data
    if rnd.random() < 0.1:
        return te.udp(MAC, peer, peer_ip, IP, 1, PORT, []), None
    # one wrong bit in the MAC, ethertype, version, fragment fields, protocol, IP or port
    at = rnd.choice([rnd.randint(0, 5), 12, 13, 14, 20, 21, 23, rnd.randint(30, 33), 36, 37])
    bit = rnd.randint(0, 5) if at == 20 else rnd.randint(0, 7)
    frame[at] ^= 1 << bit
    return frame, None

def run(seed, pattern, trace):
    rnd = random.Random(seed)
    mix = [random_frame(rnd) for _ in range(25)] + [(te.udp(MAC, [2] * 6, [10, 0, 0, 1], IP, 7, PORT, [0xFF]), [0xFF])]
    ours = [f for f, data in mix if data is not None]
    srcMac, srcIp, srcPort = Signal(intbv(0)[48:]), Signal(intbv(0)[32:]), Signal(intbv(0)[16:])

    def check_word(port, frame, word):
        if frame < len(ours):
            f = ours[frame]
            if [int(srcMac), int(srcIp), int(srcPort)] != [te.reg(f[6:12]), te.reg(f[26:30]), te.reg(f[34:36])]:
                return "wrong sender: MAC %012X, IP %08X, port %04X" % (srcMac, srcIp, srcPort)

    xtb.run_stream("ethernet_udp_rx", receiver, lambda reset, clk, i, o: (reset, clk, i, o, srcMac, srcIp, srcPort),
                   [f for f, data in mix], [data for f, data in mix if data is not None], pattern, seed,
                   bubbles_per_frame=10**6, check_word=check_word, trace=trace)   # the headers leave gaps

xtb.main("ethernet_udp_rx", run)
