# func_dft.sdc : pins of the test in the normal operation, after the DFT insertion
set_case_analysis 0 [get_ports {test_mode scan_en pad_mode}]
# the JTAG is held in reset, so that all settings of the test are 0, too
set_case_analysis 0 [get_ports {trst_n tck tms tdi}]
