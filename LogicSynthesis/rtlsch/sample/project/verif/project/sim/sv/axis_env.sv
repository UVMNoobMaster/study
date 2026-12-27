// axis_env : input streams of all lanes, with a scoreboard for each of them
class axis_env extends uvm_env;

  axis_agent      agent[img_ss_param_pkg::NUM_LANE];
  axis_scoreboard scoreboard[img_ss_param_pkg::NUM_LANE];

  `uvm_component_utils( axis_env )

  function new( string name, uvm_component parent );
    super.new( name, parent );
  endfunction : new

  virtual function void build_phase( uvm_phase phase );
    super.build_phase( phase );
    `uvm_info( "PHASE", "build_phase", UVM_LOW )
    foreach( agent[i] ) begin
      agent[i] = axis_agent::type_id::create( $sformatf( "agent_%0d", i ), this );
      scoreboard[i] = axis_scoreboard::type_id::create( $sformatf( "scoreboard_%0d", i ), this );
    end
  endfunction : build_phase

  virtual function void connect_phase( uvm_phase phase );
    super.connect_phase( phase );
    `uvm_info( "PHASE", "connect_phase", UVM_LOW )
    foreach( agent[i] ) begin
      agent[i].monitor.ap.connect( scoreboard[i].in_imp );
    end
  endfunction : connect_phase

  virtual function void end_of_elaboration_phase( uvm_phase phase );
    super.end_of_elaboration_phase( phase );
    `uvm_info( "PHASE", "end_of_elaboration_phase", UVM_LOW )
  endfunction : end_of_elaboration_phase

endclass : axis_env
