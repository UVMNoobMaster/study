// clk_mux : clock multiplexer. A parameter chooses between cell and model, and
// a macro sets its default for the whole design.
`ifndef USE_CELL_DEFAULT
`define USE_CELL_DEFAULT 0
`endif

module clk_mux #(
  parameter bit USE_CELL = `USE_CELL_DEFAULT
) (
  input  logic clk0
 ,input  logic clk1
 ,input  logic sel
 ,output logic clk_o
);

  if( USE_CELL ) begin : g_cell
    EX_CKMUX2_X4 u_ex_ckmux2_x4 (
      .I0(clk0)
     ,.I1(clk1)
     ,.S (sel)
     ,.Z (clk_o)
    );
  end else begin : g_model
    assign clk_o = sel ? clk1 : clk0;
  end

endmodule : clk_mux
