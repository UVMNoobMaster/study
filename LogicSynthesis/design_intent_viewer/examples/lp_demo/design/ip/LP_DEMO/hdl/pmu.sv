//==============================================================================
// PMU : power management unit (always-on domain PD_AON)
//   u_pwr_fsm_0 : sequencer for PD_CPU (u_cpu_core)
//   u_pwr_fsm_1 : sequencer for PD_DSP (u_dsp_core)
//==============================================================================
module PMU (
  input  logic clk                         // clock (always-on)
 ,input  logic rst_n                       // asynchronous reset, active low
 ,input  logic cpu_sleep_req               // PD_CPU power-down request
 ,input  logic cpu_wake_req                // PD_CPU power-up request
 ,input  logic dsp_sleep_req               // PD_DSP power-down request
 ,input  logic dsp_wake_req                // PD_DSP power-up request
 ,input  logic cpu_sw_ack                  // SW_CPU acknowledge
 ,input  logic dsp_sw_ack                  // SW_DSP acknowledge
 ,output logic cpu_sw_en                   // SW_CPU enable (UPF control_port)
 ,output logic isolate_CPU_CORE            // isolation enable for CPU_CORE outputs
 ,output logic cpu_save                    // RET_CPU save
 ,output logic cpu_restore                 // RET_CPU restore
 ,output logic dsp_sw_en                   // SW_DSP enable (UPF control_port)
 ,output logic isolate_DSP_CORE            // isolation enable for DSP_CORE outputs
 ,output logic dsp_save                    // RET_DSP save
 ,output logic dsp_restore                 // RET_DSP restore
);

  logic cpu_pwr_on;
  logic dsp_pwr_on;

  PWR_FSM #(
    .HAS_RET   ( 1                )
  ) u_pwr_fsm_0 (
    .clk       ( clk              )
   ,.rst_n     ( rst_n            )
   ,.sleep_req ( cpu_sleep_req    )
   ,.wake_req  ( cpu_wake_req     )
   ,.sw_ack    ( cpu_sw_ack       )
   ,.sw_en     ( cpu_sw_en        )
   ,.iso_en    ( isolate_CPU_CORE )
   ,.save      ( cpu_save         )
   ,.restore   ( cpu_restore      )
   ,.pwr_on    ( cpu_pwr_on       )
  );

  PWR_FSM #(
    .HAS_RET   ( 1                )
  ) u_pwr_fsm_1 (
    .clk       ( clk              )
   ,.rst_n     ( rst_n            )
   ,.sleep_req ( dsp_sleep_req    )
   ,.wake_req  ( dsp_wake_req     )
   ,.sw_ack    ( dsp_sw_ack       )
   ,.sw_en     ( dsp_sw_en        )
   ,.iso_en    ( isolate_DSP_CORE )
   ,.save      ( dsp_save         )
   ,.restore   ( dsp_restore      )
   ,.pwr_on    ( dsp_pwr_on       )
  );

endmodule
