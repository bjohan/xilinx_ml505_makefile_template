import queue
import struct
import time
from functions.function_ids import functionId

class Flash:
    """SPI NOR flash with logical operations (function_flash): read, write (any length,
    split into pages on the board) and erase of a 64 KB sector, each answered when done,
    and raw SPI transactions. The board gives the size when enumerated. UDP may lose a
    request or a reply, so a group of requests whose replies do not all come is sent
    again, up to RETRIES times; every request here gives the same result when repeated."""
    RAW, READ, WRITE, ERASE = 0, 1, 2, 3
    SECTOR, CHUNK, RETRIES = 0x10000, 1024, 5
    ERASE_TIME = 5                      # seconds an erase may take (N25Q256: up to 3)

    def __init__(self, addr, writer):
        self.q = queue.Queue()
        self.addr = addr
        self.writer = writer
        self.size = None
        self.timeout = 1                # seconds for each reply; longer for a simulation
        self.retries = 0                # groups sent again, as a measure of the link

    def setup(self, frame):
        (fid, self.size) = struct.unpack("<II", frame[0:8])
        if fid != functionId['flash']:
            raise ValueError("Invalid function id %d for flash" % fid)
        print("Setup flash of %d bytes" % self.size)

    def put(self, frame):
        self.q.put(frame)

    @staticmethod
    def request(op, a=0, n=0, data=b''):
        return struct.pack("<BIH", op, a, n) + bytes(data)

    def transfers(self, requests, timeout=None):
        """Sends each (request, reply length), all at once, and returns the replies
        without their first byte."""
        if not self.size:
            raise RuntimeError("no flash is connected to the function at address %s" % self.addr.hex())
        timeout = timeout or self.timeout
        for attempt in range(self.RETRIES + 1):
            if attempt:
                self.retries += 1
                time.sleep(timeout)             # a late reply comes before the queue is cleared
            with self.q.mutex:
                self.q.queue.clear()
            for r, n in requests:
                self.writer.writeFrame(self.addr + r)
            replies = []
            for r, n in requests:
                try:
                    reply = self.q.get(timeout=timeout)
                except queue.Empty:
                    break
                if len(reply) != n or reply[0] != 0:
                    break
                replies.append(reply[1:])
            if len(replies) == len(requests):
                return replies
        raise TimeoutError("flash at address %s: no answer, after %d attempts" % (self.addr.hex(), self.RETRIES + 1))

    def raw(self, data, n=0):
        """One SPI transaction: sends data, then reads n bytes."""
        return self.transfers([(self.request(self.RAW, 0, n, data), n + 1)])[0]

    def id(self):
        """The JEDEC ID: manufacturer, type, capacity."""
        return self.raw([0x9F], 3)

    def status(self):
        return self.raw([0x05], 1)[0]

    def check(self, a, n):
        if not (0 <= a and a + n <= self.size):
            raise ValueError("%X to %X is outside the flash of %X bytes" % (a, a + n, self.size))

    def done(self, status, what):
        if status & 1:
            raise RuntimeError("flash still busy after %s (status %02X)" % (what, status))

    def read(self, a, n, progress=None):
        self.check(a, n)
        out = bytearray()
        while len(out) < n:
            # up to 8 requests at once
            b, reqs = a + len(out), []
            while len(reqs) < 8 and b < a + n:
                k = min(self.CHUNK, a + n - b)
                reqs.append((self.request(self.READ, b, k), k + 1))
                b += k
            for r in self.transfers(reqs):
                out += r
            if progress:
                progress(len(out), n)
        return bytes(out)

    def erase(self, a, n=1, progress=None):
        """Erases the 64 KB sectors from the one holding a, covering n bytes."""
        self.check(a, max(n, 1))
        first, last = a // self.SECTOR, (a + max(n, 1) - 1) // self.SECTOR
        for s in range(first, last + 1):
            r = self.transfers([(self.request(self.ERASE, s * self.SECTOR), 2)], max(self.timeout, self.ERASE_TIME))
            self.done(r[0][0], "erasing the sector at %X" % (s * self.SECTOR))
            if progress:
                progress(s - first + 1, last - first + 1)

    def write(self, a, data, progress=None):
        """Programs data at a (erased first; bits only go from 1 to 0)."""
        self.check(a, len(data))
        done = 0
        while done < len(data):
            k = min(self.CHUNK, len(data) - done)
            r = self.transfers([(self.request(self.WRITE, a + done, 0, data[done:done + k]), 2)])
            self.done(r[0][0], "writing at %X" % (a + done))
            done += k
            if progress:
                progress(done, len(data))
