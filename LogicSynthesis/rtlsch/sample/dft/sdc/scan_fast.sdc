# scan_fast.sdc : two pulses of the PLL launch and capture (transition patterns).
# Read after clocks.sdc and exceptions.sdc of the normal operation
set_case_analysis 1 [get_ports {test_mode pad_mode}]
set_case_analysis 0 [get_ports scan_en]
set_case_analysis 1 [get_pins u_test_data_reg/fast_capture]
# the pins of the chip stand still during the two pulses
set not_data [get_ports {clk_ref clk_test rst_ext_n test_mode scan_en pad_mode tck tms trst_n tdi}]
set_false_path -from [remove_from_collection [all_inputs] $not_data]
set_false_path -to   [remove_from_collection [all_outputs] [get_ports {tdo tdo_en}]]
set_clock_groups -asynchronous -group [get_clocks clk_tck] -group [get_clocks {clk_ref clk_sys vclk_io}]
