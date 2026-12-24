// pmu : power management unit in the always-on domain
//   pwr_on_*, isolate_*, save_* and restore_* have no load in the RTL. The UPF
//   connects them to power switches, isolation cells and retention registers.
module pmu (
  input  logic       clk
 ,input  logic       rst_n
 ,input  logic [2:0] wake_cpu
 ,input  logic [1:0] wake_img
 ,output logic       cpu_qreqn
 ,input  logic       cpu_qacceptn
 ,input  logic       cpu_qdeny
 ,input  logic       cpu_qactive
 ,output logic       img_qreqn
 ,input  logic       img_qacceptn
 ,input  logic       img_qdeny
 ,input  logic       img_qactive
 ,output logic       pwr_on_cpu
 ,output logic       pwr_on_img
 ,output logic       isolate_cpu_ss
 ,output logic       isolate_img_ss
 ,output logic       save_img_ss
 ,output logic       restore_img_ss
 ,output logic       rst_req_cpu_n
 ,output logic       rst_req_img_n
);

  logic save_cpu_unused;
  logic restore_cpu_unused;

  pmu_dom #(
    .IDLE_CYCLES (8)
   ,.POWER_CYCLES(4)
  ) u_pmu_dom_0 (
    .clk      (clk)
   ,.rst_n    (rst_n)
   ,.wake     ((|wake_cpu)|cpu_qactive)
   ,.qreqn    (cpu_qreqn)
   ,.qacceptn (cpu_qacceptn)
   ,.qdeny    (cpu_qdeny)
   ,.pwr_on   (pwr_on_cpu)
   ,.isolate  (isolate_cpu_ss)
   ,.save     (save_cpu_unused)
   ,.restore  (restore_cpu_unused)
   ,.rst_req_n(rst_req_cpu_n)
  );

  pmu_dom #(
    .IDLE_CYCLES (8)
   ,.POWER_CYCLES(4)
  ) u_pmu_dom_1 (
    .clk      (clk)
   ,.rst_n    (rst_n)
   ,.wake     ((|wake_img)|img_qactive)
   ,.qreqn    (img_qreqn)
   ,.qacceptn (img_qacceptn)
   ,.qdeny    (img_qdeny)
   ,.pwr_on   (pwr_on_img)
   ,.isolate  (isolate_img_ss)
   ,.save     (save_img_ss)
   ,.restore  (restore_img_ss)
   ,.rst_req_n(rst_req_img_n)
  );

endmodule : pmu
