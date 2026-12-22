import queue
import struct
import time
from functions.function_ids import functionId

class Macro:
    """The start-up macro (function_macro): records the requests that enter the board's
    function chain into the SPI flash and replays them at boot, unless the C button is held.
    Requests to the macro itself, to the flash and to the configuration port are not
    recorded. The recording starts at base: the frames escaped as on the UART, up to a
    frame that starts with FF (the erased flash after them). The macro only records and
    replays; erasing is done through the flash function (see macro_tool.py)."""
    RECORD, STOP, STATUS = 1, 2, 0
    FLAGS = ["recording", "replaying"]
    ESC, END = 0xC0, 0x03
    SECTOR = 0x10000

    def __init__(self, addr, writer):
        self.q = queue.Queue()
        self.addr = addr
        self.writer = writer
        self.base = None
        self.timeout = 2

    def setup(self, frame):
        (fid, self.base) = struct.unpack("<II", frame[0:8])
        if fid != functionId['macro']:
            raise ValueError("Invalid function id %d for macro" % fid)
        print("Setup start-up macro, sector at %X" % self.base if self.base else "Setup start-up macro, no flash")

    def put(self, frame):
        self.q.put(frame)

    def command(self, cmd):
        """Sends cmd and returns the status: bytes recorded, and the flags."""
        with self.q.mutex:
            self.q.queue.clear()
        self.writer.writeFrame(self.addr + struct.pack("<I", cmd))
        try:
            reply = self.q.get(timeout=self.timeout)
        except queue.Empty:
            raise TimeoutError("start-up macro at address %s: no answer to command %d" % (self.addr.hex(), cmd))
        if len(reply) != 8:
            raise RuntimeError("start-up macro: reply %s, expected 8 bytes" % reply.hex())
        (n, flags) = struct.unpack("<II", reply)
        s = {name: bool(flags >> k & 1) for k, name in enumerate(self.FLAGS)}
        s['bytes'] = n
        return s

    def record(self):
        """Records from now on; erase first."""
        return self.command(self.RECORD)

    def stop(self, timeout=5):
        """Stops recording and waits until the last frame is written."""
        s, t0 = self.command(self.STOP), time.time()
        while s['recording']:
            if time.time() - t0 > timeout:
                raise TimeoutError("start-up macro still writing %g s after stop" % timeout)
            time.sleep(0.01)
            s = self.status()
        return s

    def status(self):
        return self.command(self.STATUS)

    @staticmethod
    def describe(s):
        return ", ".join([name for name in Macro.FLAGS if s[name]] + ["%d bytes" % s['bytes']])

    @classmethod
    def parse(cls, data):
        """The frames of a recording read from the flash, as the macro replays them; None
        when data ends inside or right after a frame (read more); or an error message."""
        from functions.interface import DeEscaper        # interface imports this module
        d = DeEscaper(cls.ESC, cls.END)
        d.addData(data)
        frames = []
        while True:
            if not d.data:
                return None
            if d.data[0] == 0xFF:
                return frames
            try:
                f = d.getFrame()
            except ValueError as e:
                return "bad recording after %d frames: %s" % (len(frames), e)
            if f is None:
                return None
            frames.append(f)
