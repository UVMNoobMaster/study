// clk_rst_vip_agent
class clk_rst_vip_agent extends uvm_agent;

  clk_rst_vip_config    cfg;
  clk_rst_vip_sequencer sequencer;
  clk_rst_vip_driver    driver;
  clk_rst_vip_monitor   monitor;

  `uvm_component_utils( clk_rst_vip_agent )

  function new( string name, uvm_component parent );
    super.new( name, parent );
  endfunction : new

  virtual function void build_phase( uvm_phase phase );
    super.build_phase( phase );
    `uvm_info( "PHASE", "build_phase", UVM_LOW )
    if( !uvm_config_db # ( clk_rst_vip_config )::get( this, "", "cfg", cfg ) ) begin
      cfg = clk_rst_vip_config::type_id::create( "cfg" );
    end
    is_active = cfg.is_active;
    monitor = clk_rst_vip_monitor::type_id::create( "monitor", this );
    if( get_is_active()==UVM_ACTIVE ) begin
      sequencer = clk_rst_vip_sequencer::type_id::create( "sequencer", this );
      driver = clk_rst_vip_driver::type_id::create( "driver", this );
    end
  endfunction : build_phase

  virtual function void connect_phase( uvm_phase phase );
    super.connect_phase( phase );
    `uvm_info( "PHASE", "connect_phase", UVM_LOW )
    if( get_is_active()==UVM_ACTIVE ) begin
      driver.cfg = cfg;
      driver.seq_item_port.connect( sequencer.seq_item_export );
    end
  endfunction : connect_phase

endclass : clk_rst_vip_agent
