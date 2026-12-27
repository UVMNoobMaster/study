// img_ss_virtual_sequencer : knows the sequencer of every interface
class img_ss_virtual_sequencer extends uvm_sequencer;

  img_ss_param                param;
  clk_rst_vip_sequencer       clk_rst_sequencer;
  apb_vip_sequencer           apb_sequencer;
  lpi_sequencer               q_sequencer;
  axis_sequencer              rx_sequencer[NUM_LANE];
  img_ss_uvc_target_sequencer tx_sequencer[NUM_LANE];

  `uvm_component_utils( img_ss_virtual_sequencer )

  function new( string name, uvm_component parent );
    super.new( name, parent );
  endfunction : new

  virtual function void build_phase( uvm_phase phase );
    super.build_phase( phase );
    `uvm_info( "PHASE", "build_phase", UVM_LOW )
    if( !uvm_config_db # ( img_ss_param )::get( this, "", "param", param ) ) begin
      `uvm_fatal( "NOCFG", "no img_ss_param" )
    end
  endfunction : build_phase

  virtual function void connect_phase( uvm_phase phase );
    super.connect_phase( phase );
    `uvm_info( "PHASE", "connect_phase", UVM_LOW )
  endfunction : connect_phase

endclass : img_ss_virtual_sequencer
