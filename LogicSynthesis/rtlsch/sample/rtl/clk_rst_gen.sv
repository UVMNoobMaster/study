// clk_rst_gen : clock divider and reset synchronizer
module clk_rst_gen (
  input  logic clk_ref
 ,input  logic rst_ext_n
 ,output logic clk_sys
 ,output logic clk_per
 ,output logic rst_sys_n
);

  logic [1:0] div_q;
  logic [1:0] sync_q;

  assign clk_sys = clk_ref;
  assign clk_per = div_q[1];
  assign rst_sys_n = sync_q[1];

  always_ff @( posedge clk_ref or negedge rst_ext_n ) begin
    if( !rst_ext_n ) begin
      div_q <= 2'd0;
    end else begin
      div_q <= div_q+2'd1;
    end
  end

  always_ff @( posedge clk_ref or negedge rst_ext_n ) begin
    if( !rst_ext_n ) begin
      sync_q <= 2'b00;
    end else begin
      sync_q <= {sync_q[0], 1'b1};
    end
  end

endmodule : clk_rst_gen
