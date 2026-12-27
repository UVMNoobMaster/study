// apb_vip_env : one requester agent. The widths are set by the parameters.
class apb_vip_env # (
  parameter int unsigned ADDR_WIDTH = 32
 ,parameter int unsigned DATA_WIDTH = 32
) extends uvm_env;

  apb_vip_agent # ( ADDR_WIDTH, DATA_WIDTH ) active_requester;

  `uvm_component_param_utils( apb_vip_env # ( ADDR_WIDTH, DATA_WIDTH ) )

  function new( string name, uvm_component parent );
    super.new( name, parent );
  endfunction : new

  virtual function void build_phase( uvm_phase phase );
    super.build_phase( phase );
    `uvm_info( "PHASE", "build_phase", UVM_LOW )
    active_requester = apb_vip_agent # ( ADDR_WIDTH, DATA_WIDTH )::type_id::create( "active_requester", this );
  endfunction : build_phase

  virtual function void end_of_elaboration_phase( uvm_phase phase );
    super.end_of_elaboration_phase( phase );
    `uvm_info( "PHASE", "end_of_elaboration_phase", UVM_LOW )
  endfunction : end_of_elaboration_phase

endclass : apb_vip_env
