//==============================================================================
// CLKDIV : clock divider (DIV must be even), registered output
//   SDC : create_generated_clock CLK_DIV2 -divide_by 2 on u_clkdiv/clk_out
//==============================================================================
module CLKDIV #(
  parameter int DIV = 2                    // division ratio (even)
) (
  input  logic clk_in                      // master clock (CLK_SYS)
 ,input  logic rst_n                       // asynchronous reset, active low
 ,output logic clk_out                     // divided clock
);

  localparam logic [7:0] LAST = 8'( DIV / 2 - 1 );

  logic [7:0] cnt;
  logic       clk_q;

  always_ff @( posedge clk_in or negedge rst_n ) begin
    if( !rst_n ) begin
      cnt   <= 8'd0;
      clk_q <= 1'b0;
    end else begin
      if( cnt==LAST ) begin
        cnt   <= 8'd0;
        clk_q <= ~clk_q;
      end else begin
        cnt <= cnt + 8'd1;
      end
    end
  end

  assign clk_out = clk_q;

endmodule
