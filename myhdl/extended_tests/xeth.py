# Ethernet helpers for the extended tests. Frames start with the destination MAC (the
# preamble and SFD are stripped at the PHY edge) and end with the FCS, zlib's CRC-32
# sent lowest byte first.
import struct, zlib
from myhdl import block, always_comb

SFD = 0xD5

def fcs(data):
    return list(struct.pack('<I', zlib.crc32(bytes(data))))

def le(value, n):
    """Bytes of value, lowest first: the order the components send register fields in."""
    return list(value.to_bytes(n, 'little'))

def random_frame(rnd, min_payload=46, max_payload=120, bad=False):
    """dst, src, ethertype, payload, FCS. bad: one FCS bit flipped."""
    body = [rnd.randint(0, 255) for _ in range(14 + rnd.randint(min_payload, max_payload))]
    f = fcs(body)
    if bad:
        f[rnd.randint(0, 3)] ^= 1 << rnd.randint(0, 7)
    return body + f

@block
def gmii(i, rxdata, rx_dv):
    """A stream that never waits drives rxdata and rx_dv; the bus cannot be stalled."""
    @always_comb
    def drive():
        rxdata.next = i.data
        rx_dv.next = i.valid
        i.ready.next = 1
    return drive

def with_preamble(frame, n=7):
    """The frame as GMII carries it: n x 0x55, the SFD, the frame."""
    return [0x55] * n + [SFD] + frame

def gmii_send(clk, rxd, rx_dv, frames, idle):
    """Sends the words of each frame on GMII, then idle() cycles with rx_dv low."""
    for f in frames:
        for w in f:
            rxd.next, rx_dv.next = w, 1
            yield clk.posedge
        rx_dv.next = 0
        for _ in range(idle()):
            yield clk.posedge

def gmii_receive(clk, txd, tx_en, tx_er, out, idles, problems):
    """Collects the frames sent on GMII into out, and the idle cycles before each into
    idles. A cycle with tx_er high goes into problems."""
    cur, idle = [], 0
    while True:
        yield clk.posedge
        if tx_er:
            problems.append("tx_er high in frame %d" % len(out))
        if tx_en:
            if not cur:
                idles.append(idle)
            cur.append(int(txd))
            idle = 0
        else:
            if cur:
                out.append(cur)
                cur = []
            idle += 1
