// scan_compactor : the sum of all scan chains on one pin of the tester. A chain
// with unknown values can be masked.
module scan_compactor (
  input  logic [1:0] chain_out
 ,input  logic [1:0] chain_mask
 ,output logic       channel_out
);

  assign channel_out = ^(chain_out&~chain_mask);

endmodule : scan_compactor
