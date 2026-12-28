// occ_ctrl : on-chip clock controller. The scan test shifts with the slow clock
// of the tester. For the capture it passes one slow pulse, or two pulses of the
// PLL to test at speed.
module occ_ctrl (
  input  logic clk_fast
 ,input  logic clk_slow
 ,input  logic rst_n
 ,input  logic scan_en
 ,input  logic fast_capture
 ,output logic clk_o
);

  logic       start_q;
  logic       start_s;
  logic [2:0] step_q;
  logic       fast_en;
  logic       slow_en;
  logic       clk_fast_g;
  logic       clk_slow_g;

  // the first slow clock after the shift starts the two fast pulses
  always_ff @( posedge clk_slow or negedge rst_n ) begin
    if( !rst_n ) begin
      start_q <= 1'b0;
    end else begin
      start_q <= fast_capture&!scan_en;
    end
  end

  prim_sync2 u_prim_sync2 (
    .clk  (clk_fast)
   ,.rst_n(rst_n)
   ,.d    (start_q)
   ,.q    (start_s)
  );

  always_ff @( posedge clk_fast or negedge rst_n ) begin
    if( !rst_n ) begin
      step_q <= 3'd0;
    end else begin
      step_q <= {step_q[1:0], start_s};
    end
  end

  assign fast_en = step_q[0]&!step_q[2];
  assign slow_en = scan_en|!fast_capture;

  prim_clk_gate u_prim_clk_gate_0 (
    .clk    (clk_fast)
   ,.en     (fast_en)
   ,.scan_en(1'b0)
   ,.clk_o  (clk_fast_g)
  );

  prim_clk_gate u_prim_clk_gate_1 (
    .clk    (clk_slow)
   ,.en     (slow_en)
   ,.scan_en(scan_en)
   ,.clk_o  (clk_slow_g)
  );

  assign clk_o = clk_fast_g|clk_slow_g;

endmodule : occ_ctrl
