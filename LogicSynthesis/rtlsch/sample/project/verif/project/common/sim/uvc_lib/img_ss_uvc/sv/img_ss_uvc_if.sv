// img_ss_uvc_if : output stream of one lane, seen from the target
interface img_ss_uvc_if # (
  parameter int unsigned DW = 32
) (
  input  logic clk
 ,input  logic rst_n
);

  logic          tvalid;
  logic          tready;
  logic [DW-1:0] tdata;
  logic          tlast;

  modport target ( input clk, input rst_n, input tvalid, input tdata, input tlast, output tready );
  modport monitor ( input clk, input rst_n, input tvalid, input tdata, input tlast, input tready );

endinterface : img_ss_uvc_if
