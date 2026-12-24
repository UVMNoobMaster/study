// axi_arb2 : two AXI managers to one subordinate, one write and one read at a time
// s1 has the in-house signal names of legacy_dma.
module axi_arb2 (
  input  logic        clk
 ,input  logic        rst_n
 ,input  logic        s0_axi_awvalid
 ,output logic        s0_axi_awready
 ,input  logic [31:0] s0_axi_awaddr
 ,input  logic [7:0]  s0_axi_awlen
 ,input  logic        s0_axi_wvalid
 ,output logic        s0_axi_wready
 ,input  logic [31:0] s0_axi_wdata
 ,input  logic [3:0]  s0_axi_wstrb
 ,input  logic        s0_axi_wlast
 ,output logic        s0_axi_bvalid
 ,input  logic        s0_axi_bready
 ,output logic [1:0]  s0_axi_bresp
 ,input  logic        s0_axi_arvalid
 ,output logic        s0_axi_arready
 ,input  logic [31:0] s0_axi_araddr
 ,input  logic [7:0]  s0_axi_arlen
 ,output logic        s0_axi_rvalid
 ,input  logic        s0_axi_rready
 ,output logic [31:0] s0_axi_rdata
 ,output logic [1:0]  s0_axi_rresp
 ,output logic        s0_axi_rlast
 ,input  logic        s1_wa_vld
 ,output logic        s1_wa_rdy
 ,input  logic [31:0] s1_wa_adr
 ,input  logic [7:0]  s1_wa_len
 ,input  logic        s1_wd_vld
 ,output logic        s1_wd_rdy
 ,input  logic [31:0] s1_wd_dat
 ,input  logic [3:0]  s1_wd_stb
 ,input  logic        s1_wd_lst
 ,output logic        s1_wr_vld
 ,input  logic        s1_wr_rdy
 ,output logic [1:0]  s1_wr_rsp
 ,input  logic        s1_ra_vld
 ,output logic        s1_ra_rdy
 ,input  logic [31:0] s1_ra_adr
 ,input  logic [7:0]  s1_ra_len
 ,output logic        s1_rd_vld
 ,input  logic        s1_rd_rdy
 ,output logic [31:0] s1_rd_dat
 ,output logic [1:0]  s1_rd_rsp
 ,output logic        s1_rd_lst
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

  logic wr_busy_q;
  logic wr_own_q;
  logic wr_own;
  logic rd_busy_q;
  logic rd_own_q;
  logic rd_own;

  // s0 has priority, the owner stays until the response has been taken
  assign wr_own = wr_busy_q ? wr_own_q : !s0_axi_awvalid;
  assign rd_own = rd_busy_q ? rd_own_q : !s0_axi_arvalid;

  assign m_axi_awvalid = !wr_busy_q&(wr_own ? s1_wa_vld : s0_axi_awvalid);
  assign m_axi_awaddr = wr_own ? s1_wa_adr : s0_axi_awaddr;
  assign m_axi_awlen = wr_own ? s1_wa_len : s0_axi_awlen;
  assign s0_axi_awready = !wr_busy_q&!wr_own&m_axi_awready;
  assign s1_wa_rdy = !wr_busy_q&wr_own&m_axi_awready;

  assign m_axi_wvalid = wr_busy_q&(wr_own ? s1_wd_vld : s0_axi_wvalid);
  assign m_axi_wdata = wr_own ? s1_wd_dat : s0_axi_wdata;
  assign m_axi_wstrb = wr_own ? s1_wd_stb : s0_axi_wstrb;
  assign m_axi_wlast = wr_own ? s1_wd_lst : s0_axi_wlast;
  assign s0_axi_wready = wr_busy_q&!wr_own&m_axi_wready;
  assign s1_wd_rdy = wr_busy_q&wr_own&m_axi_wready;

  assign m_axi_bready = wr_busy_q&(wr_own ? s1_wr_rdy : s0_axi_bready);
  assign s0_axi_bvalid = wr_busy_q&!wr_own&m_axi_bvalid;
  assign s0_axi_bresp = m_axi_bresp;
  assign s1_wr_vld = wr_busy_q&wr_own&m_axi_bvalid;
  assign s1_wr_rsp = m_axi_bresp;

  assign m_axi_arvalid = !rd_busy_q&(rd_own ? s1_ra_vld : s0_axi_arvalid);
  assign m_axi_araddr = rd_own ? s1_ra_adr : s0_axi_araddr;
  assign m_axi_arlen = rd_own ? s1_ra_len : s0_axi_arlen;
  assign s0_axi_arready = !rd_busy_q&!rd_own&m_axi_arready;
  assign s1_ra_rdy = !rd_busy_q&rd_own&m_axi_arready;

  assign m_axi_rready = rd_busy_q&(rd_own ? s1_rd_rdy : s0_axi_rready);
  assign s0_axi_rvalid = rd_busy_q&!rd_own&m_axi_rvalid;
  assign s0_axi_rdata = m_axi_rdata;
  assign s0_axi_rresp = m_axi_rresp;
  assign s0_axi_rlast = m_axi_rlast;
  assign s1_rd_vld = rd_busy_q&rd_own&m_axi_rvalid;
  assign s1_rd_dat = m_axi_rdata;
  assign s1_rd_rsp = m_axi_rresp;
  assign s1_rd_lst = m_axi_rlast;

  always_ff @( posedge clk or negedge rst_n ) begin
    if( !rst_n ) begin
      wr_busy_q <= 1'b0;
      wr_own_q <= 1'b0;
    end else if( m_axi_awvalid&m_axi_awready ) begin
      wr_busy_q <= 1'b1;
      wr_own_q <= wr_own;
    end else if( m_axi_bvalid&m_axi_bready ) begin
      wr_busy_q <= 1'b0;
    end
  end

  always_ff @( posedge clk or negedge rst_n ) begin
    if( !rst_n ) begin
      rd_busy_q <= 1'b0;
      rd_own_q <= 1'b0;
    end else if( m_axi_arvalid&m_axi_arready ) begin
      rd_busy_q <= 1'b1;
      rd_own_q <= rd_own;
    end else if( m_axi_rvalid&m_axi_rready&m_axi_rlast ) begin
      rd_busy_q <= 1'b0;
    end
  end

endmodule : axi_arb2
