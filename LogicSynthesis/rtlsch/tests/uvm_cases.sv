// uvm_cases : ways to build a UVM testbench that the static elaboration of
// rtlsch has to follow. tests/uvm_topology.txt holds what a simulation printed.
`include "uvm_macros.svh"

interface bus_if # (
  parameter int DW = 8
) (
  input logic clk
);

  logic          vld;
  logic          rdy;
  logic [DW-1:0] dat;

  clocking cb @( posedge clk );
    output vld;
    output dat;
    input  rdy;
  endclocking : cb

  modport drv ( clocking cb, input clk );
  modport mon ( input clk, input vld, input rdy, input dat );

endinterface : bus_if

package case_pkg;

  import uvm_pkg::*;

  typedef enum int {MODE_OFF, MODE_ONE = 3, MODE_MANY} mode_e;

  typedef struct {
    string label;
    int    count;
  } plan_t;

  // ------------------------------------------------------------ transactions
  class word extends uvm_sequence_item;

    rand bit [15:0] d;

    `uvm_object_utils( word )

    function new( string name = "word" );
      super.new( name );
    endfunction : new

  endclass : word

  class long_word extends word;

    `uvm_object_utils( long_word )

    function new( string name = "long_word" );
      super.new( name );
    endfunction : new

  endclass : long_word

  // ----------------------------------------------------------- configuration
  class agent_cfg extends uvm_object;

    virtual interface bus_if # ( .DW(16) ) vif;
    uvm_active_passive_enum                active = UVM_ACTIVE;
    int                                    id;
    mode_e                                 mode = MODE_ONE;

    `uvm_object_utils( agent_cfg )

    function new( string name = "agent_cfg" );
      super.new( name );
    endfunction : new

    function bit wants_cover();
      case( mode )
        MODE_OFF: begin
          return 1'b0;
        end
        default: begin
          return mode.name()!="MODE_ONE";
        end
      endcase
    endfunction : wants_cover

  endclass : agent_cfg

  class env_cfg extends uvm_object;

    agent_cfg    agents[$];
    int unsigned extra[string];
    plan_t       plan = '{label:"fifo", count:2};
    bit [3:0]    mask = 4'b1010;

    `uvm_object_utils( env_cfg )

    function new( string name = "env_cfg" );
      super.new( name );
    endfunction : new

    function void fill( int n );
      agent_cfg c;
      for( int i=0; i<n; i++ ) begin
        c = agent_cfg::type_id::create( $sformatf( "c%0d", i ) );
        c.id = i;
        c.active = ( i%2 )==0 ? UVM_ACTIVE : UVM_PASSIVE;
        c.mode = i==n-1 ? MODE_MANY : MODE_ONE;
        agents.push_back( c );
      end
      extra["left"] = 1;
      extra["right"] = 2;
      extra["none"] = 0;
    endfunction : fill

  endclass : env_cfg

  // -------------------------------------------------------------- components
  class drv extends uvm_driver # ( word );

    agent_cfg                               cfg;
    uvm_analysis_port # ( word )            sent;
    uvm_blocking_put_port # ( word )        log_port;

    `uvm_component_utils( drv )

    function new( string name, uvm_component parent );
      super.new( name, parent );
    endfunction : new

    virtual function void build_phase( uvm_phase phase );
      super.build_phase( phase );
      sent = new( "sent", this );
      log_port = new( "log_port", this, 0 );
    endfunction : build_phase

    virtual task run_phase( uvm_phase phase );
      forever begin
        seq_item_port.get_next_item( req );
        @( cfg.vif.cb );
        cfg.vif.cb.vld <= 1'b1;
        cfg.vif.cb.dat <= req.d;
        seq_item_port.item_done();
      end
    endtask : run_phase

  endclass : drv

  class fast_drv extends drv;

    `uvm_component_utils( fast_drv )

    function new( string name, uvm_component parent );
      super.new( name, parent );
    endfunction : new

  endclass : fast_drv

  class best_drv extends fast_drv;

    `uvm_component_utils( best_drv )

    function new( string name, uvm_component parent );
      super.new( name, parent );
    endfunction : new

  endclass : best_drv

  class mon extends uvm_monitor;

    virtual interface bus_if # ( .DW(16) ) vif;
    uvm_analysis_port # ( word )           ap;

    `uvm_component_utils( mon )

    // the port is made in the constructor
    function new( string name, uvm_component parent );
      super.new( name, parent );
      ap = new( "ap", this );
    endfunction : new

    virtual task run_phase( uvm_phase phase );
      word w;
      forever begin
        @( posedge vif.clk );
        if( vif.vld ) begin
          w = word::type_id::create( "w" );
          w.d = vif.dat;
          ap.write( w );
        end
      end
    endtask : run_phase

  endclass : mon

  class cover_sub extends uvm_subscriber # ( word );

    int seen;

    `uvm_component_utils( cover_sub )

    function new( string name, uvm_component parent );
      super.new( name, parent );
    endfunction : new

    virtual function void write( word t );
      seen++;
    endfunction : write

  endclass : cover_sub

  class agent # (
    type T = drv
  ) extends uvm_agent;

    agent_cfg                      cfg;
    T                              driver;
    mon                            monitor;
    uvm_sequencer # ( word )       sqr;
    cover_sub                      cov;
    uvm_analysis_port # ( word )   ap;

    `uvm_component_param_utils( agent # ( T ) )

    function new( string name, uvm_component parent );
      super.new( name, parent );
    endfunction : new

    virtual function void build_phase( uvm_phase phase );
      super.build_phase( phase );
      if( !uvm_config_db # ( agent_cfg )::get( this, "", "cfg", cfg ) ) begin
        `uvm_fatal( "NOCFG", { "no configuration for ", get_full_name() } )
      end
      ap = new( "ap", this );
      monitor = mon::type_id::create( "monitor", this );
      if( cfg.active==UVM_ACTIVE&&get_is_active()==UVM_ACTIVE ) begin
        driver = T::type_id::create( "driver", this );
        sqr = uvm_sequencer # ( word )::type_id::create( "sqr", this );
      end
      if( cfg.wants_cover() ) begin
        cov = cover_sub::type_id::create( "cov", this );
      end
    endfunction : build_phase

    virtual function void connect_phase( uvm_phase phase );
      super.connect_phase( phase );
      monitor.vif = cfg.vif;
      monitor.ap.connect( ap );
      if( driver!=null ) begin
        driver.cfg = cfg;
        driver.seq_item_port.connect( sqr.seq_item_export );
        driver.rsp_port.connect( sqr.rsp_export );
      end
      if( cov!=null ) begin
        monitor.ap.connect( cov.analysis_export );
      end
    endfunction : connect_phase

  endclass : agent

  class checker_comp extends uvm_scoreboard;

    uvm_analysis_export # ( word )              in_export;
    uvm_tlm_analysis_fifo # ( word )            fifos[];
    uvm_blocking_put_imp # ( word, checker_comp ) log_imp;
    uvm_in_order_class_comparator # ( word )    cmp;

    `uvm_component_utils( checker_comp )

    function new( string name, uvm_component parent );
      super.new( name, parent );
      in_export = new( "in_export", this );
      log_imp = new( "log_imp", this );
    endfunction : new

    virtual function void build_phase( uvm_phase phase );
      env_cfg cfg;
      super.build_phase( phase );
      if( uvm_config_db # ( env_cfg )::get( this, "", "env_cfg", cfg ) ) begin
        fifos = new[cfg.plan.count];
        foreach( fifos[i] ) begin
          fifos[i] = new( { cfg.plan.label, "_", $sformatf( "%02d", i ) }, this );
        end
      end
      cmp = uvm_in_order_class_comparator # ( word )::type_id::create( "cmp", this );
    endfunction : build_phase

    virtual function void connect_phase( uvm_phase phase );
      super.connect_phase( phase );
      if( fifos.size()>0 ) begin
        in_export.connect( fifos[0].analysis_export );
      end
    endfunction : connect_phase

    virtual task put( word t );
    endtask : put

  endclass : checker_comp

  class env extends uvm_env;

    env_cfg                cfg;
    agent # ( drv )        agents[];
    agent # ( fast_drv )   special;
    uvm_component          extras[string];
    checker_comp           sb;
    int                    depth = 4;
    string                 tag = "none";

    `uvm_component_utils_begin( env )
      `uvm_field_int( depth, UVM_ALL_ON )
      `uvm_field_string( tag, UVM_ALL_ON )
    `uvm_component_utils_end

    function new( string name, uvm_component parent );
      super.new( name, parent );
    endfunction : new

    virtual function void build_phase( uvm_phase phase );
      agent_cfg c;
      super.build_phase( phase );
      if( !uvm_config_db # ( env_cfg )::get( this, "", "env_cfg", cfg ) ) begin
        `uvm_fatal( "NOCFG", "no env_cfg" )
      end
      agents = new[cfg.agents.size()];
      foreach( cfg.agents[i] ) begin
        uvm_config_db # ( agent_cfg )::set( this, $sformatf( "agents[%0d]", i ), "cfg", cfg.agents[i] );
        agents[i] = agent # ( drv )::type_id::create( $sformatf( "agents[%0d]", i ), this );
      end
      // a copy of a configuration object
      $cast( c, cfg.agents[0].clone() );
      c.id = 99;
      uvm_config_db # ( agent_cfg )::set( this, "special", "cfg", c );
      special = agent # ( fast_drv )::type_id::create( "special", this );
      make_extras();
      sb = checker_comp::type_id::create( .name( "sb" ), .parent( this ) );
      if( depth>4 ) begin
        extras["deep"] = cover_sub::type_id::create( { "deep_", tag }, this );
      end
    endfunction : build_phase

    // names from the keys and the values of an associative array
    virtual function void make_extras();
      string key;
      if( cfg.extra.first( key ) ) begin
        do begin
          for( int k=cfg.extra[key]; k>0; k-- ) begin
            extras[{ key, "_", $sformatf( "%0d", k ) }] = create_component( "cover_sub", { key.toupper(), "_", $sformatf( "%0d", k ) } );
          end
        end while( cfg.extra.next( key ) );
      end
      foreach( cfg.mask[b] ) begin
        if( cfg.mask[b] ) begin
          extras[$sformatf( "bit%0d", b )] = cover_sub::type_id::create( $sformatf( "bit%0d", b ), this );
        end
      end
    endfunction : make_extras

    virtual function void connect_phase( uvm_phase phase );
      cover_sub s;
      super.connect_phase( phase );
      foreach( agents[i] ) begin
        agents[i].ap.connect( sb.in_export );
      end
      special.monitor.ap.connect( sb.cmp.before_export );
      agents[0].ap.connect( sb.cmp.after_export );
      if( agents[0].driver!=null ) begin
        agents[0].driver.log_port.connect( sb.log_imp );
      end
      if( $cast( s, extras["left_1"] ) ) begin
        agents[1].ap.connect( s.analysis_export );
      end
    endfunction : connect_phase

  endclass : env

  // --------------------------------------------------------------- sequences
  class word_seq extends uvm_sequence # ( word );

    int unsigned n = 2;

    `uvm_object_utils( word_seq )

    function new( string name = "word_seq" );
      super.new( name );
    endfunction : new

    virtual task body();
      repeat( n ) begin
        req = word::type_id::create( "req" );
        start_item( req );
        req.d = 16'h55;
        finish_item( req );
      end
    endtask : body

  endclass : word_seq

  // ------------------------------------------------------------------- tests
  class base_test extends uvm_test;

    env     e;
    env_cfg cfg;

    `uvm_component_utils( base_test )

    function new( string name, uvm_component parent );
      super.new( name, parent );
    endfunction : new

    virtual function int agent_count();
      return 2;
    endfunction : agent_count

    virtual function void build_phase( uvm_phase phase );
      super.build_phase( phase );
      cfg = env_cfg::type_id::create( "cfg" );
      cfg.fill( agent_count() );
      foreach( cfg.agents[i] ) begin
        if( !uvm_config_db # ( virtual interface bus_if # ( .DW(16) ) )::get( this, "", $sformatf( "vif_%0d", i ), cfg.agents[i].vif ) ) begin
          `uvm_error( "NOVIF", $sformatf( "vif_%0d", i ) )
        end
      end
      uvm_config_db # ( env_cfg )::set( this, "e*", "env_cfg", cfg );
      e = env::type_id::create( "e", this );
    endfunction : build_phase

    virtual function void end_of_elaboration_phase( uvm_phase phase );
      super.end_of_elaboration_phase( phase );
      uvm_top.print_topology();
      case_dump();
    endfunction : end_of_elaboration_phase

    virtual task run_phase( uvm_phase phase );
      word_seq s;
      phase.raise_objection( this );
      s = word_seq::type_id::create( "s" );
      s.start( e.agents[0].sqr );
      phase.drop_objection( this );
    endtask : run_phase

  endclass : base_test

  // type overrides in a chain, and one for a single instance
  class override_test extends base_test;

    `uvm_component_utils( override_test )

    function new( string name, uvm_component parent );
      super.new( name, parent );
    endfunction : new

    virtual function int agent_count();
      return 3;
    endfunction : agent_count

    virtual function void build_phase( uvm_phase phase );
      uvm_factory f = uvm_factory::get();
      drv::type_id::set_type_override( fast_drv::get_type() );
      f.set_inst_override_by_type( fast_drv::get_type(), best_drv::get_type(), "uvm_test_top.e.agents[2].*" );
      word::type_id::set_type_override( long_word::get_type() );
      super.build_phase( phase );
    endfunction : build_phase

  endclass : override_test

  // configuration by name, and which setting wins
  class config_test extends base_test;

    `uvm_component_utils( config_test )

    function new( string name, uvm_component parent );
      super.new( name, parent );
    endfunction : new

    virtual function void build_phase( uvm_phase phase );
      uvm_config_db # ( uvm_active_passive_enum )::set( this, "e.agents[0]", "is_active", UVM_PASSIVE );
      uvm_config_db # ( int )::set( this, "e", "depth", 8 );
      uvm_config_db # ( string )::set( this, "*", "tag", "low" );
      uvm_config_db # ( string )::set( this, "e", "tag", "high" );
      super.build_phase( phase );
    endfunction : build_phase

    virtual task run_phase( uvm_phase phase );
    endtask : run_phase

    virtual function void connect_phase( uvm_phase phase );
      super.connect_phase( phase );
    endfunction : connect_phase

  endclass : config_test

  // every connection that the UVM knows, for the comparison
  function automatic void case_dump();
    uvm_component           all[$];
    uvm_port_component_base p;
    uvm_port_list           list;
    uvm_top.find_all( "*", all );
    foreach( all[i] ) begin
      if( $cast( p, all[i] ) ) begin
        list.delete();
        p.get_connected_to( list );
        foreach( list[n] ) begin
          $display( "CASE_LINK %s -> %s", p.get_full_name(), list[n].get_full_name() );
        end
      end
    end
  endfunction : case_dump

endpackage : case_pkg

module case_top;

  import uvm_pkg::*;
  import case_pkg::*;

  logic clk;

  for( genvar i=0; i<3; i++ ) begin : g_bus
    bus_if # ( .DW(16) ) u_bus_if ( .clk(clk) );

    initial begin
      uvm_config_db # ( virtual interface bus_if # ( .DW(16) ) )::set( null, "uvm_test_top", $sformatf( "vif_%0d", i ), u_bus_if );
    end
  end

  initial begin
    clk = 1'b0;
    forever begin
      # 5ns;
      clk = !clk;
    end
  end

  initial begin
    string name;
    if( !$value$plusargs( "UVM_TESTNAME=%s", name ) ) begin
      name = "base_test";
    end
    run_test( name );
  end

endmodule : case_top
