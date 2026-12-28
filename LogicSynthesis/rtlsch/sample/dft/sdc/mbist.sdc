# mbist.sdc : the BIST tests the SRAM with the clock of the PLL. Read after
# clocks.sdc and exceptions.sdc of the normal operation
set_case_analysis 0 [get_ports {test_mode scan_en pad_mode}]
set_case_analysis 1 [get_pins u_mbist_ctrl/bist_en]
# start and result cross to the JTAG: a synchronizer takes the start, and the
# result stands still when it is read
set_clock_groups -asynchronous -group [get_clocks clk_tck] -group [get_clocks {clk_ref clk_sys vclk_io}]
