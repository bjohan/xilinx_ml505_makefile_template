import random, types
from simutil_macro_bench import Bench, MACRO, DUMMY, FLASH

# The start-up macro in a small application (simutil_macro_bench): with an empty flash
# nothing is replayed; the extended address register is set to 1 by the client; start,
# frames of 1 to 600 bytes to the dummy function, across pages, with an ID read of the
# flash and a status between (neither recorded); stop; the sector holds the header and
# the escaped frames; a replay sends the frames to the dummy again with no reply to the client;
# the extended address register is still 1; a restart replays them; a restart with skip
# does not; after erase a restart does not. The flash model sees no protocol error.
PAYLOADS = [[1], [2, 3], [4, 5, 6], list(range(256)) * 2 + list(range(88)), [7] * 255, [8] * 256,
            [9] * 257, [0xFF] * 3, [0x13, 0xFF]]
FRAMES = [[DUMMY] + p for p in PAYLOADS]

def script(b):
    yield b.wait(100)
    yield b.until_replayed()
    b.check(b.last_status['stored'] == 0 and b.last_status['replaying'] == 0, "empty flash: %s" % b.last_status)
    b.check(b.dummy == [], "empty flash: the dummy got %d frames" % len(b.dummy))
    yield b.ask([FLASH, 0, 0, 0x06], [FLASH, 0xFF, 0])
    yield b.ask([FLASH, 0, 0, 0xC5, 1], [FLASH, 0xFF, 0])
    yield b.ask([MACRO, 1], [MACRO, 0xFF, 0])
    for n, f in enumerate(FRAMES):
        yield b.ask(f, [DUMMY, 0xFF, 0])
        if n == 3:
            yield b.ask([FLASH, 3, 0, 0x9F], [FLASH, 0xFF, 0, 0x20, 0xBA, 0x19])
            yield b.status()
            b.check(b.last_status['recording'] == 1, "recording: %s" % b.last_status)
    yield b.ask([MACRO, 2], [MACRO, 0xFF, 0])
    yield b.status()
    want = b.expected_flash(FRAMES)
    b.check(b.last_status['frames'] == len(FRAMES) and b.last_status['stored'] == 1 and
            b.last_status['bytes'] == len(want) - 256, "after stop: %s" % b.last_status)
    got = b.flash_bytes(len(want) + 4)
    b.check(got[:len(want)] == want and got[len(want):] == b'\xff' * 4,
            "the sector: %s, expected %s" % (got[:16].hex(), want[:16].hex()))
    b.dummy.clear()
    n = len(b.replies)
    yield b.ask([MACRO, 5], [MACRO, 0xFF, 0])
    yield b.until_replayed()
    b.check(b.dummy == PAYLOADS, "replay: the dummy got %d frames, %s" % (len(b.dummy), [len(f) for f in b.dummy]))
    b.check(all(r[0] == MACRO for r in b.replies[n:]), "replay: the client got %s" % [bytes(r[:4]).hex() for r in b.replies[n:]])
    b.check(b.last_status['timeouts'] == 0 and b.last_status['bad'] == 0, "replay: %s" % b.last_status)
    yield b.ask([FLASH, 1, 0, 0xC8], [FLASH, 0xFF, 0, 1])
    b.dummy.clear()
    yield b.restart(0)
    yield b.until_replayed()
    b.check(b.dummy == PAYLOADS, "boot: the dummy got %d frames" % len(b.dummy))
    b.dummy.clear()
    yield b.restart(1)
    yield b.wait(30000)
    yield b.status()
    b.check(b.dummy == [] and b.last_status['replaying'] == 0, "skip: the dummy got %d frames" % len(b.dummy))
    yield b.ask([MACRO, 4], [MACRO, 0xFF, 0])
    yield b.restart(0)
    yield b.wait(30000)
    yield b.status()
    b.check(b.dummy == [] and b.last_status['stored'] == 0, "after erase: %d frames, %s" % (len(b.dummy), b.last_status))
    b.check(not b.problems, "flash model: %s" % b.problems[:3])

b = Bench(random.Random(1), types.SimpleNamespace(gap_p=0, gap_max=1, ready_p=1, initial_stall=0))
tb = b.bench(script)
tb.config_sim(trace=False)
tb.run_sim(quiet=1)
if b.failure:
    print(b.failure)
    quit(-1)
print("Simulation ended successfully")
