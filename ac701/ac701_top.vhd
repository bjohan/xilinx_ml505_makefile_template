-- AC701 top level: application_test_str over the USB-UART at 115200 baud.
-- No Ethernet data path yet (the PHY is RGMII); MDIO and the PHY reset are connected.
-- GPIO outputs 3:0 drive the LEDs; inputs 3:0 read the DIP switches, 12:8 the buttons
-- N, E, S, W, C. Debug core 1 sees the GPIO inputs. The character display is written
-- only, so RW is low.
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
        lcd_rw : out std_logic
    );
end ac701_top;

architecture rtl of ac701_top is
    signal clk, locked, rst : std_logic;

    signal rx_data : unsigned(7 downto 0);
    signal rx_valid, rx_ready : std_logic;
    signal i_framed_data : unsigned(7 downto 0);
    signal i_framed_valid, i_framed_ready, i_framed_last : std_logic;
    signal o_framed_data : unsigned(7 downto 0);
    signal o_framed_valid, o_framed_ready, o_framed_last : std_logic;
    signal tx_data : unsigned(7 downto 0);
    signal tx_valid, tx_ready : std_logic;

    signal mdio_tristate, mdio_to_phy, mdio_from_phy : std_logic;
    signal gpo : unsigned(7 downto 0);
    signal gpi : unsigned(12 downto 0);
    signal debug0 : unsigned(15 downto 0);
    signal lcd_data : unsigned(3 downto 0);
begin
    i_clk : entity work.ac701_clk
    port map (sysclk_p => sysclk_p, sysclk_n => sysclk_n, rst => cpu_reset,
              clk_125 => clk, locked => locked);
    rst <= cpu_reset or not locked;

    i_rs232rx : entity work.rs232rx
    port map (reset => rst, clk => clk, rxdi => uart_rx, baudDiv => to_unsigned(1085, 24),
              o_data => rx_data, o_valid => rx_valid, o_ready => rx_ready, o_last => open);

    i_deescaper : entity work.axi4s_last_deescaper
    port map (reset => rst, clk => clk, frameError => open,
              i_data => rx_data, i_valid => rx_valid, i_ready => rx_ready,
              o_data => i_framed_data, o_valid => i_framed_valid, o_ready => i_framed_ready, o_last => i_framed_last);

    i_application : entity work.application_test_str
    port map (reset => rst, clk => clk,
              mdio_in => mdio_from_phy, mdio_out_o => mdio_to_phy, mdio_tristate_o => mdio_tristate, mdio_clk_o => phy_mdc,
              debug0 => debug0, gpo => gpo, gpi => gpi,
              lcd_data => lcd_data, lcd_e => lcd_e, lcd_rs => lcd_rs,
              i_data => i_framed_data, i_valid => i_framed_valid, i_ready => i_framed_ready, i_last => i_framed_last,
              o_data => o_framed_data, o_valid => o_framed_valid, o_ready => o_framed_ready, o_last => o_framed_last);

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

    led <= std_logic_vector(gpo(3 downto 0));
    lcd_db <= std_logic_vector(lcd_data);
    lcd_rw <= '0';
    gpi <= unsigned(button) & "0000" & unsigned(dip_sw);
    debug0 <= "000" & gpi;
end rtl;
