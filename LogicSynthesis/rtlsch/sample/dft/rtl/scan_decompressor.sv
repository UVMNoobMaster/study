// scan_decompressor : fills several scan chains from one pin of the tester. The
// bits of the pin are mixed into a feedback shift register, and every chain
// takes another sum of its bits.
module scan_decompressor (
  input  logic       clk
 ,input  logic       scan_en
 ,input  logic       channel_in
 ,output logic [1:0] chain_in
);

  logic [7:0] ring_q;

  // the capture clears the register, so that every pattern begins alike
  always_ff @( posedge clk ) begin
    if( !scan_en ) begin
      ring_q <= 8'd0;
    end else begin
      ring_q <= {ring_q[6:0], ring_q[7]^channel_in}^{3'b000, {3{ring_q[7]}}, 2'b00};
    end
  end

  assign chain_in[0] = ring_q[0]^ring_q[3];
  assign chain_in[1] = ring_q[1]^ring_q[6]^ring_q[7];

endmodule : scan_decompressor
