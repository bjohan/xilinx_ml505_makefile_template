# Test helpers: Ethernet frames as lists of bytes in wire order, from the destination
# MAC to the end of the payload (no preamble, no FCS), padded to 60 bytes.
import struct, zlib

BROADCAST = [0xFF] * 6

def fcs(frame):
    return list(struct.pack('<I', zlib.crc32(bytes(frame))))

def with_preamble(frame, n=7):
    """The frame as GMII carries it: n x 0x55, the SFD, the frame."""
    return [0x55] * n + [0xD5] + frame

def reg(values):
    """A register for the components: the first byte in the lowest bits."""
    return int.from_bytes(bytes(values), 'little')

def checksum(data):
    """The IPv4/ICMP checksum of data."""
    if len(data) % 2:
        data = data + [0]
    s = sum((data[n] << 8) | data[n + 1] for n in range(0, len(data), 2))
    while s >> 16:
        s = (s & 0xFFFF) + (s >> 16)
    return ~s & 0xFFFF

def pad(frame):
    return frame + [0] * max(0, 60 - len(frame))

def arp(dst, src, opcode, sender_mac, sender_ip, target_mac, target_ip):
    return pad(dst + src + [0x08, 0x06, 0, 1, 0x08, 0x00, 6, 4, 0, opcode] +
               sender_mac + sender_ip + target_mac + target_ip)

def ipv4(dst, src, src_ip, dst_ip, protocol, payload, ttl=64, ident=0x1234):
    total = 20 + len(payload)
    header = [0x45, 0, total >> 8, total & 0xFF, ident >> 8, ident & 0xFF, 0x40, 0,
              ttl, protocol, 0, 0] + src_ip + dst_ip
    c = checksum(header)
    header[10:12] = [c >> 8, c & 0xFF]
    return pad(dst + src + [0x08, 0x00] + header + payload)

def icmp(icmp_type, ident, seq, data):
    message = [icmp_type, 0, 0, 0, ident >> 8, ident & 0xFF, seq >> 8, seq & 0xFF] + data
    c = checksum(message)
    message[2:4] = [c >> 8, c & 0xFF]
    return message

def ping(dst, src, src_ip, dst_ip, ident, seq, data):
    return ipv4(dst, src, src_ip, dst_ip, 1, icmp(8, ident, seq, data))

def udp(dst, src, src_ip, dst_ip, src_port, dst_port, data, ident=0x1234):
    """A UDP packet without UDP checksum."""
    length = 8 + len(data)
    return ipv4(dst, src, src_ip, dst_ip, 17, [src_port >> 8, src_port & 0xFF, dst_port >> 8, dst_port & 0xFF,
                                               length >> 8, length & 0xFF, 0, 0] + data, ident=ident)

def arp_reply_to(request, mac, ip):
    """The reply to an ARP request for ip."""
    sender_mac, sender_ip = request[22:28], request[28:32]
    return arp(sender_mac, mac, 2, mac, ip, sender_mac, sender_ip)

def echo_reply_to(request, mac):
    """The reply to a ping: addresses swapped, type 0, the ICMP checksum computed
    again. The Ethernet padding of the request is kept."""
    reply = request[6:12] + mac + request[12:26] + request[30:34] + request[26:30] + request[34:]
    total = (reply[16] << 8) | reply[17]
    message = reply[34:14 + total]
    message[0] = 0
    message[2:4] = [0, 0]
    c = checksum(message)
    message[2:4] = [c >> 8, c & 0xFF]
    return reply[:34] + message + reply[14 + total:]

def same_reply(got, expected):
    """got equals expected, except that an ICMP checksum may be 0xFFFF where expected
    has 0x0000 (both are valid)."""
    if len(got) != len(expected):
        return False
    if expected[12:14] == [0x08, 0x00] and expected[23] == 1 and expected[36:38] == [0, 0]:
        return got[:36] + got[38:] == expected[:36] + expected[38:] and got[36:38] in ([0, 0], [0xFF, 0xFF])
    return got == expected
