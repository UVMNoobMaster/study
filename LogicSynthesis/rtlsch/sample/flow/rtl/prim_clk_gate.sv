// prim_clk_gate : clock gate. A standard cell in the synthesis.
module prim_clk_gate (
  input  logic clk
 ,input  logic en
 ,input  logic scan_en
 ,output logic clk_o
);

`ifdef SYNTHESIS
  EX_ICG_X4 u_ex_icg_x4 (
    .CK (clk)
   ,.E  (en)
   ,.SE (scan_en)
   ,.GCK(clk_o)
  );
`else
  logic en_q;

  always_latch begin
    if( !clk ) begin
      en_q = en|scan_en;
    end
  end

  assign clk_o = clk&en_q;
`endif

endmodule : prim_clk_gate
