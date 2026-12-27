// img_ss : NUM_LANE parallel crop and scale lanes with an APB register block
module img_ss #(
  parameter int unsigned DW       = 32
 ,parameter int unsigned NUM_LANE = 2
) (
  input  logic                           clk
 ,input  logic                           rst_n
 ,input  logic                           qreqn
 ,output logic                           qacceptn
 ,output logic                           qdeny
 ,output logic                           qactive
 ,input  logic                           s_apb_psel
 ,input  logic                           s_apb_penable
 ,input  logic                           s_apb_pwrite
 ,input  logic [11:0]                    s_apb_paddr
 ,input  logic [31:0]                    s_apb_pwdata
 ,output logic [31:0]                    s_apb_prdata
 ,output logic                           s_apb_pready
 ,output logic                           s_apb_pslverr
 ,input  logic [NUM_LANE-1:0]            rx_axis_tvalid
 ,output logic [NUM_LANE-1:0]            rx_axis_tready
 ,input  logic [NUM_LANE-1:0][DW-1:0]    rx_axis_tdata
 ,input  logic [NUM_LANE-1:0]            rx_axis_tlast
 ,output logic [NUM_LANE-1:0]            tx_axis_tvalid
 ,input  logic [NUM_LANE-1:0]            tx_axis_tready
 ,output logic [NUM_LANE-1:0][DW-1:0]    tx_axis_tdata
 ,output logic [NUM_LANE-1:0]            tx_axis_tlast
);

  logic        crop_en;
  logic        scale_en;
  logic [11:0] col_start;
  logic [11:0] col_end;
  logic        lane_stop;

  lpi_dev u_lpi_dev (
    .clk     (clk)
   ,.rst_n   (rst_n)
   ,.busy    ((|tx_axis_tvalid)|s_apb_psel)
   ,.work    (|rx_axis_tvalid)
   ,.qreqn   (qreqn)
   ,.qacceptn(qacceptn)
   ,.qdeny   (qdeny)
   ,.qactive (qactive)
   ,.stop    (lane_stop)
  );

  img_csr u_img_csr (
    .clk      (clk)
   ,.rst_n    (rst_n)
   ,.psel     (s_apb_psel)
   ,.penable  (s_apb_penable)
   ,.pwrite   (s_apb_pwrite)
   ,.paddr    (s_apb_paddr)
   ,.pwdata   (s_apb_pwdata)
   ,.prdata   (s_apb_prdata)
   ,.pready   (s_apb_pready)
   ,.pslverr  (s_apb_pslverr)
   ,.crop_en  (crop_en)
   ,.scale_en (scale_en)
   ,.col_start(col_start)
   ,.col_end  (col_end)
  );

  for( genvar i=0; i<NUM_LANE; i++ ) begin : g_lane
    axis_if #(.DW(DW)) rx_if (.clk(clk), .rst_n(rst_n));
    axis_if #(.DW(DW)) crop_if (.clk(clk), .rst_n(rst_n));
    axis_if #(.DW(DW)) scale_if (.clk(clk), .rst_n(rst_n));

    assign rx_if.tvalid = rx_axis_tvalid[i]&!lane_stop;
    assign rx_if.tdata = rx_axis_tdata[i];
    assign rx_if.tlast = rx_axis_tlast[i];
    assign rx_axis_tready[i] = rx_if.tready&!lane_stop;

    img_crop #(
      .DW(DW)
    ) u_img_crop (
      .clk      (clk)
     ,.rst_n    (rst_n)
     ,.crop_en  (crop_en)
     ,.col_start(col_start)
     ,.col_end  (col_end)
     ,.s_axis   (rx_if)
     ,.m_axis   (crop_if)
    );

    img_scale #(
      .DW(DW)
    ) u_img_scale (
      .clk     (clk)
     ,.rst_n   (rst_n)
     ,.scale_en(scale_en)
     ,.s_axis  (crop_if)
     ,.m_axis  (scale_if)
    );

    assign tx_axis_tvalid[i] = scale_if.tvalid;
    assign tx_axis_tdata[i] = scale_if.tdata;
    assign tx_axis_tlast[i] = scale_if.tlast;
    assign scale_if.tready = tx_axis_tready[i];
  end

endmodule : img_ss
