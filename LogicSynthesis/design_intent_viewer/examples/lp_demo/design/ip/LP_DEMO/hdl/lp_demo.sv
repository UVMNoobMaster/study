//==============================================================================
// LP_DEMO : top of the low-power demo (always-on domain PD_AON)
//
//   u_pmu      : PMU       PD_AON  (0.90V, always on)
//   u_cpu_core : CPU_CORE  PD_CPU  (0.90V, SW_CPU, isolation in parent, retention)
//   u_dsp_core : DSP_CORE  PD_DSP  (0.72V, SW_DSP, block UPF, isolation self, LS)
//   u_out_mux  : OUT_MUX   PD_AON
//
//   cpu_pwr_ack / dsp_pwr_ack are driven by the ack ports of the UPF power
//   switches (SW_CPU / SW_DSP). They have no RTL driver; the testbench models them.
//==============================================================================
module LP_DEMO (
  input  logic       clk                   // clock (always-on)
 ,input  logic       rst_n                 // asynchronous reset, active low
 ,input  logic       cpu_sleep_req         // PD_CPU power-down request
 ,input  logic       cpu_wake_req          // PD_CPU power-up request
 ,input  logic       dsp_sleep_req         // PD_DSP power-down request
 ,input  logic       dsp_wake_req          // PD_DSP power-up request
 ,input  logic [7:0] i_data                // input data
 ,input  logic       i_vld                 // input data valid
 ,output logic [7:0] o_data                // output data
 ,output logic       o_vld                 // output data valid
 ,output logic       cpu_irq_n             // CPU interrupt, active low
);

  /* verilator lint_off UNDRIVEN */
  wire        cpu_pwr_ack;                 // SW_CPU ack (driven by power switch)
  wire        dsp_pwr_ack;                 // SW_DSP ack (driven by power switch)
  /* verilator lint_on UNDRIVEN */
  logic       cpu_sw_en;
  logic       isolate_CPU_CORE;
  logic       cpu_save;
  logic       cpu_restore;
  logic       dsp_sw_en;
  logic       isolate_DSP_CORE;
  logic       dsp_save;
  logic       dsp_restore;
  logic [7:0] cpu_data;
  logic       cpu_vld;
  logic [7:0] dsp_data;
  logic       dsp_vld;

  PMU u_pmu (
    .clk              ( clk              )
   ,.rst_n            ( rst_n            )
   ,.cpu_sleep_req    ( cpu_sleep_req    )
   ,.cpu_wake_req     ( cpu_wake_req     )
   ,.dsp_sleep_req    ( dsp_sleep_req    )
   ,.dsp_wake_req     ( dsp_wake_req     )
   ,.cpu_sw_ack       ( cpu_pwr_ack      )
   ,.dsp_sw_ack       ( dsp_pwr_ack      )
   ,.cpu_sw_en        ( cpu_sw_en        )
   ,.isolate_CPU_CORE ( isolate_CPU_CORE )
   ,.cpu_save         ( cpu_save         )
   ,.cpu_restore      ( cpu_restore      )
   ,.dsp_sw_en        ( dsp_sw_en        )
   ,.isolate_DSP_CORE ( isolate_DSP_CORE )
   ,.dsp_save         ( dsp_save         )
   ,.dsp_restore      ( dsp_restore      )
  );

  CPU_CORE u_cpu_core (
    .clk              ( clk              )
   ,.rst_n            ( rst_n            )
   ,.i_data           ( i_data           )
   ,.i_vld            ( i_vld            )
   ,.cpu_data         ( cpu_data         )
   ,.cpu_vld          ( cpu_vld          )
   ,.cpu_irq_n        ( cpu_irq_n        )
  );

  DSP_CORE u_dsp_core (
    .clk              ( clk              )
   ,.rst_n            ( rst_n            )
   ,.isolate_DSP_CORE ( isolate_DSP_CORE )
   ,.ret_save         ( dsp_save         )
   ,.ret_restore      ( dsp_restore      )
   ,.i_data           ( cpu_data         )
   ,.i_vld            ( cpu_vld          )
   ,.dsp_data         ( dsp_data         )
   ,.dsp_vld          ( dsp_vld          )
  );

  OUT_MUX u_out_mux (
    .clk              ( clk              )
   ,.rst_n            ( rst_n            )
   ,.cpu_data         ( cpu_data         )
   ,.cpu_vld          ( cpu_vld          )
   ,.dsp_data         ( dsp_data         )
   ,.dsp_vld          ( dsp_vld          )
   ,.o_data           ( o_data           )
   ,.o_vld            ( o_vld            )
  );

endmodule
