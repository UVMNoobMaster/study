# scan_shift.sdc : the chains are shifted through the decompressor and the
# compactor. Their channels share two pins with the picture
set_case_analysis 1 [get_ports scan_en]
# the tester changes the input 5 ns after the edge of the clock, and reads the
# output 5 ns before the next one
set_input_delay  -clock vclk_io 5.0 [get_ports s_axis_tlast]
set_output_delay -clock vclk_io 5.0 [get_ports m_axis_tlast]
