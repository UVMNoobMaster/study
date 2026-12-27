// a design whose ports are SystemVerilog interfaces
interface bus_if( input logic clk );
  logic req;
  logic gnt;
  logic [7:0] dat;
  modport host( output req, output dat, input gnt );
  modport device( input req, input dat, output gnt );
endinterface

module core( input logic clk, bus_if.device s, bus_if.host m );
  assign m.req = s.req;
  assign m.dat = s.dat;
  assign s.gnt = m.gnt;
endmodule

package env_pkg;
  import uvm_pkg::*;
  `include "uvm_macros.svh"
  class item extends uvm_sequence_item;
    `uvm_object_utils( item )
    rand bit [7:0] dat;
    function new( string name = "item" );
      super.new( name );
    endfunction
  endclass
  class drv extends uvm_driver #( item );
    `uvm_component_utils( drv )
    virtual bus_if vif;
    function new( string name, uvm_component parent );
      super.new( name, parent );
    endfunction
    function void build_phase( uvm_phase phase );
      super.build_phase( phase );
      if( !uvm_config_db#( virtual bus_if )::get( this, "", "vif", vif ) ) begin
        `uvm_fatal( "NOVIF", "no interface" )
      end
    endfunction
    task run_phase( uvm_phase phase );
      forever begin
        seq_item_port.get_next_item( req );
        @( posedge vif.clk );
        vif.req <= 1'b1;
        vif.dat <= req.dat;
        seq_item_port.item_done();
      end
    endtask
  endclass
  class mon extends uvm_monitor;
    `uvm_component_utils( mon )
    virtual bus_if vif;
    uvm_analysis_port #( item ) ap;
    function new( string name, uvm_component parent );
      super.new( name, parent );
    endfunction
    function void build_phase( uvm_phase phase );
      super.build_phase( phase );
      ap = new( "ap", this );
      void'( uvm_config_db#( virtual bus_if )::get( this, "", "vif", vif ) );
    endfunction
    task run_phase( uvm_phase phase );
      item it;
      forever begin
        @( posedge vif.clk );
        if( vif.req&&vif.gnt ) begin
          it = item::type_id::create( "it" );
          it.dat = vif.dat;
          ap.write( it );
        end
      end
    endtask
  endclass
  class agt extends uvm_agent;
    `uvm_component_utils( agt )
    drv d;
    mon m;
    uvm_sequencer #( item ) sqr;
    function new( string name, uvm_component parent );
      super.new( name, parent );
    endfunction
    function void build_phase( uvm_phase phase );
      super.build_phase( phase );
      m = mon::type_id::create( "m", this );
      if( get_is_active()==UVM_ACTIVE ) begin
        d = drv::type_id::create( "d", this );
        sqr = uvm_sequencer #( item )::type_id::create( "sqr", this );
      end
    endfunction
    function void connect_phase( uvm_phase phase );
      if( get_is_active()==UVM_ACTIVE ) begin
        d.seq_item_port.connect( sqr.seq_item_export );
      end
    endfunction
  endclass
  class env extends uvm_env;
    `uvm_component_utils( env )
    agt host;
    agt dev;
    uvm_in_order_class_comparator #( item ) cmp;
    function new( string name, uvm_component parent );
      super.new( name, parent );
    endfunction
    function void build_phase( uvm_phase phase );
      super.build_phase( phase );
      uvm_config_db#( uvm_active_passive_enum )::set( this, "dev", "is_active", UVM_PASSIVE );
      host = agt::type_id::create( "host", this );
      dev = agt::type_id::create( "dev", this );
      cmp = uvm_in_order_class_comparator #( item )::type_id::create( "cmp", this );
    endfunction
    function void connect_phase( uvm_phase phase );
      host.m.ap.connect( cmp.before_export );
      dev.m.ap.connect( cmp.after_export );
    endfunction
  endclass
  class smoke extends uvm_test;
    `uvm_component_utils( smoke )
    env e;
    function new( string name, uvm_component parent );
      super.new( name, parent );
    endfunction
    function void build_phase( uvm_phase phase );
      super.build_phase( phase );
      e = env::type_id::create( "e", this );
    endfunction
  endclass
endpackage

module tb;
  import uvm_pkg::*;
  import env_pkg::*;
  logic clk = 1'b0;
  always #5 clk = !clk;
  bus_if s_if( clk );
  bus_if m_if( clk );
  core dut( .clk( clk ), .s( s_if ), .m( m_if ) );
  initial begin
    uvm_config_db#( virtual bus_if )::set( null, "uvm_test_top.e.host.*", "vif", s_if );
    uvm_config_db#( virtual bus_if )::set( null, "uvm_test_top.e.dev.*", "vif", m_if );
    run_test( "smoke" );
  end
endmodule
