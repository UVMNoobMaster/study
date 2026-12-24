// cpu_ss : CPU subsystem
module cpu_ss (
  input  logic        clk
 ,input  logic        rst_n
 ,input  logic [3:0]  irq
 ,input  logic        qreqn
 ,output logic        qacceptn
 ,output logic        qdeny
 ,output logic        qactive
 ,output logic        m_axi_awvalid
 ,input  logic        m_axi_awready
 ,output logic [31:0] m_axi_awaddr
 ,output logic [7:0]  m_axi_awlen
 ,output logic        m_axi_wvalid
 ,input  logic        m_axi_wready
 ,output logic [31:0] m_axi_wdata
 ,output logic [3:0]  m_axi_wstrb
 ,output logic        m_axi_wlast
 ,input  logic        m_axi_bvalid
 ,output logic        m_axi_bready
 ,input  logic [1:0]  m_axi_bresp
 ,output logic        m_axi_arvalid
 ,input  logic        m_axi_arready
 ,output logic [31:0] m_axi_araddr
 ,output logic [7:0]  m_axi_arlen
 ,input  logic        m_axi_rvalid
 ,output logic        m_axi_rready
 ,input  logic [31:0] m_axi_rdata
 ,input  logic [1:0]  m_axi_rresp
 ,input  logic        m_axi_rlast
);

  logic [3:0] irq_sync_q;
  logic       core_busy;
  logic       core_stop;

  always_ff @( posedge clk or negedge rst_n ) begin
    if( !rst_n ) begin
      irq_sync_q <= 4'd0;
    end else begin
      irq_sync_q <= irq;
    end
  end

  lpi_dev u_lpi_dev (
    .clk     (clk)
   ,.rst_n   (rst_n)
   ,.busy    (core_busy)
   ,.work    (|irq_sync_q)
   ,.qreqn   (qreqn)
   ,.qacceptn(qacceptn)
   ,.qdeny   (qdeny)
   ,.qactive (qactive)
   ,.stop    (core_stop)
  );

  cpu_core u_cpu_core (
    .clk          (clk)
   ,.rst_n        (rst_n)
   ,.irq          (irq_sync_q)
   ,.stop         (core_stop)
   ,.busy         (core_busy)
   ,.m_axi_awvalid(m_axi_awvalid)
   ,.m_axi_awready(m_axi_awready)
   ,.m_axi_awaddr (m_axi_awaddr)
   ,.m_axi_awlen  (m_axi_awlen)
   ,.m_axi_wvalid (m_axi_wvalid)
   ,.m_axi_wready (m_axi_wready)
   ,.m_axi_wdata  (m_axi_wdata)
   ,.m_axi_wstrb  (m_axi_wstrb)
   ,.m_axi_wlast  (m_axi_wlast)
   ,.m_axi_bvalid (m_axi_bvalid)
   ,.m_axi_bready (m_axi_bready)
   ,.m_axi_bresp  (m_axi_bresp)
   ,.m_axi_arvalid(m_axi_arvalid)
   ,.m_axi_arready(m_axi_arready)
   ,.m_axi_araddr (m_axi_araddr)
   ,.m_axi_arlen  (m_axi_arlen)
   ,.m_axi_rvalid (m_axi_rvalid)
   ,.m_axi_rready (m_axi_rready)
   ,.m_axi_rdata  (m_axi_rdata)
   ,.m_axi_rresp  (m_axi_rresp)
   ,.m_axi_rlast  (m_axi_rlast)
  );

endmodule : cpu_ss
