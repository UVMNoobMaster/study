# clock.sdc : clocks
create_clock -name clk_ref  -period 2.5  [get_ports clk_ref]
create_clock -name clk_test -period 20.0 [get_ports clk_test]
# clock of the blocks around this one. It enters nowhere (virtual clock), only
# the input and output delays refer to it
create_clock -name vclk_io -period 2.5

# EX_CKMUX2_X4: both clocks reach the registers behind it, but never at the same
# time. Paths from one to the other do not exist
set_clock_groups -logically_exclusive \
  -group {clk_ref vclk_io} \
  -group {clk_test}
