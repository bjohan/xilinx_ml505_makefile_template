import sys
from tcp import TcpClient
from functions.interface import FunctionInterface
from functions.udp import UdpFunctionInterface

# Runs against interactive_application_test.py, over TCP, or over UDP with the argument
# udp, as the simulation. The addresses are set in application_test_str.
DEBUG_GPIO = b'\x01'  # debug core 1: GPIO outputs (bits 7:0) and a counter (15:8)
DEBUG_MDIO = b'\x03'  # debug core 3: MDC, tristate, MDIO out, MDIO in (bits 3..0)
MDIO = b'\x05'
GPIO = b'\x07'

def function(iface, addr):
    functions = iface.frameMapper.functionMap
    if addr not in functions:
        raise KeyError("no function at address %s; found %s" % (addr.hex(), ', '.join(a.hex() for a in sorted(functions))))
    return functions[addr]

def mdio_capture(iface):
    """Capture the MDIO lines while reading and writing a PHY register."""
    mdio = function(iface, MDIO)
    dbg = function(iface, DEBUG_MDIO)
    mdio.setPhyAddr(7)
    dbg.setReferenceWord('1000')  # trigger on MDC
    dbg.setCareMask('1000')
    dbg.setArm()
    print("PHY register 1: %04X" % mdio.readRegister(1))
    mdio.writeRegister(1, 0x137f)
    dbg.receiveData()
    dbg.dumpVcd('mdio.vcd')

def check_gpio_capture(debugData, pattern, snapshot):
    """Check the capture of debug core 1: every sample holds pattern in bits 7:0 and the
    counter, one step per sample, in 15:8. The GPIO reply to the write samples the counter
    in the same clock as the first sample, so snapshot must equal its counter."""
    words = [w[::-1].uint for w in debugData]
    if not words:
        print("No debug data")
        return
    bad = [n for n, w in enumerate(words) if w & 0xFF != pattern or n and (w >> 8) != ((words[n-1] >> 8) + 1) % 256]
    if bad:
        print("Debug data wrong from sample %d: %s" % (bad[0], ' '.join('%04X' % w for w in words[bad[0]:bad[0]+4])))
    else:
        print("Debug data correct: %02X and a running counter in all %d samples, first %04X" % (pattern, len(words), words[0]))
    if words[0] >> 8 == snapshot:
        print("Counter snapshot correct: %02X, first sample %02X" % (snapshot, words[0] >> 8))
    else:
        print("Counter snapshot %02X differs from the first sample %02X" % (snapshot, words[0] >> 8))

def gpio_trigger(iface):
    """Trigger debug core 1 from the GPIO and check the capture and the GPIO reply."""
    gpio = function(iface, GPIO)
    dbg = function(iface, DEBUG_GPIO)
    gpio.write(0)
    # Trigger when gpo (debug bits 7:0) is 1E. The strings give bits 7..0, then 15..8.
    dbg.setReferenceWord('00011110' + '00000000')
    dbg.setCareMask('11111111' + '00000000')
    dbg.setArm()
    gpio.write(0x1F)  # one bit from the pattern: must not trigger
    (outputs, inputs) = gpio.write(0x1E)
    print("GPIO outputs and inputs: %02X %04X" % (outputs, inputs))
    print("GPIO read: %02X %04X" % gpio.read())
    dbg.receiveData()
    dbg.dumpVcd('gpio_trigger.vcd')
    check_gpio_capture(dbg.debugData, 0x1E, inputs & 0xFF)

if sys.argv[1:] == ['udp']:
    print("Connecting to localhost:4660 over UDP")
    iface = UdpFunctionInterface("localhost", 4660, timeout=60)
else:
    print("Connecting to localhost:8080")
    cli = TcpClient("localhost", 8080)
    iface = FunctionInterface(cli, cli)
try:
    mdio_capture(iface)
    gpio_trigger(iface)
except KeyboardInterrupt:
    print("Interrupted")
finally:
    iface.stop()
