from myhdl import *
from interface_axi4s import Axi4sInterface

from component_application_test_str import application_test_str

def convert_axi4s_application_test_str(hdl):
    clk = Signal(False)
    reset = ResetSignal(False, active=1, isasync=False)
    
    streamIn = Axi4sInterface(8)
    streamOut = Axi4sInterface(8) 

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
    flash_size = Signal(intbv(0)[32:])
    flash_sck, flash_cs_n, flash_mosi, flash_miso = Signal(False), Signal(True), Signal(False), Signal(False)
    icap_clk, icap_cs_n, icap_rdwr_n = Signal(False), Signal(True), Signal(False)
    icap_i, icap_o = Signal(intbv(0)[32:]), Signal(intbv(0)[32:])
    dna_clk, dna_read, dna_shift, dna_dout = Signal(False), Signal(False), Signal(False), Signal(False)
    usr_access = Signal(intbv(0)[32:])
    macro_skip = Signal(False)
    application_test_str_inst = application_test_str(reset, clk, streamIn, streamOut, mdio_in, mdio_out, mdio_tristate, mdio_clk, debug0, gpo, gpi, lcd_data, lcd_e, lcd_rs, drp_addr, drp_di, drp_do, drp_en, drp_we, drp_rdy, flash_size, flash_sck, flash_cs_n, flash_mosi, flash_miso,
                         icap_clk, icap_cs_n, icap_rdwr_n, icap_i, icap_o, dna_clk, dna_read, dna_shift, dna_dout, usr_access,
                         macro_skip)

    application_test_str_inst.convert(hdl=hdl);


convert_axi4s_application_test_str(hdl='VHDL')
