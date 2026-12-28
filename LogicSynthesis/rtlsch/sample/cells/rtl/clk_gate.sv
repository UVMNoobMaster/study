// clk_gate : clock gate. The synthesis takes the cell of the library, a
// simulation of the RTL the model below.
module clk_gate (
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

endmodule : clk_gate
