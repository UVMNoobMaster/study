// hw_top : the DUT and its interfaces, connections only
module hw_top;

  import img_ss_param_pkg::*;

  clk_rst_vip_if u_clk_rst_vip_if ();

  apb_vip_if # (
    .ADDR_WIDTH(ADDR_WIDTH)
   ,.DATA_WIDTH(DATA_WIDTH)
  ) u_apb_vip_if (
    .clk  (u_clk_rst_vip_if.clk)
   ,.rst_n(u_clk_rst_vip_if.rst_n)
  );

  lpi_if u_lpi_if (
    .clk  (u_clk_rst_vip_if.clk)
   ,.rst_n(u_clk_rst_vip_if.rst_n)
  );

  axis_if # (
    .DW(DW)
  ) u_axis_if_0 (
    .clk  (u_clk_rst_vip_if.clk)
   ,.rst_n(u_clk_rst_vip_if.rst_n)
  );

  axis_if # (
    .DW(DW)
  ) u_axis_if_1 (
    .clk  (u_clk_rst_vip_if.clk)
   ,.rst_n(u_clk_rst_vip_if.rst_n)
  );

  img_ss_uvc_if # (
    .DW(DW)
  ) u_img_ss_uvc_if_0 (
    .clk  (u_clk_rst_vip_if.clk)
   ,.rst_n(u_clk_rst_vip_if.rst_n)
  );

  img_ss_uvc_if # (
    .DW(DW)
  ) u_img_ss_uvc_if_1 (
    .clk  (u_clk_rst_vip_if.clk)
   ,.rst_n(u_clk_rst_vip_if.rst_n)
  );

  img_ss # (
    .DW      (DW)
   ,.NUM_LANE(NUM_LANE)
  ) u_img_ss (
    .clk           (u_clk_rst_vip_if.clk)
   ,.rst_n         (u_clk_rst_vip_if.rst_n)
   ,.qreqn         (u_lpi_if.qreqn)
   ,.qacceptn      (u_lpi_if.qacceptn)
   ,.qdeny         (u_lpi_if.qdeny)
   ,.qactive       (u_lpi_if.qactive)
   ,.s_apb_psel    (u_apb_vip_if.psel)
   ,.s_apb_penable (u_apb_vip_if.penable)
   ,.s_apb_pwrite  (u_apb_vip_if.pwrite)
   ,.s_apb_paddr   (u_apb_vip_if.paddr[11:0])
   ,.s_apb_pwdata  (u_apb_vip_if.pwdata)
   ,.s_apb_prdata  (u_apb_vip_if.prdata)
   ,.s_apb_pready  (u_apb_vip_if.pready)
   ,.s_apb_pslverr (u_apb_vip_if.pslverr)
   ,.rx_axis_tvalid({u_axis_if_1.tvalid, u_axis_if_0.tvalid})
   ,.rx_axis_tready({u_axis_if_1.tready, u_axis_if_0.tready})
   ,.rx_axis_tdata ({u_axis_if_1.tdata, u_axis_if_0.tdata})
   ,.rx_axis_tlast ({u_axis_if_1.tlast, u_axis_if_0.tlast})
   ,.tx_axis_tvalid({u_img_ss_uvc_if_1.tvalid, u_img_ss_uvc_if_0.tvalid})
   ,.tx_axis_tready({u_img_ss_uvc_if_1.tready, u_img_ss_uvc_if_0.tready})
   ,.tx_axis_tdata ({u_img_ss_uvc_if_1.tdata, u_img_ss_uvc_if_0.tdata})
   ,.tx_axis_tlast ({u_img_ss_uvc_if_1.tlast, u_img_ss_uvc_if_0.tlast})
  );

endmodule : hw_top
