-- 125 MHz from the AC701's 200 MHz SYSCLK: MMCM VCO 1000 MHz, divided by 8.
library ieee;
use ieee.std_logic_1164.all;
library unisim;
use unisim.vcomponents.all;

entity ac701_clk is
    port (
        sysclk_p, sysclk_n : in std_logic;
        rst : in std_logic;
        clk_125 : out std_logic;
        locked : out std_logic
    );
end ac701_clk;

architecture rtl of ac701_clk is
    signal sysclk, clkfb, clk_125_unbuf : std_logic;
begin
    i_ibufds : IBUFDS
    port map (i => sysclk_p, ib => sysclk_n, o => sysclk);

    i_mmcm : MMCME2_BASE
    generic map (
        CLKIN1_PERIOD => 5.0,
        DIVCLK_DIVIDE => 1,
        CLKFBOUT_MULT_F => 5.0,
        CLKOUT0_DIVIDE_F => 8.0
    )
    port map (
        clkin1 => sysclk,
        clkfbin => clkfb,
        clkfbout => clkfb,
        clkout0 => clk_125_unbuf,
        rst => rst,
        pwrdwn => '0',
        locked => locked
    );

    i_bufg : BUFG
    port map (i => clk_125_unbuf, o => clk_125);
end rtl;
