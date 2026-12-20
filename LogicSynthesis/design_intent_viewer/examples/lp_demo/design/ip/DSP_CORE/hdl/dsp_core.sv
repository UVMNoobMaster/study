//==============================================================================
// DSP_CORE : separately delivered IP (own block UPF, PD_DSP at 0.72V)
//   2-tap averaging filter on the CPU result
//   isolate_DSP_CORE / ret_save / ret_restore drive cells that synthesis inserts
//   from the block UPF (isolation location self, retention); unused in RTL.
//==============================================================================
module DSP_CORE (
  input  logic       clk                   // clock
 ,input  logic       rst_n                 // asynchronous reset, active low
 ,input  logic       isolate_DSP_CORE      // isolation enable (UPF ISO_DSP_OUT, location self)
 ,input  logic       ret_save              // retention save (UPF RET_DSP)
 ,input  logic       ret_restore           // retention restore (UPF RET_DSP)
 ,input  logic [7:0] i_data                // input data (from CPU_CORE)
 ,input  logic       i_vld                 // input data valid
 ,output logic [7:0] dsp_data              // filtered data
 ,output logic       dsp_vld               // dsp_data valid
);

  logic [7:0] x_d1;
  logic [8:0] sum;

  assign sum = { 1'b0, i_data } + { 1'b0, x_d1 };

  always_ff @( posedge clk or negedge rst_n ) begin
    if( !rst_n ) begin
      x_d1     <= 8'h00;
      dsp_data <= 8'h00;
      dsp_vld  <= 1'b0;
    end else begin
      dsp_vld <= i_vld;
      if( i_vld ) begin
        x_d1     <= i_data;
        dsp_data <= sum[8:1];
      end
    end
  end

  // control inputs for UPF-inserted cells (not used by RTL logic)
  logic unused_ctrl;
  assign unused_ctrl = isolate_DSP_CORE ^ ret_save ^ ret_restore;

endmodule
