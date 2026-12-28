// clk_rst_ctrl : clocks and resets, with bypasses for the test. The DFT
// insertion has put the on-chip clock controller behind clk_test.
module clk_rst_ctrl (
  input  logic clk_ref
 ,input  logic clk_test
 ,input  logic rst_ext_n
 ,input  logic test_mode
 ,input  logic scan_en
 ,input  logic fast_capture
 ,input  logic bist_en
 ,input  logic filter_en
 ,output logic clk_sys
 ,output logic clk_filter
 ,output logic rst_sys_n
 ,output logic pll_lock
);

  logic clk_pll;
  logic clk_occ;
  logic gate_open;
  logic rst_meta_n;

  // hard macro of the analog team, there is no RTL of it
  pll_ip u_pll_ip (
    .clk_ref (clk_ref)
   ,.rst_n   (rst_ext_n)
   ,.clk_out (clk_pll)
   ,.lock    (pll_lock)
  );

  occ_ctrl u_occ_ctrl (
    .clk_fast    (clk_pll)
   ,.clk_slow    (clk_test)
   ,.rst_n       (rst_ext_n)
   ,.scan_en     (scan_en)
   ,.fast_capture(fast_capture)
   ,.clk_o       (clk_occ)
  );

  prim_clk_mux u_prim_clk_mux (
    .clk0 (clk_pll)
   ,.clk1 (clk_occ)
   ,.sel  (test_mode)
   ,.clk_o(clk_sys)
  );

  // the clock of the SRAM also runs for the BIST and while the chains are shifted
  assign gate_open = scan_en|bist_en;

  prim_clk_gate u_prim_clk_gate (
    .clk    (clk_sys)
   ,.en     (filter_en)
   ,.scan_en(gate_open)
   ,.clk_o  (clk_filter)
  );

  prim_sync2 u_prim_sync2 (
    .clk  (clk_sys)
   ,.rst_n(rst_ext_n)
   ,.d    (1'b1)
   ,.q    (rst_meta_n)
  );

  assign rst_sys_n = test_mode ? rst_ext_n : rst_meta_n;

endmodule : clk_rst_ctrl
