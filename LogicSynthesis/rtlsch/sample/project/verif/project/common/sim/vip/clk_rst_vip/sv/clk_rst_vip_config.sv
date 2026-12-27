// clk_rst_vip_config : settings of one clock and reset agent
class clk_rst_vip_config extends uvm_object;

  uvm_active_passive_enum is_active = UVM_ACTIVE;
  int unsigned            half_ns   = 5;

  `uvm_object_utils( clk_rst_vip_config )

  function new( string name = "clk_rst_vip_config" );
    super.new( name );
  endfunction : new

endclass : clk_rst_vip_config
