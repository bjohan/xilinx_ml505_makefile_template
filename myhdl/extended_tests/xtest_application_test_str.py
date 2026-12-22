import random, struct
import xtb
from myhdl import block, Signal, modbv, intbv
from component_application_test_str import application_test_str
from xtest_mdio_interface import phy
from xtest_function_mdio_interface import word
from simutil_spi_flash import spi_flash_model, ID
from simutil_icap import icap_model, dna_model, IDCODE, swap

# The whole application as the PC sees it (functions/interface.py). Debug cores sit
# at addresses 1 and 3, the MDIO interface at 5, the GPIO at 7, the LCD display at 9,
# the XADC at B, the stream at D, the flash at F, the configuration port at 11, the
# start-up macro at 13 (the flash is empty, so nothing is replayed). The PC sends a broadcast [FF], MDIO commands to
# [5, ...], GPIO requests to [7, ...], text to [9, ...], a register read to [B, ...] (the
# DRP is not connected, so it times out), a status request to [D, ...], a raw flash ID read
# to [F, ...], an IDCODE read to [11, ...], a status request to [13] and a frame to an unknown address. Every function answers the
# broadcast with [address, FF, function id] (the debug cores, the GPIO and the display
# also with their sizes), commands are answered as [address, FF, answer], and the
# broadcast and the unknown frame come back unchanged.
# Answers from different sources may interleave.
GPI = 0x1A5A
FLASH_SIZE = 1 << 25
USR, DNA = 0x5B2C8A4D, 0x0123456789ABCDE
@block
def bench(reset, clk, i, o, regs, frames):
    mdio_in, mdio_out, mdio_t, mdc = Signal(True), Signal(False), Signal(False), Signal(False)
    debug0 = Signal(modbv(0x1234)[16:])
    gpo, gpi = Signal(intbv(0)[8:]), Signal(intbv(GPI)[13:])
    lcd_data, lcd_e, lcd_rs = Signal(intbv(0)[4:]), Signal(False), Signal(False)
    drp_addr, drp_di, drp_do = Signal(intbv(0)[7:]), Signal(intbv(0)[16:]), Signal(intbv(0)[16:])
    drp_en, drp_we, drp_rdy = Signal(False), Signal(False), Signal(False)
    flash_size = Signal(intbv(FLASH_SIZE)[32:])
    flash_sck, flash_cs_n, flash_mosi, flash_miso = Signal(False), Signal(True), Signal(False), Signal(False)
    icap_clk, icap_cs_n, icap_rdwr_n = Signal(False), Signal(True), Signal(False)
    icap_i, icap_o = Signal(intbv(0)[32:]), Signal(intbv(0)[32:])
    dna_clk, dna_read, dna_shift, dna_dout = Signal(False), Signal(False), Signal(False), Signal(False)
    usr_access = Signal(intbv(USR)[32:])
    macro_skip = Signal(False)
    return (application_test_str(reset, clk, i, o, mdio_in, mdio_out, mdio_t, mdc, debug0, gpo, gpi, lcd_data, lcd_e, lcd_rs, drp_addr, drp_di, drp_do, drp_en, drp_we, drp_rdy,
                                 flash_size, flash_sck, flash_cs_n, flash_mosi, flash_miso,
                                 icap_clk, icap_cs_n, icap_rdwr_n, icap_i, icap_o, dna_clk, dna_read, dna_shift, dna_dout, usr_access,
                                 macro_skip),
            phy(mdc, mdio_out, mdio_t, mdio_in, regs, frames),
            spi_flash_model(clk, flash_sck, flash_cs_n, flash_mosi, flash_miso, {}, FLASH_SIZE, [], []),
            icap_model(icap_clk, icap_cs_n, icap_rdwr_n, icap_i, icap_o, {IDCODE: 0x03636093}, [], [], 0),
            dna_model(dna_clk, dna_read, dna_shift, dna_dout, DNA))

