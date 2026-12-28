# scan_capture.sdc : one pulse of the clock takes the answer of the logic. The
# exceptions of the normal operation are not read here: every path has one cycle
set_case_analysis 0 [get_ports scan_en]
# the tester changes the inputs 5 ns after the edge of the clock, and reads the
# outputs 5 ns before the next one
set not_data [get_ports {clk_ref clk_test rst_ext_n test_mode scan_en}]
set data_in  [remove_from_collection [all_inputs] $not_data]
set_input_delay  -clock vclk_io 5.0 $data_in
set_output_delay -clock vclk_io 5.0 [all_outputs]
