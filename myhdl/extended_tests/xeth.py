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
