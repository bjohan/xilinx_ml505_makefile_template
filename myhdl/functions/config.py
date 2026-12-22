import queue
import struct
import time
from functions.function_ids import functionId

def swap(w):
    """The port takes and gives words with the bits of each byte reversed."""
    return int.from_bytes(bytes(int('{:08b}'.format(b)[::-1], 2) for b in w.to_bytes(4, 'big')), 'big')

class Config:
    """The FPGA's configuration port (function_config): registers by number, as in UG470
    (7 series) and UG191 (Virtex-5), and a restart from the flash. The DNA and the value
    in USR_ACCESS (the build time) come with the enumeration. The read latency of the
    port is found once, by reading IDCODE, whose low 12 bits are 093 on every Xilinx part.
    A group of requests whose replies do not all come is sent again, as UDP may lose one."""
    STAT, CMD, IDCODE, WBSTAR, BOOTSTS = 7, 4, 12, 16, 22
    SYNC = [0xFFFFFFFF, 0xAA995566, 0x20000000]
    DESYNC = [0x30008001, 0x0000000D, 0x20000000, 0x20000000]
    NAMES = {0x3636093: "XC7A200T", 0x2AD6093: "XC5VLX50T"}
    RETRIES = 5

    def __init__(self, addr, writer):
        self.q = queue.Queue()
        self.addr = addr
        self.writer = writer
        self.dna = None
        self.usrAccess = None
        self.latency = None
        self.timeout = 1
        self.retries = 0

    def setup(self, frame):
        (fid, self.usrAccess, low, high) = struct.unpack("<IIII", frame[0:16])
        if fid != functionId['config']:
            raise ValueError("Invalid function id %d for config" % fid)
        self.dna = high << 32 | low
        print("Setup configuration port, DNA %015X" % self.dna)

    def put(self, frame):
        self.q.put(frame)

    def send(self, words, n):
        self.writer.writeFrame(self.addr + struct.pack("<H", n) + b''.join(struct.pack("<I", swap(w)) for w in words))

    def transfers(self, requests):
        """Sends each (words to write, number of words to read), all at once, and returns
        the words read by each."""
        for attempt in range(self.RETRIES + 1):
            if attempt:
                self.retries += 1
                time.sleep(self.timeout)
            with self.q.mutex:
                self.q.queue.clear()
            for words, n in requests:
                self.send(words, n)
            replies = []
            for words, n in requests:
                try:
                    reply = self.q.get(timeout=self.timeout)
                except queue.Empty:
                    break
                if len(reply) != 1 + 4 * n:
                    break
                replies.append([swap(w) for w in struct.unpack("<%dI" % n, reply[1:])])
            if len(replies) == len(requests):
                return replies
        raise TimeoutError("configuration port at address %s: no answer, after %d attempts" % (self.addr.hex(), self.RETRIES + 1))

    def readWords(self, reg, n):
        header = [0x28000001 | reg << 13, 0x20000000, 0x20000000]
        return self.transfers([(self.SYNC + header, n), (self.DESYNC, 0)])[0]

    def read(self, reg):
        """The register reg (5 bits)."""
        if self.latency is None:
            words = self.readWords(self.IDCODE, 8)
            found = [k for k, w in enumerate(words) if w & 0xFFF == 0x093]
            if not found:
                raise RuntimeError("configuration port: no IDCODE among %s" % ' '.join("%08X" % w for w in words))
            self.latency = found[0]
        return self.readWords(reg, self.latency + 1)[-1]

    def idcode(self):
        return self.read(self.IDCODE)

    def name(self, idcode=None):
        idcode = self.idcode() if idcode is None else idcode
        return self.NAMES.get(idcode & 0x0FFFFFFF, "unknown part")

    def buildTime(self):
        """USR_ACCESS as written by bitgen -g USR_ACCESS:Timestamp: day, month, year - 2000,
        hour, minute, second in 5, 4, 6, 5, 6, 6 bits."""
        v = self.usrAccess
        return "%04d-%02d-%02d %02d:%02d:%02d" % (2000 + (v >> 17 & 0x3F), v >> 23 & 0xF, v >> 27,
                                                  v >> 12 & 0x1F, v >> 6 & 0x3F, v & 0x3F)

    def reboot(self, address=0):
        """Restarts the FPGA from the image at address in the flash (WBSTAR, then IPROG).
        No reply comes: the FPGA restarts."""
        self.send(self.SYNC + [0x30020001, address, 0x30008001, 0x0000000F, 0x20000000], 0)

def describeStat(v):
    """STAT of the 7 series (UG470)."""
    return ("mode %d%d%d, bus %d bits, DONE %d, INIT_B %d, CRC error %d, ID error %d, startup state %d" %
            (v >> 10 & 1, v >> 9 & 1, v >> 8 & 1, [1, 8, 16, 32][v >> 25 & 3], v >> 14 & 1, v >> 12 & 1,
             v & 1, v >> 15 & 1, v >> 18 & 7))

def describeBoot(v):
    """BOOTSTS of the 7 series (UG470): bits 7:0 for the last configuration, 15:8 for the one
    before."""
    flags = ["valid", "fallback", "IPROG", "watchdog timeout", "ID error", "CRC error", "wrap error"]
    def one(b):
        return ", ".join(f for k, f in enumerate(flags) if b >> k & 1) or "nothing"
    return "last start: %s; the one before: %s" % (one(v & 0xFF), one(v >> 8 & 0xFF))
