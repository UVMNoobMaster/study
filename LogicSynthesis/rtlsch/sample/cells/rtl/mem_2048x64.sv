// mem_2048x64 : one memory of four macros: two banks, two halves of a word.
// The logic around the macros is synthesized.
module mem_2048x64 (
  input  logic        clk
 ,input  logic        rst_n
 ,input  logic        ce
 ,input  logic        we
 ,input  logic [10:0] addr
 ,input  logic [63:0] wdata
 ,output logic [63:0] rdata
);

  logic        bank_q;
  logic [1:0]  bank_ce;
  logic [63:0] bank_rdata [0:1];

  assign bank_ce = {ce&addr[10], ce&!addr[10]};
  assign rdata = bank_rdata[bank_q];

  for( genvar b=0; b<2; b++ ) begin : g_bank
    for( genvar h=0; h<2; h++ ) begin : g_half
      sram_1rw_1024x32 u_sram_1rw_1024x32 (
        .clk  (clk)
       ,.ce   (bank_ce[b])
       ,.we   (we)
       ,.addr (addr[9:0])
       ,.wdata(wdata[32*h+:32])
       ,.rdata(bank_rdata[b][32*h+:32])
      );
    end
  end

  // the bank of the last read is on the output
  always_ff @( posedge clk or negedge rst_n ) begin
    if( !rst_n ) begin
      bank_q <= 1'b0;
    end else if( ce&!we ) begin
      bank_q <= addr[10];
    end
  end

endmodule : mem_2048x64
