// lpi_sequencer
class lpi_sequencer extends uvm_sequencer # ( lpi_item );

  `uvm_component_utils( lpi_sequencer )

  function new( string name, uvm_component parent );
    super.new( name, parent );
  endfunction : new

endclass : lpi_sequencer
