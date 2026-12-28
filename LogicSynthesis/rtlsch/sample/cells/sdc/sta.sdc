# sta.sdc : with the clock tree. Delay and skew come from the tree
set_propagated_clock [get_clocks {clk_ref clk_test}]
# a virtual clock has no tree. It gets the mean delay of the real one
set_clock_latency 0.47 [get_clocks vclk_io]
set_clock_uncertainty -setup 0.08 [all_clocks]
set_clock_uncertainty -hold  0.03 [all_clocks]
set_timing_derate -late  1.04
set_timing_derate -early 0.96
