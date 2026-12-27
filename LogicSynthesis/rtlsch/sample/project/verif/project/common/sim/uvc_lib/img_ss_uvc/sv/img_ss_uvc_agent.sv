// img_ss_uvc_agent : target of the output stream of one lane
class img_ss_uvc_agent extends uvm_agent;

  img_ss_uvc_target_sequencer target_sequencer;
  img_ss_uvc_target_driver    target_driver;
  img_ss_uvc_monitor          monitor;

  `uvm_component_utils( img_ss_uvc_agent )

  function new( string name, uvm_component parent );
    super.new( name, parent );
  endfunction : new

  virtual function void build_phase( uvm_phase phase );
    super.build_phase( phase );
    `uvm_info( "PHASE", "build_phase", UVM_LOW )
    monitor = img_ss_uvc_monitor::type_id::create( "monitor", this );
    if( get_is_active()==UVM_ACTIVE ) begin
      target_sequencer = img_ss_uvc_target_sequencer::type_id::create( "target_sequencer", this );
      target_driver = img_ss_uvc_target_driver::type_id::create( "target_driver", this );
    end
  endfunction : build_phase

  virtual function void connect_phase( uvm_phase phase );
    super.connect_phase( phase );
    `uvm_info( "PHASE", "connect_phase", UVM_LOW )
    if( get_is_active()==UVM_ACTIVE ) begin
      target_driver.seq_item_port.connect( target_sequencer.seq_item_export );
    end
  endfunction : connect_phase

endclass : img_ss_uvc_agent
