import sys
from functions.udp import UdpFunctionInterface
from functions.macro import Macro
from functions.flash import Flash

USAGE = """Records the requests sent to the board into its flash; they are replayed at every
boot or reset, unless the C button is held while the board starts.
  macro_tool.py host start [sectors]   erases 64 KB sectors for the recording (default 1),
                                       then records from now on
  macro_tool.py host stop              stops recording
  macro_tool.py host status
  macro_tool.py host show              lists the recorded frames
  macro_tool.py host erase [sectors]   erases the recording
To replay now, press the reset button."""
SHOW_LIMIT = 16 * Macro.SECTOR          # show reads at most this much

if not 3 <= len(sys.argv) <= 4:
    sys.exit(USAGE)
host, cmd = sys.argv[1:3]
sectors = int(sys.argv[3]) if len(sys.argv) == 4 else 1
iface = UdpFunctionInterface(host, timeout=2)
try:
    functions = iface.frameMapper.functionMap.values()
    macros = [f for f in functions if isinstance(f, Macro)]
    flashes = [f for f in functions if isinstance(f, Flash)]
    if not macros:
        sys.exit("%s has no start-up macro function" % host)
    if not flashes:
        sys.exit("%s has no flash function with read, write and erase" % host)
    macro, flash = macros[0], flashes[0]
    if not macro.base:
        sys.exit("%s has no flash for the start-up macro" % host)
    if cmd == "start":
        flash.erase(macro.base, sectors * Macro.SECTOR)
        s = macro.record()
        if not s['recording']:
            sys.exit("the macro did not start recording: %s" % Macro.describe(s))
        print(Macro.describe(s))
    elif cmd == "stop":
        print(Macro.describe(macro.stop()))
    elif cmd == "status":
        print(Macro.describe(macro.status()))
    elif cmd == "show":
        data = b''
        while True:
            data += flash.read(macro.base + len(data), 4096)
            frames = Macro.parse(data)
            if frames is not None or len(data) >= SHOW_LIMIT:
                break
        if frames is None:
            sys.exit("no end of the recording within %d bytes" % len(data))
        if isinstance(frames, str):
            sys.exit(frames)
        for f in frames:
            print(f.hex())
        print("%d frames" % len(frames))
    elif cmd == "erase":
        flash.erase(macro.base, sectors * Macro.SECTOR)
    else:
        sys.exit(USAGE)
finally:
    iface.stop()
