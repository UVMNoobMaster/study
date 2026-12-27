// apb_vip_agent
class apb_vip_agent # (
  parameter int unsigned ADDR_WIDTH = 32
 ,parameter int unsigned DATA_WIDTH = 32
) extends uvm_agent;

  apb_vip_config                               cfg;
  apb_vip_sequencer                            sequencer;
  apb_vip_driver # ( ADDR_WIDTH, DATA_WIDTH )  driver;
  apb_vip_monitor # ( ADDR_WIDTH, DATA_WIDTH ) monitor;
  uvm_analysis_port # ( apb_vip_item )         ap;

  `uvm_component_param_utils( apb_vip_agent # ( ADDR_WIDTH, DATA_WIDTH ) )

  function new( string name, uvm_component parent );
    super.new( name, parent );
    ap = new( "ap", this );
  endfunction : new

  virtual function void build_phase( uvm_phase phase );
    super.build_phase( phase );
    `uvm_info( "PHASE", "build_phase", UVM_LOW )
    if( !uvm_config_db # ( apb_vip_config )::get( this, "", "cfg", cfg ) ) begin
      cfg = apb_vip_config::type_id::create( "cfg" );
    end
    is_active = cfg.is_active;
    monitor = apb_vip_monitor # ( ADDR_WIDTH, DATA_WIDTH )::type_id::create( "monitor", this );
    if( get_is_active()==UVM_ACTIVE ) begin
      sequencer = apb_vip_sequencer::type_id::create( "sequencer", this );
      driver = apb_vip_driver # ( ADDR_WIDTH, DATA_WIDTH )::type_id::create( "driver", this );
    end
  endfunction : build_phase

  virtual function void connect_phase( uvm_phase phase );
    super.connect_phase( phase );
    `uvm_info( "PHASE", "connect_phase", UVM_LOW )
    monitor.ap.connect( ap );
    if( get_is_active()==UVM_ACTIVE ) begin
      driver.cfg = cfg;
      driver.seq_item_port.connect( sequencer.seq_item_export );
    end
  endfunction : connect_phase

endclass : apb_vip_agent
