import queue
import struct
import time
from functions.function_ids import functionId

class SpiFlash:
    """SPI NOR flash (function_spi_flash). The board gives the size when enumerated;
    the commands are those of the N25Q256 and M25P32: read 03, page program 02, sector
    erase D8 (64 KB), and the extended address register C5/C8 above 16 MB. UDP may lose
    a request or a reply, so a group of requests whose replies do not all come is sent
    again, up to RETRIES times; every request here gives the same result when repeated."""
    PAGE, SECTOR, CHUNK, RETRIES = 256, 0x10000, 1024, 5

    def __init__(self, addr, writer):
        self.q = queue.Queue()
        self.addr = addr
        self.writer = writer
        self.size = None
        self.ext = None                 # the extended address register, when known
        self.timeout = 1                # seconds for each reply; longer for a simulation
        self.retries = 0                # groups sent again, as a measure of the link

    def setup(self, frame):
        (fid, self.size) = struct.unpack("<II", frame[0:8])
        if fid != functionId['spi_flash']:
            raise ValueError("Invalid function id %d for spi_flash" % fid)
        print("Setup SPI flash of %d bytes" % self.size)

    def put(self, frame):
        self.q.put(frame)

    def transfers(self, requests):
        """Sends each (bytes to send, number of bytes to read), all at once, and returns
        the bytes read by each."""
        if not self.size:
            raise RuntimeError("no SPI flash is connected to the function at address %s" % self.addr.hex())
        for attempt in range(self.RETRIES + 1):
            if attempt:
                self.retries += 1
                time.sleep(self.timeout)        # a late reply comes before the queue is cleared
            with self.q.mutex:
                self.q.queue.clear()
            for data, n in requests:
                self.writer.writeFrame(self.addr + struct.pack("<H", n) + bytes(data))
            replies = []
            for data, n in requests:
                try:
                    reply = self.q.get(timeout=self.timeout)
                except queue.Empty:
                    break
                if len(reply) != n + 1:
                    break
                replies.append(reply[1:])
            if len(replies) == len(requests):
                return replies
        raise TimeoutError("SPI flash at address %s: no answer, after %d attempts" % (self.addr.hex(), self.RETRIES + 1))

    def transfer(self, data, n=0):
        return self.transfers([(data, n)])[0]

    def id(self):
        """The JEDEC ID: manufacturer, type, capacity."""
        return self.transfer([0x9F], 3)

    def status(self):
        return self.transfer([0x05], 1)[0]

    def wait(self, timeout, interval=0):
        """Until the flash is not busy, asking every interval seconds."""
        t0 = time.time()
        while self.status() & 1:
            if time.time() - t0 > timeout:
                raise TimeoutError("SPI flash still busy after %g s" % timeout)
            time.sleep(interval)

    def command(self, cmd, a):
        """cmd with the address a: the low 24 bits, after setting the extended address
        register to the rest when the flash is larger than 16 MB."""
        if not 0 <= a < self.size:
            raise ValueError("address %X is outside the flash of %X bytes" % (a, self.size))
        if self.size > 1 << 24 and self.ext != a >> 24:
            self.transfers([([0x06], 0), ([0xC5, a >> 24], 0)])
            if self.transfer([0xC8], 1)[0] != a >> 24:
                raise RuntimeError("SPI flash: the extended address register did not take %d" % (a >> 24))
            self.ext = a >> 24
        return [cmd, (a >> 16) & 0xFF, (a >> 8) & 0xFF, a & 0xFF]

    def read(self, a, n, progress=None):
        out = bytearray()
        while len(out) < n:
            # up to 8 requests at once, within one 16 MB part
            b, reqs = a + len(out), []
            part = b >> 24
            while len(reqs) < 8 and b < a + n and b >> 24 == part:
                k = min(self.CHUNK, a + n - b, (part + 1 << 24) - b)
                reqs.append((self.command(0x03, b), k))
                b += k
            for r in self.transfers(reqs):
                out += r
            if progress:
                progress(len(out), n)
        return bytes(out)

    def erase(self, a, n=1, progress=None):
        """Erases the 64 KB sectors from the one holding a, covering n bytes."""
        first, last = a // self.SECTOR, (a + max(n, 1) - 1) // self.SECTOR
        for s in range(first, last + 1):
            self.transfers([([0x06], 0), (self.command(0xD8, s * self.SECTOR), 0)])
            self.wait(10, 0.01)             # an erase takes about 0.7 s
            if progress:
                progress(s - first + 1, last - first + 1)

    def write(self, a, data, progress=None):
        """Programs data at a (erased first; bits only go from 1 to 0), page by page."""
        done = 0
        while done < len(data):
            b = a + done
            k = min(self.PAGE - b % self.PAGE, len(data) - done)
            self.transfers([([0x06], 0), (self.command(0x02, b) + list(data[done:done + k]), 0)])
            self.wait(1)
            done += k
            if progress:
                progress(done, len(data))
