from myhdl import *
from interface_axi4s import Axi4sInterface
from component_application_test_str import application_test_str
from component_axi4s_last_deescaper import axi4s_last_deescaper
from component_axi4s_last_escaper import axi4s_last_escaper
from simutil_component_tcp_rx import tcp_rx
from simutil_component_tcp_tx import tcp_tx
from simutil_component_udp import udp_rx, udp_tx
from simutil_spi_flash import spi_flash_model
from simutil_icap import icap_model, dna_model, IDCODE, STAT, BOOTSTS
from tcp import TcpServer
import socket, sys

# The application as on the board, without the UART: escaped frames come from and go to
# client_application_test.py over TCP on localhost:8080. The simulation stops when the
# client disconnects. With the argument udp, frames come and go over UDP on
# localhost:4660 instead, one per datagram, as over Ethernet. Either way it stops after
# 1000000 clocks.
# There is no PHY model: mdio_in is tied high, so MDIO reads give FFFF. The SPI flash is
# a model of 32 MB, empty at the start. The configuration port is a model of an XC7A200T
# that booted from SPI flash.
FLASH_SIZE = 1 << 25

@block
def interactive_application_test(conn, udp=None):
    clk = Signal(False)
    reset = ResetSignal(0, active=1, isasync=False)
    frameError = Signal(False)

    streamIn = Axi4sInterface(8)
    streamInDeescaped = Axi4sInterface(8)
    streamOut = Axi4sInterface(8)
    streamOutEscaped = Axi4sInterface(8)

    mdio_in = Signal(True)
    mdio_out = Signal(False)
    mdio_tristate = Signal(False)
    mdio_clk = Signal(False)

    debug0 = Signal(modbv(0)[16:])
    gpo = Signal(intbv(0)[8:])
    gpi = Signal(intbv(0)[13:])
    lcd_data = Signal(intbv(0)[4:])
    lcd_e = Signal(False)
    lcd_rs = Signal(False)
    drp_addr = Signal(intbv(0)[7:])
    drp_di = Signal(intbv(0)[16:])
    drp_do = Signal(intbv(0)[16:])
    drp_en = Signal(False)
    drp_we = Signal(False)
    drp_rdy = Signal(False)
    flash_size = Signal(intbv(FLASH_SIZE)[32:])
    flash_sck, flash_cs_n, flash_mosi, flash_miso = Signal(False), Signal(True), Signal(False), Signal(False)
    flash_inst = spi_flash_model(clk, flash_sck, flash_cs_n, flash_mosi, flash_miso, {}, FLASH_SIZE, [], [])
    icap_clk, icap_cs_n, icap_rdwr_n = Signal(False), Signal(True), Signal(False)
    icap_i, icap_o = Signal(intbv(0)[32:]), Signal(intbv(0)[32:])
    dna_clk, dna_read, dna_shift, dna_dout = Signal(False), Signal(False), Signal(False), Signal(False)
    usr_access = Signal(intbv(0x5B2C8A4D)[32:])
    macro_skip = Signal(False)
    icap_inst = icap_model(icap_clk, icap_cs_n, icap_rdwr_n, icap_i, icap_o, {IDCODE: 0x03636093, STAT: 0x401079FC, BOOTSTS: 0x00000001}, [], [])
    dna_inst = dna_model(dna_clk, dna_read, dna_shift, dna_dout, 0x0123456789ABCDE)
    counter = Signal(modbv(0)[8:])

    if udp:
        peer = {}
        i_stdin = udp_rx(reset, clk, streamInDeescaped, udp, peer)
        i_axi4s_last_deescaper = None
    else:
        i_stdin = tcp_rx(reset, clk, streamIn, conn)
        i_axi4s_last_deescaper = axi4s_last_deescaper(reset, clk, streamIn, streamInDeescaped, frameError, 0xc0, 0x03)
    application_test_str_inst = application_test_str(reset, clk, streamInDeescaped, streamOut, mdio_in, mdio_out, mdio_tristate, mdio_clk, debug0, gpo, gpi, lcd_data, lcd_e, lcd_rs, drp_addr, drp_di, drp_do, drp_en, drp_we, drp_rdy, flash_size, flash_sck, flash_cs_n, flash_mosi, flash_miso,
                         icap_clk, icap_cs_n, icap_rdwr_n, icap_i, icap_o, dna_clk, dna_read, dna_shift, dna_dout, usr_access,
                         macro_skip)
    if udp:
        i_axi4s_last_escaper = None
        i_stdout = udp_tx(reset, clk, streamOut, udp, peer)
    else:
        i_axi4s_last_escaper = axi4s_last_escaper(reset, clk, streamOut, streamOutEscaped, 0xc0, 0x03)
        i_stdout = tcp_tx(reset, clk, streamOutEscaped, conn)

    # Debug core 1 sees the GPIO outputs (bits 7:0) and a counter (15:8). The GPIO inputs
    # read the counter (bits 7:0) and GPIO outputs 4:0 (12:8).
    @always_seq(clk.posedge, reset=reset)
    def count():
        counter.next = counter + 1

    @always_comb
    def gpio_wiring():
        debug0.next = concat(counter, gpo)
        gpi.next = concat(gpo[5:], counter)

    @always(delay(10))
    def clkgen():
        clk.next = not clk

    @instance
    def monitor():
        for i in range(1000000):
            yield clk.posedge
        raise StopSimulation("Simulation did not end within 1000000 clocks")

    @instance
    def gen_reset():
        reset.next = 1
        for i in range(3):
            yield clk.posedge
        reset.next = 0

    return [g for g in (clkgen, gen_reset, monitor, count, gpio_wiring, i_stdin, i_axi4s_last_deescaper,
                        application_test_str_inst, i_axi4s_last_escaper, i_stdout, flash_inst, icap_inst, dna_inst) if g is not None]

if sys.argv[1:] == ['udp']:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("localhost", 4660))
    sock.setblocking(False)
    print("Simulating, frames over UDP on localhost:4660")
    tb = interactive_application_test(None, sock)
else:
    srv = TcpServer("localhost", 8080)
    print("Waiting for a client on localhost:8080")
    conn = srv.getConnection()
    conn.conn.settimeout(0)
    print("Got connection, starting simulation")
    tb = interactive_application_test(conn)
tb.config_sim(trace=True)
tb.run_sim()
print("Simulation done")
