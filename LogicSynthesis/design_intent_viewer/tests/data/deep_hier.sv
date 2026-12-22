// Four-level test design for the block diagram depth (tests/test_hierarchy_depth.py).
//   deep_top -> u_subsys (subsys) -> u_cluster_0 / u_cluster_1 (cluster) -> u_axi_slave (axi_slave) -> u_leaf
// AXI port groups (drawn as one bundle pin), constants, a black box (ANALOG_MACRO), an inout port and a
// generate block are included on purpose.

module leaf (
  input  logic       clk
 ,input  logic       rst_n
 ,input  logic [7:0] d
 ,output logic [7:0] q
 ,output logic       vld
);
  always_ff @( posedge clk or negedge rst_n ) begin
    if( !rst_n ) begin
      q <= '0;
    end else begin
      q <= d;
    end
  end
  assign vld = |q;
endmodule

module axi_slave (
  input  logic        clk
 ,input  logic        rst_n
 ,input  logic [31:0] s_axi_awaddr
 ,input  logic        s_axi_awvalid
 ,output logic        s_axi_awready
 ,input  logic [31:0] s_axi_wdata
 ,input  logic        s_axi_wvalid
 ,output logic        s_axi_wready
 ,output logic [1:0]  s_axi_bresp
 ,output logic        s_axi_bvalid
 ,input  logic        s_axi_bready
 ,output logic [7:0]  status
);
  leaf u_leaf (
     .clk   ( clk )
    ,.rst_n ( rst_n )
    ,.d     ( s_axi_wdata[7:0] )
    ,.q     ( status )
    ,.vld   (  )
  );
  assign s_axi_awready = 1'b1;
  assign s_axi_wready  = 1'b1;
  assign s_axi_bresp   = 2'b00;
  assign s_axi_bvalid  = s_axi_wvalid;
endmodule

module cluster (
  input  logic        clk
 ,input  logic        rst_n
 ,input  logic [7:0]  din
 ,output logic [7:0]  dout
 ,input  logic [31:0] m_axi_awaddr
 ,input  logic        m_axi_awvalid
 ,output logic        m_axi_awready
 ,input  logic [31:0] m_axi_wdata
 ,input  logic        m_axi_wvalid
 ,output logic        m_axi_wready
 ,output logic [1:0]  m_axi_bresp
 ,output logic        m_axi_bvalid
 ,input  logic        m_axi_bready
 ,output logic [7:0]  status
);
  logic [7:0] mid;
  leaf u_leaf_0 (
     .clk   ( clk )
    ,.rst_n ( rst_n )
    ,.d     ( din )
    ,.q     ( mid )
    ,.vld   (  )
  );
  leaf u_leaf_1 (
     .clk   ( clk )
    ,.rst_n ( rst_n )
    ,.d     ( mid )
    ,.q     ( dout )
    ,.vld   (  )
  );
  axi_slave u_axi_slave (
     .clk           ( clk )
    ,.rst_n         ( rst_n )
    ,.s_axi_awaddr  ( m_axi_awaddr )
    ,.s_axi_awvalid ( m_axi_awvalid )
    ,.s_axi_awready ( m_axi_awready )
    ,.s_axi_wdata   ( m_axi_wdata )
    ,.s_axi_wvalid  ( m_axi_wvalid )
    ,.s_axi_wready  ( m_axi_wready )
    ,.s_axi_bresp   ( m_axi_bresp )
    ,.s_axi_bvalid  ( m_axi_bvalid )
    ,.s_axi_bready  ( m_axi_bready )
    ,.status        ( status )
  );
  genvar i;
  generate
    for( i = 0; i<2; i++ ) begin : g_lane
      leaf u_leaf (
         .clk   ( clk )
        ,.rst_n ( rst_n )
        ,.d     ( din )
        ,.q     (  )
        ,.vld   (  )
      );
    end
  endgenerate
endmodule

module subsys (
  input  logic        clk
 ,input  logic        rst_n
 ,input  logic [7:0]  din
 ,output logic [7:0]  dout
 ,output logic [7:0]  dbg
 ,inout  wire         pad
 ,input  logic [31:0] axi_awaddr
 ,input  logic        axi_awvalid
 ,output logic        axi_awready
 ,input  logic [31:0] axi_wdata
 ,input  logic        axi_wvalid
 ,output logic        axi_wready
 ,output logic [1:0]  axi_bresp
 ,output logic        axi_bvalid
 ,input  logic        axi_bready
);
  logic [7:0] c0_out;
  cluster u_cluster_0 (
     .clk           ( clk )
    ,.rst_n         ( rst_n )
    ,.din           ( din )
    ,.dout          ( c0_out )
    ,.m_axi_awaddr  ( axi_awaddr )
    ,.m_axi_awvalid ( axi_awvalid )
    ,.m_axi_awready ( axi_awready )
    ,.m_axi_wdata   ( axi_wdata )
    ,.m_axi_wvalid  ( axi_wvalid )
    ,.m_axi_wready  ( axi_wready )
    ,.m_axi_bresp   ( axi_bresp )
    ,.m_axi_bvalid  ( axi_bvalid )
    ,.m_axi_bready  ( axi_bready )
    ,.status        (  )
  );
  cluster u_cluster_1 (
     .clk           ( clk )
    ,.rst_n         ( rst_n )
    ,.din           ( c0_out )
    ,.dout          ( dout )
    ,.m_axi_awaddr  ( 32'h0 )
    ,.m_axi_awvalid ( 1'b0 )
    ,.m_axi_awready (  )
    ,.m_axi_wdata   ( 32'h0 )
    ,.m_axi_wvalid  ( 1'b0 )
    ,.m_axi_wready  (  )
    ,.m_axi_bresp   (  )
    ,.m_axi_bvalid  (  )
    ,.m_axi_bready  ( 1'b1 )
    ,.status        ( dbg )
  );
  ANALOG_MACRO u_analog_macro (
     .clk    ( clk )
    ,.pad    ( pad )
    ,.status (  )
  );
endmodule

module deep_top (
  input  logic        clk
 ,input  logic        rst_n
 ,input  logic [7:0]  din
 ,output logic [7:0]  dout
 ,output logic [7:0]  dbg
 ,inout  wire         pad
 ,input  logic [31:0] axi_awaddr
 ,input  logic        axi_awvalid
 ,output logic        axi_awready
 ,input  logic [31:0] axi_wdata
 ,input  logic        axi_wvalid
 ,output logic        axi_wready
 ,output logic [1:0]  axi_bresp
 ,output logic        axi_bvalid
 ,input  logic        axi_bready
);
  subsys u_subsys (
     .clk         ( clk )
    ,.rst_n       ( rst_n )
    ,.din         ( din )
    ,.dout        ( dout )
    ,.dbg         ( dbg )
    ,.pad         ( pad )
    ,.axi_awaddr  ( axi_awaddr )
    ,.axi_awvalid ( axi_awvalid )
    ,.axi_awready ( axi_awready )
    ,.axi_wdata   ( axi_wdata )
    ,.axi_wvalid  ( axi_wvalid )
    ,.axi_wready  ( axi_wready )
    ,.axi_bresp   ( axi_bresp )
    ,.axi_bvalid  ( axi_bvalid )
    ,.axi_bready  ( axi_bready )
  );
  leaf u_leaf (
     .clk   ( clk )
    ,.rst_n ( rst_n )
    ,.d     ( din )
    ,.q     (  )
    ,.vld   (  )
  );
endmodule
