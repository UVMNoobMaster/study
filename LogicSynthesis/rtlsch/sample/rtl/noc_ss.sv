// noc_ss : interconnect subsystem
module noc_ss (
  input  logic        clk
 ,input  logic        rst_n
 ,input  logic        s_axi_cpu_awvalid
 ,output logic        s_axi_cpu_awready
 ,input  logic [31:0] s_axi_cpu_awaddr
 ,input  logic [7:0]  s_axi_cpu_awlen
 ,input  logic        s_axi_cpu_wvalid
 ,output logic        s_axi_cpu_wready
 ,input  logic [31:0] s_axi_cpu_wdata
 ,input  logic [3:0]  s_axi_cpu_wstrb
 ,input  logic        s_axi_cpu_wlast
 ,output logic        s_axi_cpu_bvalid
 ,input  logic        s_axi_cpu_bready
 ,output logic [1:0]  s_axi_cpu_bresp
 ,input  logic        s_axi_cpu_arvalid
 ,output logic        s_axi_cpu_arready
 ,input  logic [31:0] s_axi_cpu_araddr
 ,input  logic [7:0]  s_axi_cpu_arlen
 ,output logic        s_axi_cpu_rvalid
 ,input  logic        s_axi_cpu_rready
 ,output logic [31:0] s_axi_cpu_rdata
 ,output logic [1:0]  s_axi_cpu_rresp
 ,output logic        s_axi_cpu_rlast
 ,input  logic        dma_wa_vld
 ,output logic        dma_wa_rdy
 ,input  logic [31:0] dma_wa_adr
 ,input  logic [7:0]  dma_wa_len
 ,input  logic        dma_wd_vld
 ,output logic        dma_wd_rdy
 ,input  logic [31:0] dma_wd_dat
 ,input  logic [3:0]  dma_wd_stb
 ,input  logic        dma_wd_lst
 ,output logic        dma_wr_vld
 ,input  logic        dma_wr_rdy
 ,output logic [1:0]  dma_wr_rsp
 ,input  logic        dma_ra_vld
 ,output logic        dma_ra_rdy
 ,input  logic [31:0] dma_ra_adr
 ,input  logic [7:0]  dma_ra_len
 ,output logic        dma_rd_vld
 ,input  logic        dma_rd_rdy
 ,output logic [31:0] dma_rd_dat
 ,output logic [1:0]  dma_rd_rsp
 ,output logic        dma_rd_lst
 ,output logic        m_axi_sram_awvalid
 ,input  logic        m_axi_sram_awready
 ,output logic [31:0] m_axi_sram_awaddr
 ,output logic [7:0]  m_axi_sram_awlen
 ,output logic        m_axi_sram_wvalid
 ,input  logic        m_axi_sram_wready
 ,output logic [31:0] m_axi_sram_wdata
 ,output logic [3:0]  m_axi_sram_wstrb
 ,output logic        m_axi_sram_wlast
 ,input  logic        m_axi_sram_bvalid
 ,output logic        m_axi_sram_bready
 ,input  logic [1:0]  m_axi_sram_bresp
 ,output logic        m_axi_sram_arvalid
 ,input  logic        m_axi_sram_arready
 ,output logic [31:0] m_axi_sram_araddr
 ,output logic [7:0]  m_axi_sram_arlen
 ,input  logic        m_axi_sram_rvalid
 ,output logic        m_axi_sram_rready
 ,input  logic [31:0] m_axi_sram_rdata
 ,input  logic [1:0]  m_axi_sram_rresp
 ,input  logic        m_axi_sram_rlast
 ,output logic        m_apb_img_psel
 ,output logic        m_apb_img_penable
 ,output logic        m_apb_img_pwrite
 ,output logic [11:0] m_apb_img_paddr
 ,output logic [31:0] m_apb_img_pwdata
 ,input  logic [31:0] m_apb_img_prdata
 ,input  logic        m_apb_img_pready
 ,input  logic        m_apb_img_pslverr
 ,output logic        m_apb_per_psel
 ,output logic        m_apb_per_penable
 ,output logic        m_apb_per_pwrite
 ,output logic [11:0] m_apb_per_paddr
 ,output logic [31:0] m_apb_per_pwdata
 ,input  logic [31:0] m_apb_per_prdata
 ,input  logic        m_apb_per_pready
 ,input  logic        m_apb_per_pslverr
);

  logic        d0_awvalid;
  logic        d0_awready;
  logic [31:0] d0_awaddr;
  logic [7:0]  d0_awlen;
  logic        d0_wvalid;
  logic        d0_wready;
  logic [31:0] d0_wdata;
  logic [3:0]  d0_wstrb;
  logic        d0_wlast;
  logic        d0_bvalid;
  logic        d0_bready;
  logic [1:0]  d0_bresp;
  logic        d0_arvalid;
  logic        d0_arready;
  logic [31:0] d0_araddr;
  logic [7:0]  d0_arlen;
  logic        d0_rvalid;
  logic        d0_rready;
  logic [31:0] d0_rdata;
  logic [1:0]  d0_rresp;
  logic        d0_rlast;
  logic        br_awvalid;
  logic        br_awready;
  logic [31:0] br_awaddr;
  logic [7:0]  br_awlen;
  logic        br_wvalid;
  logic        br_wready;
  logic [31:0] br_wdata;
  logic [3:0]  br_wstrb;
  logic        br_wlast;
  logic        br_bvalid;
  logic        br_bready;
  logic [1:0]  br_bresp;
  logic        br_arvalid;
  logic        br_arready;
  logic [31:0] br_araddr;
  logic [7:0]  br_arlen;
  logic        br_rvalid;
  logic        br_rready;
  logic [31:0] br_rdata;
  logic [1:0]  br_rresp;
  logic        br_rlast;

  axi_demux u_axi_demux (
    .clk           (clk)
   ,.rst_n         (rst_n)
   ,.s_axi_awvalid (s_axi_cpu_awvalid)
   ,.s_axi_awready (s_axi_cpu_awready)
   ,.s_axi_awaddr  (s_axi_cpu_awaddr)
   ,.s_axi_awlen   (s_axi_cpu_awlen)
   ,.s_axi_wvalid  (s_axi_cpu_wvalid)
   ,.s_axi_wready  (s_axi_cpu_wready)
   ,.s_axi_wdata   (s_axi_cpu_wdata)
   ,.s_axi_wstrb   (s_axi_cpu_wstrb)
   ,.s_axi_wlast   (s_axi_cpu_wlast)
   ,.s_axi_bvalid  (s_axi_cpu_bvalid)
   ,.s_axi_bready  (s_axi_cpu_bready)
   ,.s_axi_bresp   (s_axi_cpu_bresp)
   ,.s_axi_arvalid (s_axi_cpu_arvalid)
   ,.s_axi_arready (s_axi_cpu_arready)
   ,.s_axi_araddr  (s_axi_cpu_araddr)
   ,.s_axi_arlen   (s_axi_cpu_arlen)
   ,.s_axi_rvalid  (s_axi_cpu_rvalid)
   ,.s_axi_rready  (s_axi_cpu_rready)
   ,.s_axi_rdata   (s_axi_cpu_rdata)
   ,.s_axi_rresp   (s_axi_cpu_rresp)
   ,.s_axi_rlast   (s_axi_cpu_rlast)
   ,.m0_axi_awvalid(d0_awvalid)
   ,.m0_axi_awready(d0_awready)
   ,.m0_axi_awaddr (d0_awaddr)
   ,.m0_axi_awlen  (d0_awlen)
   ,.m0_axi_wvalid (d0_wvalid)
   ,.m0_axi_wready (d0_wready)
   ,.m0_axi_wdata  (d0_wdata)
   ,.m0_axi_wstrb  (d0_wstrb)
   ,.m0_axi_wlast  (d0_wlast)
   ,.m0_axi_bvalid (d0_bvalid)
   ,.m0_axi_bready (d0_bready)
   ,.m0_axi_bresp  (d0_bresp)
   ,.m0_axi_arvalid(d0_arvalid)
   ,.m0_axi_arready(d0_arready)
   ,.m0_axi_araddr (d0_araddr)
   ,.m0_axi_arlen  (d0_arlen)
   ,.m0_axi_rvalid (d0_rvalid)
   ,.m0_axi_rready (d0_rready)
   ,.m0_axi_rdata  (d0_rdata)
   ,.m0_axi_rresp  (d0_rresp)
   ,.m0_axi_rlast  (d0_rlast)
   ,.m1_axi_awvalid(br_awvalid)
   ,.m1_axi_awready(br_awready)
   ,.m1_axi_awaddr (br_awaddr)
   ,.m1_axi_awlen  (br_awlen)
   ,.m1_axi_wvalid (br_wvalid)
   ,.m1_axi_wready (br_wready)
   ,.m1_axi_wdata  (br_wdata)
   ,.m1_axi_wstrb  (br_wstrb)
   ,.m1_axi_wlast  (br_wlast)
   ,.m1_axi_bvalid (br_bvalid)
   ,.m1_axi_bready (br_bready)
   ,.m1_axi_bresp  (br_bresp)
   ,.m1_axi_arvalid(br_arvalid)
   ,.m1_axi_arready(br_arready)
   ,.m1_axi_araddr (br_araddr)
   ,.m1_axi_arlen  (br_arlen)
   ,.m1_axi_rvalid (br_rvalid)
   ,.m1_axi_rready (br_rready)
   ,.m1_axi_rdata  (br_rdata)
   ,.m1_axi_rresp  (br_rresp)
   ,.m1_axi_rlast  (br_rlast)
  );

  axi_arb2 u_axi_arb2 (
    .clk           (clk)
   ,.rst_n         (rst_n)
   ,.s0_axi_awvalid(d0_awvalid)
   ,.s0_axi_awready(d0_awready)
   ,.s0_axi_awaddr (d0_awaddr)
   ,.s0_axi_awlen  (d0_awlen)
   ,.s0_axi_wvalid (d0_wvalid)
   ,.s0_axi_wready (d0_wready)
   ,.s0_axi_wdata  (d0_wdata)
   ,.s0_axi_wstrb  (d0_wstrb)
   ,.s0_axi_wlast  (d0_wlast)
   ,.s0_axi_bvalid (d0_bvalid)
   ,.s0_axi_bready (d0_bready)
   ,.s0_axi_bresp  (d0_bresp)
   ,.s0_axi_arvalid(d0_arvalid)
   ,.s0_axi_arready(d0_arready)
   ,.s0_axi_araddr (d0_araddr)
   ,.s0_axi_arlen  (d0_arlen)
   ,.s0_axi_rvalid (d0_rvalid)
   ,.s0_axi_rready (d0_rready)
   ,.s0_axi_rdata  (d0_rdata)
   ,.s0_axi_rresp  (d0_rresp)
   ,.s0_axi_rlast  (d0_rlast)
   ,.s1_wa_vld     (dma_wa_vld)
   ,.s1_wa_rdy     (dma_wa_rdy)
   ,.s1_wa_adr     (dma_wa_adr)
   ,.s1_wa_len     (dma_wa_len)
   ,.s1_wd_vld     (dma_wd_vld)
   ,.s1_wd_rdy     (dma_wd_rdy)
   ,.s1_wd_dat     (dma_wd_dat)
   ,.s1_wd_stb     (dma_wd_stb)
   ,.s1_wd_lst     (dma_wd_lst)
   ,.s1_wr_vld     (dma_wr_vld)
   ,.s1_wr_rdy     (dma_wr_rdy)
   ,.s1_wr_rsp     (dma_wr_rsp)
   ,.s1_ra_vld     (dma_ra_vld)
   ,.s1_ra_rdy     (dma_ra_rdy)
   ,.s1_ra_adr     (dma_ra_adr)
   ,.s1_ra_len     (dma_ra_len)
   ,.s1_rd_vld     (dma_rd_vld)
   ,.s1_rd_rdy     (dma_rd_rdy)
   ,.s1_rd_dat     (dma_rd_dat)
   ,.s1_rd_rsp     (dma_rd_rsp)
   ,.s1_rd_lst     (dma_rd_lst)
   ,.m_axi_awvalid (m_axi_sram_awvalid)
   ,.m_axi_awready (m_axi_sram_awready)
   ,.m_axi_awaddr  (m_axi_sram_awaddr)
   ,.m_axi_awlen   (m_axi_sram_awlen)
   ,.m_axi_wvalid  (m_axi_sram_wvalid)
   ,.m_axi_wready  (m_axi_sram_wready)
   ,.m_axi_wdata   (m_axi_sram_wdata)
   ,.m_axi_wstrb   (m_axi_sram_wstrb)
   ,.m_axi_wlast   (m_axi_sram_wlast)
   ,.m_axi_bvalid  (m_axi_sram_bvalid)
   ,.m_axi_bready  (m_axi_sram_bready)
   ,.m_axi_bresp   (m_axi_sram_bresp)
   ,.m_axi_arvalid (m_axi_sram_arvalid)
   ,.m_axi_arready (m_axi_sram_arready)
   ,.m_axi_araddr  (m_axi_sram_araddr)
   ,.m_axi_arlen   (m_axi_sram_arlen)
   ,.m_axi_rvalid  (m_axi_sram_rvalid)
   ,.m_axi_rready  (m_axi_sram_rready)
   ,.m_axi_rdata   (m_axi_sram_rdata)
   ,.m_axi_rresp   (m_axi_sram_rresp)
   ,.m_axi_rlast   (m_axi_sram_rlast)
  );

  axi2apb u_axi2apb (
    .clk           (clk)
   ,.rst_n         (rst_n)
   ,.s_axi_awvalid (br_awvalid)
   ,.s_axi_awready (br_awready)
   ,.s_axi_awaddr  (br_awaddr)
   ,.s_axi_awlen   (br_awlen)
   ,.s_axi_wvalid  (br_wvalid)
   ,.s_axi_wready  (br_wready)
   ,.s_axi_wdata   (br_wdata)
   ,.s_axi_wstrb   (br_wstrb)
   ,.s_axi_wlast   (br_wlast)
   ,.s_axi_bvalid  (br_bvalid)
   ,.s_axi_bready  (br_bready)
   ,.s_axi_bresp   (br_bresp)
   ,.s_axi_arvalid (br_arvalid)
   ,.s_axi_arready (br_arready)
   ,.s_axi_araddr  (br_araddr)
   ,.s_axi_arlen   (br_arlen)
   ,.s_axi_rvalid  (br_rvalid)
   ,.s_axi_rready  (br_rready)
   ,.s_axi_rdata   (br_rdata)
   ,.s_axi_rresp   (br_rresp)
   ,.s_axi_rlast   (br_rlast)
   ,.m0_apb_psel   (m_apb_img_psel)
   ,.m0_apb_penable(m_apb_img_penable)
   ,.m0_apb_pwrite (m_apb_img_pwrite)
   ,.m0_apb_paddr  (m_apb_img_paddr)
   ,.m0_apb_pwdata (m_apb_img_pwdata)
   ,.m0_apb_prdata (m_apb_img_prdata)
   ,.m0_apb_pready (m_apb_img_pready)
   ,.m0_apb_pslverr(m_apb_img_pslverr)
   ,.m1_apb_psel   (m_apb_per_psel)
   ,.m1_apb_penable(m_apb_per_penable)
   ,.m1_apb_pwrite (m_apb_per_pwrite)
   ,.m1_apb_paddr  (m_apb_per_paddr)
   ,.m1_apb_pwdata (m_apb_per_pwdata)
   ,.m1_apb_prdata (m_apb_per_prdata)
   ,.m1_apb_pready (m_apb_per_pready)
   ,.m1_apb_pslverr(m_apb_per_pslverr)
  );

endmodule : noc_ss
