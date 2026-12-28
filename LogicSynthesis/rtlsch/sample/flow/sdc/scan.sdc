# scan.sdc : clocks of the scan test, 50 MHz, for shift and capture
create_clock -name clk_test -period 20.0 [get_ports clk_test]
# clock of the tester, which drives the inputs and reads the outputs (virtual clock)
create_clock -name vclk_io -period 20.0
set_case_analysis 1 [get_ports test_mode]
set_false_path -from [get_ports rst_ext_n]
