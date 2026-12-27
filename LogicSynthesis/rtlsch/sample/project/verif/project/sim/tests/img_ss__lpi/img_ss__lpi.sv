// img_ss__lpi : stop and restart by the Q-Channel after the frames
class img_ss__lpi extends img_ss_base_test;

  `uvm_component_utils( img_ss__lpi )

  function new( string name, uvm_component parent );
    super.new( name, parent );
  endfunction : new

  virtual function void build_phase( uvm_phase phase );
    bit             use_vseq_lib;
    img_ss_vseq_lib vseq_lib;
    super.build_phase( phase );
    use_vseq_lib = 1'b1;
    if( use_vseq_lib ) begin
      vseq_lib = img_ss_vseq_lib::type_id::create( "vseq_lib" );
      // the order is fixed, so nothing of the library has to be random
      vseq_lib.do_not_randomize = 1'b1;
      uvm_config_db # ( uvm_sequence_base )::set( this, "tb_env.virtual_sequencer.run_phase", "default_sequence", vseq_lib );
    end
  endfunction : build_phase

endclass : img_ss__lpi
