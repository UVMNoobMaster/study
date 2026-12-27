// img_ss_uvc_target_driver : ready of the target. An item is a pause.
class img_ss_uvc_target_driver extends uvm_driver # ( img_ss_uvc_item );

  virtual interface img_ss_uvc_if # ( .DW(32) ) vif;

  `uvm_component_utils( img_ss_uvc_target_driver )

  function new( string name, uvm_component parent );
    super.new( name, parent );
  endfunction : new

  virtual function void build_phase( uvm_phase phase );
    super.build_phase( phase );
    `uvm_info( "PHASE", "build_phase", UVM_LOW )
    if( !uvm_config_db # ( virtual interface img_ss_uvc_if # ( .DW(32) ) )::get( this, "", "vif", vif ) ) begin
      `uvm_fatal( "NOVIF", "no virtual interface for the output stream" )
    end
  endfunction : build_phase

  virtual task run_phase( uvm_phase phase );
    `uvm_info( "PHASE", "run_phase", UVM_LOW )
    vif.tready <= 1'b1;
    forever begin
      seq_item_port.get_next_item( req );
      vif.tready <= 1'b0;
      repeat( req.stall ) begin
        @( posedge vif.clk );
      end
      vif.tready <= 1'b1;
      @( posedge vif.clk );
      seq_item_port.item_done();
    end
  endtask : run_phase

endclass : img_ss_uvc_target_driver
