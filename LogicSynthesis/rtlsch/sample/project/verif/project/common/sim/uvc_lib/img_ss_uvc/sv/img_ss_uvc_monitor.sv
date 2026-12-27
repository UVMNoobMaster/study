// img_ss_uvc_monitor : reports every pixel of the output stream
class img_ss_uvc_monitor extends uvm_monitor;

  virtual interface img_ss_uvc_if # ( .DW(32) ) vif;
  uvm_analysis_port # ( img_ss_uvc_item )       ap;

  `uvm_component_utils( img_ss_uvc_monitor )

  function new( string name, uvm_component parent );
    super.new( name, parent );
    ap = new( "ap", this );
  endfunction : new

  virtual function void build_phase( uvm_phase phase );
    super.build_phase( phase );
    `uvm_info( "PHASE", "build_phase", UVM_LOW )
    if( !uvm_config_db # ( virtual interface img_ss_uvc_if # ( .DW(32) ) )::get( this, "", "vif", vif ) ) begin
      `uvm_fatal( "NOVIF", "no virtual interface for the output stream" )
    end
  endfunction : build_phase

  virtual task run_phase( uvm_phase phase );
    img_ss_uvc_item item;
    longint         cycle;
    bit             beat;
    `uvm_info( "PHASE", "run_phase", UVM_LOW )
    cycle = 0;
    forever begin
      @( posedge vif.clk );
      cycle++;
      beat = vif.tvalid&vif.tready&vif.rst_n;
      if( beat ) begin
        item = img_ss_uvc_item::type_id::create( "item" );
        item.data = vif.tdata;
        item.last = vif.tlast;
        item.cycle = cycle;
        ap.write( item );
      end
    end
  endtask : run_phase

endclass : img_ss_uvc_monitor
