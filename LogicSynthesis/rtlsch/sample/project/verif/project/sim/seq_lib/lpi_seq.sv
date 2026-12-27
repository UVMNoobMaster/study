// lpi_seq : asks the DUT to stop, or to run again
class lpi_seq extends uvm_sequence # ( lpi_item );

  bit stop;
  bit accepted;

  `uvm_object_utils( lpi_seq )

  function new( string name = "lpi_seq" );
    super.new( name );
  endfunction : new

  virtual task body();
    `uvm_create( req )
    req.stop = stop;
    `uvm_send( req )
    accepted = req.accepted;
  endtask : body

endclass : lpi_seq
