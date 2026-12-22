-- AC701 top level: application_test_str over the USB-UART at 115200 baud and over UDP
-- port 4660; replies go to whichever sent the last request.
-- Ethernet: ethernet_udp receives and sends UDP and answers ARP and ping for
-- 192.168.1.10, from 02:00:00:00:00:01, over RGMII at 1 Gb/s. LED 3 toggles for each good
-- frame received, LED 2 for each dropped one. MDIO and the PHY reset are connected.
-- GPIO outputs 1:0 drive LEDs 1:0; inputs 3:0 read the DIP switches, 12:8 the buttons
-- N, E, S, W, C. Debug core 1 sees the GPIO inputs. The character display is written
-- only, so RW is low. The XADC samples temperature, VCCINT, VCCAUX, VCCBRAM and VP/VN
-- continuously, with calibration, at ADCCLK = 125 MHz / 5 = 25 MHz.
-- The SPI flash (32 MB) is used one bit wide: D0 out, D1 in, W# and HOLD# high; its
-- clock is the configuration clock pin, so it goes out through STARTUPE2.
-- The configuration port (ICAPE2), the DNA and USR_ACCESS (the build time) are read by the
-- function at address 11.
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
library unisim;
use unisim.vcomponents.all;
use work.all;

entity ac701_top is
    port (
        sysclk_p, sysclk_n : in std_logic;
        cpu_reset : in std_logic;
        uart_rx : in std_logic;
        uart_tx : out std_logic;
        led : out std_logic_vector(3 downto 0);
        dip_sw : in std_logic_vector(3 downto 0);
        button : in std_logic_vector(4 downto 0); -- N, E, S, W, C
        phy_reset_n : out std_logic;
        phy_mdc : out std_logic;
        phy_mdio : inout std_logic;
        lcd_db : out std_logic_vector(7 downto 4);
        lcd_e : out std_logic;
        lcd_rs : out std_logic;
        lcd_rw : out std_logic;
        vp, vn : in std_logic;
        rgmii_rxc : in std_logic;
        rgmii_rx_ctl : in std_logic;
        rgmii_rxd : in std_logic_vector(3 downto 0);
        rgmii_txc : out std_logic;
        rgmii_tx_ctl : out std_logic;
        rgmii_txd : out std_logic_vector(3 downto 0);
        flash_d0 : out std_logic;
        flash_d1 : in std_logic;
        flash_d2, flash_d3 : out std_logic;
        flash_cs_n : out std_logic
    );
end ac701_top;

