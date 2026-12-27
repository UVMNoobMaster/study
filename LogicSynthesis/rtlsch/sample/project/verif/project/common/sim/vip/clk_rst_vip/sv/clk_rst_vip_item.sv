// clk_rst_vip_item : reset level that is held for a number of clock cycles
class clk_rst_vip_item extends uvm_sequence_item;

  bit          rst_n;
  int unsigned cycles;

  `uvm_object_utils( clk_rst_vip_item )

  function new( string name = "clk_rst_vip_item" );
    super.new( name );
  endfunction : new

  virtual function string convert2string();
    return $sformatf( "rst_n=%0b for %0d cycles", rst_n, cycles );
  endfunction : convert2string

endclass : clk_rst_vip_item
