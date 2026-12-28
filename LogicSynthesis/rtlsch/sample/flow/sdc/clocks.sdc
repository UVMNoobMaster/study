# clocks.sdc : clocks of the normal operation (all stages)
create_clock -name clk_ref -period 40.0 [get_ports clk_ref]
# the PLL makes 400 MHz of 25 MHz
create_generated_clock -name clk_sys -source [get_ports clk_ref] -multiply_by 16 \
  [get_pins u_clk_rst_ctrl/u_pll_ip/clk_out]
# clock of the blocks around this one. It enters nowhere (virtual clock), only
# the input and output delays refer to it
create_clock -name vclk_io -period 2.5
