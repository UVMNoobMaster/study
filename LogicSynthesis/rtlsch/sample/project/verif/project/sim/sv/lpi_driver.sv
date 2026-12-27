// lpi_driver : controller side of the Q-Channel
class lpi_driver extends uvm_driver # ( lpi_item );

  virtual interface lpi_if vif;
  lpi_config               cfg;

  `uvm_component_utils( lpi_driver )

  function new( string name, uvm_component parent );
    super.new( name, parent );
  endfunction : new

  virtual function void build_phase( uvm_phase phase );
    super.build_phase( phase );
    `uvm_info( "PHASE", "build_phase", UVM_LOW )
    if( !uvm_config_db # ( virtual interface lpi_if )::get( this, "", "vif", vif ) ) begin
      `uvm_fatal( "NOVIF", "no virtual interface for the Q-Channel" )
    end
  endfunction : build_phase

  virtual task run_phase( uvm_phase phase );
    `uvm_info( "PHASE", "run_phase", UVM_LOW )
    vif.qreqn <= 1'b1;
    forever begin
      seq_item_port.get_next_item( req );
      request( req );
      seq_item_port.item_done();
    end
  endtask : run_phase

  virtual task request( lpi_item item );
    int unsigned left;
    left = cfg.timeout;
    vif.qreqn <= !item.stop;
    @( posedge vif.clk );
    while( !answered( item ) ) begin
      left--;
      if( left==0 ) begin
        `uvm_error( "LPI", { "no answer: ", item.convert2string() } )
        return;
      end
      @( posedge vif.clk );
    end
    item.accepted = !vif.qdeny;
    `uvm_info( "LPI", item.convert2string(), UVM_LOW )
    if( item.stop&&vif.qdeny ) begin
      // a denied request is taken back
      vif.qreqn <= 1'b1;
      @( posedge vif.clk );
    end
  endtask : request

  virtual function bit answered( lpi_item item );
    if( item.stop ) begin
      return vif.qdeny|!vif.qacceptn;
    end
    return vif.qacceptn&!vif.qdeny;
  endfunction : answered

endclass : lpi_driver
