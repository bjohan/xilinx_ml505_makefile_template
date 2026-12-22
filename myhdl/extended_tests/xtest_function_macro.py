import random
import xtb
from simutil_macro_bench import Bench, MACRO, DUMMY, FLASH, BASE

# The start-up macro in a small application (simutil_macro_bench), with random frames of
# 1 to 400 bytes to the dummy function (sometimes slow; frames starting with EE get no
# reply), frames to an address with no function (they come back), and, not recorded,
# flash ID reads, status requests and broadcasts-free requests to the macro. Some runs
# use a small sector that fills up: the frames before the first that does not fit are
# kept. After stop the sector holds the header and the escaped frames; a replay and a restart send the recorded
# frames to the dummy again in order, nothing reaches the client, timeouts count the EE
# frames; the extended address register keeps the client's value; the flash model sees
# no protocol error.
def run(seed, pattern, trace):
    rnd = random.Random(seed)
    sector = rnd.choice([0x10000, 0x10000, 1024, 2048])
    b = Bench(rnd, pattern, sector=sector, timeout=3000, dummy_ready=rnd.choice([1.0, 0.5, 0.2]))
    name = "function_macro %s seed=%d sector=%d" % (pattern, seed, sector)

    def script(b):
        yield b.wait(100)
        yield b.until_replayed()
        ext = rnd.choice([0, 1])
        if ext:
            yield b.ask([FLASH, 0, 0, 0x06], [FLASH, 0xFF, 0])
            yield b.ask([FLASH, 0, 0, 0xC5, 1], [FLASH, 0xFF, 0])
        yield b.ask([MACRO, 1], [MACRO, 0xFF, 0])
        sent, room = [], b.sector - 256
        for _ in range(rnd.randint(3, 12) if b.sector == 0x10000 else rnd.randint(8, 16)):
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
                while len(b.dummy) == n:
                    yield b.wait(10)
            elif r < 0.8:
                f = [0x21] + [rnd.randrange(256) for _ in range(rnd.randint(0, 30))]
                yield b.ask(f, f)
            elif r < 0.9:
                yield b.ask([FLASH, 3, 0, 0x9F], [FLASH, 0xFF, 0, 0x20, 0xBA, 0x19])
                continue
            else:
                yield b.status()
                b.check(b.last_status['recording'] == 1, "%s: not recording: %s" % (name, b.last_status))
                continue
            sent.append(f)
        yield b.ask([MACRO, 2], [MACRO, 0xFF, 0])
        kept, used = [], 0
        b.summary = None
        for f in sent:
            need = len(Bench.stream([f]))
            if used + need > room:
                break
            kept.append(f)
            used += need
        yield b.status()
        st = b.last_status
        b.check(st['frames'] == len(kept) and st['stored'] == 1 and st['full'] == (len(kept) < len(sent)),
                "%s: after stop %s, %d of %d frames should fit" % (name, st, len(kept), len(sent)))
        want = b.expected_flash(kept)
        got = b.flash_bytes(min(len(want) + 16, sector))
        b.check(got[:len(want)] == want, "%s: the sector differs from byte %d" %
                (name, next((k for k in range(len(want)) if got[k] != want[k]), len(want))))
        wanted = [f[1:] for f in kept if f[0] == DUMMY]
        silent = sum(1 for f in kept if f[0] == DUMMY and f[1] == 0xEE)
        for how in rnd.sample(["replay", "restart"], 2):
            b.dummy.clear()
            n = len(b.replies)
            if how == "replay":
                yield b.ask([MACRO, 5], [MACRO, 0xFF, 0])
            else:
                yield b.restart(0)
            yield b.until_replayed()
            b.check(b.dummy == wanted, "%s: %s sent %d frames to the dummy, expected %d" % (name, how, len(b.dummy), len(wanted)))
            b.check(all(r[0] == MACRO for r in b.replies[n:]), "%s: %s: the client got %s" %
                    (name, how, [bytes(r[:4]).hex() for r in b.replies[n:] if r[0] != MACRO][:3]))
            b.check(b.last_status['timeouts'] == silent and b.last_status['bad'] == 0,
                    "%s: %s: %s, %d timeouts expected" % (name, how, b.last_status, silent))
        b.summary = "%d of %d frames kept%s" % (len(kept), len(sent), ", sector full" if len(kept) < len(sent) else "")
        yield b.ask([FLASH, 1, 0, 0xC8], [FLASH, 0xFF, 0, ext])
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
