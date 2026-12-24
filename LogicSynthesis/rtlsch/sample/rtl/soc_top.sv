// soc_top : sample SoC for rtlsch
module soc_top (
  input  logic             clk_ref
 ,input  logic             clk_aon
 ,input  logic             rst_ext_n
 ,input  logic             test_mode
 ,input  logic [1:0]       eth_rx_axis_tvalid
 ,output logic [1:0]       eth_rx_axis_tready
 ,input  logic [1:0][31:0] eth_rx_axis_tdata
 ,input  logic [1:0]       eth_rx_axis_tlast
 ,output logic [3:0]       pcie_txp
 ,output logic [3:0]       pcie_txn
 ,input  logic [3:0]       pcie_rxp
 ,input  logic [3:0]       pcie_rxn
 ,output logic             uart_txd
 ,input  logic             uart_rxd
 ,output logic [7:0]       gpio_o
 ,output logic [7:0]       gpio_oe
 ,input  logic [7:0]       gpio_i
);

  logic clk_sys;
  logic clk_per;
  logic rst_sys_n;
  logic rst_aon_n;
  logic rst_cpu_n;
  logic rst_img_n;
  logic rst_req_cpu_n;
  logic rst_req_img_n;
  logic irq_per;
  logic pcie_link_up;
  logic pcie_err;
  logic cpu_qreqn;
  logic cpu_qacceptn;
  logic cpu_qdeny;
  logic cpu_qactive;
  logic img_qreqn;
  logic img_qacceptn;
  logic img_qdeny;
  logic img_qactive;
  logic pwr_on_cpu;
  logic pwr_on_img;
  logic isolate_cpu_ss;
  logic isolate_img_ss;
  logic save_img_ss;
  logic restore_img_ss;
  logic        cpu_awvalid;
  logic        cpu_awready;
  logic [31:0] cpu_awaddr;
  logic [7:0]  cpu_awlen;
  logic        cpu_wvalid;
  logic        cpu_wready;
  logic [31:0] cpu_wdata;
  logic [3:0]  cpu_wstrb;
  logic        cpu_wlast;
  logic        cpu_bvalid;
  logic        cpu_bready;
  logic [1:0]  cpu_bresp;
  logic        cpu_arvalid;
  logic        cpu_arready;
  logic [31:0] cpu_araddr;
  logic [7:0]  cpu_arlen;
  logic        cpu_rvalid;
  logic        cpu_rready;
  logic [31:0] cpu_rdata;
  logic [1:0]  cpu_rresp;
  logic        cpu_rlast;
  logic        dma_wa_vld;
  logic        dma_wa_rdy;
  logic [31:0] dma_wa_adr;
  logic [7:0]  dma_wa_len;
  logic        dma_wd_vld;
  logic        dma_wd_rdy;
  logic [31:0] dma_wd_dat;
  logic [3:0]  dma_wd_stb;
  logic        dma_wd_lst;
  logic        dma_wr_vld;
  logic        dma_wr_rdy;
  logic [1:0]  dma_wr_rsp;
  logic        dma_ra_vld;
  logic        dma_ra_rdy;
  logic [31:0] dma_ra_adr;
  logic [7:0]  dma_ra_len;
  logic        dma_rd_vld;
  logic        dma_rd_rdy;
  logic [31:0] dma_rd_dat;
  logic [1:0]  dma_rd_rsp;
  logic        dma_rd_lst;
  logic        sram_awvalid;
  logic        sram_awready;
  logic [31:0] sram_awaddr;
  logic [7:0]  sram_awlen;
  logic        sram_wvalid;
  logic        sram_wready;
  logic [31:0] sram_wdata;
  logic [3:0]  sram_wstrb;
  logic        sram_wlast;
  logic        sram_bvalid;
  logic        sram_bready;
  logic [1:0]  sram_bresp;
  logic        sram_arvalid;
  logic        sram_arready;
  logic [31:0] sram_araddr;
  logic [7:0]  sram_arlen;
  logic        sram_rvalid;
  logic        sram_rready;
  logic [31:0] sram_rdata;
  logic [1:0]  sram_rresp;
  logic        sram_rlast;
  logic        img_psel;
  logic        img_penable;
  logic        img_pwrite;
  logic [11:0] img_paddr;
  logic [31:0] img_pwdata;
  logic [31:0] img_prdata;
  logic        img_pready;
  logic        img_pslverr;
  logic        per_psel;
  logic        per_penable;
  logic        per_pwrite;
  logic [11:0] per_paddr;
  logic [31:0] per_pwdata;
  logic [31:0] per_prdata;
  logic        per_pready;
  logic        per_pslverr;
  logic [1:0]       pci_tvalid;
  logic [1:0]       pci_tready;
  logic [1:0][31:0] pci_tdata;
  logic [1:0]       pci_tlast;

  clk_rst_gen u_clk_rst_gen (
    .clk_ref      (clk_ref)
   ,.clk_aon      (clk_aon)
   ,.rst_ext_n    (rst_ext_n)
   ,.test_mode    (test_mode)
   ,.rst_req_cpu_n(rst_req_cpu_n)
   ,.rst_req_img_n(rst_req_img_n)
   ,.clk_sys      (clk_sys)
   ,.clk_per      (clk_per)
   ,.rst_sys_n    (rst_sys_n)
   ,.rst_aon_n    (rst_aon_n)
   ,.rst_cpu_n    (rst_cpu_n)
   ,.rst_img_n    (rst_img_n)
  );

  // the outputs without a load are used by the UPF (sample/upf)
  pmu u_pmu (
    .clk           (clk_aon)
   ,.rst_n         (rst_aon_n)
   ,.wake_cpu      ({pcie_err, pcie_link_up, irq_per})
   ,.wake_img      (eth_rx_axis_tvalid)
   ,.cpu_qreqn     (cpu_qreqn)
   ,.cpu_qacceptn  (cpu_qacceptn)
   ,.cpu_qdeny     (cpu_qdeny)
   ,.cpu_qactive   (cpu_qactive)
   ,.img_qreqn     (img_qreqn)
   ,.img_qacceptn  (img_qacceptn)
   ,.img_qdeny     (img_qdeny)
   ,.img_qactive   (img_qactive)
   ,.pwr_on_cpu    (pwr_on_cpu)
   ,.pwr_on_img    (pwr_on_img)
   ,.isolate_cpu_ss(isolate_cpu_ss)
   ,.isolate_img_ss(isolate_img_ss)
   ,.save_img_ss   (save_img_ss)
   ,.restore_img_ss(restore_img_ss)
   ,.rst_req_cpu_n (rst_req_cpu_n)
   ,.rst_req_img_n (rst_req_img_n)
  );

  cpu_ss u_cpu_ss (
    .clk          (clk_sys)
   ,.rst_n        (rst_cpu_n)
   ,.irq          ({1'b0, pcie_err, pcie_link_up, irq_per})
   ,.qreqn        (cpu_qreqn)
   ,.qacceptn     (cpu_qacceptn)
   ,.qdeny        (cpu_qdeny)
   ,.qactive      (cpu_qactive)
   ,.m_axi_awvalid(cpu_awvalid)
   ,.m_axi_awready(cpu_awready)
   ,.m_axi_awaddr (cpu_awaddr)
   ,.m_axi_awlen  (cpu_awlen)
   ,.m_axi_wvalid (cpu_wvalid)
   ,.m_axi_wready (cpu_wready)
   ,.m_axi_wdata  (cpu_wdata)
   ,.m_axi_wstrb  (cpu_wstrb)
   ,.m_axi_wlast  (cpu_wlast)
   ,.m_axi_bvalid (cpu_bvalid)
   ,.m_axi_bready (cpu_bready)
   ,.m_axi_bresp  (cpu_bresp)
   ,.m_axi_arvalid(cpu_arvalid)
   ,.m_axi_arready(cpu_arready)
   ,.m_axi_araddr (cpu_araddr)
   ,.m_axi_arlen  (cpu_arlen)
   ,.m_axi_rvalid (cpu_rvalid)
   ,.m_axi_rready (cpu_rready)
   ,.m_axi_rdata  (cpu_rdata)
   ,.m_axi_rresp  (cpu_rresp)
   ,.m_axi_rlast  (cpu_rlast)
  );

  legacy_dma #(
    .INTERVAL(8'd15)
  ) u_legacy_dma (
    .clk   (clk_sys)
   ,.rst_n (rst_sys_n)
   ,.wa_vld(dma_wa_vld)
   ,.wa_rdy(dma_wa_rdy)
   ,.wa_adr(dma_wa_adr)
   ,.wa_len(dma_wa_len)
   ,.wd_vld(dma_wd_vld)
   ,.wd_rdy(dma_wd_rdy)
   ,.wd_dat(dma_wd_dat)
   ,.wd_stb(dma_wd_stb)
   ,.wd_lst(dma_wd_lst)
   ,.wr_vld(dma_wr_vld)
   ,.wr_rdy(dma_wr_rdy)
   ,.wr_rsp(dma_wr_rsp)
   ,.ra_vld(dma_ra_vld)
   ,.ra_rdy(dma_ra_rdy)
   ,.ra_adr(dma_ra_adr)
   ,.ra_len(dma_ra_len)
   ,.rd_vld(dma_rd_vld)
   ,.rd_rdy(dma_rd_rdy)
   ,.rd_dat(dma_rd_dat)
   ,.rd_rsp(dma_rd_rsp)
   ,.rd_lst(dma_rd_lst)
  );

  noc_ss u_noc_ss (
    .clk               (clk_sys)
   ,.rst_n             (rst_sys_n)
   ,.s_axi_cpu_awvalid (cpu_awvalid)
   ,.s_axi_cpu_awready (cpu_awready)
   ,.s_axi_cpu_awaddr  (cpu_awaddr)
   ,.s_axi_cpu_awlen   (cpu_awlen)
   ,.s_axi_cpu_wvalid  (cpu_wvalid)
   ,.s_axi_cpu_wready  (cpu_wready)
   ,.s_axi_cpu_wdata   (cpu_wdata)
   ,.s_axi_cpu_wstrb   (cpu_wstrb)
   ,.s_axi_cpu_wlast   (cpu_wlast)
   ,.s_axi_cpu_bvalid  (cpu_bvalid)
   ,.s_axi_cpu_bready  (cpu_bready)
   ,.s_axi_cpu_bresp   (cpu_bresp)
   ,.s_axi_cpu_arvalid (cpu_arvalid)
   ,.s_axi_cpu_arready (cpu_arready)
   ,.s_axi_cpu_araddr  (cpu_araddr)
   ,.s_axi_cpu_arlen   (cpu_arlen)
   ,.s_axi_cpu_rvalid  (cpu_rvalid)
   ,.s_axi_cpu_rready  (cpu_rready)
   ,.s_axi_cpu_rdata   (cpu_rdata)
   ,.s_axi_cpu_rresp   (cpu_rresp)
   ,.s_axi_cpu_rlast   (cpu_rlast)
   ,.dma_wa_vld        (dma_wa_vld)
   ,.dma_wa_rdy        (dma_wa_rdy)
   ,.dma_wa_adr        (dma_wa_adr)
   ,.dma_wa_len        (dma_wa_len)
   ,.dma_wd_vld        (dma_wd_vld)
   ,.dma_wd_rdy        (dma_wd_rdy)
   ,.dma_wd_dat        (dma_wd_dat)
   ,.dma_wd_stb        (dma_wd_stb)
   ,.dma_wd_lst        (dma_wd_lst)
   ,.dma_wr_vld        (dma_wr_vld)
   ,.dma_wr_rdy        (dma_wr_rdy)
   ,.dma_wr_rsp        (dma_wr_rsp)
   ,.dma_ra_vld        (dma_ra_vld)
   ,.dma_ra_rdy        (dma_ra_rdy)
   ,.dma_ra_adr        (dma_ra_adr)
   ,.dma_ra_len        (dma_ra_len)
   ,.dma_rd_vld        (dma_rd_vld)
   ,.dma_rd_rdy        (dma_rd_rdy)
   ,.dma_rd_dat        (dma_rd_dat)
   ,.dma_rd_rsp        (dma_rd_rsp)
   ,.dma_rd_lst        (dma_rd_lst)
   ,.m_axi_sram_awvalid(sram_awvalid)
   ,.m_axi_sram_awready(sram_awready)
   ,.m_axi_sram_awaddr (sram_awaddr)
   ,.m_axi_sram_awlen  (sram_awlen)
   ,.m_axi_sram_wvalid (sram_wvalid)
   ,.m_axi_sram_wready (sram_wready)
   ,.m_axi_sram_wdata  (sram_wdata)
   ,.m_axi_sram_wstrb  (sram_wstrb)
   ,.m_axi_sram_wlast  (sram_wlast)
   ,.m_axi_sram_bvalid (sram_bvalid)
   ,.m_axi_sram_bready (sram_bready)
   ,.m_axi_sram_bresp  (sram_bresp)
   ,.m_axi_sram_arvalid(sram_arvalid)
   ,.m_axi_sram_arready(sram_arready)
   ,.m_axi_sram_araddr (sram_araddr)
   ,.m_axi_sram_arlen  (sram_arlen)
   ,.m_axi_sram_rvalid (sram_rvalid)
   ,.m_axi_sram_rready (sram_rready)
   ,.m_axi_sram_rdata  (sram_rdata)
   ,.m_axi_sram_rresp  (sram_rresp)
   ,.m_axi_sram_rlast  (sram_rlast)
   ,.m_apb_img_psel    (img_psel)
   ,.m_apb_img_penable (img_penable)
   ,.m_apb_img_pwrite  (img_pwrite)
   ,.m_apb_img_paddr   (img_paddr)
   ,.m_apb_img_pwdata  (img_pwdata)
   ,.m_apb_img_prdata  (img_prdata)
   ,.m_apb_img_pready  (img_pready)
   ,.m_apb_img_pslverr (img_pslverr)
   ,.m_apb_per_psel    (per_psel)
   ,.m_apb_per_penable (per_penable)
   ,.m_apb_per_pwrite  (per_pwrite)
   ,.m_apb_per_paddr   (per_paddr)
   ,.m_apb_per_pwdata  (per_pwdata)
   ,.m_apb_per_prdata  (per_prdata)
   ,.m_apb_per_pready  (per_pready)
   ,.m_apb_per_pslverr (per_pslverr)
  );

  axi_sram u_axi_sram (
    .clk          (clk_sys)
   ,.rst_n        (rst_sys_n)
   ,.s_axi_awvalid(sram_awvalid)
   ,.s_axi_awready(sram_awready)
   ,.s_axi_awaddr (sram_awaddr)
   ,.s_axi_awlen  (sram_awlen)
   ,.s_axi_wvalid (sram_wvalid)
   ,.s_axi_wready (sram_wready)
   ,.s_axi_wdata  (sram_wdata)
   ,.s_axi_wstrb  (sram_wstrb)
   ,.s_axi_wlast  (sram_wlast)
   ,.s_axi_bvalid (sram_bvalid)
   ,.s_axi_bready (sram_bready)
   ,.s_axi_bresp  (sram_bresp)
   ,.s_axi_arvalid(sram_arvalid)
   ,.s_axi_arready(sram_arready)
   ,.s_axi_araddr (sram_araddr)
   ,.s_axi_arlen  (sram_arlen)
   ,.s_axi_rvalid (sram_rvalid)
   ,.s_axi_rready (sram_rready)
   ,.s_axi_rdata  (sram_rdata)
   ,.s_axi_rresp  (sram_rresp)
   ,.s_axi_rlast  (sram_rlast)
  );

  img_ss #(
    .DW      (32)
   ,.NUM_LANE(2)
  ) u_img_ss (
    .clk           (clk_sys)
   ,.rst_n         (rst_img_n)
   ,.qreqn         (img_qreqn)
   ,.qacceptn      (img_qacceptn)
   ,.qdeny         (img_qdeny)
   ,.qactive       (img_qactive)
   ,.s_apb_psel    (img_psel)
   ,.s_apb_penable (img_penable)
   ,.s_apb_pwrite  (img_pwrite)
   ,.s_apb_paddr   (img_paddr)
   ,.s_apb_pwdata  (img_pwdata)
   ,.s_apb_prdata  (img_prdata)
   ,.s_apb_pready  (img_pready)
   ,.s_apb_pslverr (img_pslverr)
   ,.rx_axis_tvalid(eth_rx_axis_tvalid)
   ,.rx_axis_tready(eth_rx_axis_tready)
   ,.rx_axis_tdata (eth_rx_axis_tdata)
   ,.rx_axis_tlast (eth_rx_axis_tlast)
   ,.tx_axis_tvalid(pci_tvalid)
   ,.tx_axis_tready(pci_tready)
   ,.tx_axis_tdata (pci_tdata)
   ,.tx_axis_tlast (pci_tlast)
  );

  periph_ss u_periph_ss (
    .clk          (clk_per)
   ,.rst_n        (rst_sys_n)
   ,.s_apb_psel   (per_psel)
   ,.s_apb_penable(per_penable)
   ,.s_apb_pwrite (per_pwrite)
   ,.s_apb_paddr  (per_paddr)
   ,.s_apb_pwdata (per_pwdata)
   ,.s_apb_prdata (per_prdata)
   ,.s_apb_pready (per_pready)
   ,.s_apb_pslverr(per_pslverr)
   ,.uart_txd     (uart_txd)
   ,.uart_rxd     (uart_rxd)
   ,.gpio_o       (gpio_o)
   ,.gpio_oe      (gpio_oe)
   ,.gpio_i       (gpio_i)
   ,.irq          (irq_per)
  );

  // vendor IP: no source is supplied, so the viewer shows it as a blackbox
  pcie_phy_ip u_pcie_phy_ip (
    .clk          (clk_sys)
   ,.rst_n        (rst_sys_n)
   ,.s_axis_tvalid(pci_tvalid)
   ,.s_axis_tready(pci_tready)
   ,.s_axis_tdata (pci_tdata)
   ,.s_axis_tlast (pci_tlast)
   ,.link_up      (pcie_link_up)
   ,.err          (pcie_err)
   ,.pcie_txp     (pcie_txp)
   ,.pcie_txn     (pcie_txn)
   ,.pcie_rxp     (pcie_rxp)
   ,.pcie_rxn     (pcie_rxn)
  );

endmodule : soc_top
