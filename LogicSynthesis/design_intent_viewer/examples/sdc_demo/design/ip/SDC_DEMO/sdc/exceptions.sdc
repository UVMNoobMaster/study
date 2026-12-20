#==============================================================================
# SDC_DEMO : case analysis and timing exceptions
#==============================================================================
# functional mode: test_mode is tied low
set_case_analysis 0 [get_ports test_mode]

# asynchronous reset, quasi-static configuration, status LED
set_false_path -from [get_ports rst_n]
set_false_path -from [get_ports cfg_mode]
set_false_path -to [get_ports led]

# the MAC accumulates every second CLK_SYS cycle (en)
set_multicycle_path 2 -setup -to [get_cells u_core/u_mac/acc_reg*]
set_multicycle_path 1 -hold -to [get_cells u_core/u_mac/acc_reg*]

# CLK_SYS -> CLK_DIV2 (fast to slow): data is held for 2 CLK_SYS cycles
set_multicycle_path 2 -setup -start -from [get_clocks CLK_SYS] -to [get_clocks CLK_DIV2]

# left over from an older version
set_multicycle_path 3 -setup -from [get_clocks CLK_EXT] -to [get_clocks CLK_SYS]

if {$SDC_MODE eq "scan"} {
  set_case_analysis 1 [get_ports test_mode]
  set_false_path -from [get_ports din] -to [get_ports dout]
}
