// img_ss_tb_env : environments of all interfaces, and the virtual sequencer
class img_ss_tb_env extends uvm_component;

  img_ss_param                                               param;
  axis_config                                                rx_cfg[NUM_LANE];
  clk_rst_vip_env                                            clk_rst_env;
  apb_vip_env # ( .ADDR_WIDTH(ADDR_WIDTH), .DATA_WIDTH(DATA_WIDTH) ) apb_env;
  lpi_env                                                    q_env;
  axis_env                                                   rx_env;
  img_ss_uvc_agent                                           tx_agent[NUM_LANE];
  img_ss_virtual_sequencer                                   virtual_sequencer;

  `uvm_component_utils( img_ss_tb_env )

  function new( string name, uvm_component parent );
    super.new( name, parent );
  endfunction : new

  virtual function void build_phase( uvm_phase phase );
    super.build_phase( phase );
    `uvm_info( "PHASE", "build_phase", UVM_LOW )
    if( !uvm_config_db # ( img_ss_param )::get( this, "", "param", param ) ) begin
      `uvm_fatal( "NOCFG", "no img_ss_param" )
    end
    set_lanes();
    clk_rst_env = clk_rst_vip_env::type_id::create( "clk_rst_env", this );
    apb_env = apb_vip_env # ( .ADDR_WIDTH(ADDR_WIDTH), .DATA_WIDTH(DATA_WIDTH) )::type_id::create( "apb_env", this );
    q_env = lpi_env::type_id::create( "q_env", this );
    rx_env = axis_env::type_id::create( "rx_env", this );
    for( int i=0; i<NUM_LANE; i++ ) begin
      tx_agent[i] = img_ss_uvc_agent::type_id::create( $sformatf( "tx_agent_%0d", i ), this );
    end
    virtual_sequencer = img_ss_virtual_sequencer::type_id::create( "virtual_sequencer", this );
  endfunction : build_phase

  // the agent and the scoreboard of a lane share one configuration
  virtual function void set_lanes();
    string exp_dir;
    if( !$value$plusargs( "EXP_DIR=%s", exp_dir ) ) begin
      exp_dir = ".";
    end
    foreach( rx_cfg[i] ) begin
      rx_cfg[i] = axis_config::type_id::create( $sformatf( "rx_cfg_%0d", i ) );
      rx_cfg[i].lane = i;
      rx_cfg[i].out_width = param.out_width();
      rx_cfg[i].height = param.height;
      rx_cfg[i].frames = param.frames;
      rx_cfg[i].exp_dir = exp_dir;
      uvm_config_db # ( axis_config )::set( this, $sformatf( "rx_env.*_%0d", i ), "cfg", rx_cfg[i] );
    end
  endfunction : set_lanes

  virtual function void connect_phase( uvm_phase phase );
    super.connect_phase( phase );
    `uvm_info( "PHASE", "connect_phase", UVM_LOW )
    virtual_sequencer.clk_rst_sequencer = clk_rst_env.agent.sequencer;
    virtual_sequencer.apb_sequencer = apb_env.active_requester.sequencer;
    virtual_sequencer.q_sequencer = q_env.agent.sequencer;
    foreach( tx_agent[i] ) begin
      virtual_sequencer.rx_sequencer[i] = rx_env.agent[i].sequencer;
      virtual_sequencer.tx_sequencer[i] = tx_agent[i].target_sequencer;
      tx_agent[i].monitor.ap.connect( rx_env.scoreboard[i].out_imp );
    end
  endfunction : connect_phase

  virtual function void end_of_elaboration_phase( uvm_phase phase );
    super.end_of_elaboration_phase( phase );
    `uvm_info( "PHASE", "end_of_elaboration_phase", UVM_LOW )
  endfunction : end_of_elaboration_phase

  virtual function void start_of_simulation_phase( uvm_phase phase );
    super.start_of_simulation_phase( phase );
    `uvm_info( "PHASE", "start_of_simulation_phase", UVM_LOW )
  endfunction : start_of_simulation_phase

  virtual function void report_phase( uvm_phase phase );
    super.report_phase( phase );
    `uvm_info( "PHASE", "report_phase", UVM_LOW )
  endfunction : report_phase

endclass : img_ss_tb_env
