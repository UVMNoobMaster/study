// img_ss__bypass : both functions off, the input comes out as it is
class img_ss__bypass extends img_ss_base_test;

  `uvm_component_utils( img_ss__bypass )

  function new( string name, uvm_component parent );
    super.new( name, parent );
  endfunction : new

  virtual function void build_phase( uvm_phase phase );
    bit              use_test_vseq;
    img_ss_test_vseq test_vseq;
    super.build_phase( phase );
    use_test_vseq = 1'b1;
    if( use_test_vseq ) begin
      test_vseq = img_ss_test_vseq::type_id::create( "test_vseq" );
      uvm_config_db # ( uvm_sequence_base )::set( this, "tb_env.virtual_sequencer.run_phase", "default_sequence", test_vseq );
    end
  endfunction : build_phase

endclass : img_ss__bypass
