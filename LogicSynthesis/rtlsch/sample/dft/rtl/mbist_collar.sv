// mbist_collar : in front of an SRAM. It takes the access of the normal
// operation or that of the MBIST.
module mbist_collar (
  input  logic        t_en
 ,input  logic        t_ce
 ,input  logic        t_we
 ,input  logic [9:0]  t_addr
 ,input  logic [23:0] t_wdata
 ,input  logic        ce
 ,input  logic        we
 ,input  logic [9:0]  addr
 ,input  logic [23:0] wdata
 ,output logic        mem_ce
 ,output logic        mem_we
 ,output logic [9:0]  mem_addr
 ,output logic [23:0] mem_wdata
);

  assign mem_ce = t_en ? t_ce : ce;
  assign mem_we = t_en ? t_we : we;
  assign mem_addr = t_en ? t_addr : addr;
  assign mem_wdata = t_en ? t_wdata : wdata;

endmodule : mbist_collar
