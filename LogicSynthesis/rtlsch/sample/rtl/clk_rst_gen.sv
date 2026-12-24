// clk_rst_gen : clock divider and reset synchronizers
module clk_rst_gen (
  input  logic clk_ref
 ,input  logic clk_aon
 ,input  logic rst_ext_n
 ,input  logic test_mode
 ,input  logic rst_req_cpu_n
 ,input  logic rst_req_img_n
 ,output logic clk_sys
 ,output logic clk_per
 ,output logic rst_sys_n
 ,output logic rst_aon_n
 ,output logic rst_cpu_n
 ,output logic rst_img_n
);

  logic [1:0] div_q;

  assign clk_sys = clk_ref;
  assign clk_per = div_q[1];

  always_ff @( posedge clk_ref or negedge rst_ext_n ) begin
    if( !rst_ext_n ) begin
      div_q <= 2'd0;
    end else begin
      div_q <= div_q+2'd1;
    end
  end

  rst_sync u_rst_sync_0 (
    .clk      (clk_ref)
   ,.rst_in_n (rst_ext_n)
   ,.test_mode(test_mode)
   ,.rst_out_n(rst_sys_n)
  );

  rst_sync u_rst_sync_1 (
    .clk      (clk_aon)
   ,.rst_in_n (rst_ext_n)
   ,.test_mode(test_mode)
   ,.rst_out_n(rst_aon_n)
  );

  // the resets of the switched domains are asked for by the PMU
  rst_sync u_rst_sync_2 (
    .clk      (clk_ref)
   ,.rst_in_n (rst_req_cpu_n)
   ,.test_mode(test_mode)
   ,.rst_out_n(rst_cpu_n)
  );

  rst_sync u_rst_sync_3 (
    .clk      (clk_ref)
   ,.rst_in_n (rst_req_img_n)
   ,.test_mode(test_mode)
   ,.rst_out_n(rst_img_n)
  );

endmodule : clk_rst_gen
