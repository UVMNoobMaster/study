# scan_capture.sdc : one pulse of the slow clock takes the answer of the logic
# (stuck-at patterns). Every path has one cycle
set_case_analysis 0 [get_ports scan_en]
set_case_analysis 0 [get_pins u_test_data_reg/fast_capture]
set not_data [get_ports {clk_ref clk_test rst_ext_n test_mode scan_en pad_mode tck tms trst_n tdi}]
set_input_delay  -clock vclk_io 5.0 [remove_from_collection [all_inputs] $not_data]
set_output_delay -clock vclk_io 5.0 [remove_from_collection [all_outputs] [get_ports {tdo tdo_en}]]
