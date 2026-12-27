// lpi_monitor : reports when the DUT stops and when it runs again
class lpi_monitor extends uvm_monitor;

  virtual interface lpi_if         vif;
  uvm_analysis_port # ( lpi_item ) ap;

  `uvm_component_utils( lpi_monitor )

  function new( string name, uvm_component parent );
    super.new( name, parent );
    ap = new( "ap", this );
  endfunction : new

  virtual function void build_phase( uvm_phase phase );
    super.build_phase( phase );
    `uvm_info( "PHASE", "build_phase", UVM_LOW )
    if( !uvm_config_db # ( virtual interface lpi_if )::get( this, "", "vif", vif ) ) begin
      `uvm_fatal( "NOVIF", "no virtual interface for the Q-Channel" )
    end
  endfunction : build_phase

  virtual task run_phase( uvm_phase phase );
    lpi_item item;
    bit      was;
    `uvm_info( "PHASE", "run_phase", UVM_LOW )
    was = 1'b0;
    forever begin
      @( posedge vif.clk );
      if( vif.qacceptn!==was ) begin
        was = vif.qacceptn;
        item = lpi_item::type_id::create( "item" );
        item.stop = !was;
        item.accepted = 1'b1;
        ap.write( item );
      end
    end
  endtask : run_phase

endclass : lpi_monitor