architecture rtl of ac701_top is
    signal clk, clk_200, locked, rst : std_logic;

    signal rx_data : unsigned(7 downto 0);
    signal rx_valid, rx_ready : std_logic;
    signal i_framed_data : unsigned(7 downto 0);
    signal i_framed_valid, i_framed_ready, i_framed_last : std_logic;
    signal o_framed_data : unsigned(7 downto 0);
    signal o_framed_valid, o_framed_ready, o_framed_last : std_logic;
    -- The application's requests and replies, and UDP's
    signal request_data, reply_data : unsigned(7 downto 0);
    signal request_valid, request_ready, request_last : std_logic;
    signal reply_valid, reply_ready, reply_last : std_logic;
    signal udp_request_data, udp_reply_data : unsigned(7 downto 0);
    signal udp_request_valid, udp_request_ready, udp_request_last : std_logic;
    signal udp_reply_valid, udp_reply_ready, udp_reply_last : std_logic;
    signal tx_data : unsigned(7 downto 0);
    signal tx_valid, tx_ready : std_logic;

    signal mdio_tristate, mdio_to_phy, mdio_from_phy : std_logic;
    signal gpo : unsigned(7 downto 0);
    signal gpi : unsigned(12 downto 0);
    signal debug0 : unsigned(15 downto 0);
    signal lcd_data : unsigned(3 downto 0);
    signal drp_addr : unsigned(6 downto 0);
    signal drp_di, drp_do : unsigned(15 downto 0);
    signal drp_do_slv : std_logic_vector(15 downto 0);
    signal drp_en, drp_we, drp_rdy : std_logic;
    signal flash_sck : std_logic;
    signal icap_clk, icap_cs_n, icap_rdwr_n, dna_clk, dna_read, dna_shift, dna_dout : std_logic;
    signal icap_i, icap_o, usr_access : unsigned(31 downto 0);
    signal icap_o_slv, usr_access_slv : std_logic_vector(31 downto 0);

    -- Fields are sent lowest byte first, so addresses are stored byte-reversed
    function reverse_bytes(a : unsigned) return unsigned is
        constant bytes : integer := a'length / 8;
        variable v, r : unsigned(a'length - 1 downto 0);
    begin
        v := a;
        for n in 0 to bytes - 1 loop
            r(8*n + 7 downto 8*n) := v(8*(bytes - n) - 1 downto 8*(bytes - n - 1));
        end loop;
        return r;
    end function;
    constant mac : unsigned(47 downto 0) := reverse_bytes(x"020000000001"); -- 02:00:00:00:00:01
    constant ip : unsigned(31 downto 0) := reverse_bytes(x"C0A8010A");      -- 192.168.1.10
    constant udp_port : unsigned(15 downto 0) := reverse_bytes(to_unsigned(4660, 16));
    signal clk_rx : std_logic;
    signal rst_rx_meta, rst_rx : std_logic := '1';
    signal gmii_rxd, gmii_txd : unsigned(7 downto 0);
    signal gmii_rx_dv, gmii_tx_en, gmii_tx_er : std_logic;
    signal good_frame, bad_frame : std_logic;
    signal good_toggle, bad_toggle : std_logic := '0';
begin
    i_clk : entity work.ac701_clk
    port map (sysclk_p => sysclk_p, sysclk_n => sysclk_n, rst => cpu_reset,
              clk_125 => clk, clk_200 => clk_200, locked => locked);
    rst <= cpu_reset or not locked;

    i_rs232rx : entity work.rs232rx
    port map (reset => rst, clk => clk, rxdi => uart_rx, baudDiv => to_unsigned(1085, 24),
              o_data => rx_data, o_valid => rx_valid, o_ready => rx_ready, o_last => open);

    i_deescaper : entity work.axi4s_last_deescaper
    port map (reset => rst, clk => clk, frameError => open,
              i_data => rx_data, i_valid => rx_valid, i_ready => rx_ready,
              o_data => i_framed_data, o_valid => i_framed_valid, o_ready => i_framed_ready, o_last => i_framed_last);

    i_reply_router : entity work.axi4s_reply_router
    port map (reset => rst, clk => clk,
              ia_data => i_framed_data, ia_valid => i_framed_valid, ia_ready => i_framed_ready, ia_last => i_framed_last,
              ib_data => udp_request_data, ib_valid => udp_request_valid, ib_ready => udp_request_ready, ib_last => udp_request_last,
              o_data => request_data, o_valid => request_valid, o_ready => request_ready, o_last => request_last,
              r_data => reply_data, r_valid => reply_valid, r_ready => reply_ready, r_last => reply_last,
              oa_data => o_framed_data, oa_valid => o_framed_valid, oa_ready => o_framed_ready, oa_last => o_framed_last,
              ob_data => udp_reply_data, ob_valid => udp_reply_valid, ob_ready => udp_reply_ready, ob_last => udp_reply_last);

    i_application : entity work.application_test_str
    port map (reset => rst, clk => clk,
              mdio_in => mdio_from_phy, mdio_out_o => mdio_to_phy, mdio_tristate_o => mdio_tristate, mdio_clk_o => phy_mdc,
              debug0 => debug0, gpo => gpo, gpi => gpi,
              lcd_data => lcd_data, lcd_e => lcd_e, lcd_rs => lcd_rs,
              drp_addr => drp_addr, drp_di => drp_di, drp_do => drp_do, drp_en => drp_en, drp_we => drp_we, drp_rdy => drp_rdy,
              flash_size => to_unsigned(32 * 1024 * 1024, 32), flash_sck => flash_sck, flash_cs_n => flash_cs_n,
              flash_mosi => flash_d0, flash_miso => flash_d1,
              icap_clk => icap_clk, icap_cs_n => icap_cs_n, icap_rdwr_n => icap_rdwr_n, icap_i => icap_i, icap_o => icap_o,
              dna_clk => dna_clk, dna_read => dna_read, dna_shift => dna_shift, dna_dout => dna_dout, usr_access => usr_access,
              macro_skip => button(4), -- held at power-up: the start-up macro is not replayed
              i_data => request_data, i_valid => request_valid, i_ready => request_ready, i_last => request_last,
              o_data => reply_data, o_valid => reply_valid, o_ready => reply_ready, o_last => reply_last);

    i_escaper : entity work.axi4s_last_escaper
    port map (reset => rst, clk => clk,
              i_data => o_framed_data, i_valid => o_framed_valid, i_ready => o_framed_ready, i_last => o_framed_last,
              o_data => tx_data, o_valid => tx_valid, o_ready => tx_ready);

    i_rs232tx : entity work.rs232tx
    port map (reset => rst, clk => clk, txd => uart_tx, baudDiv => to_unsigned(1085, 24),
              i_data => tx_data, i_valid => tx_valid, i_ready => tx_ready);

    i_mdiobuf : IOBUF
    port map (t => mdio_tristate, io => phy_mdio, i => mdio_to_phy, o => mdio_from_phy);
    phy_reset_n <= '1';

    -- The reset, synchronous to the receive clock
    process (clk_rx)
    begin
        if rising_edge(clk_rx) then
            rst_rx_meta <= rst;
            rst_rx <= rst_rx_meta;
        end if;
    end process;

    i_rgmii_rx : entity work.rgmii_rx
    port map (refclk => clk_200, rst => rst, rgmii_rxc => rgmii_rxc, rgmii_rx_ctl => rgmii_rx_ctl, rgmii_rxd => rgmii_rxd,
              clk_rx => clk_rx, rxd => gmii_rxd, rx_dv => gmii_rx_dv);

    i_udp : entity work.ethernet_udp
    port map (reset_rx => rst_rx, clk_rx => clk_rx, rxd => gmii_rxd, rx_dv => gmii_rx_dv,
              reset => rst, clk => clk, txd => gmii_txd, tx_en => gmii_tx_en, tx_er => gmii_tx_er,
              mac => mac, ip => ip, udpPort => udp_port,
              requests_data => udp_request_data, requests_valid => udp_request_valid, requests_ready => udp_request_ready, requests_last => udp_request_last,
              replies_data => udp_reply_data, replies_valid => udp_reply_valid, replies_ready => udp_reply_ready, replies_last => udp_reply_last,
              goodFrame => good_frame, badFrame => bad_frame);

    i_rgmii_tx : entity work.rgmii_tx
    port map (clk => clk, txd => gmii_txd, tx_en => gmii_tx_en, tx_er => gmii_tx_er,
              rgmii_txc => rgmii_txc, rgmii_tx_ctl => rgmii_tx_ctl, rgmii_txd => rgmii_txd);

    process (clk)
    begin
        if rising_edge(clk) then
            good_toggle <= good_toggle xor good_frame;
            bad_toggle <= bad_toggle xor bad_frame;
        end if;
    end process;

    led <= good_toggle & bad_toggle & std_logic_vector(gpo(1 downto 0));
    lcd_db <= std_logic_vector(lcd_data);
    lcd_rw <= '0';

    -- 41h: continuous sequence, calibration on; 42h: ADCCLK = DCLK / 5;
    -- 48h: calibration, temperature, VCCINT, VCCAUX, VP/VN, VCCBRAM
    i_xadc : XADC
    generic map (INIT_41 => X"20F0", INIT_42 => X"0500", INIT_48 => X"4F01")
    port map (dclk => clk, reset => rst,
              daddr => std_logic_vector(drp_addr), den => drp_en, di => std_logic_vector(drp_di),
              dwe => drp_we, do => drp_do_slv, drdy => drp_rdy,
              vp => vp, vn => vn, vauxp => (others => '0'), vauxn => (others => '0'),
              convst => '0', convstclk => '0',
              alm => open, busy => open, channel => open, eoc => open, eos => open,
              jtagbusy => open, jtaglocked => open, jtagmodified => open, muxaddr => open, ot => open);
    drp_do <= unsigned(drp_do_slv);

    i_startup : STARTUPE2
    generic map (PROG_USR => "FALSE", SIM_CCLK_FREQ => 0.0)
    port map (cfgclk => open, cfgmclk => open, eos => open, preq => open,
              clk => '0', gsr => '0', gts => '0', keyclearb => '1', pack => '0',
              usrcclko => flash_sck, usrcclkts => '0', usrdoneo => '1', usrdonets => '1');
    flash_d2 <= '1';
    flash_d3 <= '1';

    i_icap : ICAPE2
    generic map (ICAP_WIDTH => "X32")
    port map (clk => icap_clk, csib => icap_cs_n, rdwrb => icap_rdwr_n, i => std_logic_vector(icap_i), o => icap_o_slv);
    icap_o <= unsigned(icap_o_slv);

    i_dna : DNA_PORT
    port map (clk => dna_clk, din => '0', read => dna_read, shift => dna_shift, dout => dna_dout);

    i_usr_access : USR_ACCESSE2
    port map (cfgclk => open, data => usr_access_slv, datavalid => open);
    usr_access <= unsigned(usr_access_slv);

    gpi <= unsigned(button) & "0000" & unsigned(dip_sw);
    debug0 <= "000" & gpi;
end rtl;
