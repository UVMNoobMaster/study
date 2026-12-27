// apb_vip_config : settings of one APB agent
class apb_vip_config extends uvm_object;

  uvm_active_passive_enum is_active = UVM_ACTIVE;
  int unsigned            idle_cycles = 0;

  `uvm_object_utils( apb_vip_config )

  function new( string name = "apb_vip_config" );
    super.new( name );
  endfunction : new

endclass : apb_vip_config
