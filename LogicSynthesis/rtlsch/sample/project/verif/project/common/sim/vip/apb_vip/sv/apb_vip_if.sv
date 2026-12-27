// apb_vip_if : APB between the VIP and one completer
interface apb_vip_if # (
  parameter int unsigned ADDR_WIDTH = 32
 ,parameter int unsigned DATA_WIDTH = 32
) (
  input  logic clk
 ,input  logic rst_n
);

  logic                  psel;
  logic                  penable;
  logic                  pwrite;
  logic [ADDR_WIDTH-1:0] paddr;
  logic [DATA_WIDTH-1:0] pwdata;
  logic [DATA_WIDTH-1:0] prdata;
  logic                  pready;
  logic                  pslverr;

  modport requester ( input clk, input rst_n, output psel, output penable, output pwrite, output paddr, output pwdata, input prdata, input pready, input pslverr );
  modport monitor ( input clk, input rst_n, input psel, input penable, input pwrite, input paddr, input pwdata, input prdata, input pready, input pslverr );

endinterface : apb_vip_if
