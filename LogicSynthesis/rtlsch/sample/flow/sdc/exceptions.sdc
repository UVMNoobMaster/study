# exceptions.sdc : paths of the normal operation that need not be fast (all stages)
set_false_path -from [get_ports rst_ext_n]
# lock changes once, and a synchronizer takes it. No path starts at an output of
# a macro, so it is named with -through
set_false_path -through [get_pins u_clk_rst_ctrl/u_pll_ip/lock]
# the coefficient is written while no picture runs. The second line takes the
# check of hold back to where it was
set_multicycle_path 2 -setup -from [get_cells u_isp_csr/coef_q_reg*]
set_multicycle_path 1 -hold  -from [get_cells u_isp_csr/coef_q_reg*]
