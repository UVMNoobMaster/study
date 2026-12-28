// clk_buf : clock buffer. It is always the cell of the library, so that a
// simulation needs the model of the cell, too (../model).
module clk_buf (
  input  logic clk
 ,output logic clk_o
);

  EX_CKBUF_X8 u_ex_ckbuf_x8 (
    .A(clk)
   ,.Y(clk_o)
  );

endmodule : clk_buf
