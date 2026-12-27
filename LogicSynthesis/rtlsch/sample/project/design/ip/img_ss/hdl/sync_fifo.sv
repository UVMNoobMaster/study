// sync_fifo : single clock FIFO
module sync_fifo #(
  parameter int unsigned DW = 32
 ,parameter int unsigned AW = 3
) (
  input  logic          clk
 ,input  logic          rst_n
 ,input  logic          wr_valid
 ,output logic          wr_ready
 ,input  logic [DW-1:0] wr_data
 ,output logic          rd_valid
 ,input  logic          rd_ready
 ,output logic [DW-1:0] rd_data
);

  logic [DW-1:0] mem [2**AW];
  logic [AW:0]   wptr_q;
  logic [AW:0]   rptr_q;
  logic          full;
  logic          push;
  logic          pop;

  assign full = (wptr_q[AW]!=rptr_q[AW])&&(wptr_q[AW-1:0]==rptr_q[AW-1:0]);
  assign wr_ready = !full;
  assign rd_valid = wptr_q!=rptr_q;
  assign push = wr_valid&wr_ready;
  assign pop = rd_valid&rd_ready;
  assign rd_data = mem[rptr_q[AW-1:0]];

  always_ff @( posedge clk or negedge rst_n ) begin
    if( !rst_n ) begin
      wptr_q <= '0;
      rptr_q <= '0;
    end else begin
      if( push ) begin
        wptr_q <= wptr_q+1'b1;
      end
      if( pop ) begin
        rptr_q <= rptr_q+1'b1;
      end
    end
  end

  always_ff @( posedge clk ) begin
    if( push ) begin
      mem[wptr_q[AW-1:0]] <= wr_data;
    end
  end

endmodule : sync_fifo
