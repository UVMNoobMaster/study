// axis_if : AXI-Stream bundle as a SystemVerilog interface
interface axis_if #(
  parameter int unsigned DW = 32
) (
  input  logic clk
 ,input  logic rst_n
);

  logic          tvalid;
  logic          tready;
  logic [DW-1:0] tdata;
  logic          tlast;

  modport mst ( output tvalid, output tdata, output tlast, input tready );
  modport slv ( input tvalid, input tdata, input tlast, output tready );

endinterface : axis_if
