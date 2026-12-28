// reg_file_16x32 : small memory that stays flip-flops (512 bits)
module reg_file_16x32 (
  input  logic        clk
 ,input  logic        we
 ,input  logic [3:0]  waddr
 ,input  logic [31:0] wdata
 ,input  logic [3:0]  raddr
 ,output logic [31:0] rdata
);

  logic [31:0] mem_q [0:15];

  assign rdata = mem_q[raddr];

  always_ff @( posedge clk ) begin
    if( we ) begin
      mem_q[waddr] <= wdata;
    end
  end

endmodule : reg_file_16x32
