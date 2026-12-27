// img_ss_uvc_item : one pixel of the output stream, or a pause of the target
class img_ss_uvc_item extends uvm_sequence_item;

  bit [31:0]   data;
  bit          last;
  longint      cycle;
  int unsigned stall;

  `uvm_object_utils( img_ss_uvc_item )

  function new( string name = "img_ss_uvc_item" );
    super.new( name );
  endfunction : new

  virtual function string convert2string();
    return $sformatf( "data=0x%08h last=%0b cycle=%0d stall=%0d", data, last, cycle, stall );
  endfunction : convert2string

endclass : img_ss_uvc_item
