// img_ss_uvc_package : UVC that takes the output streams of img_ss
package img_ss_uvc_package;

  import uvm_pkg::*;
  `include "uvm_macros.svh"

  `include "img_ss_uvc_types.svh"
  `include "img_ss_uvc_item.sv"
  `include "img_ss_uvc_target_sequencer.sv"
  `include "img_ss_uvc_target_driver.sv"
  `include "img_ss_uvc_monitor.sv"
  `include "img_ss_uvc_agent.sv"
  `include "img_ss_uvc_stall_seq.sv"

endpackage : img_ss_uvc_package
