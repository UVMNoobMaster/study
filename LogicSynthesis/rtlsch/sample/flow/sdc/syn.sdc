# syn.sdc : only for the synthesis. The clock tree does not exist yet, so its
# delay and skew are estimated, with a margin for what the P&R adds.
set_clock_latency     0.50 [all_clocks]
set_clock_uncertainty -setup 0.35 [all_clocks]
set_clock_uncertainty -hold  0.05 [all_clocks]
set_clock_transition  0.08 [get_clocks clk_*]
set_max_transition 0.25 [current_design]
set_max_fanout     24   [current_design]
