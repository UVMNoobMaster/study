// apb_vip_seq : one write or one read
class apb_vip_seq extends uvm_sequence # ( apb_vip_item );

  bit        write = 1'b1;
  bit [31:0] addr;
  bit [63:0] data;

  `uvm_object_utils( apb_vip_seq )

  function new( string name = "apb_vip_seq" );
    super.new( name );
  endfunction : new

  virtual task body();
    `uvm_create( req )
    req.write = write;
    req.addr = addr;
    req.data = data;
    `uvm_send( req )
    data = req.data;
  endtask : body

endclass : apb_vip_seq
