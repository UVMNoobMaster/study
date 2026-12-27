// clk_rst_vip_env
class clk_rst_vip_env extends uvm_env;

  clk_rst_vip_agent agent;

  `uvm_component_utils( clk_rst_vip_env )

  function new( string name, uvm_component parent );
    super.new( name, parent );
  endfunction : new

  virtual function void build_phase( uvm_phase phase );
    super.build_phase( phase );
    `uvm_info( "PHASE", "build_phase", UVM_LOW )
    agent = clk_rst_vip_agent::type_id::create( "agent", this );
  endfunction : build_phase

  virtual function void end_of_elaboration_phase( uvm_phase phase );
    super.end_of_elaboration_phase( phase );
    `uvm_info( "PHASE", "end_of_elaboration_phase", UVM_LOW )
  endfunction : end_of_elaboration_phase

endclass : clk_rst_vip_env
