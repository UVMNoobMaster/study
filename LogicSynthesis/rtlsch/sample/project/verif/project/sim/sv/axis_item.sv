// axis_item : one line of an image
class axis_item extends uvm_sequence_item;

  bit [31:0]   pixel[$];
  int unsigned frame;
  int unsigned line;
  int unsigned gap;

  `uvm_object_utils( axis_item )

  function new( string name = "axis_item" );
    super.new( name );
  endfunction : new

  virtual function string convert2string();
    return $sformatf( "frame=%0d line=%0d pixels=%0d gap=%0d", frame, line, pixel.size(), gap );
  endfunction : convert2string

endclass : axis_item
