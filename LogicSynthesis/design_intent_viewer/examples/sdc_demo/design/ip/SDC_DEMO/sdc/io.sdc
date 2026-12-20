#==============================================================================
# SDC_DEMO : input / output delays
#==============================================================================
set clk_ports [get_ports {clk_sys clk_ext}]
set data_in   [remove_from_collection [all_inputs] $clk_ports]

# all data inputs come from a device on CLK_SYS ...
set_input_delay -max 1.5 -clock CLK_SYS $data_in
set_input_delay -min 0.5 -clock CLK_SYS $data_in
# ... except the external interface (no -add_delay: replaces the CLK_SYS delays)
set_input_delay -max 6.0 -clock CLK_EXT [get_ports {ext_din* ext_vld}]
set_input_delay -min 1.0 -clock CLK_EXT [get_ports {ext_din* ext_vld}]

set_output_delay -max 1.0 -clock CLK_SYS [get_ports {dout dout_vld}]
set_output_delay -min -0.2 -clock CLK_SYS [get_ports {dout dout_vld}]
set_output_delay 2.0 -clock CLK_EXT [get_ports ext_ack]
set_output_delay 3.0 -clock VCLK_SLOW [get_ports slow_out]
set_output_delay 1.0 -clock CLK_SYS [get_ports d_out]
# dbg_out : no output delay

set_load 0.05 [all_outputs]
set_driving_cell -lib_cell BUFX2 $data_in
