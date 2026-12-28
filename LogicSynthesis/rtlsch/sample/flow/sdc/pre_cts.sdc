# pre_cts.sdc : P&R before the clock tree. The skew is still an estimate.
set_clock_latency     0.50 [all_clocks]
set_clock_uncertainty -setup 0.25 [all_clocks]
set_clock_uncertainty -hold  0.05 [all_clocks]
set_max_transition 0.20 [current_design]
