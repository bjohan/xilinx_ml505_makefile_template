import queue
import struct
from functions.function_ids import functionId

class Gpio:
    """General purpose outputs and inputs (function_gpio)."""
    def __init__(self, addr, writer):
        self.q = queue.Queue()
        self.addr = addr
        self.writer = writer
        self.nOut = None
        self.nIn = None

    def setup(self, frame):
        (fid, widths) = struct.unpack("II", frame[0:8])
        if fid != functionId['gpio']:
            raise ValueError("Invalid function id %d for gpio" % fid)
        self.nOut = widths & 0xFFFF
        self.nIn = widths >> 16
        print("Setup gpio with", self.nOut, "outputs and", self.nIn, "inputs")

    def put(self, frame):
        self.q.put(frame)

    def modify(self, mask, value):
        """Set the outputs selected by mask to value. Returns (outputs, inputs)."""
        with self.q.mutex:
            self.q.queue.clear()
        self.writer.writeFrame(self.addr + struct.pack("II", mask & 0xFFFFFFFF, value & 0xFFFFFFFF))
        try:
            reply = self.q.get(timeout=1)
        except queue.Empty:
            raise TimeoutError("gpio at address %s did not answer" % self.addr.hex())
        return struct.unpack("II", reply[0:8])

    def write(self, value):
        """Set all outputs. Returns (outputs, inputs)."""
        return self.modify(0xFFFFFFFF, value)

    def read(self):
        """Returns (outputs, inputs) without changing the outputs."""
        return self.modify(0, 0)
