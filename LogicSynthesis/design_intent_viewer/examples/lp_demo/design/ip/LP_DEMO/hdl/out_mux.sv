//==============================================================================
// OUT_MUX : always-on output stage (PD_AON)
//   selects DSP result when valid, otherwise CPU result
//==============================================================================
module OUT_MUX (
  input  logic       clk                   // clock
 ,input  logic       rst_n                 // asynchronous reset, active low
 ,input  logic [7:0] cpu_data              // from CPU_CORE (isolated, clamp 0)
 ,input  logic       cpu_vld               // from CPU_CORE (isolated, clamp 0)
 ,input  logic [7:0] dsp_data              // from DSP_CORE (isolated + level shifted)
 ,input  logic       dsp_vld               // from DSP_CORE (isolated + level shifted)
 ,output logic [7:0] o_data                // output data
 ,output logic       o_vld                 // output data valid
);

  always_ff @( posedge clk or negedge rst_n ) begin
    if( !rst_n ) begin
      o_data <= 8'h00;
      o_vld  <= 1'b0;
    end else begin
      if( dsp_vld ) begin
        o_data <= dsp_data;
        o_vld  <= 1'b1;
      end else if( cpu_vld ) begin
        o_data <= cpu_data;
        o_vld  <= 1'b1;
      end else begin
        o_vld  <= 1'b0;
      end
    end
  end

endmodule
