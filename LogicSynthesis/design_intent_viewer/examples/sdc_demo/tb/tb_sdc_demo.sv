//==============================================================================
// tb_sdc_demo : RTL testbench for SDC_DEMO (Icarus Verilog / Cadence Xcelium)
//   Drives the clocks and the external devices so that the dumped waveform
//   can be compared with the SDC (clock periods, case analysis, input delays).
//
//   plusargs : +WAVE=<file>  dump file name (default sdc_demo.vcd)
//              +BUG          inject SDC mismatches for the checker demo:
//                            clk_ext period 25 ns (SDC: 30 ns),
//                            test_mode pulses to 1 (SDC: set_case_analysis 0),
//                            din arrives 3.2 ns after clk_sys (SDC: -max 1.5)
//              +NOVCD        no VCD ($dumpvars): Xcelium writes SHM by Tcl instead
//==============================================================================
`timescale 1ns/1ps

module tb_sdc_demo;

  logic       clk_sys;
  logic       clk_ext;
  logic       rst_n;
  logic       test_mode;
  logic [1:0] cfg_mode;
  logic [7:0] din;
  logic       din_vld;
  logic [3:0] ext_din;
  logic       ext_vld;
  logic [7:0] dout;
  logic       dout_vld;
  logic [7:0] slow_out;
  logic       ext_ack;
  logic       led;
  logic       dbg_out;
  logic [5:0] ext_cnt;
  real        ext_half;                    // clk_ext half period [ns]
  real        din_dly;                     // din arrival after the clk_sys rising edge [ns]
  string      wave_file;
  bit         bug_mode;

  //----------------------------------------------------------------------------
  // DUT
  //----------------------------------------------------------------------------
  SDC_DEMO u_sdc_demo (
    .clk_sys   ( clk_sys   )
   ,.clk_ext   ( clk_ext   )
   ,.rst_n     ( rst_n     )
   ,.test_mode ( test_mode )
   ,.cfg_mode  ( cfg_mode  )
   ,.din       ( din       )
   ,.din_vld   ( din_vld   )
   ,.ext_din   ( ext_din   )
   ,.ext_vld   ( ext_vld   )
   ,.dout      ( dout      )
   ,.dout_vld  ( dout_vld  )
   ,.slow_out  ( slow_out  )
   ,.ext_ack   ( ext_ack   )
   ,.led       ( led       )
   ,.dbg_out   ( dbg_out   )
  );

  //----------------------------------------------------------------------------
  // clocks
  //----------------------------------------------------------------------------
  // clk_sys : 200 MHz (SDC: create_clock -name CLK_SYS -period 5)
  initial begin
    clk_sys = 1'b0;
    forever begin
      #2.5 clk_sys = ~clk_sys;
    end
  end

  // clk_ext : 33.3 MHz (SDC: create_clock -name CLK_EXT -period 30), own phase
  initial begin
    clk_ext = 1'b0;
    #7.3;
    forever begin
      #( ext_half ) clk_ext = ~clk_ext;
    end
  end

  //----------------------------------------------------------------------------
  // external devices
  //----------------------------------------------------------------------------
  // data source on CLK_SYS : din arrives din_dly after the rising edge
  always @( posedge clk_sys ) begin
    if( rst_n ) begin
      din     <= #( din_dly ) din + 8'h05;
      din_vld <= #( din_dly ) 1'b1;
    end
  end

  // device on CLK_EXT : ext_din / ext_vld arrive 4 ns after its rising edge
  always @( posedge clk_ext ) begin
    if( rst_n ) begin
      ext_cnt <= ext_cnt + 6'd1;
      ext_vld <= #4.0 ( ext_cnt[1:0]==2'b11 );
      ext_din <= #4.0 ext_cnt[5:2];
    end
  end

  //----------------------------------------------------------------------------
  // scenario
  //----------------------------------------------------------------------------
  initial begin
    wave_file = "sdc_demo.vcd";
    if( $value$plusargs( "WAVE=%s", wave_file ) ) begin
      $display( "[TB] wave file : %s", wave_file );
    end
    bug_mode = $test$plusargs( "BUG" );
    ext_half = ( bug_mode ) ? 12.5 : 15.0;
    din_dly  = ( bug_mode ) ? 3.2 : 1.0;
    if( !$test$plusargs( "NOVCD" ) ) begin
      $dumpfile( wave_file );
      $dumpvars( 0, tb_sdc_demo );
    end

    rst_n     = 1'b0;
    test_mode = 1'b0;
    cfg_mode  = 2'b01;
    din       = 8'h00;
    din_vld   = 1'b0;
    ext_din   = 4'h0;
    ext_vld   = 1'b0;
    ext_cnt   = 6'd0;
    #52;
    rst_n = 1'b1;

    if( bug_mode ) begin
      // test_mode is 1 for a while although the SDC says set_case_analysis 0
      #900;
      test_mode = 1'b1;
      #300;
      test_mode = 1'b0;
      #748;
    end else begin
      #1948;
    end
    $display( "[TB] done at %0t", $time );
    $finish;
  end

endmodule
