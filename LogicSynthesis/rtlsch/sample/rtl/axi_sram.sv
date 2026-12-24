// axi_sram : AXI SRAM (behavioral)
module axi_sram (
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
);

  logic [31:0] mem [256];
  logic [7:0]  waddr_q;
  logic        bvalid_q;
  logic        rvalid_q;
  logic [31:0] rdata_q;

  assign s_axi_awready = 1'b1;
  assign s_axi_wready = 1'b1;
  assign s_axi_bvalid = bvalid_q;
  assign s_axi_bresp = 2'b00;
  assign s_axi_arready = !rvalid_q;
  assign s_axi_rvalid = rvalid_q;
  assign s_axi_rdata = rdata_q;
  assign s_axi_rresp = 2'b00;
  assign s_axi_rlast = 1'b1;

  always_ff @( posedge clk or negedge rst_n ) begin
    if( !rst_n ) begin
      waddr_q <= 8'd0;
      bvalid_q <= 1'b0;
      rvalid_q <= 1'b0;
    end else begin
      if( s_axi_awvalid ) begin
        waddr_q <= s_axi_awaddr[9:2];
      end
      bvalid_q <= (s_axi_wvalid&s_axi_wlast)|(bvalid_q&!s_axi_bready);
      rvalid_q <= (s_axi_arvalid&!rvalid_q)|(rvalid_q&!s_axi_rready);
    end
  end

  always_ff @( posedge clk ) begin
    if( s_axi_wvalid&s_axi_wstrb[0] ) begin
      mem[waddr_q] <= s_axi_wdata;
    end
    rdata_q <= mem[s_axi_araddr[9:2]];
  end

endmodule : axi_sram
