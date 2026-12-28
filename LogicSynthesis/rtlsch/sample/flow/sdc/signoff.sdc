# signoff.sdc : STA with extracted wires
set_propagated_clock [get_clocks clk_*]
# mean delay of the clock tree that the P&R has built
set_clock_latency 0.47 [get_clocks vclk_io]
set_clock_uncertainty -setup 0.08 [all_clocks]
set_clock_uncertainty -hold  0.03 [all_clocks]
set_max_transition 0.20 [current_design]
set_timing_derate -late  1.04
set_timing_derate -early 0.96
