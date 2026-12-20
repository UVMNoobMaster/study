//==============================================================================
// SYNC2 : two flip-flop synchronizer (CLK_EXT -> CLK_SYS)
//==============================================================================
module SYNC2 (
  input  logic clk                         // destination clock (CLK_SYS)
 ,input  logic rst_n                       // asynchronous reset, active low
 ,input  logic d                           // asynchronous input
 ,output logic q                           // synchronized output
);

  logic [1:0] ff;

  always_ff @( posedge clk or negedge rst_n ) begin
    if( !rst_n ) begin
      ff <= 2'b00;
    end else begin
      ff <= { ff[0], d };
    end
  end

  assign q = ff[1];

endmodule
