// verification IP whose source is not at hand
`include "uvm_macros.svh"
interface ahb_if( input logic hclk );
  logic [31:0] haddr;
  logic hready;
endinterface
module dut( input logic hclk, input logic [31:0] haddr, output logic hready );
  assign hready = haddr[0];
endmodule
typedef class nest_drv;
package tb_pkg;
  import uvm_pkg::*;
  import cdnAhbUvm::*;
  class my_ahb_agent extends cdnAhbUvmAgent;
    `uvm_component_utils( my_ahb_agent )
    function new( string name = "my_ahb_agent", uvm_component parent = null );
      super.new( name, parent );
    endfunction
    virtual function void build_phase( uvm_phase phase );
      super.build_phase( phase );
      regInst.writeReg( DENALI_AHB_REG_ErrCtrl, 0 );
    endfunction
  endclass
  class ahb_env extends cdnAhbUvmEnv;
    `uvm_component_utils( ahb_env )
    my_ahb_agent active_master;
    cdnAhbUvmAgent passive_slave;
    function new( string name, uvm_component parent );
      super.new( name, parent );
    endfunction
    virtual function void build_phase( uvm_phase phase );
      super.build_phase( phase );
      active_master = my_ahb_agent::type_id::create( "active_master", this );
      passive_slave = cdnAhbUvmAgent::type_id::create( "passive_slave", this );
    endfunction
  endclass
  class sb extends uvm_scoreboard;
    `uvm_component_utils( sb )
    uvm_analysis_imp #( denaliAhbTransaction, sb ) imp;
    function new( string name, uvm_component parent );
      super.new( name, parent );
      imp = new( "imp", this );
    endfunction
    function void write( denaliAhbTransaction t );
    endfunction
  endclass
  class vsqr extends uvm_sequencer;
    `uvm_component_utils( vsqr )
    cdnAhbUvmSequencer ahb_sqr;
    function new( string name, uvm_component parent );
      super.new( name, parent );
    endfunction
  endclass
  class env extends uvm_env;
    `uvm_component_utils( env )
    ahb_env ahb;
    sb score;
    vsqr v;
    $unit::nest_drv nest;
    function new( string name, uvm_component parent );
      super.new( name, parent );
    endfunction
    virtual function void build_phase( uvm_phase phase );
      super.build_phase( phase );
      ahb = ahb_env::type_id::create( "ahb", this );
      score = sb::type_id::create( "score", this );
      v = vsqr::type_id::create( "v", this );
      nest = new( "nest", this );
    endfunction
    virtual function void connect_phase( uvm_phase phase );
      super.connect_phase( phase );
      ahb.active_master.monitor.EndedCbPort.connect( score.imp );
      v.ahb_sqr = ahb.active_master.sequencer;
    endfunction
  endclass
  class t extends uvm_test;
    `uvm_component_utils( t )
    env e;
    function new( string name, uvm_component parent );
      super.new( name, parent );
    endfunction
    virtual function void build_phase( uvm_phase phase );
      super.build_phase( phase );
      e = env::type_id::create( "e", this );
    endfunction
  endclass
endpackage
interface part_if;
  logic hready;
endinterface
interface nest_if( input logic hclk );
  part_if decoder();
  part_if other();
  logic hsel;
endinterface
class nest_drv extends uvm_pkg::uvm_component;
  virtual part_if vif;
  function new( string name, uvm_pkg::uvm_component parent );
    super.new( name, parent );
  endfunction
  function void build_phase( uvm_pkg::uvm_phase phase );
    void'( uvm_pkg::uvm_config_db#( virtual part_if )::get( this, "", "vif", vif ) );
  endfunction
  task run_phase( uvm_pkg::uvm_phase phase );
    vif.hready <= 1'b1;
  endtask
endclass
module top;
  import uvm_pkg::*;
  import tb_pkg::*;
  logic hclk;
  ahb_if u_ahb( hclk );
  nest_if u_nest( hclk );
  cdnAhbInterface #( .W( 32 ) ) u_cdn( .hclk( hclk ), .hresetn( 1'b1 ) );
  dut u_dut2( .hclk( hclk ), .haddr( u_cdn.haddr ), .hready( u_cdn.decoder.hready ) );
  dut u_dut3( .hclk( hclk ), .haddr( 32'd0 ), .hready( u_nest.decoder.hready ) );
  dut u_dut( .hclk( hclk ), .haddr( u_ahb.haddr ), .hready( u_ahb.hready ) );
  initial begin
    uvm_config_db#( virtual ahb_if )::set( null, "*.e.ahb.active_master", "vif", u_ahb );
    uvm_config_db#( virtual cdnAhbActiveMasterInterface#( 32 ) )::set( null, "*.e.ahb.active_master", "vif2", u_ahb );
    uvm_config_db#( virtual interface cdnAhbDecorderInterface # ( .NUM_OF_SLAVES(1), .DEFAULT_SLAVE_IDX(0) ))::set( null, "*.e.ahb.passive_slave", "vif", top.u_cdn.decoder );
    uvm_config_db#( virtual part_if )::set( null, "*.nest", "vif", top.u_nest.decoder );
    run_test( "t" );
  end
endmodule
