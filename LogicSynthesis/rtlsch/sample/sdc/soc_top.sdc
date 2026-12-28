# soc_top.sdc : timing constraints of the sample SoC, times in ns

# ---------------------------------------------------------------------------
# global
# ---------------------------------------------------------------------------
set_units -time ns -capacitance pF
set_max_fanout 32 [current_design]
set_max_transition 0.20 [current_design]

set REF_MHZ   400.0
set REF_NS    [expr {1000.0/$REF_MHZ}]
set IO_MAX    [expr {0.4*$REF_NS}]
set IO_MIN    0.10

# ---------------------------------------------------------------------------
# clocks
# ---------------------------------------------------------------------------
create_clock -name clk_ref -period $REF_NS [get_ports clk_ref]
create_clock -name clk_aon -period 30517.6 [get_ports clk_aon]
create_generated_clock -name clk_per -source [get_ports clk_ref] -divide_by 4 \
  [get_pins {u_clk_rst_gen/div_q_reg[1]/Q}]

set_clock_uncertainty -setup 0.08 [get_clocks clk_ref]
set_clock_uncertainty -hold  0.03 [all_clocks]
set_clock_transition 0.05 [all_clocks]

# the always-on clock has no phase relation to the others
set_clock_groups -asynchronous \
  -group {clk_ref clk_per} \
  -group {clk_aon}

# ---------------------------------------------------------------------------
# input and output delays
# ---------------------------------------------------------------------------
set eth_in [get_ports {eth_rx_axis_tvalid eth_rx_axis_tdata eth_rx_axis_tlast}]
set_input_delay  -clock clk_ref -max $IO_MAX $eth_in
set_input_delay  -clock clk_ref -min $IO_MIN $eth_in
set_output_delay -clock clk_ref -max $IO_MAX [get_ports eth_rx_axis_tready]
set_output_delay -clock clk_ref -min $IO_MIN [get_ports eth_rx_axis_tready]

foreach port {gpio_o gpio_oe uart_txd} {
  set_output_delay -clock clk_per -max 3.0 [get_ports $port]
  set_output_delay -clock clk_per -min 0.0 [get_ports $port]
}
set_load 0.02 [all_outputs]
set_input_transition 0.10 [remove_from_collection [all_inputs] [get_ports {clk_ref clk_aon}]]

# ---------------------------------------------------------------------------
# exceptions
# ---------------------------------------------------------------------------
# functional mode
set_case_analysis 0 [get_ports test_mode]

# asynchronous inputs, they are synchronized or change slowly
set_false_path -from [get_ports {rst_ext_n uart_rxd gpio_i}]

# the settings of the CSR block only change while no frame is running
set_false_path -from [get_cells {u_img_ss/u_img_csr/ctrl_q_reg[*] u_img_ss/u_img_csr/range_q_reg[*]}] \
  -through [get_pins {u_img_ss/u_img_csr/*_en u_img_ss/u_img_csr/col_*}]

# APB from the NoC (clk_ref) to the peripherals (clk_per): 4 cycles of clk_ref
set_multicycle_path 4 -setup -start -from [get_clocks clk_ref] -to [get_clocks clk_per]
set_multicycle_path 3 -hold  -start -from [get_clocks clk_ref] -to [get_clocks clk_per]

# interrupts of the PHY
set_max_delay 2.0 -from [get_pins {u_pcie_phy_ip/link_up u_pcie_phy_ip/err}] \
  -to [get_cells {u_cpu_ss/irq_sync_q_reg[*]}]
