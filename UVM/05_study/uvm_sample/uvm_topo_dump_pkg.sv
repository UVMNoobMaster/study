//------------------------------------------------------------------------------
// uvm_topo_dump_pkg.sv
//   UVMコンポーネント階層、TLMポートの接続、レジスタモデルをJSONで出力する。
//   出力したJSONは uvm_topology_viewer.html で読み込む。
//
//   使い方:
//     テストの end_of_elaboration_phase で次を呼ぶ。
//       uvm_topo_dump_pkg::uvm_topo_dumper::dump_from_plusargs();
//     シミュレーション実行時にプラス引数を付ける。
//       +UVM_TOPO_DUMP=<file>   出力ファイル名 (指定が無ければ何も出力しない)
//       +UVM_TOPO_ROOT=<path>   起点にするコンポーネントのフルパス (省略時は全体)
//       +UVM_TOPO_DEPTH=<n>     起点から何段下まで出力するか (省略時は全て)
//       +UVM_TOPO_REGS          レジスタモデル (uvm_reg_block) も出力する
//       +UVM_TOPO_FACTORY       factory の override 一覧をログへ出力する
//       +UVM_OBJECTION_TRACE    objection の増減をログへ出力する
//       +UVM_CONFIG_DB_TRACE    config_db の set / get をログへ出力する
//     +UVM_OBJECTION_TRACE と +UVM_CONFIG_DB_TRACE はUVM標準のプラス引数だが、
//     UVM_NO_DPI を定義した環境 (Verilator など) ではUVMが読み取れない。
//     その場合も動くよう、このパッケージでも同じ引数を見てトレースを有効にする。
//     config_db のトレースは、最初の set より前に次を呼ぶと有効になる。
//       uvm_topo_dump_pkg::uvm_topo_dumper::trace_from_plusargs();
//------------------------------------------------------------------------------
`ifndef UVM_TOPO_DUMP_PKG_SV
`define UVM_TOPO_DUMP_PKG_SV

