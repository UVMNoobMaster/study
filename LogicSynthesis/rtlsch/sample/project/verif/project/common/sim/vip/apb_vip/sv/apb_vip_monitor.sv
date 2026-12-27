// apb_vip_monitor : reports every finished transfer
class apb_vip_monitor # (
  parameter int unsigned ADDR_WIDTH = 32
 ,parameter int unsigned DATA_WIDTH = 32
) extends uvm_monitor;

  virtual interface apb_vip_if # ( .ADDR_WIDTH(ADDR_WIDTH), .DATA_WIDTH(DATA_WIDTH) ) vif;
  uvm_analysis_port # ( apb_vip_item )                                                ap;

  `uvm_component_param_utils( apb_vip_monitor # ( ADDR_WIDTH, DATA_WIDTH ) )

  function new( string name, uvm_component parent );
    super.new( name, parent );
    ap = new( "ap", this );
  endfunction : new

  virtual function void build_phase( uvm_phase phase );
    super.build_phase( phase );
    `uvm_info( "PHASE", "build_phase", UVM_LOW )
    if( !uvm_config_db # ( virtual interface apb_vip_if # ( .ADDR_WIDTH(ADDR_WIDTH), .DATA_WIDTH(DATA_WIDTH) ) )::get( this, "", "vif", vif ) ) begin
      `uvm_fatal( "NOVIF", "no virtual interface for the APB" )
    end
  endfunction : build_phase

  virtual task run_phase( uvm_phase phase );
    apb_vip_item item;
    bit          done;
    `uvm_info( "PHASE", "run_phase", UVM_LOW )
    forever begin
      @( posedge vif.clk );
      done = vif.psel&vif.penable&vif.pready&vif.rst_n;
      if( done ) begin
        item = apb_vip_item::type_id::create( "item" );
        item.write = vif.pwrite;
        item.addr = 32'( vif.paddr );
        item.data = 64'( vif.pwrite ? vif.pwdata : vif.prdata );
        item.slverr = vif.pslverr;
        `uvm_info( "APB", item.convert2string(), UVM_LOW )
        ap.write( item );
      end
    end
  endtask : run_phase

endclass : apb_vip_monitor
