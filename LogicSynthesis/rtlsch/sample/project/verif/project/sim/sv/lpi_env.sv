// lpi_env : Q-Channel of the DUT
class lpi_env extends uvm_env;

  lpi_agent                             agent;
  uvm_tlm_analysis_fifo # ( lpi_item )  history;

  `uvm_component_utils( lpi_env )

  function new( string name, uvm_component parent );
    super.new( name, parent );
  endfunction : new

  virtual function void build_phase( uvm_phase phase );
    super.build_phase( phase );
    `uvm_info( "PHASE", "build_phase", UVM_LOW )
    agent = lpi_agent::type_id::create( "agent", this );
    history = new( "history", this );
  endfunction : build_phase

  virtual function void connect_phase( uvm_phase phase );
    super.connect_phase( phase );
    `uvm_info( "PHASE", "connect_phase", UVM_LOW )
    agent.monitor.ap.connect( history.analysis_export );
  endfunction : connect_phase

  virtual function void end_of_elaboration_phase( uvm_phase phase );
    super.end_of_elaboration_phase( phase );
    `uvm_info( "PHASE", "end_of_elaboration_phase", UVM_LOW )
  endfunction : end_of_elaboration_phase

endclass : lpi_env
