// sva_wrap : sits inside every img_ss and hands its signals to the rules
module sva_wrap # (
  parameter int unsigned DW       = 32
 ,parameter int unsigned NUM_LANE = 2
) (
  input logic                        clk
 ,input logic                        rst_n
 ,input logic                        qreqn
 ,input logic                        qacceptn
 ,input logic                        qdeny
 ,input logic                        s_apb_psel
 ,input logic                        s_apb_penable
 ,input logic                        s_apb_pwrite
 ,input logic [11:0]                 s_apb_paddr
 ,input logic [31:0]                 s_apb_pwdata
 ,input logic                        s_apb_pready
 ,input logic [NUM_LANE-1:0]         rx_axis_tvalid
 ,input logic [NUM_LANE-1:0]         rx_axis_tready
 ,input logic [NUM_LANE-1:0][DW-1:0] rx_axis_tdata
 ,input logic [NUM_LANE-1:0]         rx_axis_tlast
 ,input logic [NUM_LANE-1:0]         tx_axis_tvalid
 ,input logic [NUM_LANE-1:0]         tx_axis_tready
 ,input logic [NUM_LANE-1:0][DW-1:0] tx_axis_tdata
 ,input logic [NUM_LANE-1:0]         tx_axis_tlast
);

  sva_tb_top # (
    .DW      (DW)
   ,.NUM_LANE(NUM_LANE)
  ) u_sva_tb_top (
    .clk           (clk)
   ,.rst_n         (rst_n)
   ,.qreqn         (qreqn)
   ,.qacceptn      (qacceptn)
   ,.qdeny         (qdeny)
   ,.s_apb_psel    (s_apb_psel)
   ,.s_apb_penable (s_apb_penable)
   ,.s_apb_pwrite  (s_apb_pwrite)
   ,.s_apb_paddr   (s_apb_paddr)
   ,.s_apb_pwdata  (s_apb_pwdata)
   ,.s_apb_pready  (s_apb_pready)
   ,.rx_axis_tvalid(rx_axis_tvalid)
   ,.rx_axis_tready(rx_axis_tready)
   ,.rx_axis_tdata (rx_axis_tdata)
   ,.rx_axis_tlast (rx_axis_tlast)
   ,.tx_axis_tvalid(tx_axis_tvalid)
   ,.tx_axis_tready(tx_axis_tready)
   ,.tx_axis_tdata (tx_axis_tdata)
   ,.tx_axis_tlast (tx_axis_tlast)
  );

endmodule : sva_wrap

bind img_ss sva_wrap # (
  .DW      (DW)
 ,.NUM_LANE(NUM_LANE)
) u_sva_wrap (
  .clk           (clk)
 ,.rst_n         (rst_n)
 ,.qreqn         (qreqn)
 ,.qacceptn      (qacceptn)
 ,.qdeny         (qdeny)
 ,.s_apb_psel    (s_apb_psel)
 ,.s_apb_penable (s_apb_penable)
 ,.s_apb_pwrite  (s_apb_pwrite)
 ,.s_apb_paddr   (s_apb_paddr)
 ,.s_apb_pwdata  (s_apb_pwdata)
 ,.s_apb_pready  (s_apb_pready)
 ,.rx_axis_tvalid(rx_axis_tvalid)
 ,.rx_axis_tready(rx_axis_tready)
 ,.rx_axis_tdata (rx_axis_tdata)
 ,.rx_axis_tlast (rx_axis_tlast)
 ,.tx_axis_tvalid(tx_axis_tvalid)
 ,.tx_axis_tready(tx_axis_tready)
 ,.tx_axis_tdata (tx_axis_tdata)
 ,.tx_axis_tlast (tx_axis_tlast)
);
