import queue
import struct
import time
from functions.function_ids import functionId

RS = 1          # control bit: character data instead of a command
NIBBLE = 2      # control bit: send only the high nibble of each byte

class LcdDisplay:
    """HD44780 character display in 4-bit mode (function_lcd_display)."""
    ROW_OFFSETS = [0x00, 0x40, 0x14, 0x54]

    def __init__(self, addr, writer):
        self.q = queue.Queue()
        self.addr = addr
        self.writer = writer
        self.cols = None
        self.rows = None

    def setup(self, frame):
        (fid, geometry) = struct.unpack("II", frame[0:8])
        if fid != functionId['lcd_display']:
            raise ValueError("Invalid function id %d for lcd_display" % fid)
        self.cols = geometry & 0xFFFF
        self.rows = geometry >> 16
        print("Setup lcd display with", self.cols, "columns and", self.rows, "rows")

    def put(self, frame):
        self.q.put(frame)

    def write(self, ctrl, data):
        """Send one frame: the control byte, then data. Returns when all bytes are written."""
        data = bytes(data)
        with self.q.mutex:
            self.q.queue.clear()
        self.writer.writeFrame(self.addr + bytes([ctrl]) + data)
        try:
            reply = self.q.get(timeout=1)
        except queue.Empty:
            raise TimeoutError("lcd display at address %s did not answer" % self.addr.hex())
        (count, geometry) = struct.unpack("II", reply[0:8])
        if count != len(data):
            raise RuntimeError("lcd display at address %s wrote %d of %d bytes" % (self.addr.hex(), count, len(data)))

    def command(self, cmd):
        """Send one command byte, in its own frame (clear and home take 2 ms)."""
        self.write(0, [cmd])

    def data(self, data):
        """Write character data at the cursor."""
        self.write(RS, data)

    def init(self):
        """Reset sequence for 4-bit mode, then display on, cursor off, clear."""
        for pause in [0.005, 0.001, 0.001]:
            self.write(NIBBLE, [0x30])
            time.sleep(pause)
        self.write(NIBBLE, [0x20])
        self.command(0x28 if self.rows > 1 else 0x20)
        self.command(0x0C)
        self.command(0x06)
        self.clear()

    def clear(self):
        self.command(0x01)

    def home(self):
        self.command(0x02)

    def text(self, s, row=0, col=0):
        """Write s from row, col; what does not fit on the line is cut."""
        if not (0 <= row < min(self.rows, len(self.ROW_OFFSETS)) and 0 <= col < self.cols):
            raise ValueError("lcd display has %d rows and %d columns, got row %d col %d" % (self.rows, self.cols, row, col))
        self.command(0x80 | (self.ROW_OFFSETS[row] + col))
        self.data(s[:self.cols - col].encode('ascii', 'replace'))
