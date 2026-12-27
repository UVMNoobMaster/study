// axis_sequencer
class axis_sequencer extends uvm_sequencer # ( axis_item );

  `uvm_component_utils( axis_sequencer )

  function new( string name, uvm_component parent );
    super.new( name, parent );
  endfunction : new

endclass : axis_sequencer
