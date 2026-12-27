// slow_target_driver : ready on every third cycle only
class slow_target_driver extends img_ss_uvc_target_driver;

  `uvm_component_utils( slow_target_driver )

  function new( string name, uvm_component parent );
    super.new( name, parent );
  endfunction : new

  virtual task run_phase( uvm_phase phase );
    `uvm_info( "PHASE", "run_phase", UVM_LOW )
    forever begin
      vif.tready <= 1'b1;
      @( posedge vif.clk );
      vif.tready <= 1'b0;
      repeat( 2 ) begin
        @( posedge vif.clk );
      end
    end
  endtask : run_phase

endclass : slow_target_driver

// img_ss__scale : half the width, and the factory gives lane 1 a slow target
class img_ss__scale extends img_ss_base_test;

  `uvm_component_utils( img_ss__scale )

  function new( string name, uvm_component parent );
    super.new( name, parent );
  endfunction : new

  virtual function void build_phase( uvm_phase phase );
    bit              use_test_vseq;
    img_ss_test_vseq test_vseq;
    super.build_phase( phase );
    set_inst_override_by_type( "tb_env.tx_agent_1.target_driver", img_ss_uvc_target_driver::get_type(), slow_target_driver::get_type() );
    use_test_vseq = 1'b1;
    if( use_test_vseq ) begin
      test_vseq = img_ss_test_vseq::type_id::create( "test_vseq" );
      test_vseq.gap = 1;
      uvm_config_db # ( uvm_sequence_base )::set( this, "tb_env.virtual_sequencer.run_phase", "default_sequence", test_vseq );
    end
  endfunction : build_phase

endclass : img_ss__scale
