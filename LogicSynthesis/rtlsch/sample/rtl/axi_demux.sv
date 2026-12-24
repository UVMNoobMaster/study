// axi_demux : one manager to two subordinates
module axi_demux (
  input  logic        clk
 ,input  logic        rst_n
 ,input  logic        s_axi_awvalid
 ,output logic        s_axi_awready
 ,input  logic [31:0] s_axi_awaddr
 ,input  logic [7:0]  s_axi_awlen
 ,input  logic        s_axi_wvalid
 ,output logic        s_axi_wready
 ,input  logic [31:0] s_axi_wdata
 ,input  logic [3:0]  s_axi_wstrb
 ,input  logic        s_axi_wlast
 ,output logic        s_axi_bvalid
 ,input  logic        s_axi_bready
 ,output logic [1:0]  s_axi_bresp
 ,input  logic        s_axi_arvalid
 ,output logic        s_axi_arready
 ,input  logic [31:0] s_axi_araddr
 ,input  logic [7:0]  s_axi_arlen
 ,output logic        s_axi_rvalid
 ,input  logic        s_axi_rready
 ,output logic [31:0] s_axi_rdata
 ,output logic [1:0]  s_axi_rresp
 ,output logic        s_axi_rlast
 ,output logic        m0_axi_awvalid
 ,input  logic        m0_axi_awready
 ,output logic [31:0] m0_axi_awaddr
 ,output logic [7:0]  m0_axi_awlen
 ,output logic        m0_axi_wvalid
 ,input  logic        m0_axi_wready
 ,output logic [31:0] m0_axi_wdata
 ,output logic [3:0]  m0_axi_wstrb
 ,output logic        m0_axi_wlast
 ,input  logic        m0_axi_bvalid
 ,output logic        m0_axi_bready
 ,input  logic [1:0]  m0_axi_bresp
 ,output logic        m0_axi_arvalid
 ,input  logic        m0_axi_arready
 ,output logic [31:0] m0_axi_araddr
 ,output logic [7:0]  m0_axi_arlen
 ,input  logic        m0_axi_rvalid
 ,output logic        m0_axi_rready
 ,input  logic [31:0] m0_axi_rdata
 ,input  logic [1:0]  m0_axi_rresp
 ,input  logic        m0_axi_rlast
 ,output logic        m1_axi_awvalid
 ,input  logic        m1_axi_awready
 ,output logic [31:0] m1_axi_awaddr
 ,output logic [7:0]  m1_axi_awlen
 ,output logic        m1_axi_wvalid
 ,input  logic        m1_axi_wready
 ,output logic [31:0] m1_axi_wdata
 ,output logic [3:0]  m1_axi_wstrb
 ,output logic        m1_axi_wlast
 ,input  logic        m1_axi_bvalid
 ,output logic        m1_axi_bready
 ,input  logic [1:0]  m1_axi_bresp
 ,output logic        m1_axi_arvalid
 ,input  logic        m1_axi_arready
 ,output logic [31:0] m1_axi_araddr
 ,output logic [7:0]  m1_axi_arlen
 ,input  logic        m1_axi_rvalid
 ,output logic        m1_axi_rready
 ,input  logic [31:0] m1_axi_rdata
 ,input  logic [1:0]  m1_axi_rresp
 ,input  logic        m1_axi_rlast
);

  logic sel_apb;
  logic sel_q;

  assign sel_apb = s_axi_awaddr[31];
  assign m0_axi_awvalid = s_axi_awvalid&!sel_apb;
  assign m1_axi_awvalid = s_axi_awvalid&sel_apb;
  assign s_axi_awready = sel_apb ? m1_axi_awready : m0_axi_awready;
  assign m0_axi_awaddr = s_axi_awaddr;
  assign m1_axi_awaddr = s_axi_awaddr;
  assign m0_axi_awlen = s_axi_awlen;
  assign m1_axi_awlen = s_axi_awlen;
  assign m0_axi_wvalid = s_axi_wvalid&!sel_q;
  assign m1_axi_wvalid = s_axi_wvalid&sel_q;
  assign s_axi_wready = sel_q ? m1_axi_wready : m0_axi_wready;
  assign m0_axi_wdata = s_axi_wdata;
  assign m1_axi_wdata = s_axi_wdata;
  assign m0_axi_wstrb = s_axi_wstrb;
  assign m1_axi_wstrb = s_axi_wstrb;
  assign m0_axi_wlast = s_axi_wlast;
  assign m1_axi_wlast = s_axi_wlast;
  assign s_axi_bvalid = sel_q ? m1_axi_bvalid : m0_axi_bvalid;
  assign m0_axi_bready = s_axi_bready;
  assign m1_axi_bready = s_axi_bready;
  assign s_axi_bresp = sel_q ? m1_axi_bresp : m0_axi_bresp;
  assign m0_axi_arvalid = s_axi_arvalid;
  assign m1_axi_arvalid = 1'b0;
  assign s_axi_arready = m0_axi_arready;
  assign m0_axi_araddr = s_axi_araddr;
  assign m1_axi_araddr = s_axi_araddr;
  assign m0_axi_arlen = s_axi_arlen;
  assign m1_axi_arlen = s_axi_arlen;
  assign s_axi_rvalid = m0_axi_rvalid;
  assign m0_axi_rready = s_axi_rready;
  assign m1_axi_rready = s_axi_rready;
  assign s_axi_rdata = m0_axi_rdata|m1_axi_rdata;
  assign s_axi_rresp = m0_axi_rresp;
  assign s_axi_rlast = m0_axi_rlast;

  always_ff @( posedge clk or negedge rst_n ) begin
    if( !rst_n ) begin
      sel_q <= 1'b0;
    end else if( s_axi_awvalid&s_axi_awready ) begin
      sel_q <= sel_apb;
    end
  end

endmodule : axi_demux
