// clk_rst_vip_pkg : clock and reset VIP
package clk_rst_vip_pkg;

  import uvm_pkg::*;
  `include "uvm_macros.svh"

  `include "clk_rst_vip_config.sv"
  `include "clk_rst_vip_item.sv"
  `include "clk_rst_vip_sequencer.sv"
  `include "clk_rst_vip_driver.sv"
  `include "clk_rst_vip_monitor.sv"
  `include "clk_rst_vip_agent.sv"
  `include "clk_rst_vip_env.sv"
  `include "clk_rst_vip_seq.sv"

endpackage : clk_rst_vip_pkg
