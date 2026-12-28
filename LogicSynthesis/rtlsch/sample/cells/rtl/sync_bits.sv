// sync_bits : synchronizer of two flip-flops, one cell for each bit
module sync_bits #(
  parameter int W = 4
) (
  input  logic         clk
 ,input  logic         rst_n
 ,input  logic [W-1:0] d
 ,output logic [W-1:0] q
);

  for( genvar i=0; i<W; i++ ) begin : g_bit
`ifdef SYNTHESIS
    EX_SYNC2_X1 u_ex_sync2_x1 (
      .CK (clk)
     ,.RDN(rst_n)
     ,.D  (d[i])
     ,.Q  (q[i])
    );
`else
    logic [1:0] sync_q;

    assign q[i] = sync_q[1];

    always_ff @( posedge clk or negedge rst_n ) begin
      if( !rst_n ) begin
        sync_q <= 2'b00;
      end else begin
        sync_q <= {sync_q[0], d[i]};
      end
    end
`endif
  end

endmodule : sync_bits
