import sys
from functions.udp import UdpFunctionInterface
from functions.macro import Macro
from functions.spi_flash import SpiFlash

USAGE = """Records the requests the PC sends to the board into its flash; they are replayed at
every boot, unless the C button is held while the board starts.
  macro_tool.py host start      erases the recording, then records the requests from now on
  macro_tool.py host stop       stops and stores the recording
  macro_tool.py host status
  macro_tool.py host show       lists the stored frames
  macro_tool.py host replay     replays the stored recording now; send nothing else until it
                                is done, as a reply then may go to the replay
  macro_tool.py host erase      erases the recording"""

if len(sys.argv) != 3:
    sys.exit(USAGE)
host, cmd = sys.argv[1:]
iface = UdpFunctionInterface(host, timeout=2)
try:
    functions = iface.frameMapper.functionMap.values()
    macros = [f for f in functions if isinstance(f, Macro)]
    if not macros:
        sys.exit("%s has no start-up macro function" % host)
    macro = macros[0]
    if not macro.base:
        sys.exit("%s has no flash for the start-up macro" % host)
    if cmd == "replay":
        macro.replay()
    elif cmd in ("start", "stop", "erase"):
        getattr(macro, cmd)()
        print(", ".join(Macro.describe(macro.status())))
    elif cmd == "status":
        print(", ".join(Macro.describe(macro.status())))
    elif cmd == "show":
        flash = [f for f in functions if isinstance(f, SpiFlash)][0]
        frames = Macro.parse(flash.read(macro.base, Macro.SECTOR))
        if isinstance(frames, str):
            sys.exit(frames)
        for f in frames:
            print(f.hex())
        print("%d frames" % len(frames))
    else:
        sys.exit(USAGE)
finally:
    iface.stop()
