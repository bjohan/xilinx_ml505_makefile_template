import random
import xtb, xeth
from myhdl import block, instance, always, delay, Signal, ResetSignal, intbv, StopSimulation
from component_ethernet_echo import ethernet_echo

# GMII frames from random senders, with good and bad FCS, arrive in the PHY's clock,
# 0.1% slower, equal or 0.1% faster than ours. Each good frame goes back to its sender
# from our MAC, with its ethertype and payload and a new FCS, in order; bad frames are
# dropped. goodFrame and badFrame pulse once per frame.
MAC = [0x02, 0x00, 0x00, 0x00, 0x00, 0x01]

def run(seed, pattern, trace):
    rnd = random.Random(seed)
    tc = 2000
    trx = rnd.choice([1998, 2000, 2002])
    bad = [rnd.random() < 0.3 for _ in range(10)]
    frames = [xeth.random_frame(rnd, 46, rnd.choice([60, 300, 1500]), b) for b in bad]
    replies = []
    for f, b in zip(frames, bad):
        if not b:
            body = f[6:12] + MAC + f[12:-4]
            replies.append(xeth.with_preamble(body + xeth.fcs(body)))
    out, idles, problems, counts, done = [], [], [], [0, 0], [False]

    def idle():
        return 12 + (rnd.randint(1, pattern.gap_max) if rnd.random() < pattern.gap_p else 0)

    @block
    def bench():
        clk_rx, clk = Signal(False), Signal(False)
        reset_rx = ResetSignal(1, active=1, isasync=False)
        reset = ResetSignal(1, active=1, isasync=False)
        rxd, txd = Signal(intbv(0)[8:]), Signal(intbv(0)[8:])
        rx_dv, tx_en, tx_er = Signal(False), Signal(False), Signal(False)
        mac = Signal(intbv(int.from_bytes(bytes(MAC), 'little'))[48:])  # sent lowest byte first
        goodFrame, badFrame = Signal(False), Signal(False)
        dut = ethernet_echo(reset_rx, clk_rx, rxd, rx_dv, reset, clk, txd, tx_en, tx_er, mac, goodFrame, badFrame)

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
            yield xeth.gmii_send(clk_rx, rxd, rx_dv, [xeth.with_preamble(f) for f in frames], idle)
            for _ in range(5000):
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
    name = "ethernet_echo %s seed=%d periods %d/%d" % (pattern, seed, tc, trx)
    if problems:
        xtb.fail("%s: %s" % (name, problems[0]))
    if out != replies:
        n = next(k for k in range(len(replies)) if k >= len(out) or out[k] != replies[k])
        xtb.fail("%s: reply %d is %s, expected %s" % (name, n, out[n][8:24] if n < len(out) else None, replies[n][8:24]))
    if counts != [len(replies), sum(bad)]:
        xtb.fail("%s: goodFrame pulsed %d times and badFrame %d, for %d good and %d bad frames"
                 % (name, counts[0], counts[1], len(replies), sum(bad)))
    if idles[1:] and min(idles[1:]) < 12:
        xtb.fail("%s: only %d idle cycles between replies" % (name, min(idles[1:])))
    print("ok   %s  %d replies" % (name, len(out)))

if __name__ == "__main__":
    xtb.main("ethernet_echo", run)
