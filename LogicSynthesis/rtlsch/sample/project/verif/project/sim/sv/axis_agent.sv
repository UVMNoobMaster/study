// axis_agent : input stream of one lane
class axis_agent extends uvm_agent;

  axis_config    cfg;
  axis_sequencer sequencer;
  axis_driver    driver;
  axis_monitor   monitor;

  `uvm_component_utils( axis_agent )

  function new( string name, uvm_component parent );
    super.new( name, parent );
  endfunction : new

  virtual function void build_phase( uvm_phase phase );
    super.build_phase( phase );
    `uvm_info( "PHASE", "build_phase", UVM_LOW )
    if( !uvm_config_db # ( axis_config )::get( this, "", "cfg", cfg ) ) begin
      `uvm_fatal( "NOCFG", "no axis_config" )
    end
    is_active = cfg.is_active;
    monitor = axis_monitor::type_id::create( "monitor", this );
    if( get_is_active()==UVM_ACTIVE ) begin
      sequencer = axis_sequencer::type_id::create( "sequencer", this );
      driver = axis_driver::type_id::create( "driver", this );
    end
  endfunction : build_phase

  virtual function void connect_phase( uvm_phase phase );
    super.connect_phase( phase );
    `uvm_info( "PHASE", "connect_phase", UVM_LOW )
    if( get_is_active()==UVM_ACTIVE ) begin
      driver.seq_item_port.connect( sequencer.seq_item_export );
    end
  endfunction : connect_phase

endclass : axis_agent
