import queue
import struct
from functions.function_ids import functionId

class Macro:
    """The start-up macro (function_macro): records the requests the PC sends to the other
    functions into the SPI flash and replays them at boot, unless the C button is held.
    Requests to the macro itself, to the flash and to the configuration port are not
    recorded. The recording is in one 64 KB sector: a header (marker, length of the stream),
    then from byte 256 the frames as a stream, escaped as on the UART."""
    START, STOP, STATUS, ERASE, REPLAY = 1, 2, 3, 4, 5
    FLAGS = ["recording", "replaying", "full", "stored", "bad", "noflash"]
    MARKER = 0x4D414332
    ESC, END = 0xC0, 0x03
    SECTOR = 0x10000

    def __init__(self, addr, writer):
        self.q = queue.Queue()
        self.addr = addr
        self.writer = writer
        self.base = None
        self.timeout = 5                # start erases a sector first, which takes up to 3 s

    def setup(self, frame):
        (fid, self.base) = struct.unpack("<II", frame[0:8])
        if fid != functionId['macro']:
            raise ValueError("Invalid function id %d for macro" % fid)
        print("Setup start-up macro, sector at %X" % self.base if self.base else "Setup start-up macro, no flash")

    def put(self, frame):
        self.q.put(frame)

    def command(self, cmd):
        with self.q.mutex:
            self.q.queue.clear()
        self.writer.writeFrame(self.addr + bytes([cmd]))
        try:
            return self.q.get(timeout=self.timeout)
        except queue.Empty:
            raise TimeoutError("start-up macro at address %s: no answer to command %d" % (self.addr.hex(), cmd))

    def do(self, cmd):
        reply = self.command(cmd)
        if reply != b'\x00':
            raise RuntimeError("start-up macro: command %d refused (%s)" % (cmd, ", ".join(self.describe(self.status()))))

    def start(self):
        """Erases the sector and records from now on."""
        self.do(self.START)

    def stop(self):
        """Stops recording and writes the header, so the recording is replayed at boot."""
        self.do(self.STOP)

    def erase(self):
        self.do(self.ERASE)

    def replay(self):
        """Replays the recording now. Send nothing else until it is done: a reply then may
        go to the replay."""
        self.do(self.REPLAY)

    def status(self):
        reply = self.command(self.STATUS)
        if len(reply) != 10:
            raise RuntimeError("start-up macro: status %s, expected 10 bytes" % reply.hex())
        (_, flags, n, frames, timeouts) = struct.unpack("<BBIHH", reply)
        s = {name: bool(flags >> k & 1) for k, name in enumerate(self.FLAGS)}
        s.update(bytes=n, frames=frames, timeouts=timeouts)
        return s

    @staticmethod
    def describe(s):
        return [name for name in Macro.FLAGS if s[name]] + ["%d bytes" % s['bytes'], "%d frames" % s['frames'],
                                                             "%d timeouts" % s['timeouts']]

    @classmethod
    def parse(cls, sector):
        """The frames of a recording read from the flash, or an error message."""
        (marker, n) = struct.unpack(">II", sector[0:8])
        if marker != cls.MARKER:
            return "no recording (marker %08X)" % marker
        if 256 + n > len(sector):
            return "bad recording: %d bytes, more than the sector holds" % n
        from functions.interface import DeEscaper        # interface imports this module
        d = DeEscaper(cls.ESC, cls.END)
        d.addData(sector[256:256 + n])
        frames = []
        while True:
            f = d.getFrame()
            if f is None:
                break
            frames.append(f)
        if d.data:
            return "bad recording: %d bytes after the last whole frame" % len(d.data)
        return frames
