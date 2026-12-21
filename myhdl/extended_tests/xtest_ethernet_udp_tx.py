import random
import xtb
import tb_ethernet as te
from myhdl import Signal, intbv
from component_ethernet_udp_tx import ethernet_udp_tx

# Payloads of 1 to 1472 bytes, many of them short, to a random address in each run. Every
# packet comes out with the right headers and checksum. The addresses favour 0 and 255,
# where the checksum carries most.
def run(seed, pattern, trace):
    rnd = random.Random(seed)
    def address():
        return [rnd.choice([0, 255, rnd.randint(0, 255)]) for _ in range(4)]
    my_ip, dst_ip = address(), address()
    my_port, port = rnd.randint(0, 0xFFFF), rnd.randint(0, 0xFFFF)
    frames = xtb.random_frames(rnd, 40, max_len=40)
    frames += [[rnd.randint(0, 255) for _ in range(n)] for n in (1472, rnd.randint(1, 1472), 227, 228, 229)]
    rnd.shuffle(frames)
    expected = [te.udp([0] * 6, [0] * 6, my_ip, dst_ip, my_port, port, f, ident=0)[12:42 + len(f)] for f in frames]
    ip, dstIp = Signal(intbv(te.reg(my_ip))[32:]), Signal(intbv(te.reg(dst_ip))[32:])
    srcPort = Signal(intbv(te.reg([my_port >> 8, my_port & 0xFF]))[16:])
    dstPort = Signal(intbv(te.reg([port >> 8, port & 0xFF]))[16:])
    xtb.run_stream("ethernet_udp_tx", ethernet_udp_tx,
                   lambda reset, clk, i, o: (reset, clk, i, o, ip, srcPort, dstIp, dstPort),
                   frames, expected, pattern, seed, bubbles_per_frame=10**6, trace=trace,
                   info="%s -> %s" % ('.'.join(map(str, my_ip)), '.'.join(map(str, dst_ip))))

xtb.main("ethernet_udp_tx", run)
