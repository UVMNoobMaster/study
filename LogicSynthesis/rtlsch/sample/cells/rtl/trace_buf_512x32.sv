// trace_buf_512x32 : 16,384 bits that nobody has made a macro of. It is here
// to show what rtlsch says to that.
module trace_buf_512x32 (
  input  logic        clk
 ,input  logic        we
 ,input  logic [8:0]  addr
 ,input  logic [31:0] wdata
 ,output logic [31:0] rdata
);

  logic [31:0] mem_q [0:511];

  always_ff @( posedge clk ) begin
    if( we ) begin
      mem_q[addr] <= wdata;
    end else begin
      rdata <= mem_q[addr];
    end
  end

endmodule : trace_buf_512x32
