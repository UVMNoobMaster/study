// apb_vip_sequencer
class apb_vip_sequencer extends uvm_sequencer # ( apb_vip_item );

  `uvm_component_utils( apb_vip_sequencer )

  function new( string name, uvm_component parent );
    super.new( name, parent );
  endfunction : new

endclass : apb_vip_sequencer
