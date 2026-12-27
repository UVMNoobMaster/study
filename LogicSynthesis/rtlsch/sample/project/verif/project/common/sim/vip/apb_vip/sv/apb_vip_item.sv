// apb_vip_item : one APB transfer
class apb_vip_item extends uvm_sequence_item;

  bit        write;
  bit [31:0] addr;
  bit [63:0] data;
  bit        slverr;

  `uvm_object_utils( apb_vip_item )

  function new( string name = "apb_vip_item" );
    super.new( name );
  endfunction : new

  virtual function string convert2string();
    return $sformatf( "%s addr=0x%0h data=0x%0h slverr=%0b", write ? "WRITE" : "READ", addr, data, slverr );
  endfunction : convert2string

endclass : apb_vip_item
