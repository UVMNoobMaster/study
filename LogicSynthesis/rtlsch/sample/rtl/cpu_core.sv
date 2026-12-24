// cpu_core : AXI manager stub issuing one write per irq
module cpu_core (
  input  logic        clk
 ,input  logic        rst_n
 ,input  logic [3:0]  irq
 ,input  logic        stop
 ,output logic        busy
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

  typedef enum logic [1:0] {
    ST_IDLE
   ,ST_ADDR
   ,ST_DATA
   ,ST_RESP
  } state_t;

  state_t      state_q;
  state_t      state_d;
  logic [31:0] addr_q;
  logic [31:0] rdata_q;
  logic        read_q;

  always_comb begin
    state_d = state_q;
    case( state_q )
      ST_IDLE: begin
        if( (|irq)&!stop ) begin
          state_d = ST_ADDR;
        end
      end
      ST_ADDR: begin
        if( m_axi_awready ) begin
          state_d = ST_DATA;
        end
      end
      ST_DATA: begin
        if( m_axi_wready ) begin
          state_d = ST_RESP;
        end
      end
      default: begin
        if( m_axi_bvalid ) begin
          state_d = ST_IDLE;
        end
      end
    endcase
  end

  always_ff @( posedge clk or negedge rst_n ) begin
    if( !rst_n ) begin
      state_q <= ST_IDLE;
      addr_q <= 32'd0;
      rdata_q <= 32'd0;
      read_q <= 1'b0;
    end else begin
      state_q <= state_d;
      if( m_axi_bvalid&m_axi_bready ) begin
        addr_q <= addr_q+32'd4+{30'd0, m_axi_bresp};
      end
      if( m_axi_rvalid&m_axi_rlast ) begin
        rdata_q <= m_axi_rdata^{30'd0, m_axi_rresp};
      end
      if( m_axi_arvalid&m_axi_arready ) begin
        read_q <= 1'b1;
      end else if( m_axi_rvalid&m_axi_rlast ) begin
        read_q <= 1'b0;
      end
    end
  end

  assign busy = (state_q!=ST_IDLE)|read_q;
  assign m_axi_awvalid = state_q==ST_ADDR;
  assign m_axi_awaddr = addr_q;
  assign m_axi_awlen = 8'd0;
  assign m_axi_wvalid = state_q==ST_DATA;
  assign m_axi_wdata = rdata_q;
  assign m_axi_wstrb = 4'hf;
  assign m_axi_wlast = 1'b1;
  assign m_axi_bready = state_q==ST_RESP;
  assign m_axi_arvalid = (state_q==ST_IDLE)&m_axi_arready&!stop;
  assign m_axi_araddr = addr_q;
  assign m_axi_arlen = 8'd0;
  assign m_axi_rready = 1'b1;

endmodule : cpu_core
