// axis_monitor : collects the lines that go into one lane
class axis_monitor extends uvm_monitor;

  virtual interface axis_if # ( .DW(32) ) vif;
  uvm_analysis_port # ( axis_item )       ap;

  `uvm_component_utils( axis_monitor )

  function new( string name, uvm_component parent );
    super.new( name, parent );
    ap = new( "ap", this );
  endfunction : new

  virtual function void build_phase( uvm_phase phase );
    super.build_phase( phase );
    `uvm_info( "PHASE", "build_phase", UVM_LOW )
    if( !uvm_config_db # ( virtual interface axis_if # ( .DW(32) ) )::get( this, "", "vif", vif ) ) begin
      `uvm_fatal( "NOVIF", "no virtual interface for the input stream" )
    end
  endfunction : build_phase

  virtual task run_phase( uvm_phase phase );
    axis_item item;
    bit       beat;
    `uvm_info( "PHASE", "run_phase", UVM_LOW )
    item = axis_item::type_id::create( "item" );
    forever begin
      @( posedge vif.clk );
      beat = vif.tvalid&vif.tready&vif.rst_n;
      if( beat ) begin
        item.pixel.push_back( vif.tdata );
        if( vif.tlast ) begin
          ap.write( item );
          item = axis_item::type_id::create( "item" );
        end
      end
    end
  endtask : run_phase

endclass : axis_monitor
