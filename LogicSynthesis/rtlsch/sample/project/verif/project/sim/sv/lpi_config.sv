// lpi_config : settings of the Q-Channel agent
class lpi_config extends uvm_object;

  uvm_active_passive_enum is_active = UVM_ACTIVE;
  int unsigned            timeout   = 200;

  `uvm_object_utils( lpi_config )

  function new( string name = "lpi_config" );
    super.new( name );
  endfunction : new

endclass : lpi_config
