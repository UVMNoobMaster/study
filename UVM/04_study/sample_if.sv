//----------------------------------------
// Interface
//----------------------------------------
interface sample_if();
  logic       clk;
  logic       rst_n;
  logic       ivld;
  logic [1:0] data_in;
  logic       ovld;
  logic [1:0] data_out;
endinterface
