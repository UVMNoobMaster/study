// lpi_dev : device side of a Q-Channel
//   A request is accepted when the block is idle, and denied when new work waits.
module lpi_dev (
  input  logic clk
 ,input  logic rst_n
 ,input  logic busy
 ,input  logic work
 ,input  logic qreqn
 ,output logic qacceptn
 ,output logic qdeny
 ,output logic qactive
 ,output logic stop
);

  logic [1:0] req_sync_q;
  logic       acceptn_q;
  logic       deny_q;

  assign qacceptn = acceptn_q;
  assign qdeny = deny_q;
  assign qactive = busy|work;
  // no new transfer starts from the request on
  assign stop = !acceptn_q|(!req_sync_q[1]&!deny_q);

  always_ff @( posedge clk or negedge rst_n ) begin
    if( !rst_n ) begin
      req_sync_q <= 2'b00;
      acceptn_q <= 1'b0;
      deny_q <= 1'b0;
    end else begin
      req_sync_q <= {req_sync_q[0], qreqn};
      if( req_sync_q[1] ) begin
        acceptn_q <= 1'b1;
        deny_q <= 1'b0;
      end else if( acceptn_q&!deny_q ) begin
        if( work ) begin
          deny_q <= 1'b1;
        end else if( !busy ) begin
          acceptn_q <= 1'b0;
        end
      end
    end
  end

endmodule : lpi_dev
