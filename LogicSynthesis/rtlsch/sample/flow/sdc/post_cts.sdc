# post_cts.sdc : P&R with the clock tree. Delay and skew come from the tree,
# the uncertainty only holds jitter and a margin.
set_propagated_clock [get_clocks clk_*]
# a virtual clock has no tree. It keeps the delay that was planned
set_clock_latency 0.50 [get_clocks vclk_io]
set_clock_uncertainty -setup 0.12 [all_clocks]
set_clock_uncertainty -hold  0.05 [all_clocks]
set_max_transition 0.20 [current_design]
