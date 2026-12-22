from myhdl import block, instance, Signal

# Model of the configuration port as the 7 series and Virtex-5 have it (UG470, UG191):
# words go in with the bits of each byte swapped. After the sync word AA995566, type 1
# packets (bits 31:29 = 001, op 28:27: 1 read, 2 write; register 17:13; count 10:0)
# write or read registers. Read words come out, swapped, after latency read clocks
# (cs_n low, rdwr_n high) counted from the last write; before that it gives 0. With
# cs_n high a clock does nothing. CMD (4) 0F is IPROG: restartClocks clocks later the
# restart is appended to reboots with WBSTAR (16); 0D is DESYNC. regs holds the register
# values. problems gets protocol errors, such as rdwr_n changing in a clock with cs_n
# low; written, if given, every word written.
IDCODE, STAT, BOOTSTS, WBSTAR, CMD = 12, 7, 22, 16, 4

def swap(w):
    """Reverses the bits of each byte of a 32-bit word."""
    return int.from_bytes(bytes(int('{:08b}'.format(b)[::-1], 2) for b in w.to_bytes(4, 'big')), 'big')

@block
def icap_model(icap_clk, icap_cs_n, icap_rdwr_n, icap_i, icap_o, regs, reboots, problems, latency=3, written=None,
               restartClocks=8):
    st = dict(synced=False, reg=None, count=0, out=[], reads=0, rdwr=None, restart=0)
    written = [] if written is None else written

    @instance
    def port():
        while True:
            yield icap_clk.posedge
            if st['restart']:
                st['restart'] -= 1
                if not st['restart']:
                    reboots.append(regs.get(WBSTAR, 0))
                    st['synced'], st['count'] = False, 0
            if st['rdwr'] is not None and st['rdwr'] != bool(icap_rdwr_n) and not icap_cs_n:
                problems.append("rdwr_n changed in a clock with cs_n low")
            st['rdwr'] = bool(icap_rdwr_n)
            if icap_cs_n:
                continue
            if icap_rdwr_n:
                st['reads'] += 1
                if st['reads'] > latency and st['out']:
                    icap_o.next = swap(st['out'].pop(0))
                else:
                    icap_o.next = 0
                continue
            st['reads'] = 0
            w = swap(int(icap_i))
            written.append(w)
            if not st['synced']:
                st['synced'] = w == 0xAA995566
            elif st['count']:
                st['count'] -= 1
                regs[st['reg']] = w
                if st['reg'] == CMD and w == 0x0F:
                    st['restart'] = restartClocks
                elif st['reg'] == CMD and w == 0x0D:
                    st['synced'] = False
            elif w >> 29 == 1:
                op, reg, n = (w >> 27) & 3, (w >> 13) & 0x1F, w & 0x7FF
                if op == 2:
                    st['reg'], st['count'] = reg, n
                elif op == 1:
                    st['out'] += [regs.get(reg, 0)] * n

    return port

@block
def dna_model(dna_clk, dna_read, dna_shift, dna_dout, dna):
    st = dict(r=0)

    @instance
    def port():
        while True:
            yield dna_clk.posedge
            if dna_read:
                st['r'] = dna
            elif dna_shift:
                st['r'] = (st['r'] << 1) & ((1 << 57) - 1)
            dna_dout.next = (st['r'] >> 56) & 1

    return port
