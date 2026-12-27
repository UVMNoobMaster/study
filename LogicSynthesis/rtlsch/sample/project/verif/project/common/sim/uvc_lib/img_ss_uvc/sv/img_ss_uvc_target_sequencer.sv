// img_ss_uvc_target_sequencer
class img_ss_uvc_target_sequencer extends uvm_sequencer # ( img_ss_uvc_item );

  `uvm_component_utils( img_ss_uvc_target_sequencer )

  function new( string name, uvm_component parent );
    super.new( name, parent );
  endfunction : new

endclass : img_ss_uvc_target_sequencer
