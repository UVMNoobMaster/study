// ex_scan.v : behaviour of the cells of lib/ex_scan.lib, for simulations only
module EX_INV_X1 (
  input  wire A
 ,output wire Y
);

  assign Y = !A;

endmodule

module EX_BUF_X1 (
  input  wire A
 ,output wire Y
);

  assign Y = A;

endmodule

module EX_NAND2_X1 (
  input  wire A
 ,input  wire B
 ,output wire Y
);

  assign Y = !(A&B);

endmodule

module EX_NOR2_X1 (
  input  wire A
 ,input  wire B
 ,output wire Y
);

  assign Y = !(A|B);

endmodule

module EX_AND2_X1 (
  input  wire A
 ,input  wire B
 ,output wire Y
);

  assign Y = A&B;

endmodule

module EX_MUX2_X1 (
  input  wire A
 ,input  wire B
 ,input  wire S
 ,output wire Y
);

  assign Y = S ? B : A;

endmodule

// scan flip-flop with a reset
module EX_SDFFRQ_X1 (
  input  wire CK
 ,input  wire RN
 ,input  wire SE
 ,input  wire SI
 ,input  wire D
 ,output reg  Q
);

  always @( posedge CK or negedge RN ) begin
    if( !RN ) begin
      Q <= 1'b0;
    end else begin
      Q <= SE ? SI : D;
    end
  end

endmodule

// scan flip-flop with a set
module EX_SDFFSQ_X1 (
  input  wire CK
 ,input  wire SN
 ,input  wire SE
 ,input  wire SI
 ,input  wire D
 ,output reg  Q
);

  always @( posedge CK or negedge SN ) begin
    if( !SN ) begin
      Q <= 1'b1;
    end else begin
      Q <= SE ? SI : D;
    end
  end

endmodule
