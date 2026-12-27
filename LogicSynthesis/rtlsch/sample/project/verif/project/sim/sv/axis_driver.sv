// axis_driver : sends lines to one lane of the DUT
class axis_driver extends uvm_driver # ( axis_item );

  virtual interface axis_if # ( .DW(32) ) vif;

  `uvm_component_utils( axis_driver )

  function new( string name, uvm_component parent );
    super.new( name, parent );
  endfunction : new

  virtual function void build_phase( uvm_phase phase );
    super.build_phase( phase );
    `uvm_info( "PHASE", "build_phase", UVM_LOW )
    if( !uvm_config_db # ( virtual interface axis_if # ( .DW(32) ) )::get( this, "", "vif", vif ) ) begin
      `uvm_fatal( "NOVIF", "no virtual interface for the input stream" )
    end
  endfunction : build_phase

  virtual task run_phase( uvm_phase phase );
    `uvm_info( "PHASE", "run_phase", UVM_LOW )
    vif.tvalid <= 1'b0;
    vif.tdata <= '0;
    vif.tlast <= 1'b0;
    forever begin
      seq_item_port.get_next_item( req );
      send( req );
      seq_item_port.item_done();
    end
  endtask : run_phase

  virtual task send( axis_item item );
    for( int i=0; i<item.pixel.size(); i++ ) begin
      vif.tvalid <= 1'b1;
      vif.tdata <= item.pixel[i];
      vif.tlast <= i==item.pixel.size()-1;
      @( posedge vif.clk );
      while( !vif.tready ) begin
        @( posedge vif.clk );
      end
      vif.tvalid <= 1'b0;
      vif.tlast <= 1'b0;
      repeat( item.gap ) begin
        @( posedge vif.clk );
      end
    end
  endtask : send

endclass : axis_driver
