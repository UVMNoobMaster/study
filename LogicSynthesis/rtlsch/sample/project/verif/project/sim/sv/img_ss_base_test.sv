// img_ss_base_test : reads the settings of the scenario and builds the environment
class img_ss_base_test extends uvm_test;

  img_ss_param  param;
  img_ss_tb_env tb_env;

  `uvm_component_utils( img_ss_base_test )

  function new( string name, uvm_component parent );
    super.new( name, parent );
  endfunction : new

  virtual function void build_phase( uvm_phase phase );
    string path;
    super.build_phase( phase );
    `uvm_info( "PHASE", "build_phase", UVM_LOW )
    param = img_ss_param::type_id::create( "param" );
    if( $value$plusargs( "PARAM=%s", path ) ) begin
      param.read( path );
    end
    uvm_config_db # ( img_ss_param )::set( this, "*", "param", param );
    tb_env = img_ss_tb_env::type_id::create( "tb_env", this );
  endfunction : build_phase

  virtual function void connect_phase( uvm_phase phase );
    super.connect_phase( phase );
    `uvm_info( "PHASE", "connect_phase", UVM_LOW )
  endfunction : connect_phase

  virtual function void end_of_elaboration_phase( uvm_phase phase );
    super.end_of_elaboration_phase( phase );
    `uvm_info( "PHASE", "end_of_elaboration_phase", UVM_LOW )
    uvm_top.print_topology();
  endfunction : end_of_elaboration_phase

  virtual function void start_of_simulation_phase( uvm_phase phase );
    super.start_of_simulation_phase( phase );
    `uvm_info( "PHASE", "start_of_simulation_phase", UVM_LOW )
  endfunction : start_of_simulation_phase

  virtual task run_phase( uvm_phase phase );
    uvm_objection objection;
    `uvm_info( "PHASE", "run_phase", UVM_LOW )
    objection = phase.get_objection();
    objection.set_drain_time( this, 500ns );
  endtask : run_phase

  virtual function void report_phase( uvm_phase phase );
    uvm_report_server server;
    int               errors;
    super.report_phase( phase );
    `uvm_info( "PHASE", "report_phase", UVM_LOW )
    server = uvm_report_server::get_server();
    errors = server.get_severity_count( UVM_ERROR )+server.get_severity_count( UVM_FATAL );
    if( errors==0 ) begin
      `uvm_info( "RESULT", "TEST PASSED", UVM_NONE )
    end else begin
      `uvm_info( "RESULT", "TEST FAILED", UVM_NONE )
    end
  endfunction : report_phase

endclass : img_ss_base_test
