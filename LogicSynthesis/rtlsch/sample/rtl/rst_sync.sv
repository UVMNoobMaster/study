// rst_sync : asserts a reset at once and releases it with the clock
module rst_sync (
  input  logic clk
 ,input  logic rst_in_n
 ,input  logic test_mode
 ,output logic rst_out_n
);

  logic [1:0] sync_q;

  assign rst_out_n = test_mode ? rst_in_n : sync_q[1];

  always_ff @( posedge clk or negedge rst_in_n ) begin
    if( !rst_in_n ) begin
      sync_q <= 2'b00;
    end else begin
      sync_q <= {sync_q[0], 1'b1};
    end
  end

endmodule : rst_sync