`include "uvm_macros.svh"

package uvm_topo_dump_pkg;

  import uvm_pkg::*;

  class uvm_topo_dumper;

    int fd;
    int node_count;
    int reg_count;
    int max_depth;

    function new();
      fd = 0;
      node_count = 0;
      reg_count = 0;
      max_depth = -1;
    endfunction

    // JSON文字列として安全な形にする
    function string json_escape( string s );
      string r;
      byte c;
      r = "";
      for( int i=0; i<s.len(); i++ ) begin
        c = s.getc( i );
        if( c==8'h22 ) begin
          r = {r, "\\\""};
        end else if( c==8'h5c ) begin
          r = {r, "\\\\"};
        end else if( c<8'h20 ) begin
          r = {r, " "};
        end else begin
          r = {r, s.substr( i, i )};
        end
      end
      return r;
    endfunction

    // 基底クラスから種別を求める
    //   uvm_driver はパラメータ付きクラスで共通の基底を持たないため、seq_item_port の有無で判定する
    function string base_kind( uvm_component comp );
      uvm_port_component_base port_h;
      uvm_test test_h;
      uvm_env env_h;
      uvm_agent agent_h;
      uvm_monitor monitor_h;
      uvm_scoreboard scoreboard_h;
      uvm_sequencer_base sequencer_h;
      string kind;
      kind = "comp";
      if( $cast(port_h,comp) ) begin
        kind = "port";
      end else if( $cast(test_h,comp) ) begin
        kind = "test";
      end else if( $cast(env_h,comp) ) begin
        kind = "env";
      end else if( $cast(agent_h,comp) ) begin
        kind = "agent";
      end else if( $cast(monitor_h,comp) ) begin
        kind = "monitor";
      end else if( $cast(scoreboard_h,comp) ) begin
        kind = "scoreboard";
      end else if( $cast(sequencer_h,comp) ) begin
        kind = "sequencer";
      end else if( comp.has_child("seq_item_port")!=0 ) begin
        kind = "driver";
      end
      return kind;
    endfunction

    // ポートの向き、接続先、接続元の数をJSONの断片にする
    //   conn  : get_connected_to() が返す相手 (port から export / imp へ向かう側)
    //   nfrom : get_provided_to() が返す相手の数 (このポートへ接続してきている数)
    function string port_json( uvm_port_component_base port_h );
      uvm_port_list conn_list;
      uvm_port_list from_list;
      string dir;
      string conn_str;
      dir = "port";
      if( port_h.is_imp() ) begin
        dir = "imp";
      end else if( port_h.is_export() ) begin
        dir = "export";
      end
      conn_str = "";
      port_h.get_connected_to( conn_list );
      port_h.get_provided_to( from_list );
      foreach( conn_list[name] ) begin
        if( conn_str!="" ) begin
          conn_str = {conn_str, ","};
        end
        conn_str = {conn_str, "\"", json_escape( conn_list[name].get_full_name() ), "\""};
      end
      return $sformatf( ",\"dir\":\"%s\",\"nfrom\":%0d,\"conn\":[%s]", dir, from_list.num(), conn_str );
    endfunction

    // 1コンポーネントをJSONの1行として出力し、子を再帰的にたどる
    //   print_topology() と同じく、print_enabled が 0 の子 (シーケンサ内部のFIFOなど) は出力しない
    function void dump_node( uvm_component comp, int depth );
      uvm_component children[$];
      uvm_port_component_base port_h;
      uvm_agent agent_h;
      string kind;
      string extra;
      string sep;
      kind = base_kind( comp );
      extra = "";
      sep = ",";
      if( node_count==0 ) begin
        sep = " ";
      end
      if( $cast(port_h,comp) ) begin
        extra = port_json( port_h );
      end else if( $cast(agent_h,comp) ) begin
        if( agent_h.get_is_active()==UVM_ACTIVE ) begin
          extra = ",\"active\":\"active\"";
        end else begin
          extra = ",\"active\":\"passive\"";
        end
      end
      $fdisplay( fd, "%s{\"path\":\"%s\",\"name\":\"%s\",\"type\":\"%s\",\"base\":\"%s\",\"depth\":%0d%s}",
                 sep, json_escape( comp.get_full_name() ), json_escape( comp.get_name() ),
                 json_escape( comp.get_type_name() ), kind, depth, extra );
      node_count++;
      if( (max_depth<0)||(depth<max_depth) ) begin
        comp.get_children( children );
        foreach( children[i] ) begin
          if( children[i].print_enabled ) begin
            dump_node( children[i], depth+1 );
          end
        end
      end
    endfunction

    // レジスタモデルの1要素をJSONの1行として出力する
    function void put_reg_line( string path, string name, string type_name, string kind, int depth, string extra );
      string sep;
      sep = ",";
      if( reg_count==0 ) begin
        sep = " ";
      end
      $fdisplay( fd, "%s{\"path\":\"%s\",\"name\":\"%s\",\"type\":\"%s\",\"base\":\"%s\",\"depth\":%0d%s}",
                 sep, json_escape( path ), json_escape( name ), json_escape( type_name ), kind, depth, extra );
      reg_count++;
    endfunction

    // レジスタとそのフィールドを出力する。アドレスは、そのレジスタが属する最初のマップでの値
    function void dump_reg( uvm_reg rg, int depth );
      uvm_reg_field fields[$];
      uvm_reg_map maps[$];
      string extra;
      extra = $sformatf( ",\"bits\":%0d,\"access\":\"%s\",\"reset\":\"%0h\"", rg.get_n_bits(), rg.get_rights(), rg.get_reset() );
      rg.get_maps( maps );
      if( maps.size()>0 ) begin
        extra = {extra, $sformatf( ",\"addr\":\"%0h\"", rg.get_address( maps[0] ) )};
      end
      put_reg_line( rg.get_full_name(), rg.get_name(), rg.get_type_name(), "reg", depth, extra );
      rg.get_fields( fields );
      foreach( fields[i] ) begin
        extra = $sformatf( ",\"lsb\":%0d,\"bits\":%0d,\"access\":\"%s\",\"reset\":\"%0h\"",
                           fields[i].get_lsb_pos(), fields[i].get_n_bits(), fields[i].get_access(), fields[i].get_reset() );
        put_reg_line( fields[i].get_full_name(), fields[i].get_name(), fields[i].get_type_name(), "regfield", depth+1, extra );
      end
    endfunction

    // メモリを出力する
    function void dump_mem( uvm_mem mem, int depth );
      uvm_reg_map maps[$];
      string extra;
      string type_name;
      // uvm_mem は型名を登録していないので、名前が取れないときは uvm_mem とする
      type_name = mem.get_type_name();
      if( type_name=="<unknown>" ) begin
        type_name = "uvm_mem";
      end
      extra = $sformatf( ",\"bits\":%0d,\"size\":%0d,\"access\":\"%s\"", mem.get_n_bits(), mem.get_size(), mem.get_rights() );
      mem.get_maps( maps );
      if( maps.size()>0 ) begin
        extra = {extra, $sformatf( ",\"addr\":\"%0h\"", mem.get_address( 0, maps[0] ) )};
      end
      put_reg_line( mem.get_full_name(), mem.get_name(), type_name, "regmem", depth, extra );
    endfunction

    // レジスタブロックを出力し、配下のレジスタ、メモリ、子ブロックを再帰的にたどる
    function void dump_reg_block( uvm_reg_block blk, int depth );
      uvm_reg_block blks[$];
      uvm_reg regs[$];
      uvm_mem mems[$];
      uvm_reg_map map;
      string extra;
      extra = "";
      map = blk.get_default_map();
      if( map!=null ) begin
        extra = $sformatf( ",\"map\":\"%s\",\"addr\":\"%0h\"", json_escape( map.get_name() ), map.get_base_addr() );
      end
      put_reg_line( blk.get_full_name(), blk.get_name(), blk.get_type_name(), "regblock", depth, extra );
      blk.get_registers( regs, UVM_NO_HIER );
      foreach( regs[i] ) begin
        dump_reg( regs[i], depth+1 );
      end
      blk.get_memories( mems, UVM_NO_HIER );
      foreach( mems[i] ) begin
        dump_mem( mems[i], depth+1 );
      end
      blk.get_blocks( blks, UVM_NO_HIER );
      foreach( blks[i] ) begin
        dump_reg_block( blks[i], depth+1 );
      end
    endfunction

    // root を起点に file_name へ出力する。root が null のときは全体を出力する
    function void dump( string file_name, uvm_component root=null, int depth_limit=-1, bit with_regs=0 );
      uvm_root top;
      uvm_component children[$];
      uvm_reg_block root_blocks[$];
      fd = $fopen( file_name, "w" );
      if( fd==0 ) begin
        `uvm_error( "UVMTOPO", $sformatf( "cannot open %s", file_name ) )
        return;
      end
      node_count = 0;
      reg_count = 0;
      max_depth = depth_limit;
      $fdisplay( fd, "{\"format\":\"uvm-topology\",\"version\":2,\"nodes\":[" );
      if( root==null ) begin
        top = uvm_root::get();
        top.get_children( children );
        foreach( children[i] ) begin
          if( children[i].print_enabled ) begin
            dump_node( children[i], 0 );
          end
        end
      end else begin
        dump_node( root, 0 );
      end
      if( with_regs ) begin
        $fdisplay( fd, "],\"regs\":[" );
        uvm_reg_block::get_root_blocks( root_blocks );
        foreach( root_blocks[i] ) begin
          dump_reg_block( root_blocks[i], 0 );
        end
      end
      $fdisplay( fd, "]}" );
      $fclose( fd );
      `uvm_info( "UVMTOPO", $sformatf( "UVM topology: %0d nodes, %0d register model entries written to %s", node_count, reg_count, file_name ), UVM_NONE )
    endfunction

    // +UVM_CONFIG_DB_TRACE が指定されていれば、config_db のトレースを有効にする
    //   tb_top の initial の先頭など、最初の uvm_config_db::set より前に呼ぶ
    static function void trace_from_plusargs();
      if( $test$plusargs("UVM_CONFIG_DB_TRACE") ) begin
        uvm_config_db_options::turn_on_tracing();
      end
    endfunction

    // 実行時フェーズの objection のトレースを有効にする
    static function void trace_objections();
      string names[$];
      uvm_domain common;
      uvm_phase ph;
      uvm_objection obj;
      names = '{ "run", "pre_reset", "reset", "post_reset", "pre_configure", "configure", "post_configure",
                 "pre_main", "main", "post_main", "pre_shutdown", "shutdown", "post_shutdown" };
      common = uvm_domain::get_common_domain();
      foreach( names[i] ) begin
        ph = common.find_by_name( names[i], 0 );
        if( ph!=null ) begin
          obj = ph.get_objection();
          if( obj!=null ) begin
            void'( obj.trace_mode( 1 ) );
          end
        end
      end
    endfunction

    // factory の override 一覧をログへ出力する (登録済みの型の一覧は出さない)
    static function void print_factory();
      uvm_factory factory;
      factory = uvm_factory::get();
      factory.print( 0 );
    endfunction

    // プラス引数に従って出力する。テストの end_of_elaboration_phase で呼ぶ
    static function void dump_from_plusargs();
      uvm_topo_dumper dumper;
      uvm_root top;
      uvm_component root;
      string file_name;
      string root_path;
      int depth_limit;
      bit with_regs;
      if( $test$plusargs("UVM_OBJECTION_TRACE") ) begin
        trace_objections();
      end
      if( $test$plusargs("UVM_TOPO_FACTORY") ) begin
        print_factory();
      end
      if( !$value$plusargs("UVM_TOPO_DUMP=%s",file_name) ) begin
        return;
      end
      root = null;
      depth_limit = -1;
      with_regs = 0;
      if( $value$plusargs("UVM_TOPO_ROOT=%s",root_path) ) begin
        top = uvm_root::get();
        root = top.find( root_path );
        if( root==null ) begin
          `uvm_warning( "UVMTOPO", $sformatf( "+UVM_TOPO_ROOT=%s not found, dumping all", root_path ) )
        end
      end
      if( !$value$plusargs("UVM_TOPO_DEPTH=%d",depth_limit) ) begin
        depth_limit = -1;
      end
      if( $test$plusargs("UVM_TOPO_REGS") ) begin
        with_regs = 1;
      end
      dumper = new();
      dumper.dump( file_name, root, depth_limit, with_regs );
    endfunction

  endclass

endpackage

`endif
