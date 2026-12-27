// lpi_if : Q-Channel between the testbench and the DUT
interface lpi_if (
  input  logic clk
 ,input  logic rst_n
);

  logic qreqn;
  logic qacceptn;
  logic qdeny;
  logic qactive;

  modport controller ( input clk, input rst_n, output qreqn, input qacceptn, input qdeny, input qactive );
  modport device ( input clk, input rst_n, input qreqn, output qacceptn, output qdeny, output qactive );

endinterface : lpi_if
