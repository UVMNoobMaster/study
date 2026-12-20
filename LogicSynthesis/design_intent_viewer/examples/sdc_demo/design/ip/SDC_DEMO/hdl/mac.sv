//==============================================================================
// MAC : multiply-accumulate, updated every second clock (en)
//   SDC : set_multicycle_path 2 -setup / 1 -hold -to u_core/u_mac/acc_reg*
//==============================================================================
module MAC (
  input  logic       clk                   // clock (CLK_SYS)
 ,input  logic       rst_n                 // asynchronous reset, active low
 ,input  logic       en                    // accumulate enable (every 2nd cycle)
 ,input  logic [7:0] a                     // operand a
 ,input  logic [3:0] b                     // operand b
 ,output logic [7:0] acc                   // accumulator (2-cycle path)
);

  always_ff @( posedge clk or negedge rst_n ) begin
    if( !rst_n ) begin
      acc <= 8'h00;
    end else begin
      if( en ) begin
        acc <= acc + ( a * b );
      end
    end
  end

endmodule
