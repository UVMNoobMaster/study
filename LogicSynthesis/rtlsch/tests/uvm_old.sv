// a testbench in the style of UVM 1.1
`include "uvm_macros.svh"
import uvm_pkg::*;
interface spi_if( input bit clk );
  logic cs;
  logic mosi;
  logic miso;
endinterface
module spi( input bit clk, input logic cs, input logic mosi, output logic miso );
  always_ff @( posedge clk ) begin
    miso <= cs ? 1'b0 : mosi;
  end
endmodule
class spi_item extends uvm_sequence_item;
  rand bit [7:0] data;
  rand int unsigned gap;
  `uvm_object_utils_begin( spi_item )
    `uvm_field_int( data, UVM_ALL_ON )
    `uvm_field_int( gap, UVM_DEFAULT|UVM_DEC )
  `uvm_object_utils_end
  function new( string name = "spi_item" );
    super.new( name );
  endfunction
endclass
typedef class spi_sequencer;
class spi_seq extends uvm_sequence #( spi_item );
  `uvm_sequence_utils( spi_seq, spi_sequencer )
  function new( string name = "spi_seq" );
    super.new( name );
  endfunction
  virtual task pre_body();
    if( starting_phase!=null ) begin
      starting_phase.raise_objection( this );
    end
  endtask
  virtual task body();
    repeat( 4 ) begin
      `uvm_do_with( req, { req.gap<4; } )
    end
  endtask
endclass
class spi_sequencer extends uvm_sequencer #( spi_item );
  `uvm_sequencer_utils( spi_sequencer )
  function new( string name, uvm_component parent );
    super.new( name, parent );
    `uvm_update_sequence_lib_and_item( spi_item )
  endfunction
endclass
class spi_driver extends uvm_driver #( spi_item );
  virtual spi_if vif;
  int id;
  `uvm_component_utils_begin( spi_driver )
    `uvm_field_int( id, UVM_ALL_ON )
  `uvm_component_utils_end
  function new( string name, uvm_component parent );
    super.new( name, parent );
  endfunction
  virtual function void build();
    super.build();
    void'( uvm_resource_db#( virtual spi_if )::read_by_name( get_full_name(), "vif", vif ) );
  endfunction
  virtual task run();
    forever begin
      seq_item_port.get_next_item( req );
      vif.cs <= 1'b0;
      vif.mosi <= req.data[0];
      seq_item_port.item_done();
    end
  endtask
endclass
class spi_agent extends uvm_agent;
  spi_driver driver;
  spi_sequencer sequencer;
  `uvm_component_utils( spi_agent )
  function new( string name, uvm_component parent );
    super.new( name, parent );
  endfunction
  virtual function void build();
    super.build();
    driver = spi_driver::type_id::create( "driver", this );
    sequencer = spi_sequencer::type_id::create( "sequencer", this );
  endfunction
  virtual function void connect();
    driver.seq_item_port.connect( sequencer.seq_item_export );
  endfunction
endclass
class spi_env extends uvm_env;
  int unsigned num_agents = 1;
  spi_agent agents[];
  `uvm_component_utils_begin( spi_env )
    `uvm_field_int( num_agents, UVM_ALL_ON )
  `uvm_component_utils_end
  function new( string name, uvm_component parent );
    super.new( name, parent );
  endfunction
  virtual function void build();
    super.build();
    agents = new[num_agents];
    for( int i=0; i<num_agents; i++ ) begin
      set_config_int( $sformatf( "agents[%0d].*", i ), "id", i );
      $cast( agents[i], create_component( "spi_agent", $sformatf( "agents[%0d]", i ) ) );
    end
  endfunction
endclass
class old_test extends uvm_test;
  spi_env env;
  `uvm_component_utils( old_test )
  function new( string name, uvm_component parent );
    super.new( name, parent );
  endfunction
  virtual function void build();
    super.build();
    set_config_int( "env", "num_agents", 2 );
    set_config_string( "env.agents[0].sequencer", "default_sequence", "spi_seq" );
    env = spi_env::type_id::create( "env", this );
  endfunction
  virtual function void end_of_elaboration();
    uvm_top.print_topology();
    global_stop_request();
  endfunction
  virtual task run();
    spi_seq seq = spi_seq::type_id::create( "seq" );
    uvm_test_done.raise_objection( this );
    seq.start( env.agents[1].sequencer );
    uvm_test_done.drop_objection( this );
  endtask
endclass
module top;
  bit clk;
  always #5 clk = ~clk;
  spi_if u_if( clk );
  spi u_dut( .clk( clk ), .cs( u_if.cs ), .mosi( u_if.mosi ), .miso( u_if.miso ) );
  initial begin
    uvm_resource_db#( virtual spi_if )::set( "*", "vif", u_if );
    run_test( "old_test" );
  end
endmodule
