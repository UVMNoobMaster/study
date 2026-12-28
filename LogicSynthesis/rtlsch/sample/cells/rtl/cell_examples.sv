// cell_examples : ways to use standard cells and SRAM macros in RTL
module cell_examples (
  input  logic        clk_ref
 ,input  logic        clk_test
 ,input  logic        rst_n
 ,input  logic        test_mode
 ,input  logic        scan_en
 ,input  logic        mem_en
 ,input  logic [3:0]  mode_async
 ,output logic [3:0]  mode
 ,input  logic        mem_ce
 ,input  logic        mem_we
 ,input  logic [10:0] mem_addr
 ,input  logic [63:0] mem_wdata
 ,output logic [63:0] mem_rdata
 ,input  logic        reg_we
 ,input  logic [3:0]  reg_waddr
 ,input  logic [31:0] reg_wdata
 ,input  logic [3:0]  reg_raddr
 ,output logic [31:0] reg_rdata
 ,input  logic        trace_we
 ,input  logic [8:0]  trace_addr
 ,output logic [31:0] trace_rdata
);

  logic clk_sel;
  logic clk_core;
  logic clk_mem;

  // ---- clock: wrappers of standard cells
  clk_mux u_clk_mux (
    .clk0 (clk_ref)
   ,.clk1 (clk_test)
   ,.sel  (test_mode)
   ,.clk_o(clk_sel)
  );

  clk_buf u_clk_buf (
    .clk  (clk_sel)
   ,.clk_o(clk_core)
  );

  clk_gate u_clk_gate (
    .clk    (clk_core)
   ,.en     (mem_en)
   ,.scan_en(scan_en)
   ,.clk_o  (clk_mem)
  );

  // ---- synchronizer: one cell for each bit
  sync_bits #(
    .W(4)
  ) u_sync_bits (
    .clk  (clk_core)
   ,.rst_n(rst_n)
   ,.d    (mode_async)
   ,.q    (mode)
  );

  // ---- cells without a wrapper: spare gates for a later change of the mask
  EX_NAND2_X1 u_ex_nand2_x1_0 (
    .A(1'b0)
   ,.B(1'b0)
   ,.Y()
  );

  EX_NAND2_X1 u_ex_nand2_x1_1 (
    .A(1'b0)
   ,.B(1'b0)
   ,.Y()
  );

  // ---- memories
  mem_2048x64 u_mem_2048x64 (
    .clk  (clk_mem)
   ,.rst_n(rst_n)
   ,.ce   (mem_ce)
   ,.we   (mem_we)
   ,.addr (mem_addr)
   ,.wdata(mem_wdata)
   ,.rdata(mem_rdata)
  );

  reg_file_16x32 u_reg_file_16x32 (
    .clk  (clk_core)
   ,.we   (reg_we)
   ,.waddr(reg_waddr)
   ,.wdata(reg_wdata)
   ,.raddr(reg_raddr)
   ,.rdata(reg_rdata)
  );

  trace_buf_512x32 u_trace_buf_512x32 (
    .clk  (clk_core)
   ,.we   (trace_we)
   ,.addr (trace_addr)
   ,.wdata(reg_wdata)
   ,.rdata(trace_rdata)
  );

endmodule : cell_examples
