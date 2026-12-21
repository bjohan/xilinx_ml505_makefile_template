-- RGMII receive to GMII. The PHY delays RXC by 2 ns (88E1116R page 2 register 21
-- bit 5 is set on the AC701), so the data is centred on the clock edges. BUFIO clocks
-- the IDDRs; it still delays the clock more than the input buffer delays the data,
-- so IDELAYs delay the data by delay_taps x 78 ps to centre it again. BUFR clocks the
-- logic of the receive clock domain. RX_ER is not used: frames with errors fail the
-- FCS check.
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
library unisim;
use unisim.vcomponents.all;

entity rgmii_rx is
    generic (delay_taps : integer := 11);
    port (
        refclk : in std_logic;      -- 200 MHz, for the IDELAYCTRL
        rst : in std_logic;
        rgmii_rxc : in std_logic;
        rgmii_rx_ctl : in std_logic;
        rgmii_rxd : in std_logic_vector(3 downto 0);
        clk_rx : out std_logic;
        rxd : out unsigned(7 downto 0);
        rx_dv : out std_logic
    );
end rgmii_rx;

architecture rtl of rgmii_rx is
    signal rxc_ibuf, rxc_io : std_logic;
    signal pins, delayed : std_logic_vector(4 downto 0);   -- RX_CTL, RXD 3:0
begin
    i_idelayctrl : IDELAYCTRL
    port map (refclk => refclk, rst => rst, rdy => open);

    pins <= rgmii_rx_ctl & rgmii_rxd;
    g_delay : for n in 0 to 4 generate
        i_idelay : IDELAYE2
        generic map (IDELAY_TYPE => "FIXED", IDELAY_VALUE => delay_taps, DELAY_SRC => "IDATAIN",
                     HIGH_PERFORMANCE_MODE => "TRUE", REFCLK_FREQUENCY => 200.0)
        port map (idatain => pins(n), dataout => delayed(n), c => '0', ce => '0', inc => '0',
                  ld => '0', ldpipeen => '0', regrst => '0', cinvctrl => '0', datain => '0',
                  cntvaluein => "00000", cntvalueout => open);
    end generate;

    i_ibuf : IBUF
    port map (i => rgmii_rxc, o => rxc_ibuf);

    i_bufio : BUFIO
    port map (i => rxc_ibuf, o => rxc_io);

    i_bufr : BUFR
    generic map (BUFR_DIVIDE => "BYPASS", SIM_DEVICE => "7SERIES")
    port map (i => rxc_ibuf, o => clk_rx, ce => '1', clr => '0');

    -- Rising edge: bits 3:0; falling edge: bits 7:4. Both come out on the rising edge.
    g_data : for n in 0 to 3 generate
        i_iddr : IDDR
        generic map (DDR_CLK_EDGE => "SAME_EDGE_PIPELINED")
        port map (c => rxc_io, ce => '1', d => delayed(n), r => '0', s => '0',
                  q1 => rxd(n), q2 => rxd(n + 4));
    end generate;

    -- Rising edge: RX_DV; falling edge: RX_DV xor RX_ER
    i_iddr_ctl : IDDR
    generic map (DDR_CLK_EDGE => "SAME_EDGE_PIPELINED")
    port map (c => rxc_io, ce => '1', d => delayed(4), r => '0', s => '0',
              q1 => rx_dv, q2 => open);
end rtl;
