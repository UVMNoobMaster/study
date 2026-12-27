// clk_rst_vip_seq : reset for some cycles, then run
class clk_rst_vip_seq extends uvm_sequence # ( clk_rst_vip_item );

  int unsigned low_cycles  = 10;
  int unsigned high_cycles = 10;

  `uvm_object_utils( clk_rst_vip_seq )

  function new( string name = "clk_rst_vip_seq" );
    super.new( name );
  endfunction : new

  virtual task body();
    send( 1'b0, low_cycles );
    send( 1'b1, high_cycles );
  endtask : body

  virtual task send( bit rst_n, int unsigned cycles );
    `uvm_create( req )
    req.rst_n = rst_n;
    req.cycles = cycles;
    `uvm_send( req )
  endtask : send

endclass : clk_rst_vip_seq
