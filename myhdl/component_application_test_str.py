from myhdl import *
from component_axi4s_address_switch import axi4s_address_switch
from component_axi4s_address_merge import axi4s_address_merge
from component_axi4s_address_branch import axi4s_address_branch
from component_function_debug_core import function_debug_core
from component_function_mdio_interface import function_mdio_interface
from component_function_gpio import function_gpio
from component_function_lcd_display import function_lcd_display
from component_function_xadc import function_xadc
from component_function_stream import function_stream
from component_function_flash import function_flash
from component_axi4s_merge import axi4s_merge
from component_axi4s_switch import axi4s_switch
from component_function_config import function_config
from component_function_macro import function_macro
from component_axi4s_reply_merge import axi4s_reply_merge
from interface_axi4s import Axi4sInterface



@block
def application_test_str(reset, clk, i, o, mdio_in, mdio_out_o, mdio_tristate_o, mdio_clk_o, debug0, gpo, gpi, lcd_data, lcd_e, lcd_rs, drp_addr, drp_di, drp_do, drp_en, drp_we, drp_rdy, flash_size, flash_sck, flash_cs_n, flash_mosi, flash_miso,
                         icap_clk, icap_cs_n, icap_rdwr_n, icap_i, icap_o, dna_clk, dna_read, dna_shift, dna_dout, usr_access,
                         macro_skip):
    mdio_out_r = Signal(False)
    mdio_tristate_r = Signal(False)
    mdio_clk_r = Signal(False)
    mdio_out = Signal(True)
    mdio_tristate = Signal(False)
    mdio_clk = Signal(False)
    funcaddr= 0x01
    funcaddr2= 0x03
    funcaddr3= 0x05
    funcaddr4= 0x07
    funcaddr5= 0x09
    funcaddr6= 0x0B
    funcaddr7= 0x0D
    funcaddr8= 0x0F
    funcaddr9= 0x11
    funcaddr10= 0x13
    #debug0 = Signal(modbv(0)[73:0])
    debug1 = Signal(modbv(0)[4:]) 

    i_debug0 = Axi4sInterface(8); 
    o_debug0 = Axi4sInterface(8);

    i_debug0_to_debug1 = Axi4sInterface(8); 
    o_debug0_to_debug1 = Axi4sInterface(8);

    i_debug1 = Axi4sInterface(8); 
    o_debug1 = Axi4sInterface(8);

    i_debug1_to_mdio0 = Axi4sInterface(8); 
    o_debug1_to_mdio0 = Axi4sInterface(8);

    i_mdio0 = Axi4sInterface(8); 
    o_mdio0 = Axi4sInterface(8);

    i_mdio0_to_gpio0 = Axi4sInterface(8);
    o_mdio0_to_gpio0 = Axi4sInterface(8);

    i_gpio0 = Axi4sInterface(8);
    o_gpio0 = Axi4sInterface(8);

    i_gpio0_to_lcd0 = Axi4sInterface(8);
    o_gpio0_to_lcd0 = Axi4sInterface(8);

    i_lcd0 = Axi4sInterface(8);
    o_lcd0 = Axi4sInterface(8);

    i_lcd0_to_xadc0 = Axi4sInterface(8);
    o_lcd0_to_xadc0 = Axi4sInterface(8);

    i_xadc0 = Axi4sInterface(8);
    o_xadc0 = Axi4sInterface(8);

    i_xadc0_to_stream0 = Axi4sInterface(8);
    o_xadc0_to_stream0 = Axi4sInterface(8);

    i_stream0 = Axi4sInterface(8);
    o_stream0 = Axi4sInterface(8);

    i_stream0_to_flash0 = Axi4sInterface(8);
    o_stream0_to_flash0 = Axi4sInterface(8);

    i_flash0 = Axi4sInterface(8);
    o_flash0 = Axi4sInterface(8);

    i_flash0_to_config0 = Axi4sInterface(8);
    o_flash0_to_config0 = Axi4sInterface(8);

    i_config0 = Axi4sInterface(8);
    o_config0 = Axi4sInterface(8);
    
    i_config0_to_macro0 = Axi4sInterface(8);
    o_config0_to_macro0 = Axi4sInterface(8);

    i_macro0 = Axi4sInterface(8);
    o_macro0 = Axi4sInterface(8);

    # the start-up macro: the replayer's requests and their replies; the requests pass
    # through the macro on their way to the chain, so it can record them. The flash
    # function takes requests from the chain and from the macro (an axi4s_merge); its
    # replies go to the macro while it says so (toMacro), else to the chain
    i_chain = Axi4sInterface(8);
    o_chain = Axi4sInterface(8);
    merged = Axi4sInterface(8);
    inject = Axi4sInterface(8);
    inject_replies = Axi4sInterface(8);
    i_flash_storage = Axi4sInterface(8);
    o_flash_storage = Axi4sInterface(8);
    i_flash1 = Axi4sInterface(8);
    o_flash1 = Axi4sInterface(8);
    toMacro = Signal(False)
    toChainFlash = Signal(True)

    through = Axi4sInterface(8);
 
    @always_comb
    def flash_route():
        toChainFlash.next = not toMacro

    reply_merge_inst = axi4s_reply_merge(reset, clk, i, o, inject, inject_replies, merged, o_chain)

    axi4s_address_branch_inst = axi4s_address_branch(reset, clk, i_chain, o_chain, i_debug0, o_debug0, funcaddr, i_debug0_to_debug1, o_debug0_to_debug1)
    debug_core_inst0 = function_debug_core(reset, clk, i_debug0, o_debug0, debug0, 1024)
    
    axi4s_address_branch_inst2 = axi4s_address_branch(reset, clk, o_debug0_to_debug1, i_debug0_to_debug1, i_debug1, o_debug1, funcaddr2, i_debug1_to_mdio0, o_debug1_to_mdio0)
    debug_core_inst1 = function_debug_core(reset, clk, i_debug1, o_debug1, debug1, 512*8)

    axi4s_address_branch_inst3 = axi4s_address_branch(reset, clk, o_debug1_to_mdio0, i_debug1_to_mdio0, i_mdio0, o_mdio0, funcaddr3, i_mdio0_to_gpio0, o_mdio0_to_gpio0)
    mdio_interface_inst0 = function_mdio_interface(reset, clk, i_mdio0, o_mdio0, mdio_in, mdio_out, mdio_tristate, mdio_clk)

    axi4s_address_branch_inst4 = axi4s_address_branch(reset, clk, o_mdio0_to_gpio0, i_mdio0_to_gpio0, i_gpio0, o_gpio0, funcaddr4, i_gpio0_to_lcd0, o_gpio0_to_lcd0)
    gpio_inst0 = function_gpio(reset, clk, i_gpio0, o_gpio0, gpo, gpi)

    axi4s_address_branch_inst5 = axi4s_address_branch(reset, clk, o_gpio0_to_lcd0, i_gpio0_to_lcd0, i_lcd0, o_lcd0, funcaddr5, i_lcd0_to_xadc0, o_lcd0_to_xadc0)
    lcd_inst0 = function_lcd_display(reset, clk, i_lcd0, o_lcd0, lcd_data, lcd_e, lcd_rs)

    axi4s_address_branch_inst6 = axi4s_address_branch(reset, clk, o_lcd0_to_xadc0, i_lcd0_to_xadc0, i_xadc0, o_xadc0, funcaddr6, i_xadc0_to_stream0, o_xadc0_to_stream0)
    xadc_inst0 = function_xadc(reset, clk, i_xadc0, o_xadc0, drp_addr, drp_di, drp_do, drp_en, drp_we, drp_rdy)

    axi4s_address_branch_inst7 = axi4s_address_branch(reset, clk, o_xadc0_to_stream0, i_xadc0_to_stream0, i_stream0, o_stream0, funcaddr7, i_stream0_to_flash0, o_stream0_to_flash0)
    stream_inst0 = function_stream(reset, clk, i_stream0, o_stream0)

    axi4s_address_branch_inst8 = axi4s_address_branch(reset, clk, o_stream0_to_flash0, i_stream0_to_flash0, i_flash0, o_flash0, funcaddr8, i_flash0_to_config0, o_flash0_to_config0)
    flash_merge_inst0 = axi4s_merge(reset, clk, i_flash0, i_flash_storage, i_flash1)
    flash_inst0 = function_flash(reset, clk, i_flash1, o_flash1, flash_size, flash_sck, flash_cs_n, flash_mosi, flash_miso)
    flash_switch_inst0 = axi4s_switch(reset, clk, o_flash1, o_flash0, o_flash_storage, toChainFlash, toMacro)

    axi4s_address_branch_inst9 = axi4s_address_branch(reset, clk, o_flash0_to_config0, i_flash0_to_config0, i_config0, o_config0, funcaddr9, i_config0_to_macro0, o_config0_to_macro0)
    config_inst0 = function_config(reset, clk, i_config0, o_config0, icap_clk, icap_cs_n, icap_rdwr_n, icap_i, icap_o,
                                   dna_clk, dna_read, dna_shift, dna_dout, usr_access)

    axi4s_address_branch_inst10 = axi4s_address_branch(reset, clk, o_config0_to_macro0, i_config0_to_macro0, i_macro0, o_macro0, funcaddr10, through, through)
    macro_inst0 = function_macro(reset, clk, i_macro0, o_macro0, merged, i_chain, inject, inject_replies, i_flash_storage, o_flash_storage,
                                 toMacro, flash_size, macro_skip, [funcaddr10, funcaddr8, funcaddr9])

    @always_comb
    def comb():
        debug1.next = concat(mdio_clk_r, mdio_tristate_r, mdio_out_r, mdio_in)#Signal(modbv(-1)[13:0])
        mdio_out_o.next = mdio_out_r
        mdio_tristate_o.next = mdio_tristate_r
        mdio_clk_o.next = mdio_clk_r

    @always_seq(clk.posedge, reset=reset)
    def logic():
        mdio_out_r.next = mdio_out
        mdio_tristate_r.next = mdio_tristate
        mdio_clk_r.next = mdio_clk
        #debug0.next=debug0+1
        #debug1.next=debug1+1

    return axi4s_address_branch_inst, debug_core_inst0, axi4s_address_branch_inst2, debug_core_inst1, axi4s_address_branch_inst3, mdio_interface_inst0, axi4s_address_branch_inst4, gpio_inst0, axi4s_address_branch_inst5, lcd_inst0, axi4s_address_branch_inst6, xadc_inst0, axi4s_address_branch_inst7, stream_inst0, axi4s_address_branch_inst8, flash_merge_inst0, flash_inst0, flash_switch_inst0, axi4s_address_branch_inst9, config_inst0, axi4s_address_branch_inst10, macro_inst0, reply_merge_inst, flash_route, logic, comb
