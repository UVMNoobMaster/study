// tb_cell_examples : uses every example and compares with a model.
module tb_cell_examples;

  localparam int NUM_WORD = 500;

  logic        clk_ref;
  logic        clk_test;
  logic        rst_n;
  logic        test_mode;
  logic        scan_en;
  logic        mem_en;
  logic [3:0]  mode_async;
  logic [3:0]  mode;
  logic        mem_ce;
  logic        mem_we;
  logic [10:0] mem_addr;
  logic [63:0] mem_wdata;
  logic [63:0] mem_rdata;
  logic        reg_we;
  logic [3:0]  reg_waddr;
  logic [31:0] reg_wdata;
  logic [3:0]  reg_raddr;
  logic [31:0] reg_rdata;
  logic        trace_we;
  logic [8:0]  trace_addr;
  logic [31:0] trace_rdata;

  int          num_check;
  int          num_error;
  logic [63:0] model [int];

  cell_examples u_cell_examples (
    .clk_ref    (clk_ref)
   ,.clk_test   (clk_test)
   ,.rst_n      (rst_n)
   ,.test_mode  (test_mode)
   ,.scan_en    (scan_en)
   ,.mem_en     (mem_en)
   ,.mode_async (mode_async)
   ,.mode       (mode)
   ,.mem_ce     (mem_ce)
   ,.mem_we     (mem_we)
   ,.mem_addr   (mem_addr)
   ,.mem_wdata  (mem_wdata)
   ,.mem_rdata  (mem_rdata)
   ,.reg_we     (reg_we)
   ,.reg_waddr  (reg_waddr)
   ,.reg_wdata  (reg_wdata)
   ,.reg_raddr  (reg_raddr)
   ,.reg_rdata  (reg_rdata)
   ,.trace_we   (trace_we)
   ,.trace_addr (trace_addr)
   ,.trace_rdata(trace_rdata)
  );

  initial begin
    clk_ref = 1'b0;
    forever begin
      #1.25 clk_ref = !clk_ref;
    end
  end

  function automatic void check( input string name, input logic [63:0] got, input logic [63:0] want );
    num_check++;
    if( got!==want ) begin
      num_error++;
      $display( "NG %s: %h instead of %h at %0t", name, got, want, $time );
    end
  endfunction

  // inputs change while the clock is low
  task automatic access( input logic we, input logic [10:0] addr, input logic [63:0] data );
    mem_ce = 1'b1;
    mem_we = we;
    mem_addr = addr;
    mem_wdata = data;
    @( negedge clk_ref );
    mem_ce = 1'b0;
  endtask

  // the words lie all over both banks, none of them twice
  task automatic test_memory();
    logic [10:0] addr;
    logic [63:0] data;
    for( int i=0; i<NUM_WORD; i++ ) begin
      addr = 11'(i*613+7);
      data = {32'(i)*32'h9E3779B1, ~(32'(i)*32'h85EBCA77)};
      model[int'(addr)] = data;
      access( 1'b1, addr, data );
    end
    foreach( model[a] ) begin
      access( 1'b0, 11'(a), 64'd0 );
      check( "mem_2048x64", mem_rdata, model[a] );
    end
  endtask

  // without its clock the memory takes nothing
  task automatic test_gate();
    access( 1'b1, 11'd5, 64'h1111 );
    mem_en = 1'b0;
    access( 1'b1, 11'd5, 64'h2222 );
    mem_en = 1'b1;
    access( 1'b0, 11'd5, 64'd0 );
    check( "clk_gate", mem_rdata, 64'h1111 );
  endtask

  task automatic test_sync();
    for( int i=0; i<16; i++ ) begin
      mode_async = 4'(i);
      repeat( 2 ) begin
        @( negedge clk_ref );
      end
      check( "sync_bits", 64'(mode), 64'(i) );
    end
  endtask

  task automatic test_small();
    for( int i=0; i<16; i++ ) begin
      reg_we = 1'b1;
      reg_waddr = 4'(i);
      reg_wdata = 32'h1000+32'(i);
      trace_we = 1'b1;
      trace_addr = 9'(i*31);
      @( negedge clk_ref );
    end
    reg_we = 1'b0;
    trace_we = 1'b0;
    for( int i=0; i<16; i++ ) begin
      reg_raddr = 4'(i);
      trace_addr = 9'(i*31);
      @( negedge clk_ref );
      check( "reg_file_16x32", 64'(reg_rdata), 64'h1000+64'(i) );
      check( "trace_buf_512x32", 64'(trace_rdata), 64'h1000+64'(i) );
    end
  endtask

  task automatic test_mux();
    test_mode = 1'b1;
    for( int i=0; i<4; i++ ) begin
      clk_test = i[0];
      #0.1;
      check( "clk_mux", 64'(u_cell_examples.clk_core), 64'(i[0]) );
    end
    test_mode = 1'b0;
  endtask

  initial begin
    $dumpfile( "cell_examples.vcd" );
    $dumpvars( 0, tb_cell_examples );
    num_check = 0;
    num_error = 0;
    {clk_test, rst_n, test_mode, scan_en, mem_en} = 5'd0;
    {mem_ce, mem_we, reg_we, trace_we} = 4'd0;
    mode_async = 4'd0;
    mem_addr = 11'd0;
    mem_wdata = 64'd0;
    reg_waddr = 4'd0;
    reg_wdata = 32'd0;
    reg_raddr = 4'd0;
    trace_addr = 9'd0;
    repeat( 4 ) begin
      @( negedge clk_ref );
    end
    rst_n = 1'b1;
    mem_en = 1'b1;
    @( negedge clk_ref );
    test_gate();
    test_memory();
    test_sync();
    test_small();
    test_mux();
    $display( "cell_examples: %0d checks, %0d errors", num_check, num_error );
    $finish;
  end

endmodule : tb_cell_examples
