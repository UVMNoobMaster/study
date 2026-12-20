// UVM topology viewer の追加機能を確認するためのテストベンチ
//   メッセージ、config_db、factory override、objection、未接続ポート、レジスタモデルを意図的に含める
`include "uvm_macros.svh"

interface feat_if( input logic clk );
  logic valid;
  logic [7:0] data;
endinterface

package feat_tb_pkg;

  import uvm_pkg::*;
  import uvm_topo_dump_pkg::*;

  //----------------------------------------------------------------------------
  // シーケンスアイテムとシーケンス
  //----------------------------------------------------------------------------
  class feat_item extends uvm_sequence_item;
    `uvm_object_utils( feat_item )
    rand bit [7:0] data;
    function new( string name="feat_item" );
      super.new( name );
    endfunction
  endclass

  class feat_item_ext extends feat_item;
    `uvm_object_utils( feat_item_ext )
    function new( string name="feat_item_ext" );
      super.new( name );
    endfunction
  endclass

  class feat_seq extends uvm_sequence #( feat_item );
    `uvm_object_utils( feat_seq )
    int num_items;
    function new( string name="feat_seq" );
      super.new( name );
      num_items = 3;
    endfunction
    virtual task body();
      feat_item item;
      for( int i=0; i<num_items; i++ ) begin
        item = feat_item::type_id::create( "item" );
        start_item( item );
        item.data = 8'h10+i[7:0];
        finish_item( item );
      end
      `uvm_error( "SEQ/CHK", "response data was not checked in this sequence" )
    endtask
  endclass

  //----------------------------------------------------------------------------
  // レジスタモデル
  //----------------------------------------------------------------------------
  class feat_ctrl_reg extends uvm_reg;
    `uvm_object_utils( feat_ctrl_reg )
    uvm_reg_field enable;
    uvm_reg_field mode;
    uvm_reg_field irq_mask;
    function new( string name="feat_ctrl_reg" );
      super.new( name, 32, UVM_NO_COVERAGE );
    endfunction
    virtual function void build();
      enable = uvm_reg_field::type_id::create( "enable" );
      mode = uvm_reg_field::type_id::create( "mode" );
      irq_mask = uvm_reg_field::type_id::create( "irq_mask" );
      enable.configure( this, 1, 0, "RW", 0, 1'h0, 1, 1, 0 );
      mode.configure( this, 3, 4, "RW", 0, 3'h2, 1, 1, 0 );
      irq_mask.configure( this, 8, 16, "RW", 0, 8'hff, 1, 1, 0 );
    endfunction
  endclass

  class feat_status_reg extends uvm_reg;
    `uvm_object_utils( feat_status_reg )
    uvm_reg_field busy;
    uvm_reg_field err_code;
    function new( string name="feat_status_reg" );
      super.new( name, 32, UVM_NO_COVERAGE );
    endfunction
    virtual function void build();
      busy = uvm_reg_field::type_id::create( "busy" );
      err_code = uvm_reg_field::type_id::create( "err_code" );
      busy.configure( this, 1, 0, "RO", 1, 1'h0, 1, 0, 0 );
      err_code.configure( this, 4, 8, "W1C", 1, 4'h0, 1, 0, 0 );
    endfunction
  endclass

  class feat_dma_block extends uvm_reg_block;
    `uvm_object_utils( feat_dma_block )
    feat_ctrl_reg dma_ctrl;
    function new( string name="feat_dma_block" );
      super.new( name, UVM_NO_COVERAGE );
    endfunction
    virtual function void build();
      default_map = create_map( "dma_map", 'h0, 4, UVM_LITTLE_ENDIAN );
      dma_ctrl = feat_ctrl_reg::type_id::create( "dma_ctrl" );
      dma_ctrl.configure( this );
      dma_ctrl.build();
      default_map.add_reg( dma_ctrl, 'h0, "RW" );
    endfunction
  endclass

  class feat_reg_block extends uvm_reg_block;
    `uvm_object_utils( feat_reg_block )
    feat_ctrl_reg ctrl;
    feat_status_reg status;
    feat_dma_block dma;
    uvm_mem buf_mem;
    function new( string name="feat_reg_block" );
      super.new( name, UVM_NO_COVERAGE );
    endfunction
    virtual function void build();
      default_map = create_map( "reg_map", 'h1000, 4, UVM_LITTLE_ENDIAN );
      ctrl = feat_ctrl_reg::type_id::create( "ctrl" );
      ctrl.configure( this );
      ctrl.build();
      default_map.add_reg( ctrl, 'h0, "RW" );
      status = feat_status_reg::type_id::create( "status" );
      status.configure( this );
      status.build();
      default_map.add_reg( status, 'h4, "RO" );
      buf_mem = new( "buf_mem", 256, 32, "RW" );
      buf_mem.configure( this );
      default_map.add_mem( buf_mem, 'h400, "RW" );
      dma = feat_dma_block::type_id::create( "dma" );
      dma.configure( this );
      dma.build();
      default_map.add_submap( dma.default_map, 'h100 );
    endfunction
  endclass

  //----------------------------------------------------------------------------
  // エージェント
  //----------------------------------------------------------------------------
  class feat_driver extends uvm_driver #( feat_item );
    `uvm_component_utils( feat_driver )
    virtual feat_if vif;
    function new( string name, uvm_component parent );
      super.new( name, parent );
    endfunction
    virtual function void build_phase( uvm_phase phase );
      bit found;
      super.build_phase( phase );
      found = uvm_config_db #( virtual feat_if )::get( this, "", "vif", vif );
      if( !found ) begin
        `uvm_warning( "DRV/NOVIF", "virtual interface is not set" )
      end
    endfunction
    virtual task run_phase( uvm_phase phase );
      forever begin
        seq_item_port.get_next_item( req );
        phase.raise_objection( this, "driving item" );
        `uvm_info( "DRV/ITEM", $sformatf( "drive data=%0h", req.data ), UVM_HIGH )
        #10;
        phase.drop_objection( this, "driving item" );
        seq_item_port.item_done();
      end
    endtask
  endclass

  class feat_driver_err extends feat_driver;
    `uvm_component_utils( feat_driver_err )
    function new( string name, uvm_component parent );
      super.new( name, parent );
    endfunction
  endclass

  class feat_monitor extends uvm_monitor;
    `uvm_component_utils( feat_monitor )
    uvm_analysis_port #( feat_item ) ap;
    int late_cfg;
    bit hang;
    function new( string name, uvm_component parent );
      super.new( name, parent );
      ap = new( "ap", this );
    endfunction
    virtual function void build_phase( uvm_phase phase );
      bit found;
      super.build_phase( phase );
      // env は connect_phase で設定するので、この取得は設定より先になり失敗する
      found = uvm_config_db #( int )::get( this, "", "late_cfg", late_cfg );
      if( !found ) begin
        `uvm_warning( "MON/CFG", "late_cfg is not set, using default" )
      end
      hang = $test$plusargs( "FEAT_HANG" );
    endfunction
    virtual task run_phase( uvm_phase phase );
      feat_item item;
      if( hang ) begin
        // 解放しない objection を残し、テストが終了しない状況を作る
        phase.raise_objection( this, "waiting for a frame end that never comes" );
      end
      #25;
      item = feat_item::type_id::create( "item" );
      item.data = 8'h5a;
      ap.write( item );
    endtask
  endclass

  class feat_monitor_cov extends feat_monitor;
    `uvm_component_utils( feat_monitor_cov )
    function new( string name, uvm_component parent );
      super.new( name, parent );
    endfunction
  endclass

  class feat_agent extends uvm_agent;
    `uvm_component_utils( feat_agent )
    feat_driver driver;
    feat_monitor monitor;
    uvm_sequencer #( feat_item ) sequencer;
    uvm_analysis_port #( feat_item ) ap;
    int num_items;
    function new( string name, uvm_component parent );
      super.new( name, parent );
      ap = new( "ap", this );
    endfunction
    virtual function void build_phase( uvm_phase phase );
      bit found;
      super.build_phase( phase );
      found = uvm_config_db #( int )::get( this, "", "num_items", num_items );
      if( !found ) begin
        `uvm_warning( "AGT/CFG", "num_items is not set, using default" )
      end
      monitor = feat_monitor::type_id::create( "monitor", this );
      if( get_is_active()==UVM_ACTIVE ) begin
        driver = feat_driver::type_id::create( "driver", this );
        sequencer = uvm_sequencer #( feat_item )::type_id::create( "sequencer", this );
      end
    endfunction
    virtual function void connect_phase( uvm_phase phase );
      super.connect_phase( phase );
      monitor.ap.connect( ap );
      if( get_is_active()==UVM_ACTIVE ) begin
        driver.seq_item_port.connect( sequencer.seq_item_export );
      end
    endfunction
  endclass

  //----------------------------------------------------------------------------
  // スコアボードとカバレッジ
  //----------------------------------------------------------------------------
  class feat_scoreboard extends uvm_scoreboard;
    `uvm_component_utils( feat_scoreboard )
    uvm_analysis_imp #( feat_item, feat_scoreboard ) act_imp;
    uvm_tlm_analysis_fifo #( feat_item ) exp_fifo;
    bit [7:0] threshold;
    function new( string name, uvm_component parent );
      super.new( name, parent );
      act_imp = new( "act_imp", this );
    endfunction
    virtual function void build_phase( uvm_phase phase );
      bit found;
      super.build_phase( phase );
      exp_fifo = new( "exp_fifo", this );
      // env は int 型で設定しているので、型が合わずこの取得は失敗する
      found = uvm_config_db #( bit [7:0] )::get( this, "", "threshold", threshold );
      if( !found ) begin
        threshold = 8'h00;
      end
    endfunction
    virtual function void write( feat_item t );
      `uvm_error( "SCB/MISMATCH", $sformatf( "data mismatch: act=%0h exp=%0h", t.data, 8'ha5 ) )
    endfunction
    virtual function void check_phase( uvm_phase phase );
      super.check_phase( phase );
      `uvm_error( "SCB/EMPTY", "expected queue was never written" )
    endfunction
  endclass

  class feat_scoreboard_ext extends feat_scoreboard;
    `uvm_component_utils( feat_scoreboard_ext )
    function new( string name, uvm_component parent );
      super.new( name, parent );
    endfunction
  endclass

  class feat_coverage extends uvm_subscriber #( feat_item );
    `uvm_component_utils( feat_coverage )
    function new( string name, uvm_component parent );
      super.new( name, parent );
    endfunction
    virtual function void write( feat_item t );
    endfunction
  endclass

  class feat_virtual_sequencer extends uvm_sequencer;
    `uvm_component_utils( feat_virtual_sequencer )
    function new( string name, uvm_component parent );
      super.new( name, parent );
    endfunction
  endclass

  //----------------------------------------------------------------------------
  // 環境 (ユーザー環境と同じく uvm_component を継承する)
  //----------------------------------------------------------------------------
  class feat_env extends uvm_component;
    `uvm_component_utils( feat_env )
    feat_agent in_agent;
    feat_agent out_agent;
    feat_agent aux_agent;
    feat_scoreboard scoreboard;
    feat_coverage coverage;
    feat_virtual_sequencer virtual_sequencer;
    feat_reg_block regmodel;
    bit variant;
    function new( string name, uvm_component parent );
      super.new( name, parent );
    endfunction
    virtual function void build_phase( uvm_phase phase );
      super.build_phase( phase );
      variant = $test$plusargs( "FEAT_VARIANT" );
      // 階層名の打ち間違い: out_agent ではなく out_agnet に設定しているので届かない
      uvm_config_db #( int )::set( this, "out_agnet", "num_items", 5 );
      // 型の不一致: スコアボードは bit [7:0] で取得する
      uvm_config_db #( int )::set( this, "scoreboard", "threshold", 10 );
      // 取得されない設定
      uvm_config_db #( string )::set( this, "coverage", "mode_name", "full" );
      in_agent = feat_agent::type_id::create( "in_agent", this );
      out_agent = feat_agent::type_id::create( "out_agent", this );
      out_agent.is_active = UVM_PASSIVE;
      // factory を通さず new で生成しているので、型の差し替えは効かない
      scoreboard = new( "scoreboard", this );
      if( !variant ) begin
        coverage = feat_coverage::type_id::create( "coverage", this );
      end else begin
        aux_agent = feat_agent::type_id::create( "aux_agent", this );
        aux_agent.is_active = UVM_PASSIVE;
      end
      virtual_sequencer = feat_virtual_sequencer::type_id::create( "virtual_sequencer", this );
      regmodel = feat_reg_block::type_id::create( "regmodel" );
      regmodel.build();
      regmodel.lock_model();
    endfunction
    virtual function void connect_phase( uvm_phase phase );
      super.connect_phase( phase );
      out_agent.ap.connect( scoreboard.act_imp );
      // モニタは build_phase で取得済みなので、この設定は間に合わない
      uvm_config_db #( int )::set( this, "in_agent.monitor", "late_cfg", 7 );
    endfunction
  endclass

  //----------------------------------------------------------------------------
  // テスト
  //----------------------------------------------------------------------------
  class feat_test extends uvm_test;
    `uvm_component_utils( feat_test )
    feat_env tb_env;
    function new( string name, uvm_component parent );
      super.new( name, parent );
    endfunction
    virtual function void build_phase( uvm_phase phase );
      super.build_phase( phase );
      feat_monitor::type_id::set_type_override( feat_monitor_cov::get_type() );
      feat_item::type_id::set_type_override( feat_item_ext::get_type() );
      feat_scoreboard::type_id::set_type_override( feat_scoreboard_ext::get_type() );
      feat_driver::type_id::set_inst_override( feat_driver_err::get_type(), "tb_env.in_agent.driver", this );
      // 階層名の打ち間違い: in_agnet には一致する要素が無い
      feat_driver::type_id::set_inst_override( feat_driver_err::get_type(), "tb_env.in_agnet.*", this );
      if( $test$plusargs("FEAT_VARIANT") ) begin
        feat_monitor::type_id::set_inst_override( feat_monitor::get_type(), "tb_env.out_agent.monitor", this );
      end
      tb_env = feat_env::type_id::create( "tb_env", this );
    endfunction
    virtual function void end_of_elaboration_phase( uvm_phase phase );
      super.end_of_elaboration_phase( phase );
      uvm_top.print_topology();
      uvm_topo_dumper::dump_from_plusargs();
    endfunction
    virtual task run_phase( uvm_phase phase );
      feat_seq seq;
      phase.raise_objection( this, "main stimulus" );
      seq = feat_seq::type_id::create( "seq" );
      seq.start( tb_env.in_agent.sequencer );
      #20;
      phase.drop_objection( this, "main stimulus" );
    endtask
  endclass

endpackage

module feat_tb_top;
  import uvm_pkg::*;
  import feat_tb_pkg::*;
  logic clk;
  feat_if u_feat_if( .clk(clk) );
  initial begin
    clk = 1'b0;
    forever begin
      #5;
      clk = ~clk;
    end
  end
  initial begin
    uvm_topo_dump_pkg::uvm_topo_dumper::trace_from_plusargs();
    uvm_config_db #( virtual feat_if )::set( null, "*.tb_env.in_agent.driver", "vif", u_feat_if );
    uvm_config_db #( int )::set( null, "uvm_test_top.tb_env.in_agent", "num_items", 3 );
    uvm_top.set_timeout( 2000, 0 );
    `uvm_warning( "TB/NOTE", "message from the testbench top, not from a component" )
    run_test( "feat_test" );
  end
endmodule
