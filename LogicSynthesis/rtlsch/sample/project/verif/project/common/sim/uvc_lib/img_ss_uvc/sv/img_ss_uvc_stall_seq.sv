// img_ss_uvc_stall_seq : a number of pauses with a pseudo random length
class img_ss_uvc_stall_seq extends uvm_sequence # ( img_ss_uvc_item );

  img_ss_uvc_ready_e mode   = UVC_READY_ALWAYS;
  int unsigned       pauses = 20;

  `uvm_object_utils( img_ss_uvc_stall_seq )

  function new( string name = "img_ss_uvc_stall_seq" );
    super.new( name );
  endfunction : new

  virtual task body();
    if( mode==UVC_READY_ALWAYS ) begin
      return;
    end
    for( int i=0; i<pauses; i++ ) begin
      `uvm_create( req )
      req.stall = $urandom_range( 6, 0 );
      `uvm_send( req )
    end
  endtask : body

endclass : img_ss_uvc_stall_seq
