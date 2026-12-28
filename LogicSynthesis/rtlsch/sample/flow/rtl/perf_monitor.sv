// perf_monitor : counts pixels and waiting cycles, for simulation and FPGA only
module perf_monitor (
  input logic clk
 ,input logic rst_n
 ,input logic tvalid
 ,input logic tready
);

  logic [31:0] pixels_q;
  logic [31:0] waits_q;

  always_ff @( posedge clk or negedge rst_n ) begin
    if( !rst_n ) begin
      pixels_q <= 32'd0;
      waits_q <= 32'd0;
    end else if( tvalid ) begin
      if( tready ) begin
        pixels_q <= pixels_q+32'd1;
      end else begin
        waits_q <= waits_q+32'd1;
      end
    end
  end

endmodule : perf_monitor
