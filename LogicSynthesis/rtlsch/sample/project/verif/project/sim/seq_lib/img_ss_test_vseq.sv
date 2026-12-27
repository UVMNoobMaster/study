// img_ss_test_vseq : reset, registers and frames. The tests set the bits.
class img_ss_test_vseq extends img_ss_base_vseq;

  bit          do_reset  = 1'b1;
  bit          do_csr    = 1'b1;
  bit          do_frames = 1'b1;
  bit          do_stall  = 1'b0;
  int unsigned gap       = 0;

  `uvm_object_utils( img_ss_test_vseq )

  function new( string name = "img_ss_test_vseq" );
    super.new( name );
  endfunction : new

  virtual task body();
    super.body();
    if( do_reset ) begin
      reset();
    end
    if( do_csr ) begin
      set_csr();
    end
    if( do_stall ) begin
      stall_targets();
    end
    if( do_frames ) begin
      for( int i=0; i<p_sequencer.param.frames; i++ ) begin
        send_frame( i, gap );
      end
    end
  endtask : body

  // pauses of the targets run beside the frames
  virtual task stall_targets();
    img_ss_uvc_stall_seq seq[NUM_LANE];
    foreach( seq[i] ) begin
      `uvm_create_on( seq[i], p_sequencer.tx_sequencer[i] )
      seq[i].mode = UVC_READY_STALL;
      fork
        automatic int lane = i;
        seq[lane].start( p_sequencer.tx_sequencer[lane], this );
      join_none
    end
  endtask : stall_targets

endclass : img_ss_test_vseq
