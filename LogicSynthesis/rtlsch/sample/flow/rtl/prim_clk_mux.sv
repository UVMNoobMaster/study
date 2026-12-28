// prim_clk_mux : clock multiplexer. A standard cell in the synthesis.
module prim_clk_mux (
  input  logic clk0
 ,input  logic clk1
 ,input  logic sel
 ,output logic clk_o
);

`ifdef SYNTHESIS
  EX_CKMUX2_X4 u_ex_ckmux2_x4 (
    .I0(clk0)
   ,.I1(clk1)
   ,.S (sel)
   ,.Z (clk_o)
  );
`else
  assign clk_o = sel ? clk1 : clk0;
`endif

endmodule : prim_clk_mux
