# delay.sdc : what the blocks around take of the period of 2.5 ns
set mem_in  [get_ports {mem_en mem_ce mem_we mem_addr[*] mem_wdata[*]}]
set reg_in  [get_ports {reg_we reg_waddr[*] reg_wdata[*] reg_raddr[*] trace_we trace_addr[*]}]
set all_out [get_ports {mem_rdata[*] reg_rdata[*] trace_rdata[*] mode[*]}]

set_input_delay  -clock vclk_io -max 1.00 $mem_in
set_input_delay  -clock vclk_io -min 0.10 $mem_in
set_input_delay  -clock vclk_io -max 0.75 $reg_in
set_input_delay  -clock vclk_io -min 0.10 $reg_in
set_output_delay -clock vclk_io -max 0.75 $all_out
set_output_delay -clock vclk_io -min 0.00 $all_out