def run(seed, pattern, trace):
    rnd = random.Random(seed)
    regs, frames, model = {}, [], {}
    inputs = [[0xFF]]
    mdio = [[5, 0xFF, 2]]
    for _ in range(3):
        pa, ra = rnd.randint(0, 31), rnd.choice([0, 1, 4])
        if rnd.random() < 0.5:
            v = rnd.randint(0, 0xFFFF)
            model[(pa, ra)] = v
            cmd = word(0, pa, ra, v)
            answer = cmd
        else:
            cmd = word(1, pa, ra, 0)
            answer = word(1, pa, ra, model.get((pa, ra), 0xDEAD))
        inputs.append([5] + list(struct.pack("<I", cmd)))
        mdio.append([5, 0xFF] + list(struct.pack("<I", answer)))
    gpio = [[7, 0xFF, 3], [7, 0xFF] + list(struct.pack("<II", 3, (13 << 16) | 8))]
    outputs = 0
    for _ in range(2):
        mask, value = rnd.getrandbits(32), rnd.getrandbits(32)
        outputs = (outputs & ~mask | value & mask) & 0xFF
        inputs.append([7] + list(struct.pack("<II", mask, value)))
        gpio.append([7, 0xFF] + list(struct.pack("<II", outputs, GPI)))
    lcd = [[9, 0xFF, 4], [9, 0xFF] + list(struct.pack("<II", 4, (2 << 16) | 16))]
    text = [rnd.randrange(0x20, 0x7F) for _ in range(rnd.randint(1, 2))]
    inputs.append([9, 0x01] + text)
    lcd.append([9, 0xFF] + list(struct.pack("<II", len(text), (2 << 16) | 16)))
    reg = rnd.randrange(0x80)
    inputs.append([0x0B] + list(struct.pack("<I", reg)))
    xadc = [[0x0B, 0xFF, 5], [0x0B, 0xFF] + list(struct.pack("<I", reg | 0x100))]
    inputs.append([0x0D] + list(struct.pack("<III", 2, 0, 0)))
    stream = [[0x0D, 0xFF, 6], [0x0D, 0xFF] + [0] * 12]
    inputs.append([0x0F] + list(struct.pack("<BIH", 0, 0, 3)) + [0x9F])
    flash = [[0x0F, 0xFF, 10], [0x0F, 0xFF] + list(struct.pack("<II", 10, FLASH_SIZE)), [0x0F, 0xFF, 0] + ID]
    idread = [0xFFFFFFFF, 0xAA995566, 0x20000000, 0x28018001, 0x20000000, 0x20000000]
    inputs.append([0x11, 1, 0] + [b for w in idread for b in struct.pack("<I", swap(w))])
    config = [[0x11, 0xFF, 8], [0x11, 0xFF] + list(struct.pack("<IIII", 8, USR, DNA & 0xFFFFFFFF, DNA >> 32)),
              [0x11, 0xFF, 0] + list(struct.pack("<I", swap(0x03636093)))]
    inputs.append([0x13, 0, 0, 0, 0])
    macro = [[0x13, 0xFF, 9], [0x13, 0xFF] + list(struct.pack("<II", 9, 0x0F00000)), [0x13, 0xFF] + [0] * 8]
    inputs.append([0x15, 0x42, 0x43])
    debug0 = [[1, 0xFF, 1], [1, 0xFF] + list(struct.pack("<III", 1, 16, 1024)) + [0, 0]]
    debug1 = [[3, 0xFF, 1], [3, 0xFF] + list(struct.pack("<III", 1, 4, 4096)) + [0]]
    echo = [[0xFF], [0x15, 0x42, 0x43]]
    xtb.run_stream("application_test_str", bench, lambda reset, clk, i, o: (reset, clk, i, o, regs, frames),
                   inputs, debug0 + debug1 + mdio + gpio + lcd + xadc + stream + flash + config + macro + echo, pattern, seed, interleave={0: [debug0, debug1, mdio, gpio, lcd, xadc, stream, flash, config, macro, echo]},
                   bubbles_fixed=10**6, word_cycles=1500, trace=trace)

if __name__ == "__main__":
    xtb.main("application_test_str", run)
