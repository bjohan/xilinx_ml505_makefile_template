from myhdl import block, instance, always, Signal

# Model of an SPI NOR flash in mode 0, like the N25Q256: read ID 9F, read status 05
# (bit 0 busy, bit 1 write enabled), write enable 06, write disable 04, read 03,
# page program 02 (wraps within the 256-byte page, bits only go from 1 to 0), sector
# erase D8 (64 KB), write and read the extended address register C5/C8 (address bit 24
# and up), and read 13 with a 4-byte address, which leaves out that register. As on the
# AC701's N25Q256 there is no 4-byte program or erase (12, DC are ignored). Commands other
# than 05 are ignored while busy. mem is a dict of the bytes that are not FF. problems
# collects protocol errors; transactions gets the number of bytes of each.
ID = [0x20, 0xBA, 0x19]

@block
def spi_flash_model(clk, sck, cs_n, mosi, miso, mem, size, problems, transactions,
                    busyClocks=300, eraseClocks=3000, csHighMin=13, id=ID):
    st = dict(rx=[], bits=0, byte=0, out=0, outBits=0, wel=False, busy=0, ext=0, nRead=0, high=0)

    def address():
        # the address and the number of address bytes
        rx = st['rx']
        if rx[0] == 0x13:
            return (rx[1] << 24 | rx[2] << 16 | rx[3] << 8 | rx[4]) % size, 4
        return (st['ext'] << 24 | rx[1] << 16 | rx[2] << 8 | rx[3]) % size, 3

    def respond():
        # The byte to send after the bytes received so far
        rx = st['rx']
        if rx[0] == 0x9F:
            n = len(rx) - 1
            return id[n] if n < len(id) else 0
        if rx[0] == 0x05:
            return int(st['busy'] > 0) | int(st['wel']) << 1
        if rx[0] == 0xC8:
            return st['ext']
        if rx[0] in (0x03, 0x13) and len(rx) >= 4 + (rx[0] == 0x13):
            a, n = address()
            return mem.get((a + len(rx) - 1 - n) % size, 0xFF)
        return 0xFF

    @instance
    def select():
        while True:
            yield cs_n.negedge
            if sck:
                problems.append("cs_n fell while sck was high")
            if st['high'] < csHighMin:
                problems.append("cs_n high for %d clocks, at least %d needed" % (st['high'], csHighMin))
            st['rx'], st['bits'], st['outBits'] = [], 0, 0
            yield cs_n.posedge
            if sck:
                problems.append("cs_n rose while sck was high")
            st['high'] = 0
            rx = st['rx']
            transactions.append(len(rx))
            if st['bits']:
                problems.append("cs_n rose after %d bits of a byte" % st['bits'])
                continue
            if not rx or (st['busy'] and rx[0] != 0x05):
                continue
            if rx[0] == 0x06 and len(rx) == 1:
                st['wel'] = True
            elif rx[0] == 0x04 and len(rx) == 1:
                st['wel'] = False
            elif rx[0] == 0x02 and len(rx) >= 5 and st['wel']:
                a, k = address()
                for n, d in enumerate(rx[1 + k:]):
                    p = (a & ~0xFF) | ((a + n) & 0xFF)
                    v = mem.get(p, 0xFF) & d
                    if v == 0xFF:
                        mem.pop(p, None)
                    else:
                        mem[p] = v
                st['wel'], st['busy'] = False, busyClocks
            elif rx[0] == 0xD8 and len(rx) == 4 and st['wel']:
                base = address()[0] & ~0xFFFF
                for p in [p for p in mem if base <= p < base + 0x10000]:
                    del mem[p]
                st['wel'], st['busy'] = False, eraseClocks
            elif rx[0] == 0xC5 and len(rx) == 2 and st['wel']:
                st['ext'], st['wel'] = rx[1] & 1, False

    @instance
    def rise():
        while True:
            yield sck.posedge
            if cs_n:
                continue
            st['byte'] = (st['byte'] << 1 | int(mosi)) & 0xFF
            st['bits'] += 1
            if st['bits'] == 8:
                st['rx'].append(st['byte'])
                st['bits'] = 0

    @instance
    def fall():
        while True:
            yield sck.negedge
            if cs_n:
                continue
            if st['bits'] == 0 and st['rx']:
                st['out'], st['outBits'] = respond(), 8
            if st['outBits']:
                st['outBits'] -= 1
                miso.next = (st['out'] >> st['outBits']) & 1

    @always(clk.posedge)
    def timer():
        if st['busy']:
            st['busy'] -= 1
        if cs_n:
            st['high'] += 1

    return select, rise, fall, timer
