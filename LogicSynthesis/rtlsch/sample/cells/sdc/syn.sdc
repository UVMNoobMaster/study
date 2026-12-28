# syn.sdc : before the clock tree exists. Its delay and skew are estimated
set_clock_latency 0.50 [all_clocks]
# EX_ICG_X4 sits in the middle of the tree. The clock gets there earlier than to
# the registers, and its enable has less time
set_clock_latency 0.25 [get_pins u_clk_gate/u_ex_icg_x4/CK]
# a delay at a pin also holds for what is behind it: the SRAM gets 0.50 again
set_clock_latency 0.50 [get_pins u_clk_gate/u_ex_icg_x4/GCK]
set_clock_uncertainty -setup 0.30 [all_clocks]
set_clock_uncertainty -hold  0.05 [all_clocks]
