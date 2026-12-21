import queue
import struct
from functions.function_ids import functionId

class Xadc:
    """XADC (7 series) or SYSMON (Virtex-5) registers (function_xadc). Results are
    MSB justified in the 16-bit registers, so the conversions hold for both."""
    TEMPERATURE, VCCINT, VCCAUX, VP_VN, VCCBRAM, VAUX0 = 0x00, 0x01, 0x02, 0x03, 0x06, 0x10

    def __init__(self, addr, writer):
        self.q = queue.Queue()
        self.addr = addr
        self.writer = writer

    def put(self, frame):
        self.q.put(frame)

    def access(self, reg, value, write):
        if not 0 <= reg < 0x80:
            raise ValueError("xadc register address must be 0 to 7F, got %X" % reg)
        with self.q.mutex:
            self.q.queue.clear()
        self.writer.writeFrame(self.addr + struct.pack("I", reg | write << 7 | (value & 0xFFFF) << 16))
        try:
            reply = self.q.get(timeout=1)
        except queue.Empty:
            raise TimeoutError("xadc at address %s did not answer" % self.addr.hex())
        (word,) = struct.unpack("I", reply[0:4])
        if word & 0x100:
            raise RuntimeError("xadc at address %s: register %X did not answer on the DRP" % (self.addr.hex(), reg))
        return word >> 16

    def read(self, reg):
        """Returns the 16-bit register value."""
        return self.access(reg, 0, 0)

    def write(self, reg, value):
        self.access(reg, value, 1)

    def temperature(self):
        """Die temperature in degrees C."""
        return self.read(self.TEMPERATURE) * 503.975 / 65536 - 273.15

    def supply(self, reg):
        """Supply sensor register (VCCINT, VCCAUX, VCCBRAM) in volts."""
        return self.read(reg) * 3.0 / 65536

    def vccint(self):
        return self.supply(self.VCCINT)

    def vccaux(self):
        return self.supply(self.VCCAUX)

    def vccbram(self):
        return self.supply(self.VCCBRAM)

    def vp_vn(self):
        """Dedicated analog input VP-VN in volts, unipolar 0 to 1 V."""
        return self.read(self.VP_VN) / 65536

    def aux(self, n):
        """Auxiliary input VAUXn in volts, unipolar 0 to 1 V."""
        if not 0 <= n < 16:
            raise ValueError("xadc has VAUX0 to VAUX15, got %d" % n)
        return self.read(self.VAUX0 + n) / 65536
