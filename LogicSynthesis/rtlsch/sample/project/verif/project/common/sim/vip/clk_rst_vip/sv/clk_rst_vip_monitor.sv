// clk_rst_vip_monitor : reports every change of the reset
class clk_rst_vip_monitor extends uvm_monitor;

  virtual interface clk_rst_vip_if         vif;
  uvm_analysis_port # ( clk_rst_vip_item ) ap;

  `uvm_component_utils( clk_rst_vip_monitor )

  function new( string name, uvm_component parent );
    super.new( name, parent );
    ap = new( "ap", this );
  endfunction : new

  virtual function void build_phase( uvm_phase phase );
    super.build_phase( phase );
    `uvm_info( "PHASE", "build_phase", UVM_LOW )
    if( !uvm_config_db # ( virtual interface clk_rst_vip_if )::get( this, "", "vif", vif ) ) begin
      `uvm_fatal( "NOVIF", "no virtual interface for the clock and the reset" )
    end
  endfunction : build_phase

  virtual task run_phase( uvm_phase phase );
    clk_rst_vip_item item;
    `uvm_info( "PHASE", "run_phase", UVM_LOW )
    forever begin
      @( vif.rst_n );
      item = clk_rst_vip_item::type_id::create( "item" );
      item.rst_n = vif.rst_n;
      ap.write( item );
    end
  endtask : run_phase

endclass : clk_rst_vip_monitor
