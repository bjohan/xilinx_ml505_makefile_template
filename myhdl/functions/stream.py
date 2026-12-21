import queue
import struct
import threading

class Stream:
    """Test data at full speed (function_stream), to measure the link. Data frames are
    counted as they arrive, not queued, so the reader thread keeps up as long as it can."""
    def __init__(self, addr, writer):
        self.q = queue.Queue()
        self.addr = addr
        self.writer = writer
        self.lock = threading.Lock()
        self.reset()

    def reset(self):
        with self.lock:
            self.frames = 0
            self.bytes = 0
            self.wrong = 0
            self.length = None
            self.pattern = b''

    def put(self, frame):
        if len(frame) == 12:            # a reply; no data frame here is 12 bytes long
            self.q.put(frame)
            return
        with self.lock:
            if self.length != len(frame):
                self.length = len(frame)
                self.pattern = bytes(k & 0xFF for k in range(len(frame) - 4))
            if frame[4:] != self.pattern:
                self.wrong += 1
            self.frames += 1
            self.bytes += len(frame)

    def request(self, command, length=0, gap=0):
        """Returns the number of the next frame and the clocks since the last start."""
        with self.q.mutex:
            self.q.queue.clear()
        self.writer.writeFrame(self.addr + struct.pack("<III", command, length, gap))
        try:
            reply = self.q.get(timeout=1)
        except queue.Empty:
            raise TimeoutError("stream at address %s did not answer" % self.addr.hex())
        return struct.unpack("<IQ", reply)

    def start(self, length=1470, gap=0):
        """Starts frames of length data bytes (4 to 1470, not 12), each followed by gap
        idle clocks. Returns the number of the first frame and 0."""
        if length == 12:
            raise ValueError("stream: frames of 12 bytes look like replies; use 11 or 13")
        self.reset()
        return self.request(1, length, gap)

    def stop(self):
        return self.request(0)

    def status(self):
        return self.request(2)
