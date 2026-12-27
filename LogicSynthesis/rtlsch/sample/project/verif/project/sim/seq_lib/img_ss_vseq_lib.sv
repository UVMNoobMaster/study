// img_ss_vseq_lib : sequence library, stops and restarts the DUT between frames
class img_ss_vseq_lib extends uvm_sequence_library # ( uvm_sequence_item );

  clk_rst_vip_seq reset_seq;
  lpi_seq         q_seq;

  `uvm_object_utils( img_ss_vseq_lib )
  `uvm_sequence_library_utils( img_ss_vseq_lib )
  `uvm_declare_p_sequencer( img_ss_virtual_sequencer )

  function new( string name = "img_ss_vseq_lib" );
    super.new( name );
    init_sequence_library();
    set_automatic_phase_objection( 1 );
  endfunction : new

  virtual task body();
    img_ss_test_vseq frames_seq;
    `uvm_info( "SEQ", { get_type_name(), " starts" }, UVM_LOW )
    `uvm_do_on( reset_seq, p_sequencer.clk_rst_sequencer )
    `uvm_create_on( frames_seq, p_sequencer )
    frames_seq.do_reset = 1'b0;
    `uvm_send( frames_seq )
    # 500ns;
    power( 1'b1 );
    power( 1'b0 );
    // the registers keep their values while the DUT is stopped
    frames_seq.check_csr( 32'h0, { 30'd0, p_sequencer.param.scale_en, p_sequencer.param.crop_en } );
  endtask : body

  virtual task power( bit stop );
    `uvm_create_on( q_seq, p_sequencer.q_sequencer )
    q_seq.stop = stop;
    `uvm_send( q_seq )
    if( !q_seq.accepted ) begin
      `uvm_error( "LPI", $sformatf( "stop=%0b was denied", stop ) )
    end
  endtask : power

endclass : img_ss_vseq_lib
