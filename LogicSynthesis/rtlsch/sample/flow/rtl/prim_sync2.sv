// prim_sync2 : synchronizer of two flip-flops. A standard cell in the synthesis.
module prim_sync2 (
  input  logic clk
 ,input  logic rst_n
 ,input  logic d
 ,output logic q
);

`ifdef SYNTHESIS
  EX_SYNC2_X1 u_ex_sync2_x1 (
    .CK (clk)
   ,.RDN(rst_n)
   ,.D  (d)
   ,.Q  (q)
  );
`else
  logic [1:0] sync_q;

  assign q = sync_q[1];

  always_ff @( posedge clk or negedge rst_n ) begin
    if( !rst_n ) begin
      sync_q <= 2'b00;
    end else begin
      sync_q <= {sync_q[0], d};
    end
  end
`endif

endmodule : prim_sync2
