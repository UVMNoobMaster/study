// tb_isp_top_dft : checks isp_top after the DFT insertion by itself.
//   1 the picture is the same as without the test circuits
//   2 JTAG: IDCODE and BYPASS
//   3 MBIST: passes, and finds a bit that is stuck in either SRAM
//   4 scan: the decompressor fills the chains, the compactor brings them out
//   5 clock controller: one slow pulse, or two fast ones
module tb_isp_top_dft;

  localparam int W = 37;
  localparam int H = 9;
  localparam int COEF = 90;
  localparam logic [31:0] IDCODE = 32'h1D5F_A0ED;
  localparam logic [3:0]  I_BYPASS = 4'b1111;
  localparam logic [3:0]  I_TESTDATA = 4'b1000;

  logic        clk_ref;
  logic        clk_test;
  logic        rst_ext_n;
  logic        test_mode;
  logic        scan_en;
  logic        pad_mode;
  logic        psel;
  logic        penable;
  logic        pwrite;
  logic [11:0] paddr;
  logic [31:0] pwdata;
  logic [31:0] prdata;
  logic        pready;
  logic        pslverr;
  logic        in_valid;
  logic        in_ready;
  logic [23:0] in_data;
  logic        in_last;
  logic        out_valid;
  logic        out_ready;
  logic [23:0] out_data;
  logic        out_last;
  logic        tck;
  logic        tms;
  logic        trst_n;
  logic        tdi;
  logic        tdo;
  logic        tdo_en;

  logic [23:0] img [H][W];
  logic [1:0]  stuck;
  logic [31:0] got;
  logic        tdo_s;
  int          checks;
  int          errors;
  int          pulses;

  isp_top u_isp_top (
    .clk_ref      (clk_ref)
   ,.clk_test     (clk_test)
   ,.rst_ext_n    (rst_ext_n)
   ,.test_mode    (test_mode)
   ,.scan_en      (scan_en)
   ,.s_apb_psel   (psel)
   ,.s_apb_penable(penable)
   ,.s_apb_pwrite (pwrite)
   ,.s_apb_paddr  (paddr)
   ,.s_apb_pwdata (pwdata)
   ,.s_apb_prdata (prdata)
   ,.s_apb_pready (pready)
   ,.s_apb_pslverr(pslverr)
   ,.s_axis_tvalid(in_valid)
   ,.s_axis_tready(in_ready)
   ,.s_axis_tdata (in_data)
   ,.s_axis_tlast (in_last)
   ,.m_axis_tvalid(out_valid)
   ,.m_axis_tready(out_ready)
   ,.m_axis_tdata (out_data)
   ,.m_axis_tlast (out_last)
   ,.pad_mode     (pad_mode)
   ,.tck          (tck)
   ,.tms          (tms)
   ,.trst_n       (trst_n)
   ,.tdi          (tdi)
   ,.tdo          (tdo)
   ,.tdo_en       (tdo_en)
  );

  initial begin
    clk_ref = 1'b0;
    forever begin
      #20 clk_ref = !clk_ref;
    end
  end

  // a bit that always reads 1
  always @( negedge u_isp_top.clk_filter ) begin
    if( stuck[0] ) begin
      u_isp_top.u_isp_core.u_line_buf.g_line[0].u_sram_1rw_1024x24.mem[37][5] = 1'b1;
    end
    if( stuck[1] ) begin
      u_isp_top.u_isp_core.u_line_buf.g_line[1].u_sram_1rw_1024x24.mem[1000][20] = 1'b1;
    end
  end

  always @( posedge u_isp_top.clk_sys ) begin
    pulses = pulses+1;
  end

  task automatic check(
    input string       what
   ,input logic [63:0] is
   ,input logic [63:0] want
  );
    checks = checks+1;
    if( is!==want ) begin
      errors = errors+1;
      $display( "%0t NG %s: %0h, expected %0h", $time, what, is, want );
    end
  endtask : check

  // ------------------------------------------------------ normal operation
  task automatic apb_write( input logic [11:0] a, input logic [31:0] d );
    @( posedge u_isp_top.clk_sys );
    #0.2 psel = 1'b1;
    pwrite = 1'b1;
    paddr = a;
    pwdata = d;
    @( posedge u_isp_top.clk_sys );
    #0.2 penable = 1'b1;
    @( posedge u_isp_top.clk_sys );
    #0.2 psel = 1'b0;
    penable = 1'b0;
    pwrite = 1'b0;
  endtask : apb_write

  task automatic send_picture();
    for( int y=0; y<H; y++ ) begin
      for( int x=0; x<W; x++ ) begin
        in_valid = 1'b1;
        in_data = img[y][x];
        in_last = x==W-1;
        do begin
          @( posedge u_isp_top.clk_sys );
        end while( !in_ready );
        #0.2 in_valid = 1'b0;
        if( $urandom_range( 3 )==0 ) begin
          @( posedge u_isp_top.clk_sys );
          #0.2;
        end
      end
    end
    in_last = 1'b0;
  endtask : send_picture

  function automatic logic [23:0] mean( input int y, input int x );
    int now;
    int above;
    for( int c=0; c<3; c++ ) begin
      now = int'( img[y][x][8*c+:8] );
      above = int'( img[y-1][x][8*c+:8] );
      mean[8*c+:8] = 8'( ( now*( 256-COEF )+above*COEF )>>8 );
    end
  endfunction : mean

  task automatic take_picture();
    int n;
    n = 0;
    while( n<W*H ) begin
      @( posedge u_isp_top.clk_sys );
      if( out_valid&&out_ready ) begin
        // the first line has nothing above it
        if( n>=W ) begin
          check( "pixel", 64'( out_data ), 64'( mean( n/W, n%W ) ) );
        end
        check( "last", 64'( out_last ), 64'( n%W==W-1 ) );
        n = n+1;
      end
      #0.2 out_ready = $urandom_range( 2 )!=0;
    end
  endtask : take_picture

  // ------------------------------------------------------------------ JTAG
  task automatic clock_jtag( input logic mode, input logic data );
    tms = mode;
    tdi = data;
    #50 tdo_s = tdo;
    tck = 1'b1;
    #50 tck = 1'b0;
  endtask : clock_jtag

  task automatic jtag_ir( input logic [3:0] value );
    clock_jtag( 1'b1, 1'b0 );
    clock_jtag( 1'b1, 1'b0 );
    clock_jtag( 1'b0, 1'b0 );
    clock_jtag( 1'b0, 1'b0 );
    for( int i=0; i<4; i++ ) begin
      clock_jtag( i==3, value[i] );
    end
    clock_jtag( 1'b1, 1'b0 );
    clock_jtag( 1'b0, 1'b0 );
  endtask : jtag_ir

  task automatic jtag_dr( input int n, input logic [31:0] value );
    got = 32'd0;
    clock_jtag( 1'b1, 1'b0 );
    clock_jtag( 1'b0, 1'b0 );
    clock_jtag( 1'b0, 1'b0 );
    for( int i=0; i<n; i++ ) begin
      clock_jtag( i==n-1, value[i] );
      got[i] = tdo_s;
    end
    clock_jtag( 1'b1, 1'b0 );
    clock_jtag( 1'b0, 1'b0 );
  endtask : jtag_dr

  // the settings: {chain_mask, fast_capture, mbist_run}
  // what comes out: {mbist_fail, mbist_done, pll_lock}
  task automatic run_mbist( input string what, input logic [1:0] fail );
    int tries;
    tries = 0;
    jtag_dr( 4, 32'b0001 );
    do begin
      jtag_dr( 4, 32'b0001 );
      tries = tries+1;
    end while( !got[1]&&tries<100 );
    check( {what, ", done"}, 64'( got[1] ), 64'd1 );
    check( {what, ", fail"}, 64'( got[3:2] ), 64'( fail ) );
    jtag_dr( 4, 32'b0000 );
    #100;
  endtask : run_mbist

  // ------------------------------------------------------------------ scan
  logic [7:0]  ring;
  logic [6:0]  chain0;
  logic [5:0]  chain1;

  // the outputs of the flip-flops that the first chain goes through
  function automatic logic [6:0] first_chain();
    first_chain[0] = u_isp_top.u_isp_csr.sync_q_0;
    first_chain[1] = u_isp_top.u_isp_csr.sync_q_1;
    first_chain[2] = u_isp_top.filter_en;
    first_chain[3] = u_isp_top.isolate_isp_core;
    first_chain[4] = u_isp_top.pwr_on_isp;
    first_chain[6:5] = u_isp_top.coef[1:0];
  endfunction : first_chain

  // the same calculation as in the decompressor and in the chains
  task automatic shift(
    input logic       data
   ,input logic [1:0] mask
   ,input logic       compare
  );
    logic sum;
    sum = ( chain0[6]&!mask[0] )^( chain1[5]&!mask[1] );
    in_last = data;
    #5;
    if( compare ) begin
      check( "compactor", 64'( out_last ), 64'( sum ) );
    end
    chain0 = {chain0[5:0], ring[0]^ring[3]};
    chain1 = {chain1[4:0], ring[1]^ring[6]^ring[7]};
    ring = {ring[6:0], ring[7]^data}^{3'b000, {3{ring[7]}}, 2'b00};
    #5 clk_test = 1'b1;
    #10 clk_test = 1'b0;
  endtask : shift

  task automatic load_chains( input logic [1:0] mask );
    scan_en = 1'b1;
    for( int i=0; i<24; i++ ) begin
      shift( 1'( $urandom_range( 1 ) ), mask, i>=8 );
    end
    #2;
    check( "chain 0", 64'( first_chain() ), 64'( chain0 ) );
    check( "chain 1", 64'( u_isp_top.coef[7:2] ), 64'( chain1 ) );
  endtask : load_chains

  // one clock of the tester without scan_en
  task automatic capture( input string what, input int want );
    scan_en = 1'b0;
    #10 pulses = 0;
    clk_test = 1'b1;
    #10 clk_test = 1'b0;
    #60;
    check( what, 64'( pulses ), 64'( want ) );
    ring = 8'd0;
  endtask : capture

  initial begin
`ifdef DUMP
    $dumpfile( "isp_top_dft.vcd" );
    $dumpvars( 0, tb_isp_top_dft );
`endif
    clk_test = 1'b0;
    rst_ext_n = 1'b0;
    test_mode = 1'b0;
    scan_en = 1'b0;
    pad_mode = 1'b0;
    psel = 1'b0;
    penable = 1'b0;
    pwrite = 1'b0;
    paddr = 12'd0;
    pwdata = 32'd0;
    in_valid = 1'b0;
    in_data = 24'd0;
    in_last = 1'b0;
    out_ready = 1'b0;
    tck = 1'b0;
    tms = 1'b1;
    trst_n = 1'b0;
    tdi = 1'b0;
    stuck = 2'b00;
    checks = 0;
    errors = 0;
    pulses = 0;
    #100 rst_ext_n = 1'b1;
    #400;

    // 1: the picture
    foreach( img[y, x] ) begin
      img[y][x] = 24'( $urandom );
    end
    apb_write( 12'd4, 32'( COEF ) );
    apb_write( 12'd0, 32'b101 );
    #20;
    fork
      send_picture();
      take_picture();
    join
    paddr = 12'd0;
    #1 check( "status", 64'( prdata[3:0] ), 64'b1101 );
    apb_write( 12'd0, 32'b100 );
    $display( "picture: %0d checks, %0d errors", checks, errors );

    // 2: JTAG
    trst_n = 1'b1;
    clock_jtag( 1'b1, 1'b0 );
    clock_jtag( 1'b0, 1'b0 );
    jtag_dr( 32, 32'd0 );
    check( "IDCODE", 64'( got ), 64'( IDCODE ) );
    jtag_ir( I_BYPASS );
    jtag_dr( 9, 32'h0A5 );
    check( "BYPASS", 64'( got[8:0] ), 64'h14A );

    // 3: MBIST, with the clock gate opened by the test
    jtag_ir( I_TESTDATA );
    run_mbist( "good SRAM", 2'b00 );
    stuck = 2'b01;
    run_mbist( "SRAM 0", 2'b01 );
    stuck = 2'b10;
    run_mbist( "SRAM 1", 2'b10 );
    stuck = 2'b11;
    run_mbist( "both", 2'b11 );
    stuck = 2'b00;
    run_mbist( "good again", 2'b00 );
    $display( "with JTAG and MBIST: %0d checks, %0d errors", checks, errors );

    // 4 and 5: scan with the clock of the tester
    test_mode = 1'b1;
    pad_mode = 1'b1;
    #20;
    ring = 8'd0;
    chain0 = 7'd0;
    chain1 = 6'd0;
    capture( "slow capture", 1 );
    load_chains( 2'b00 );
    capture( "slow capture", 1 );
    chain0 = first_chain();
    check( "captured lock", 64'( chain0[0] ), 64'd1 );
    load_chains( 2'b00 );
    // mask one chain, then the other one
    jtag_dr( 4, 32'b0100 );
    capture( "slow capture", 1 );
    load_chains( 2'b01 );
    jtag_dr( 4, 32'b1000 );
    capture( "slow capture", 1 );
    load_chains( 2'b10 );
    // two pulses of the PLL
    jtag_dr( 4, 32'b0010 );
    capture( "fast capture", 2 );
    load_chains( 2'b00 );
    capture( "fast capture", 2 );
    $display( "all: %0d checks, %0d errors", checks, errors );
    $finish;
  end

  initial begin
    #2000000 $display( "NG: the simulation does not end" );
    $finish;
  end

endmodule : tb_isp_top_dft
