//==============================================================================
// tb_lp_demo : RTL testbench for LP_DEMO (Icarus / Verilator / Cadence Xcelium)
//   The RTL simulation does not execute UPF, so this TB only drives the power
//   requests and models the power switch acknowledge (SW_CPU / SW_DSP).
//   The UPF Power Viewer derives domain ON/OFF from the dumped control signals.
//
//   plusargs : +WAVE=<file>  dump file name (default lp_demo.vcd)
//              +BUG          inject power-sequence bugs for the checker demo
//              +NOVCD        no VCD ($dumpvars): Xcelium writes SHM by Tcl instead
//==============================================================================
`timescale 1ns/1ps

module tb_lp_demo;

  localparam int ACK_ON_DLY  = 6;          // switch on  -> ack high [cycles]
  localparam int ACK_OFF_DLY = 4;          // switch off -> ack low  [cycles]
  localparam int REQ_CPU_SLEEP = 0;
  localparam int REQ_CPU_WAKE  = 1;
  localparam int REQ_DSP_SLEEP = 2;
  localparam int REQ_DSP_WAKE  = 3;

  logic       clk;
  logic       rst_n;
  logic       cpu_sleep_req;
  logic       cpu_wake_req;
  logic       dsp_sleep_req;
  logic       dsp_wake_req;
  logic [7:0] i_data;
  logic       i_vld;
  logic [7:0] o_data;
  logic       o_vld;
  logic       cpu_irq_n;
  logic [7:0] cpu_sw_sr;
  logic [7:0] dsp_sw_sr;
  logic       cpu_ack_mdl;
  logic       dsp_ack_mdl;
  string      wave_file;
  bit         bug_mode;

  //----------------------------------------------------------------------------
  // DUT
  //----------------------------------------------------------------------------
  LP_DEMO u_lp_demo (
    .clk           ( clk           )
   ,.rst_n         ( rst_n         )
   ,.cpu_sleep_req ( cpu_sleep_req )
   ,.cpu_wake_req  ( cpu_wake_req  )
   ,.dsp_sleep_req ( dsp_sleep_req )
   ,.dsp_wake_req  ( dsp_wake_req  )
   ,.i_data        ( i_data        )
   ,.i_vld         ( i_vld         )
   ,.o_data        ( o_data        )
   ,.o_vld         ( o_vld         )
   ,.cpu_irq_n     ( cpu_irq_n     )
  );

  //----------------------------------------------------------------------------
  // clock / input stream
  //----------------------------------------------------------------------------
  initial begin
    clk = 1'b0;
    forever begin
      #5 clk = ~clk;
    end
  end

  always_ff @( posedge clk or negedge rst_n ) begin
    if( !rst_n ) begin
      i_data <= 8'h00;
      i_vld  <= 1'b0;
    end else begin
      i_data <= i_data + 8'h03;
      i_vld  <= 1'b1;
    end
  end

  //----------------------------------------------------------------------------
  // power switch acknowledge model (UPF: create_power_switch -ack_port)
  //----------------------------------------------------------------------------
  always_ff @( posedge clk ) begin
    cpu_sw_sr <= { cpu_sw_sr[6:0], u_lp_demo.cpu_sw_en };
    dsp_sw_sr <= { dsp_sw_sr[6:0], u_lp_demo.dsp_sw_en };
    if( &cpu_sw_sr[ACK_ON_DLY-1:0] ) begin
      cpu_ack_mdl <= 1'b1;
    end else if( ~|cpu_sw_sr[ACK_OFF_DLY-1:0] ) begin
      cpu_ack_mdl <= 1'b0;
    end
    if( &dsp_sw_sr[ACK_ON_DLY-1:0] ) begin
      dsp_ack_mdl <= 1'b1;
    end else if( ~|dsp_sw_sr[ACK_OFF_DLY-1:0] ) begin
      dsp_ack_mdl <= 1'b0;
    end
  end

  initial begin
    cpu_sw_sr   = 8'hFF;
    dsp_sw_sr   = 8'hFF;
    cpu_ack_mdl = 1'b1;
    dsp_ack_mdl = 1'b1;
  end

  // re-applied on every change (portable between Icarus and Verilator)
  always @( cpu_ack_mdl ) begin
    force u_lp_demo.cpu_pwr_ack = cpu_ack_mdl;
  end

  always @( dsp_ack_mdl ) begin
    force u_lp_demo.dsp_pwr_ack = dsp_ack_mdl;
  end

  //----------------------------------------------------------------------------
  // power request pulse
  //----------------------------------------------------------------------------
  task automatic req_pulse( input int sel );
    @( posedge clk );
    case( sel )
      REQ_CPU_SLEEP : begin
        cpu_sleep_req <= 1'b1;
      end
      REQ_CPU_WAKE : begin
        cpu_wake_req  <= 1'b1;
      end
      REQ_DSP_SLEEP : begin
        dsp_sleep_req <= 1'b1;
      end
      default : begin
        dsp_wake_req  <= 1'b1;
      end
    endcase
    @( posedge clk );
    cpu_sleep_req <= 1'b0;
    cpu_wake_req  <= 1'b0;
    dsp_sleep_req <= 1'b0;
    dsp_wake_req  <= 1'b0;
  endtask

  //----------------------------------------------------------------------------
  // scenario
  //----------------------------------------------------------------------------
  initial begin
    wave_file = "lp_demo.vcd";
    if( $value$plusargs( "WAVE=%s", wave_file ) ) begin
      $display( "[TB] wave file : %s", wave_file );
    end
    bug_mode = $test$plusargs( "BUG" );
    if( !$test$plusargs( "NOVCD" ) ) begin
      $dumpfile( wave_file );
      $dumpvars( 0, tb_lp_demo );
    end

    rst_n         = 1'b0;
    cpu_sleep_req = 1'b0;
    cpu_wake_req  = 1'b0;
    dsp_sleep_req = 1'b0;
    dsp_wake_req  = 1'b0;
    repeat( 5 ) begin
      @( posedge clk );
    end
    rst_n <= 1'b1;

    // RUN -> CPU_ONLY
    #350;
    req_pulse( REQ_DSP_SLEEP );
    // CPU_ONLY -> SLEEP
    #400;
    req_pulse( REQ_CPU_SLEEP );

    if( bug_mode ) begin
      // bug 1 : DSP wakes up while CPU is off (not a legal PST state)
      #300;
      req_pulse( REQ_DSP_WAKE );
      // bug 2 : DSP isolation released before the switch acknowledges
      repeat( 2 ) begin
        @( posedge clk );
      end
      force u_lp_demo.isolate_DSP_CORE = 1'b0;
      repeat( 3 ) begin
        @( posedge clk );
      end
      release u_lp_demo.isolate_DSP_CORE;
      #300;
      req_pulse( REQ_CPU_WAKE );
    end else begin
      // SLEEP -> CPU_ONLY -> RUN
      #500;
      req_pulse( REQ_CPU_WAKE );
      #400;
      req_pulse( REQ_DSP_WAKE );
    end

    #500;
    $display( "[TB] done at %0t", $time );
    $finish;
  end

endmodule
