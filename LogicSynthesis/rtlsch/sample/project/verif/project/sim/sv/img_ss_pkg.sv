// img_ss_pkg : everything of the testbench that is a class
package img_ss_pkg;

  import uvm_pkg::*;
  import img_ss_param_pkg::*;
  import clk_rst_vip_pkg::*;
  import apb_vip_pkg::*;
  import img_ss_uvc_package::*;
  `include "uvm_macros.svh"

  `include "img_ss_param.sv"

  // input streams
  `include "axis_config.sv"
  `include "axis_item.sv"
  `include "axis_sequencer.sv"
  `include "axis_driver.sv"
  `include "axis_monitor.sv"
  `include "axis_agent.sv"
  `include "axis_scoreboard.sv"
  `include "axis_env.sv"

  // Q-Channel
  `include "lpi_config.sv"
  `include "lpi_item.sv"
  `include "lpi_sequencer.sv"
  `include "lpi_driver.sv"
  `include "lpi_monitor.sv"
  `include "lpi_agent.sv"
  `include "lpi_env.sv"

  `include "img_ss_virtual_sequencer.sv"
  `include "img_ss_env.sv"

  // sequences
  `include "axis_seq.sv"
  `include "lpi_seq.sv"
  `include "img_ss_base_vseq.sv"
  `include "img_ss_test_vseq.sv"
  `include "img_ss_vseq_lib.sv"

  // tests
  `include "img_ss_base_test.sv"
  `include "img_ss__bypass.sv"
  `include "img_ss__crop.sv"
  `include "img_ss__scale.sv"
  `include "img_ss__lpi.sv"

endpackage : img_ss_pkg
