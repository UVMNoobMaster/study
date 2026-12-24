// axi2apb : AXI write to APB bridge, two APB targets
module axi2apb (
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
 ,output logic        m0_apb_psel
 ,output logic        m0_apb_penable
 ,output logic        m0_apb_pwrite
 ,output logic [11:0] m0_apb_paddr
 ,output logic [31:0] m0_apb_pwdata
 ,input  logic [31:0] m0_apb_prdata
 ,input  logic        m0_apb_pready
 ,input  logic        m0_apb_pslverr
 ,output logic        m1_apb_psel
 ,output logic        m1_apb_penable
 ,output logic        m1_apb_pwrite
 ,output logic [11:0] m1_apb_paddr
 ,output logic [31:0] m1_apb_pwdata
 ,input  logic [31:0] m1_apb_prdata
 ,input  logic        m1_apb_pready
 ,input  logic        m1_apb_pslverr
);

  logic [31:0] addr_q;
  logic [31:0] data_q;
  logic        busy_q;
  logic        enable_q;
  logic        ready;

  assign ready = addr_q[12] ? m1_apb_pready : m0_apb_pready;
  assign s_axi_awready = !busy_q;
  assign s_axi_wready = !busy_q;
  assign s_axi_bvalid = busy_q&enable_q&ready;
  assign s_axi_bresp = {m0_apb_pslverr|m1_apb_pslverr, 1'b0};
  assign s_axi_arready = 1'b0;
  assign s_axi_rvalid = 1'b0;
  assign s_axi_rdata = addr_q[12] ? m1_apb_prdata : m0_apb_prdata;
  assign s_axi_rresp = 2'b00;
  assign s_axi_rlast = 1'b0;
  assign m0_apb_psel = busy_q&!addr_q[12];
  assign m1_apb_psel = busy_q&addr_q[12];
  assign m0_apb_penable = enable_q;
  assign m1_apb_penable = enable_q;
  assign m0_apb_pwrite = 1'b1;
  assign m1_apb_pwrite = 1'b1;
  assign m0_apb_paddr = addr_q[11:0];
  assign m1_apb_paddr = addr_q[11:0];
  assign m0_apb_pwdata = data_q;
  assign m1_apb_pwdata = data_q;

  always_ff @( posedge clk or negedge rst_n ) begin
    if( !rst_n ) begin
      busy_q <= 1'b0;
      enable_q <= 1'b0;
      addr_q <= 32'd0;
      data_q <= 32'd0;
    end else begin
      enable_q <= busy_q&!(enable_q&ready);
      if( s_axi_awvalid&s_axi_awready ) begin
        addr_q <= s_axi_awaddr;
      end
      if( s_axi_wvalid&s_axi_wready ) begin
        busy_q <= 1'b1;
        data_q <= s_axi_wdata;
      end else if( enable_q&ready ) begin
        busy_q <= 1'b0;
      end
    end
  end

endmodule : axi2apb
