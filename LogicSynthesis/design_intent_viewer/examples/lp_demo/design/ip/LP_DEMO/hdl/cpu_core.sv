//==============================================================================
// CPU_CORE : switchable domain PD_CPU (0.90V, power switch SW_CPU, retention)
//   accumulates the input stream; raises cpu_irq_n (active low) every 16 inputs
//==============================================================================
module CPU_CORE (
  input  logic       clk                   // clock
 ,input  logic       rst_n                 // asynchronous reset, active low
 ,input  logic [7:0] i_data                // input data
 ,input  logic       i_vld                 // input data valid
 ,output logic [7:0] cpu_data              // accumulator value
 ,output logic       cpu_vld               // cpu_data valid
 ,output logic       cpu_irq_n             // interrupt, active low (UPF clamp 1)
);

  logic [7:0] acc;
  logic [3:0] cnt;
  logic       vld_q;

  always_ff @( posedge clk or negedge rst_n ) begin
    if( !rst_n ) begin
      acc   <= 8'h00;
      cnt   <= 4'h0;
      vld_q <= 1'b0;
    end else begin
      vld_q <= i_vld;
      if( i_vld ) begin
        acc <= acc + i_data;
        cnt <= cnt + 4'h1;
      end
    end
  end

  assign cpu_data  = acc;
  assign cpu_vld   = vld_q;
  assign cpu_irq_n = ~( cnt==4'hF );

endmodule
