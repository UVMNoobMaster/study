// pll_ip : behaviour of the PLL, for simulations only. The PLL itself is a hard
// macro without RTL. It makes 400 MHz of 25 MHz.
module pll_ip (
  input  logic clk_ref
 ,input  logic rst_n
 ,output logic clk_out
 ,output logic lock
);

  logic [2:0] edges_q;

  initial begin
    clk_out = 1'b0;
    forever begin
      #1.25 clk_out = !clk_out;
    end
  end

  always_ff @( posedge clk_ref or negedge rst_n ) begin
    if( !rst_n ) begin
      edges_q <= 3'd0;
    end else if( !edges_q[2] ) begin
      edges_q <= edges_q+3'd1;
    end
  end

  assign lock = edges_q[2];

endmodule : pll_ip
