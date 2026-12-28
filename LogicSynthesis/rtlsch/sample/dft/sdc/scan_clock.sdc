# scan_clock.sdc : clock of the scan test, 50 MHz, for shift and slow capture
create_clock -name clk_test -period 20.0 [get_ports clk_test]
# clock of the tester, which drives the inputs and reads the outputs (virtual clock)
create_clock -name vclk_io -period 20.0
set_case_analysis 1 [get_ports {test_mode pad_mode}]
set_false_path -from [get_ports rst_ext_n]
# the settings do not change while a pattern runs
set_clock_groups -asynchronous -group [get_clocks clk_tck] -group [get_clocks {clk_test vclk_io}]
