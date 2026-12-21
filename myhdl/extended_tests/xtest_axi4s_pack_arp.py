import random
import xtb
from myhdl import block, always_comb, Signal, intbv
from component_axi4s_pack_arp import axi4s_pack_arp

# The ARP fields are sent as one 28-byte frame, each field lowest byte first.
# A register adapter turns a one-word input stream (all fields) into the field registers.
SIZES = [2, 2, 1, 1, 2, 6, 4, 6, 4]         # bytes per field, in frame order

@block
def bench(reset, clk, i, o):
    fields = [Signal(intbv(0)[8 * n:]) for n in SIZES]
    valid, ready = Signal(False), Signal(False)
    dut = axi4s_pack_arp(reset, clk, o, *fields, valid, ready)
    f0, f1, f2, f3, f4, f5, f6, f7, f8 = fields

    @always_comb
    def adapter():
        f0.next = i.data[16:0]
        f1.next = i.data[32:16]
        f2.next = i.data[40:32]
        f3.next = i.data[48:40]
        f4.next = i.data[64:48]
        f5.next = i.data[112:64]
        f6.next = i.data[144:112]
        f7.next = i.data[192:144]
        f8.next = i.data[224:192]
        valid.next = i.valid
        i.ready.next = ready
    return dut, adapter

def run(seed, pattern, trace):
    rnd = random.Random(seed)
    values = [rnd.randint(0, (1 << 224) - 1) for _ in range(20)]
    xtb.run_stream("axi4s_pack_arp", bench, lambda reset, clk, i, o: (reset, clk, i, o),
                   [[v] for v in values], [list(v.to_bytes(28, 'little')) for v in values], pattern, seed,
                   width=224, owidth=8, bubbles_per_frame=PER_FRAME, trace=trace)

PER_FRAME = 1
if __name__ == "__main__":
    xtb.main("axi4s_pack_arp", run)
