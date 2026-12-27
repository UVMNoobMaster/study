// img_crop : passes only pixels inside the configured column range
module img_crop #(
  parameter int unsigned DW = 32
) (
  input  logic        clk
 ,input  logic        rst_n
 ,input  logic        crop_en
 ,input  logic [11:0] col_start
 ,input  logic [11:0] col_end
 ,axis_if.slv         s_axis
 ,axis_if.mst         m_axis
);

  logic [11:0] col_q;
  logic        in_range;
  logic        beat;

  assign beat = s_axis.tvalid&s_axis.tready;
  assign in_range = !crop_en||((col_q>=col_start)&&(col_q<=col_end));
  assign s_axis.tready = m_axis.tready||!in_range;
  assign m_axis.tvalid = s_axis.tvalid&&in_range;
  assign m_axis.tdata = s_axis.tdata[DW-1:0];
  assign m_axis.tlast = s_axis.tlast||(crop_en&&(col_q==col_end));

  always_ff @( posedge clk or negedge rst_n ) begin
    if( !rst_n ) begin
      col_q <= 12'd0;
    end else if( beat ) begin
      col_q <= s_axis.tlast ? 12'd0 : col_q+12'd1;
    end
  end

endmodule : img_crop
