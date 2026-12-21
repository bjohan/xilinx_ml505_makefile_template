from tcp import TcpClient
from functions.interface import FunctionInterface
import queue

print("Creating client")
cli = TcpClient("localhost", 8080)
print("Getting interface")
iface = FunctionInterface(cli, cli)
print("Interface created")
try:

    mdio = iface.frameMapper.functionMap[b'\x05']
    print("Setting phy address")
    mdio.setPhyAddr(7)
    print("Setting up debug core")
    dbg2 = iface.frameMapper.functionMap[b'\x03']
    dbg2.setReferenceWord('1000')
    dbg2.setCareMask('1000')
    dbg2.setArm()
    print("Reading phy registers")
    print(mdio.readRegister(1))
    print(mdio.writeRegister(1, 0x137f))
    print("Waiting for debugdata")
    dbg2.receiveData()
    dbg2.dumpVcd('mdio.vcd')

    print("Triggering debug core 1 from the GPIO")
    gpio = iface.frameMapper.functionMap[b'\x07']
    gpio.write(0)
    dbg = iface.frameMapper.functionMap[b'\x01']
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
    # Every sample must hold 1E in bits 7:0 and the counter, one step per sample, in 15:8
    words = [w[::-1].uint for w in dbg.debugData]
    bad = [n for n, w in enumerate(words) if w & 0xFF != 0x1E or n and (w >> 8) != ((words[n-1] >> 8) + 1) % 256]
    if not words:
        print("No debug data")
    elif bad:
        print("Debug data wrong from sample %d: %s" % (bad[0], ' '.join('%04X' % w for w in words[bad[0]:bad[0]+4])))
    else:
        print("Debug data correct: 1E and a running counter in all %d samples, first %04X" % (len(words), words[0]))
    # The reply to the write samples the counter in the same clock as the first sample
    if words and words[0] >> 8 == inputs & 0xFF:
        print("Counter snapshot correct: %02X, first sample %02X" % (inputs & 0xFF, words[0] >> 8))
    elif words:
        print("Counter snapshot %02X differs from the first sample %02X" % (inputs & 0xFF, words[0] >> 8))

    #mdio = iface.frameMapper.functionMap[b'\x05']
    #print(mdio.readRegister(3, 1))
    #print(mdio.writeRegister(4, 2, 0x137f))
    #print("Arming and reading debug core 0")
    #dbg = iface.frameMapper.functionMap[b'\x01']
    #dbg.setAndMask('1'*73)
    #dbg.setOrMask('1'*73)
    #dbg.setArm()
    #dbg.dumpVcd('test1.vcd')

    #print("Arming and reading debug core 1")
    #dbg2 = iface.frameMapper.functionMap[b'\x03']
    #dbg2.setAndMask('1'*13)
    #dbg2.setOrMask('1'*13)
    #dbg2.setArm()
    #dbg2.dumpVcd('test2.vcd')

    #print("Arming and reading debug core 0 again")
    #dbg.setArm()
    #dbg.dumpVcd('test3.vcd')
    #print("Done")
except (KeyboardInterrupt, queue.Empty, TimeoutError):
    print("Exception in client")
    pass
print("Shutting down interface")
iface.stop()
