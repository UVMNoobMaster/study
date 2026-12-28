// isp_csr : APB registers of sample/flow/rtl/isp_csr.sv as a netlist. Its 13
// flip-flops are scan flip-flops in two chains. Mapped with Yosys to the cells
// of lib/ex_scan.lib, which are invented.
module isp_csr (
  input  wire        clk
 ,input  wire        rst_n
 ,input  wire        psel
 ,input  wire        penable
 ,input  wire        pwrite
 ,input  wire [11:0] paddr
 ,input  wire [31:0] pwdata
 ,output wire [31:0] prdata
 ,output wire        pready
 ,output wire        pslverr
 ,input  wire        pll_lock
 ,output wire        filter_en
 ,output wire        isolate_isp_core
 ,output wire        pwr_on_isp
 ,output wire [7:0]  coef
 ,input  wire        scan_en
 ,input  wire [1:0]  scan_in
 ,output wire [1:0]  scan_out
);

  wire sync_q_0;
  wire sync_q_1;
  wire n_3;
  wire n_4;
  wire n_5;
  wire n_6;
  wire n_7;
  wire n_8;
  wire n_9;
  wire n_10;
  wire n_11;
  wire n_12;
  wire n_13;
  wire n_14;
  wire n_15;
  wire n_16;
  wire n_17;
  wire n_18;

  assign pready = 1'b1;
  assign pslverr = 1'b0;
  assign prdata[31:8] = 24'h000000;
  assign scan_out[0] = coef[1];
  assign scan_out[1] = coef[7];

  EX_MUX2_X1 g101 (
    .A(filter_en)
   ,.B(pwdata[0])
   ,.S(n_3)
   ,.Y(n_4)
  );

  EX_MUX2_X1 g102 (
    .A(filter_en)
   ,.B(coef[0])
   ,.S(paddr[2])
   ,.Y(prdata[0])
  );

  EX_MUX2_X1 g103 (
    .A(isolate_isp_core)
   ,.B(coef[1])
   ,.S(paddr[2])
   ,.Y(prdata[1])
  );

  EX_MUX2_X1 g104 (
    .A(isolate_isp_core)
   ,.B(pwdata[1])
   ,.S(n_3)
   ,.Y(n_5)
  );

  EX_MUX2_X1 g105 (
    .A(sync_q_1)
   ,.B(coef[3])
   ,.S(paddr[2])
   ,.Y(prdata[3])
  );

  EX_AND2_X1 g106 (
    .A(coef[7])
   ,.B(paddr[2])
   ,.Y(prdata[7])
  );

  EX_AND2_X1 g107 (
    .A(coef[4])
   ,.B(paddr[2])
   ,.Y(prdata[4])
  );

  EX_AND2_X1 g108 (
    .A(coef[5])
   ,.B(paddr[2])
   ,.Y(prdata[5])
  );

  EX_AND2_X1 g109 (
    .A(coef[6])
   ,.B(paddr[2])
   ,.Y(prdata[6])
  );

  EX_AND2_X1 g110 (
    .A(psel)
   ,.B(n_6)
   ,.Y(n_7)
  );

  EX_NAND2_X1 g111 (
    .A(paddr[2])
   ,.B(n_7)
   ,.Y(n_8)
  );

  EX_MUX2_X1 g112 (
    .A(pwdata[0])
   ,.B(coef[0])
   ,.S(n_8)
   ,.Y(n_9)
  );

  EX_MUX2_X1 g113 (
    .A(pwdata[6])
   ,.B(coef[6])
   ,.S(n_8)
   ,.Y(n_10)
  );

  EX_MUX2_X1 g114 (
    .A(pwdata[4])
   ,.B(coef[4])
   ,.S(n_8)
   ,.Y(n_11)
  );

  EX_MUX2_X1 g115 (
    .A(pwdata[5])
   ,.B(coef[5])
   ,.S(n_8)
   ,.Y(n_12)
  );

  EX_MUX2_X1 g116 (
    .A(pwdata[7])
   ,.B(coef[7])
   ,.S(n_8)
   ,.Y(n_13)
  );

  EX_MUX2_X1 g117 (
    .A(pwdata[2])
   ,.B(coef[2])
   ,.S(n_8)
   ,.Y(n_14)
  );

  EX_MUX2_X1 g118 (
    .A(pwdata[3])
   ,.B(coef[3])
   ,.S(n_8)
   ,.Y(n_15)
  );

  EX_MUX2_X1 g119 (
    .A(pwdata[1])
   ,.B(coef[1])
   ,.S(n_8)
   ,.Y(n_16)
  );

  EX_NAND2_X1 g120 (
    .A(psel)
   ,.B(n_6)
   ,.Y(n_17)
  );

  EX_NOR2_X1 g121 (
    .A(paddr[2])
   ,.B(n_17)
   ,.Y(n_3)
  );

  EX_MUX2_X1 g122 (
    .A(pwr_on_isp)
   ,.B(coef[2])
   ,.S(paddr[2])
   ,.Y(prdata[2])
  );

  EX_MUX2_X1 g123 (
    .A(pwr_on_isp)
   ,.B(pwdata[2])
   ,.S(n_3)
   ,.Y(n_18)
  );

  EX_AND2_X1 g124 (
    .A(penable)
   ,.B(pwrite)
   ,.Y(n_6)
  );

  EX_SDFFRQ_X1 \sync_q_reg[0] (
    .CK(clk)
   ,.RN(rst_n)
   ,.SE(scan_en)
   ,.SI(scan_in[0])
   ,.D (pll_lock)
   ,.Q (sync_q_0)
  );

  EX_SDFFRQ_X1 \sync_q_reg[1] (
    .CK(clk)
   ,.RN(rst_n)
   ,.SE(scan_en)
   ,.SI(sync_q_0)
   ,.D (sync_q_0)
   ,.Q (sync_q_1)
  );

  EX_SDFFRQ_X1 \ctrl_q_reg[0] (
    .CK(clk)
   ,.RN(rst_n)
   ,.SE(scan_en)
   ,.SI(sync_q_1)
   ,.D (n_4)
   ,.Q (filter_en)
  );

  EX_SDFFSQ_X1 \ctrl_q_reg[1] (
    .CK(clk)
   ,.SN(rst_n)
   ,.SE(scan_en)
   ,.SI(filter_en)
   ,.D (n_5)
   ,.Q (isolate_isp_core)
  );

  EX_SDFFRQ_X1 \ctrl_q_reg[2] (
    .CK(clk)
   ,.RN(rst_n)
   ,.SE(scan_en)
   ,.SI(isolate_isp_core)
   ,.D (n_18)
   ,.Q (pwr_on_isp)
  );

  EX_SDFFRQ_X1 \coef_q_reg[0] (
    .CK(clk)
   ,.RN(rst_n)
   ,.SE(scan_en)
   ,.SI(pwr_on_isp)
   ,.D (n_9)
   ,.Q (coef[0])
  );

  EX_SDFFRQ_X1 \coef_q_reg[1] (
    .CK(clk)
   ,.RN(rst_n)
   ,.SE(scan_en)
   ,.SI(coef[0])
   ,.D (n_16)
   ,.Q (coef[1])
  );

  EX_SDFFRQ_X1 \coef_q_reg[2] (
    .CK(clk)
   ,.RN(rst_n)
   ,.SE(scan_en)
   ,.SI(scan_in[1])
   ,.D (n_14)
   ,.Q (coef[2])
  );

  EX_SDFFRQ_X1 \coef_q_reg[3] (
    .CK(clk)
   ,.RN(rst_n)
   ,.SE(scan_en)
   ,.SI(coef[2])
   ,.D (n_15)
   ,.Q (coef[3])
  );

  EX_SDFFRQ_X1 \coef_q_reg[4] (
    .CK(clk)
   ,.RN(rst_n)
   ,.SE(scan_en)
   ,.SI(coef[3])
   ,.D (n_11)
   ,.Q (coef[4])
  );

  EX_SDFFRQ_X1 \coef_q_reg[5] (
    .CK(clk)
   ,.RN(rst_n)
   ,.SE(scan_en)
   ,.SI(coef[4])
   ,.D (n_12)
   ,.Q (coef[5])
  );

  EX_SDFFSQ_X1 \coef_q_reg[6] (
    .CK(clk)
   ,.SN(rst_n)
   ,.SE(scan_en)
   ,.SI(coef[5])
   ,.D (n_10)
   ,.Q (coef[6])
  );

  EX_SDFFRQ_X1 \coef_q_reg[7] (
    .CK(clk)
   ,.RN(rst_n)
   ,.SE(scan_en)
   ,.SI(coef[6])
   ,.D (n_13)
   ,.Q (coef[7])
  );

endmodule
