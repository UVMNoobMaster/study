// lpi_item : a request on the Q-Channel and its answer
class lpi_item extends uvm_sequence_item;

  bit stop;
  bit accepted;

  `uvm_object_utils( lpi_item )

  function new( string name = "lpi_item" );
    super.new( name );
  endfunction : new

  virtual function string convert2string();
    return $sformatf( "stop=%0b accepted=%0b", stop, accepted );
  endfunction : convert2string

endclass : lpi_item
