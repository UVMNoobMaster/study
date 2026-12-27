// apb_vip_driver : requester side of the APB
class apb_vip_driver # (
  parameter int unsigned ADDR_WIDTH = 32
 ,parameter int unsigned DATA_WIDTH = 32
) extends uvm_driver # ( apb_vip_item );

  virtual interface apb_vip_if # ( .ADDR_WIDTH(ADDR_WIDTH), .DATA_WIDTH(DATA_WIDTH) ) vif;
  apb_vip_config                                                                      cfg;

  `uvm_component_param_utils( apb_vip_driver # ( ADDR_WIDTH, DATA_WIDTH ) )

  function new( string name, uvm_component parent );
    super.new( name, parent );
  endfunction : new

  virtual function void build_phase( uvm_phase phase );
    super.build_phase( phase );
    `uvm_info( "PHASE", "build_phase", UVM_LOW )
    if( !uvm_config_db # ( virtual interface apb_vip_if # ( .ADDR_WIDTH(ADDR_WIDTH), .DATA_WIDTH(DATA_WIDTH) ) )::get( this, "", "vif", vif ) ) begin
      `uvm_fatal( "NOVIF", "no virtual interface for the APB" )
    end
  endfunction : build_phase

  virtual task run_phase( uvm_phase phase );
    `uvm_info( "PHASE", "run_phase", UVM_LOW )
    vif.psel <= 1'b0;
    vif.penable <= 1'b0;
    vif.pwrite <= 1'b0;
    vif.paddr <= '0;
    vif.pwdata <= '0;
    forever begin
      seq_item_port.get_next_item( req );
      transfer( req );
      seq_item_port.item_done();
    end
  endtask : run_phase

  virtual task transfer( apb_vip_item item );
    repeat( cfg.idle_cycles ) begin
      @( posedge vif.clk );
    end
    while( !vif.rst_n ) begin
      @( posedge vif.clk );
    end
    vif.psel <= 1'b1;
    vif.penable <= 1'b0;
    vif.pwrite <= item.write;
    vif.paddr <= item.addr[ADDR_WIDTH-1:0];
    vif.pwdata <= item.data[DATA_WIDTH-1:0];
    @( posedge vif.clk );
    vif.penable <= 1'b1;
    @( posedge vif.clk );
    while( !vif.pready ) begin
      @( posedge vif.clk );
    end
    if( !item.write ) begin
      item.data = 64'( vif.prdata );
    end
    item.slverr = vif.pslverr;
    vif.psel <= 1'b0;
    vif.penable <= 1'b0;
  endtask : transfer

endclass : apb_vip_driver
