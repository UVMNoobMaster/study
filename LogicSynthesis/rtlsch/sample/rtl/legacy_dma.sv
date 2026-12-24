// legacy_dma : copies the lower half of the SRAM to the upper half
// The AXI manager port has in-house signal names, so it cannot be recognized
// as AXI by name. Use it to try the manual bundling of the viewer.
module legacy_dma #(
  parameter logic [7:0] INTERVAL = 8'd255
) (
  input  logic        clk
 ,input  logic        rst_n
 ,output logic        wa_vld
 ,input  logic        wa_rdy
 ,output logic [31:0] wa_adr
 ,output logic [7:0]  wa_len
 ,output logic        wd_vld
 ,input  logic        wd_rdy
 ,output logic [31:0] wd_dat
 ,output logic [3:0]  wd_stb
 ,output logic        wd_lst
 ,input  logic        wr_vld
 ,output logic        wr_rdy
 ,input  logic [1:0]  wr_rsp
 ,output logic        ra_vld
 ,input  logic        ra_rdy
 ,output logic [31:0] ra_adr
 ,output logic [7:0]  ra_len
 ,input  logic        rd_vld
 ,output logic        rd_rdy
 ,input  logic [31:0] rd_dat
 ,input  logic [1:0]  rd_rsp
 ,input  logic        rd_lst
);

  typedef enum logic [2:0] {
    ST_WAIT
   ,ST_RA
   ,ST_RD
   ,ST_WA
   ,ST_WD
   ,ST_WR
  } state_t;

  state_t      state_q;
  state_t      state_d;
  logic [7:0]  timer_q;
  logic [6:0]  index_q;
  logic [31:0] data_q;
  logic        error_q;

  always_comb begin
    state_d = state_q;
    case( state_q )
      ST_WAIT: begin
        if( timer_q==INTERVAL ) begin
          state_d = ST_RA;
        end
      end
      ST_RA: begin
        if( ra_rdy ) begin
          state_d = ST_RD;
        end
      end
      ST_RD: begin
        if( rd_vld&rd_lst ) begin
          state_d = ST_WA;
        end
      end
      ST_WA: begin
        if( wa_rdy ) begin
          state_d = ST_WD;
        end
      end
      ST_WD: begin
        if( wd_rdy ) begin
          state_d = ST_WR;
        end
      end
      default: begin
        if( wr_vld ) begin
          state_d = ST_WAIT;
        end
      end
    endcase
  end

  always_ff @( posedge clk or negedge rst_n ) begin
    if( !rst_n ) begin
      state_q <= ST_WAIT;
      timer_q <= 8'd0;
      index_q <= 7'd0;
      data_q <= 32'd0;
      error_q <= 1'b0;
    end else begin
      state_q <= state_d;
      timer_q <= (state_q==ST_WAIT) ? timer_q+8'd1 : 8'd0;
      if( rd_vld&rd_rdy ) begin
        data_q <= rd_dat;
        error_q <= error_q|rd_rsp[1];
      end
      if( wr_vld&wr_rdy ) begin
        index_q <= index_q+7'd1;
        error_q <= error_q|wr_rsp[1];
      end
    end
  end

  assign ra_vld = state_q==ST_RA;
  assign ra_adr = {22'd0, 1'b0, index_q, 2'b00};
  assign ra_len = 8'd0;
  assign rd_rdy = state_q==ST_RD;
  assign wa_vld = state_q==ST_WA;
  assign wa_adr = {22'd0, 1'b1, index_q, 2'b00};
  assign wa_len = 8'd0;
  assign wd_vld = state_q==ST_WD;
  assign wd_dat = data_q;
  assign wd_stb = {4{!error_q}};
  assign wd_lst = 1'b1;
  assign wr_rdy = state_q==ST_WR;

endmodule : legacy_dma
