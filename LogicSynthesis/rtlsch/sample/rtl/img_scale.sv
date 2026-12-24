// img_scale : 1/2 horizontal decimation with FIFO output
module img_scale #(
  parameter int unsigned DW = 32
) (
  input  logic clk
 ,input  logic rst_n
 ,input  logic scale_en
 ,axis_if.slv  s_axis
 ,axis_if.mst  m_axis
);

  logic          phase_q;
  logic          last_q;
  logic          fifo_wr;
  logic          fifo_ready;
  logic [DW-1:0] avg;
  logic [DW-1:0] prev_q;

  assign avg = scale_en ? (prev_q>>1)+(s_axis.tdata>>1) : s_axis.tdata;
  assign fifo_wr = s_axis.tvalid&&(phase_q||!scale_en);
  assign s_axis.tready = fifo_ready;
  assign m_axis.tlast = last_q;

  always_ff @( posedge clk or negedge rst_n ) begin
    if( !rst_n ) begin
      phase_q <= 1'b0;
      prev_q <= '0;
      last_q <= 1'b0;
    end else if( s_axis.tvalid&&fifo_ready ) begin
      phase_q <= !phase_q;
      prev_q <= s_axis.tdata;
      last_q <= s_axis.tlast;
    end
  end

  sync_fifo #(
    .DW(DW)
   ,.AW(3)
  ) u_sync_fifo (
    .clk     (clk)
   ,.rst_n   (rst_n)
   ,.wr_valid(fifo_wr)
   ,.wr_ready(fifo_ready)
   ,.wr_data (avg)
   ,.rd_valid(m_axis.tvalid)
   ,.rd_ready(m_axis.tready)
   ,.rd_data (m_axis.tdata)
  );

endmodule : img_scale
