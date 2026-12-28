// sram_1rw_1024x24 : single port SRAM. A hard macro in the synthesis.
module sram_1rw_1024x24 (
  input  logic        clk
 ,input  logic        ce
 ,input  logic        we
 ,input  logic [9:0]  addr
 ,input  logic [23:0] wdata
 ,output logic [23:0] rdata
);

`ifdef SYNTHESIS
  EX_SRAM_1RW_1024X24 u_ex_sram_1rw_1024x24 (
    .CLK(clk)
   ,.CEN(!ce)
   ,.WEN(!we)
   ,.A  (addr)
   ,.D  (wdata)
   ,.Q  (rdata)
  );
`else
  logic [23:0] mem [0:1023];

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

endmodule : sram_1rw_1024x24
