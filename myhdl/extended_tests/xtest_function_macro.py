import random
import xtb
from simutil_macro_bench import Bench, MACRO, DUMMY, FLASH, BASE
from component_function_flash import OP_RAW, OP_READ

# The start-up macro in a small application (simutil_macro_bench), with random frames of
# 1 to 400 bytes to the dummy function (sometimes slow; frames starting with EE get no
# reply), frames to an address with no function (they come back), and, not recorded,
# flash ID reads, flash reads of what is written so far (the flash is shared with the
# macro) and status requests. After stop the flash holds the escaped frames, then erased
# flash; a restart sends the recorded frames to the dummy again in order, and
# nothing reaches the client; a restart with skip sends nothing. The flash model sees no
# protocol error.
def run(seed, pattern, trace):
    rnd = random.Random(seed)
    b = Bench(rnd, pattern, dummy_ready=rnd.choice([1.0, 0.5, 0.2]))
    name = "function_macro %s seed=%d" % (pattern, seed)

    def script(b):
        yield b.wait(100)
        yield b.until_replayed()
        yield b.start()
        sent = []
        for _ in range(rnd.randint(3, 12)):
            r = rnd.random()
            if r < 0.6:
                p = [rnd.randrange(256) for _ in range(rnd.randint(1, 400))]
                if p[0] == 0xEE:
                    p[0] = 0
                f = [DUMMY] + p
                yield b.ask(f, [DUMMY, 0xFF, 0])
            elif r < 0.7:
                f = [DUMMY, 0xEE] + [rnd.randrange(256) for _ in range(rnd.randint(0, 20))]
                n = len(b.dummy)
                yield b.send(f)
                for _ in range(40000):
                    if len(b.dummy) > n:
                        break
                    yield b.wait(10)
                b.check(len(b.dummy) > n, "%s: the dummy did not get %s within 400000 clocks" % (name, bytes(f[:4]).hex()))
            elif r < 0.8:
                f = [0x21] + [rnd.randrange(256) for _ in range(rnd.randint(0, 30))]
                yield b.ask(f, f)
            elif r < 0.9:
                if rnd.random() < 0.5:
                    yield b.flash(OP_RAW, 0, 3, [0x9F])
                    b.check(b.flash_rx == [0x20, 0xBA, 0x19], "%s: flash ID %s" % (name, b.flash_rx))
                else:
                    n = rnd.randint(1, 300)
                    yield b.flash(OP_READ, BASE, n)
                    done = b.flash_bytes(n)
                    b.check(bytes(b.flash_rx) == done, "%s: a flash read while recording gave %s, the flash has %s" %
                            (name, bytes(b.flash_rx[:8]).hex(), done[:8].hex()))
                continue
            else:
                yield b.status()
                b.check(b.last_status['recording'] == 1, "%s: not recording: %s" % (name, b.last_status))
                continue
            sent.append(f)
        yield b.stop()
        st = b.last_status
        kept, used = sent, len(Bench.stream(sent))
        b.summary = None
        b.check(st['bytes'] == used and st['recording'] == 0,
                "%s: after stop %s, expected %d bytes" % (name, st, used))
        want = b.expected_flash(kept) + b'\xff' * 16
        got = b.flash_bytes(len(want))
        b.check(got == want, "%s: the flash differs from byte %d" %
                (name, next((k for k in range(len(want)) if got[k] != want[k]), len(want))))
        wanted = [f[1:] for f in kept if f[0] == DUMMY]
        for skip in rnd.sample([0, 1], 2):
            b.dummy.clear()
            n = len(b.replies)
            yield b.restart(skip)
            yield b.until_replayed()
            expect = [] if skip else wanted
            b.check(b.dummy == expect, "%s: restart (skip %d) sent %d frames to the dummy, expected %d" %
                    (name, skip, len(b.dummy), len(expect)))
            b.check(all(r[0] == MACRO for r in b.replies[n:]), "%s: restart: the client got %s" %
                    (name, [bytes(r[:4]).hex() for r in b.replies[n:] if r[0] != MACRO][:3]))
        b.summary = "%d frames, %d bytes" % (len(kept), used)
        b.check(not b.problems, "%s: flash model: %s" % (name, b.problems[:3]))

    tb = b.bench(script)
    tb.config_sim(trace=trace)
    tb.run_sim(quiet=1)
    tb.quit_sim()
    if b.failure:
        xtb.fail(b.failure)
    print("ok   %-70s %s" % (name, b.summary))

if __name__ == "__main__":
    xtb.main("function_macro", run)
