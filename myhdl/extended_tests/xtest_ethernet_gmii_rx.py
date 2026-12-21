import random
import xtb, xeth
from myhdl import block, instance, always, delay, Signal, ResetSignal, intbv, StopSimulation
from interface_axi4s import Axi4sInterface
from component_ethernet_gmii_rx import ethernet_gmii_rx

# GMII frames with good and bad FCS and 1 to 7 preamble bytes arrive in the PHY's
# clock, 0.1% slower, equal or 0.1% faster than ours. Good frames come out in order
# without preamble and FCS, and badFrame pulses once for each bad one. With the output
# always ready no frame is lost; otherwise frames may be dropped whole.
def run(seed, pattern, trace):
    rnd = random.Random(seed)
    tc = 2000
    trx = rnd.choice([1998, 2000, 2002])
    bad = [rnd.random() < 0.3 for _ in range(12)]
    frames = [xeth.random_frame(rnd, 46, rnd.choice([60, 300, 1500]), b) for b in bad]
    gmii = [xeth.with_preamble(f, rnd.randint(1, 7)) for f in frames]
    good = [f[:-4] for f, b in zip(frames, bad) if not b]
    out, bads, done = [], [0], [False]

    def idle():
        return 12 + (rnd.randint(1, pattern.gap_max) if rnd.random() < pattern.gap_p else 0)

    @block
    def bench():
        clk_rx, clk = Signal(False), Signal(False)
        reset_rx = ResetSignal(1, active=1, isasync=False)
        reset = ResetSignal(1, active=1, isasync=False)
        rxd, rx_dv = Signal(intbv(0)[8:]), Signal(False)
        o = Axi4sInterface(8)
        packetLength, badFrame = Signal(intbv(0)[16:]), Signal(False)
        dut = ethernet_gmii_rx(reset_rx, clk_rx, rxd, rx_dv, reset, clk, o, packetLength, badFrame)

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
            yield xeth.gmii_send(clk_rx, rxd, rx_dv, gmii, idle)
            for _ in range(5000):
                yield clk_rx.posedge
            done[0] = True

        @instance
        def sink():
            cur = []
            for _ in range(4):
                yield clk.posedge
            reset.next = 0
            for _ in range(pattern.initial_stall):
                yield clk.posedge
            while not done[0]:
                o.ready.next = rnd.random() < pattern.ready_p
                yield clk.posedge
                bads[0] += int(badFrame)
                if o.valid and o.ready:
                    cur.append(int(o.data))
                    if o.last:
                        out.append(cur)
                        cur = []
            raise StopSimulation()
        return dut, clkgen, clkgen_rx, source, sink

    tb = bench()
    tb.config_sim(trace=trace)
    tb.run_sim(quiet=1)
    tb.quit_sim()
    name = "ethernet_gmii_rx %s seed=%d periods %d/%d" % (pattern, seed, tc, trx)
    k = 0
    for n, f in enumerate(out):
        while k < len(good) and good[k] != f:
            k += 1
        if k == len(good):
            xtb.fail("%s: output frame %d is not a good input frame in order: %s" % (name, n, f[:8]))
        k += 1
    if pattern.ready_p == 1 and len(out) != len(good):
        xtb.fail("%s: %d of %d good frames came out with the output always ready" % (name, len(out), len(good)))
    if bads[0] != sum(bad):
        xtb.fail("%s: badFrame pulsed %d times for %d bad frames" % (name, bads[0], sum(bad)))
    print("ok   %s  %d of %d good frames out" % (name, len(out), len(good)))

if __name__ == "__main__":
    xtb.main("ethernet_gmii_rx", run)
