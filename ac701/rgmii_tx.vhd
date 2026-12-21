-- GMII to RGMII transmit. TXC is sent with its edges on the data edges; the PHY
-- delays it by 2 ns (88E1116R page 2 register 21 bit 4 is set on the AC701).
library ieee;
use ieee.std_logic_1164.all;
use ieee.numeric_std.all;
library unisim;
use unisim.vcomponents.all;

entity rgmii_tx is
    port (
        clk : in std_logic;
        txd : in unsigned(7 downto 0);
        tx_en, tx_er : in std_logic;
        rgmii_txc : out std_logic;
        rgmii_tx_ctl : out std_logic;
        rgmii_txd : out std_logic_vector(3 downto 0)
    );
end rgmii_tx;

architecture rtl of rgmii_tx is
    signal tx_ctl_falling : std_logic;
begin
    -- Rising edge: bits 3:0; falling edge: bits 7:4
    g_data : for n in 0 to 3 generate
        i_oddr : ODDR
        generic map (DDR_CLK_EDGE => "SAME_EDGE")
        port map (c => clk, ce => '1', d1 => txd(n), d2 => txd(n + 4), r => '0', s => '0',
                  q => rgmii_txd(n));
    end generate;

    -- Rising edge: TX_EN; falling edge: TX_EN xor TX_ER
    tx_ctl_falling <= tx_en xor tx_er;
    i_oddr_ctl : ODDR
    generic map (DDR_CLK_EDGE => "SAME_EDGE")
    port map (c => clk, ce => '1', d1 => tx_en, d2 => tx_ctl_falling, r => '0', s => '0',
              q => rgmii_tx_ctl);

    i_oddr_clk : ODDR
    generic map (DDR_CLK_EDGE => "SAME_EDGE")
    port map (c => clk, ce => '1', d1 => '1', d2 => '0', r => '0', s => '0',
              q => rgmii_txc);
end rtl;
