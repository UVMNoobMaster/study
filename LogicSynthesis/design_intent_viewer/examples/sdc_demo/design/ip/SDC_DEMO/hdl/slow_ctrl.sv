//==============================================================================
// SLOW_CTRL : control logic on the divided clock CLK_DIV2
//   coef_in comes from CORE (CLK_SYS, fast to slow: multicycle -start)
//==============================================================================
module SLOW_CTRL (
  input  logic       clk                   // clock (CLK_DIV2)
 ,input  logic       rst_n                 // asynchronous reset, active low
 ,input  logic [7:0] coef_in               // coefficient from CORE (CLK_SYS)
 ,output logic [7:0] slow_out              // filtered coefficient
);

  logic [7:0] coef_q;

  always_ff @( posedge clk or negedge rst_n ) begin
    if( !rst_n ) begin
      coef_q   <= 8'h00;
      slow_out <= 8'h00;
    end else begin
      coef_q   <= coef_in;
      slow_out <= coef_q + ( slow_out >> 1 );
    end
  end

endmodule
