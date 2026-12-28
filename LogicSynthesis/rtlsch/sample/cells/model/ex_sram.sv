// ex_sram.sv : behaviour of the SRAM macro, for simulations only. A memory
// compiler writes such a file, too. The macro is invented for this sample.

// one port, 1024 words of 32 bits. CEN and WEN are active low. The output
// keeps the last word that was read.
module EX_SRAM_1RW_1024X32 (
  input  logic        CLK
 ,input  logic        CEN
 ,input  logic        WEN
 ,input  logic [9:0]  A
 ,input  logic [31:0] D
 ,output logic [31:0] Q
);

  logic [31:0] mem [0:1023];

  always_ff @( posedge CLK ) begin
    if( !CEN ) begin
      if( !WEN ) begin
        mem[A] <= D;
      end else begin
        Q <= mem[A];
      end
    end
  end

endmodule : EX_SRAM_1RW_1024X32
