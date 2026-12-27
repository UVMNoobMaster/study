// clk_rst_vip_driver : free running clock, and the reset that the items ask for
class clk_rst_vip_driver extends uvm_driver # ( clk_rst_vip_item );

  virtual interface clk_rst_vip_if vif;
  clk_rst_vip_config               cfg;

  `uvm_component_utils( clk_rst_vip_driver )

  function new( string name, uvm_component parent );
    super.new( name, parent );
  endfunction : new

  virtual function void build_phase( uvm_phase phase );
    super.build_phase( phase );
    `uvm_info( "PHASE", "build_phase", UVM_LOW )
    if( !uvm_config_db # ( virtual interface clk_rst_vip_if )::get( this, "", "vif", vif ) ) begin
      `uvm_fatal( "NOVIF", "no virtual interface for the clock and the reset" )
    end
  endfunction : build_phase

  virtual task run_phase( uvm_phase phase );
    `uvm_info( "PHASE", "run_phase", UVM_LOW )
    vif.clk = 1'b0;
    vif.rst_n = 1'b0;
    fork
      drive_clock();
      drive_reset();
    join
  endtask : run_phase

  virtual task drive_clock();
    forever begin
      # ( cfg.half_ns*1ns );
      vif.clk = !vif.clk;
    end
  endtask : drive_clock

  virtual task drive_reset();
    forever begin
      seq_item_port.get_next_item( req );
      `uvm_info( "RESET", req.convert2string(), UVM_LOW )
      vif.rst_n = req.rst_n;
      repeat( req.cycles ) begin
        @( posedge vif.clk );
      end
      seq_item_port.item_done();
    end
  endtask : drive_reset

endclass : clk_rst_vip_driver
