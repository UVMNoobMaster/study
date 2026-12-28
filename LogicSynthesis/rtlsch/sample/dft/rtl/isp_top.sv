// isp_top : the small image processor of sample/flow after the DFT insertion.
// It has got a JTAG, a BIST of the SRAM, compressed scan chains and a clock
// controller for them. isp_csr comes as a netlist with scan flip-flops.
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
 ,input  logic        pad_mode
 ,input  logic        tck
 ,input  logic        tms
 ,input  logic        trst_n
 ,input  logic        tdi
 ,output logic        tdo
 ,output logic        tdo_en
);

  logic        clk_sys;
  logic        clk_filter;
  logic        rst_sys_n;
  logic        pll_lock;
  logic        filter_en;
  logic [7:0]  coef;
  // to the power switch and the isolation cells, which the UPF describes
  logic        isolate_isp_core;
  logic        pwr_on_isp;
  // pixels leave through a pin that the test uses, too
  logic        last_out;
  // JTAG and the settings of the test
  logic        capture_dr;
  logic        shift_dr;
  logic        update_dr;
  logic        sel_testdata;
  logic        testdata_so;
  logic        fast_capture;
  logic [1:0]  chain_mask;
  // BIST of the SRAM
  logic        mbist_run;
  logic        mbist_done;
  logic [1:0]  mbist_fail;
  logic        bist_en;
  logic        bist_ce;
  logic        bist_we;
  logic [9:0]  bist_addr;
  logic [23:0] bist_wdata;
  logic [47:0] bist_rdata;
  // scan chains
  logic        edt_channels_in;
  logic        edt_channels_out;
  logic [1:0]  chain_in;
  logic [1:0]  chain_out;

  // the tester uses two pins of the picture for the scan data
  assign edt_channels_in = pad_mode&s_axis_tlast;
  assign m_axis_tlast = pad_mode ? edt_channels_out : last_out;

  clk_rst_ctrl u_clk_rst_ctrl (
    .clk_ref     (clk_ref)
   ,.clk_test    (clk_test)
   ,.rst_ext_n   (rst_ext_n)
   ,.test_mode   (test_mode)
   ,.scan_en     (scan_en)
   ,.fast_capture(fast_capture)
   ,.bist_en     (bist_en)
   ,.filter_en   (filter_en)
   ,.clk_sys     (clk_sys)
   ,.clk_filter  (clk_filter)
   ,.rst_sys_n   (rst_sys_n)
   ,.pll_lock    (pll_lock)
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
   ,.scan_en         (scan_en)
   ,.scan_in         (chain_in)
   ,.scan_out        (chain_out)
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
   ,.m_axis_tlast (last_out)
   ,.bist_en      (bist_en)
   ,.bist_ce      (bist_ce)
   ,.bist_we      (bist_we)
   ,.bist_addr    (bist_addr)
   ,.bist_wdata   (bist_wdata)
   ,.bist_rdata   (bist_rdata)
  );

  perf_monitor u_perf_monitor (
    .clk   (clk_filter)
   ,.rst_n (rst_sys_n)
   ,.tvalid(m_axis_tvalid)
   ,.tready(m_axis_tready)
  );

  jtag_tap u_jtag_tap (
    .tck         (tck)
   ,.tms         (tms)
   ,.trst_n      (trst_n)
   ,.tdi         (tdi)
   ,.tdo         (tdo)
   ,.tdo_en      (tdo_en)
   ,.capture_dr  (capture_dr)
   ,.shift_dr    (shift_dr)
   ,.update_dr   (update_dr)
   ,.sel_testdata(sel_testdata)
   ,.testdata_so (testdata_so)
  );

  test_data_reg u_test_data_reg (
    .tck         (tck)
   ,.trst_n      (trst_n)
   ,.tdi         (tdi)
   ,.sel         (sel_testdata)
   ,.capture_dr  (capture_dr)
   ,.shift_dr    (shift_dr)
   ,.update_dr   (update_dr)
   ,.so          (testdata_so)
   ,.mbist_done  (mbist_done)
   ,.mbist_fail  (mbist_fail)
   ,.pll_lock    (pll_lock)
   ,.mbist_run   (mbist_run)
   ,.fast_capture(fast_capture)
   ,.chain_mask  (chain_mask)
  );

  mbist_ctrl u_mbist_ctrl (
    .clk       (clk_sys)
   ,.rst_n     (rst_sys_n)
   ,.run       (mbist_run)
   ,.done      (mbist_done)
   ,.fail      (mbist_fail)
   ,.bist_en   (bist_en)
   ,.bist_ce   (bist_ce)
   ,.bist_we   (bist_we)
   ,.bist_addr (bist_addr)
   ,.bist_wdata(bist_wdata)
   ,.mem_q     (bist_rdata)
  );

  scan_decompressor u_scan_decompressor (
    .clk       (clk_test)
   ,.scan_en   (scan_en)
   ,.channel_in(edt_channels_in)
   ,.chain_in  (chain_in)
  );

  scan_compactor u_scan_compactor (
    .chain_out  (chain_out)
   ,.chain_mask (chain_mask)
   ,.channel_out(edt_channels_out)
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
