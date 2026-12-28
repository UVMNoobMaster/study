// isp_top : small image processor that shows how a flow treats its modules
module isp_top (
  input  logic        clk_ref
 ,input  logic        clk_test
 ,input  logic        rst_ext_n
 ,input  logic        test_mode
 ,input  logic        scan_en
 ,input  logic        s_apb_psel
 ,input  logic        s_apb_penable
 ,input  logic        s_apb_pwrite
 ,input  logic [11:0] s_apb_paddr
 ,input  logic [31:0] s_apb_pwdata
 ,output logic [31:0] s_apb_prdata
 ,output logic        s_apb_pready
 ,output logic        s_apb_pslverr
 ,input  logic        s_axis_tvalid
 ,output logic        s_axis_tready
 ,input  logic [23:0] s_axis_tdata
 ,input  logic        s_axis_tlast
 ,output logic        m_axis_tvalid
 ,input  logic        m_axis_tready
 ,output logic [23:0] m_axis_tdata
 ,output logic        m_axis_tlast
);

  logic       clk_sys;
  logic       clk_filter;
  logic       rst_sys_n;
  logic       pll_lock;
  logic       filter_en;
  logic [7:0] coef;
  // to the power switch and the isolation cells, which the UPF describes
  logic       isolate_isp_core;
  logic       pwr_on_isp;

  clk_rst_ctrl u_clk_rst_ctrl (
    .clk_ref   (clk_ref)
   ,.clk_test  (clk_test)
   ,.rst_ext_n (rst_ext_n)
   ,.test_mode (test_mode)
   ,.scan_en   (scan_en)
   ,.filter_en (filter_en)
   ,.clk_sys   (clk_sys)
   ,.clk_filter(clk_filter)
   ,.rst_sys_n (rst_sys_n)
   ,.pll_lock  (pll_lock)
  );

  isp_csr u_isp_csr (
    .clk             (clk_sys)
   ,.rst_n           (rst_sys_n)
   ,.psel            (s_apb_psel)
   ,.penable         (s_apb_penable)
   ,.pwrite          (s_apb_pwrite)
   ,.paddr           (s_apb_paddr)
   ,.pwdata          (s_apb_pwdata)
   ,.prdata          (s_apb_prdata)
   ,.pready          (s_apb_pready)
   ,.pslverr         (s_apb_pslverr)
   ,.pll_lock        (pll_lock)
   ,.filter_en       (filter_en)
   ,.isolate_isp_core(isolate_isp_core)
   ,.pwr_on_isp      (pwr_on_isp)
   ,.coef            (coef)
  );

  isp_core u_isp_core (
    .clk          (clk_filter)
   ,.rst_n        (rst_sys_n)
   ,.enable       (filter_en)
   ,.coef         (coef)
   ,.s_axis_tvalid(s_axis_tvalid)
   ,.s_axis_tready(s_axis_tready)
   ,.s_axis_tdata (s_axis_tdata)
   ,.s_axis_tlast (s_axis_tlast)
   ,.m_axis_tvalid(m_axis_tvalid)
   ,.m_axis_tready(m_axis_tready)
   ,.m_axis_tdata (m_axis_tdata)
   ,.m_axis_tlast (m_axis_tlast)
  );

  perf_monitor u_perf_monitor (
    .clk   (clk_filter)
   ,.rst_n (rst_sys_n)
   ,.tvalid(m_axis_tvalid)
   ,.tready(m_axis_tready)
  );

`ifndef SYNTHESIS
  sva_axis_hold u_sva_axis_hold (
    .clk         (clk_filter)
   ,.rst_n       (rst_sys_n)
   ,.disable_cond(test_mode)
   ,.tvalid      (m_axis_tvalid)
   ,.tready      (m_axis_tready)
   ,.tdata       (m_axis_tdata)
  );
`endif

endmodule : isp_top
