import sys
import time
from functions.udp import UdpFunctionInterface
from functions.spi_flash import SpiFlash
from functions.flash import Flash

USAGE = """Reads and writes the board's SPI flash over UDP. Addresses and sizes may be hex (0x...).
-t seconds first waits that long for each reply (default 1; longer for a simulation).
  flash_tool.py host id
  flash_tool.py host read address size file
  flash_tool.py host write address file      erases, writes and verifies; for a .bit file
                                             only the bitstream after its header is written
  flash_tool.py host verify address file
  flash_tool.py host erase address size      whole 64 KB sectors"""

def image(path):
    """The bytes of a file; for a .bit file the bitstream after the header."""
    data = open(path, "rb").read()
    if not path.endswith(".bit"):
        return data
    # Header: a 13-byte preamble, then fields a (design), b (part), c (date), d (time)
    # with 16-bit lengths, then e with a 32-bit length and the bitstream
    p = 13
    while data[p] != ord('e'):
        p += 3 + int.from_bytes(data[p + 1:p + 3], "big")
    n = int.from_bytes(data[p + 1:p + 5], "big")
    if p + 5 + n != len(data):
        raise ValueError("%s: the bitstream length in the header does not match the file" % path)
    return data[p + 5:]

def progress(what):
    t0 = time.time()
    def show(done, total):
        print("\r%s: %d of %d, %.0f s" % (what, done, total, time.time() - t0), end="", flush=True)
        if done == total:
            print()
    return show

def verify(flash, a, data):
    got = flash.read(a, len(data), progress("Verifying"))
    bad = [n for n in range(len(data)) if got[n] != data[n]]
    if bad:
        print("%d bytes differ, the first at %X: %02X, expected %02X" % (len(bad), a + bad[0], got[bad[0]], data[bad[0]]))
        return False
    print("%d bytes at %X match" % (len(data), a))
    return True

argv, timeout = sys.argv[1:], 1
if argv[:1] == ["-t"] and len(argv) > 1:
    timeout, argv = float(argv[1]), argv[2:]
if len(argv) < 2:
    sys.exit(USAGE)
host, cmd, args = argv[0], argv[1], argv[2:]
iface = UdpFunctionInterface(host, timeout=max(2, timeout))
ok, flashes = True, []
try:
    flashes = [f for f in iface.frameMapper.functionMap.values() if isinstance(f, (Flash, SpiFlash))]
    if not flashes:
        sys.exit("%s has no SPI flash function" % host)
    flash = flashes[0]
    flash.timeout = timeout
    if not flash.size:
        sys.exit("%s has no SPI flash connected" % host)
    if cmd == "id" and not args:
        print("ID %s, %d bytes (%d MB)" % (flash.id().hex(), flash.size, flash.size >> 20))
    elif cmd == "read" and len(args) == 3:
        a, n = int(args[0], 0), int(args[1], 0)
        open(args[2], "wb").write(flash.read(a, n, progress("Reading")))
    elif cmd == "write" and len(args) == 2:
        a, data = int(args[0], 0), image(args[1])
        flash.erase(a, len(data), progress("Erasing sectors"))
        flash.write(a, data, progress("Writing"))
        ok = verify(flash, a, data)
    elif cmd == "verify" and len(args) == 2:
        ok = verify(flash, int(args[0], 0), image(args[1]))
    elif cmd == "erase" and len(args) == 2:
        flash.erase(int(args[0], 0), int(args[1], 0), progress("Erasing sectors"))
    else:
        sys.exit(USAGE)
finally:
    if flashes and flashes[0].retries:
        print("%d groups of requests were sent again, as replies did not come" % flashes[0].retries)
    iface.stop()
sys.exit(0 if ok else 1)
