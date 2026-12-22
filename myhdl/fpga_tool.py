import sys
import time
from functions.udp import UdpFunctionInterface, UdpLink
from functions.config import Config, describeStat, describeBoot

USAGE = """The board's FPGA over UDP: what it is and how it started, and restarting it.
-t seconds first waits that long for each reply (default 1; longer for a simulation).
  fpga_tool.py host info
  fpga_tool.py host reboot [address]     restarts from the image at address in the flash
                                         (default 0), then shows info again"""

def restarted(host, seconds=5):
    """True when the board stops answering broadcasts, as it does while it restarts:
    two probes in a row with no reply, 50 ms each. False if it answers for seconds."""
    link = UdpLink(host, 4660)
    link.sock.settimeout(0.05)
    misses, end = 0, time.time() + seconds
    try:
        while misses < 2 and time.time() < end:
            link.writeFrame([0xFF])
            answered = False
            while link.readFrame() is not None:
                answered = True
            misses = 0 if answered else misses + 1
    finally:
        link.sock.close()
    return misses == 2

def connect(host, timeout):
    iface = UdpFunctionInterface(host, timeout=max(2, timeout))
    ports = [f for f in iface.frameMapper.functionMap.values() if isinstance(f, Config)]
    if not ports:
        iface.stop()
        sys.exit("%s has no configuration port function" % host)
    ports[0].timeout = timeout
    return iface, ports[0]

def info(port):
    idcode = port.idcode()
    print("Chip:       %s (IDCODE %08X)" % (port.name(idcode), idcode))
    print("DNA:        %015X" % port.dna)
    print("Built:      %s (USR_ACCESS %08X)" % (port.buildTime(), port.usrAccess))
    stat, boot = port.read(port.STAT), port.read(port.BOOTSTS)
    seven = port.name(idcode).startswith("XC7")
    print("STAT:       %08X%s" % (stat, "  " + describeStat(stat) if seven else ""))
    print("BOOTSTS:    %08X%s" % (boot, "  " + describeBoot(boot) if seven else ""))
    print("WBSTAR:     %08X" % port.read(port.WBSTAR))

argv, timeout = sys.argv[1:], 1
if argv[:1] == ["-t"] and len(argv) > 1:
    timeout, argv = float(argv[1]), argv[2:]
if len(argv) < 2 or argv[1] not in ("info", "reboot") or len(argv) > 3 or (argv[1] == "info" and len(argv) > 2):
    sys.exit(USAGE)
host, cmd = argv[0], argv[1]
iface, port = connect(host, timeout)
try:
    if cmd == "reboot":
        address = int(argv[2], 0) if len(argv) > 2 else 0
        port.reboot(address)
        iface.stop()
        print("Restarting from %X" % address)
        if not restarted(host):
            sys.exit("%s still answers 5 s after the restart request: it did not restart" % host)
        for _ in range(30):
            time.sleep(1)
            try:
                iface, port = connect(host, timeout)
                break
            except TimeoutError:
                pass
        else:
            sys.exit("%s did not come back within 30 s" % host)
    info(port)
    if port.retries:
        print("%d groups of requests were sent again, as replies did not come" % port.retries)
finally:
    iface.stop()
