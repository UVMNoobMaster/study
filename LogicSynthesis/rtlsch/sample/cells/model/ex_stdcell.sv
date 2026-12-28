// ex_stdcell.sv : behaviour of the standard cells, for simulations only. A
// library has such a file, too. The cells are invented for this sample.

// clock gate: the enable passes while the clock is low
module EX_ICG_X4 (
  input  logic CK
 ,input  logic E
 ,input  logic SE
 ,output logic GCK
);

  logic en_q;

  always_latch begin
    if( !CK ) begin
      en_q = E|SE;
    end
  end

  assign GCK = CK&en_q;

endmodule : EX_ICG_X4

// clock buffer
module EX_CKBUF_X8 (
  input  logic A
 ,output logic Y
);

  assign Y = A;

endmodule : EX_CKBUF_X8

// clock multiplexer
module EX_CKMUX2_X4 (
  input  logic I0
 ,input  logic I1
 ,input  logic S
 ,output logic Z
);

  assign Z = S ? I1 : I0;

endmodule : EX_CKMUX2_X4

// synchronizer of two flip-flops
module EX_SYNC2_X1 (
  input  logic CK
 ,input  logic RDN
 ,input  logic D
 ,output logic Q
);

  logic meta_q;

  always_ff @( posedge CK or negedge RDN ) begin
    if( !RDN ) begin
      meta_q <= 1'b0;
      Q <= 1'b0;
    end else begin
      meta_q <= D;
      Q <= meta_q;
    end
  end

endmodule : EX_SYNC2_X1

// NAND gate
module EX_NAND2_X1 (
  input  logic A
 ,input  logic B
 ,output logic Y
);

  assign Y = ~(A&B);

endmodule : EX_NAND2_X1
