// sram_1rw_1024x32 : single port SRAM, 1024 words of 32 bits. The synthesis
// takes the macro of the memory compiler, a simulation of the RTL the array.
module sram_1rw_1024x32 (
  input  logic        clk
 ,input  logic        ce
 ,input  logic        we
 ,input  logic [9:0]  addr
 ,input  logic [31:0] wdata
 ,output logic [31:0] rdata
);

`ifdef SYNTHESIS
  EX_SRAM_1RW_1024X32 u_ex_sram_1rw_1024x32 (
    .CLK(clk)
   ,.CEN(!ce)
   ,.WEN(!we)
   ,.A  (addr)
   ,.D  (wdata)
   ,.Q  (rdata)
  );
`else
  logic [31:0] mem [0:1023];

  always_ff @( posedge clk ) begin
    if( ce ) begin
      if( we ) begin
        mem[addr] <= wdata;
      end else begin
        rdata <= mem[addr];
      end
    end
  end
`endif

endmodule : sram_1rw_1024x32
