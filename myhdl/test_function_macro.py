import random, types
from simutil_macro_bench import Bench, MACRO, DUMMY, FLASH
from component_function_flash import OP_RAW

# The start-up macro in a small application (simutil_macro_bench): with an empty flash
# nothing is replayed; start (as macro_tool.py: erase, record), frames of 1 to 600 bytes
# to the dummy function, across pages and with escape bytes, with an ID read of the flash
# and a status between (neither recorded); stop; the flash holds the escaped frames, then
# erased flash; a restart replays them to the dummy with no reply to
# the client; a restart with skip does not; after an erase a restart does not. The flash
# model sees no protocol error.
PAYLOADS = [[1], [2, 3], [4, 5, 6], list(range(256)) * 2 + list(range(88)), [7] * 255, [8] * 256,
            [9] * 257, [0xFF] * 3, [0x13, 0xFF], [0xC0], [0xC0, 0xC0, 3]]
FRAMES = [[DUMMY] + p for p in PAYLOADS]

def script(b):
    yield b.wait(100)
    yield b.until_replayed()
    b.check(b.last_status == dict(recording=0, replaying=0, bytes=0), "empty flash: %s" % b.last_status)
    b.check(b.dummy == [], "empty flash: the dummy got %d frames" % len(b.dummy))
    yield b.start()
    for n, f in enumerate(FRAMES):
        yield b.ask(f, [DUMMY, 0xFF, 0])
        if n == 3:
            yield b.flash(OP_RAW, 0, 3, [0x9F])
            b.check(b.flash_rx == [0x20, 0xBA, 0x19], "flash ID: %s" % b.flash_rx)
            yield b.status()
            b.check(b.last_status['recording'] == 1, "recording: %s" % b.last_status)
    yield b.stop()
    want = b.expected_flash(FRAMES)
    b.check(b.last_status['bytes'] == len(want) and b.last_status['recording'] == 0,
            "after stop: %s, expected %d bytes" % (b.last_status, len(want)))
    got = b.flash_bytes(len(want) + 4)
    b.check(got[:len(want)] == want and got[len(want):] == b'\xff' * 4, "the sector differs from byte %d" %
            next((k for k in range(len(want)) if got[k] != want[k]), len(want)))
    b.dummy.clear()
    n = len(b.replies)
    yield b.restart(0)
    yield b.until_replayed()
    b.check(b.dummy == PAYLOADS, "boot: the dummy got %d frames, %s" % (len(b.dummy), [len(f) for f in b.dummy]))
    b.check(all(r[0] == MACRO for r in b.replies[n:]), "boot: the client got %s" % [bytes(r[:4]).hex() for r in b.replies[n:]])
    b.dummy.clear()
    yield b.restart(1)
    yield b.wait(30000)
    yield b.status()
    b.check(b.dummy == [] and b.last_status['replaying'] == 0, "skip: the dummy got %d frames" % len(b.dummy))
    yield b.erase()
    yield b.restart(0)
    yield b.wait(30000)
    yield b.status()
    b.check(b.dummy == [] and b.last_status['replaying'] == 0, "after erase: the dummy got %d frames" % len(b.dummy))
    b.check(not b.problems, "flash model: %s" % b.problems[:3])

b = Bench(random.Random(1), types.SimpleNamespace(gap_p=0, gap_max=1, ready_p=1, initial_stall=0))
tb = b.bench(script)
tb.config_sim(trace=False)
tb.run_sim(quiet=1)
if b.failure:
    print(b.failure)
    quit(-1)
print("Simulation ended successfully")
