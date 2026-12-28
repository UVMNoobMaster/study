# io.sdc : what the blocks around take of the period of 2.5 ns (all stages)
set stream_in  [get_ports {s_axis_tvalid s_axis_tdata[*] s_axis_tlast m_axis_tready}]
set stream_out [get_ports {m_axis_tvalid m_axis_tdata[*] m_axis_tlast s_axis_tready}]
set apb_in     [get_ports {s_apb_psel s_apb_penable s_apb_pwrite s_apb_paddr[*] s_apb_pwdata[*]}]
set apb_out    [get_ports {s_apb_prdata[*] s_apb_pready s_apb_pslverr}]

set_input_delay  -clock vclk_io -max 1.00 $stream_in
set_input_delay  -clock vclk_io -min 0.10 $stream_in
set_output_delay -clock vclk_io -max 0.75 $stream_out
set_output_delay -clock vclk_io -min 0.00 $stream_out
set_input_delay  -clock vclk_io -max 1.25 $apb_in
set_input_delay  -clock vclk_io -min 0.10 $apb_in
set_output_delay -clock vclk_io -max 1.25 $apb_out
set_output_delay -clock vclk_io -min 0.00 $apb_out
