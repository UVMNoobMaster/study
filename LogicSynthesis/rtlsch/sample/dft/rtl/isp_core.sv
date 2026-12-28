// isp_core : line buffer and a vertical filter over two lines, with the access
// of the MBIST to the SRAM
module isp_core (
  input  logic        clk
 ,input  logic        rst_n
 ,input  logic        enable
 ,input  logic [7:0]  coef
 ,input  logic        s_axis_tvalid
 ,output logic        s_axis_tready
 ,input  logic [23:0] s_axis_tdata
 ,input  logic        s_axis_tlast
 ,output logic        m_axis_tvalid
 ,input  logic        m_axis_tready
 ,output logic [23:0] m_axis_tdata
 ,output logic        m_axis_tlast
 ,input  logic        bist_en
 ,input  logic        bist_ce
 ,input  logic        bist_we
 ,input  logic [9:0]  bist_addr
 ,input  logic [23:0] bist_wdata
 ,output logic [47:0] bist_rdata
);

  logic [23:0] above;
  logic [23:0] pix;
  logic        pix_valid;
  logic        pix_last;
  logic        stall;

  line_buf u_line_buf (
    .clk      (clk)
   ,.rst_n    (rst_n)
   ,.stall    (stall)
   ,.in_valid (s_axis_tvalid&enable)
   ,.in_data  (s_axis_tdata)
   ,.in_last  (s_axis_tlast)
   ,.out_valid(pix_valid)
   ,.out_last (pix_last)
   ,.out_data (pix)
   ,.above    (above)
   ,.t_en     (bist_en)
   ,.t_ce     (bist_ce)
   ,.t_we     (bist_we)
   ,.t_addr   (bist_addr)
   ,.t_wdata  (bist_wdata)
   ,.t_rdata  (bist_rdata)
  );

  vfilter u_vfilter (
    .clk          (clk)
   ,.rst_n        (rst_n)
   ,.stall        (stall)
   ,.coef         (coef)
   ,.in_valid     (pix_valid)
   ,.in_last      (pix_last)
   ,.pix          (pix)
   ,.above        (above)
   ,.m_axis_tvalid(m_axis_tvalid)
   ,.m_axis_tready(m_axis_tready)
   ,.m_axis_tdata (m_axis_tdata)
   ,.m_axis_tlast (m_axis_tlast)
  );

  assign s_axis_tready = !stall&enable;

endmodule : isp_core
