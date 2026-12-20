### LP_DEMO (top)

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 | 電源ドメイン | UPF 推定セル |
|---|---|---|---|---|---|---|
| clk | 入力 | clock (always-on) | 1 | rise | PD_AON | - |
| rst_n | 入力 | asynchronous reset, active low | 1 | Low | PD_AON | - |
| cpu_sleep_req | 入力 | PD_CPU power-down request | 1 | High | PD_AON | - |
| cpu_wake_req | 入力 | PD_CPU power-up request | 1 | High | PD_AON | - |
| dsp_sleep_req | 入力 | PD_DSP power-down request | 1 | High | PD_AON | - |
| dsp_wake_req | 入力 | PD_DSP power-up request | 1 | High | PD_AON | - |
| i_data | 入力 | input data | 8 | High | PD_AON | - |
| i_vld | 入力 | input data valid | 1 | High | PD_AON | - |
| o_data | 出力 | output data | 8 | High | PD_AON | - |
| o_vld | 出力 | output data valid | 1 | High | PD_AON | - |
| cpu_irq_n | 出力 | CPU interrupt, active low | 1 | Low | PD_AON | - |

### PMU (u_pmu)

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 | 電源ドメイン | UPF 推定セル |
|---|---|---|---|---|---|---|
| clk | 入力 | clock (always-on) | 1 | rise | PD_AON | - |
| rst_n | 入力 | asynchronous reset, active low | 1 | Low | PD_AON | - |
| cpu_sleep_req | 入力 | PD_CPU power-down request | 1 | High | PD_AON | - |
| cpu_wake_req | 入力 | PD_CPU power-up request | 1 | High | PD_AON | - |
| dsp_sleep_req | 入力 | PD_DSP power-down request | 1 | High | PD_AON | - |
| dsp_wake_req | 入力 | PD_DSP power-up request | 1 | High | PD_AON | - |
| cpu_sw_ack | 入力 | SW_CPU acknowledge | 1 | High | PD_AON | - |
| dsp_sw_ack | 入力 | SW_DSP acknowledge | 1 | High | PD_AON | - |
| cpu_sw_en | 出力 | SW_CPU enable (UPF control_port) | 1 | High | PD_AON | - |
| isolate_CPU_CORE | 出力 | isolation enable for CPU_CORE outputs | 1 | High | PD_AON | - |
| cpu_save | 出力 | RET_CPU save | 1 | High | PD_AON | - |
| cpu_restore | 出力 | RET_CPU restore | 1 | High | PD_AON | - |
| dsp_sw_en | 出力 | SW_DSP enable (UPF control_port) | 1 | High | PD_AON | - |
| isolate_DSP_CORE | 出力 | isolation enable for DSP_CORE outputs | 1 | High | PD_AON | - |
| dsp_save | 出力 | RET_DSP save | 1 | High | PD_AON | - |
| dsp_restore | 出力 | RET_DSP restore | 1 | High | PD_AON | - |

### PWR_FSM (u_pmu/u_pwr_fsm_0)

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 | 電源ドメイン | UPF 推定セル |
|---|---|---|---|---|---|---|
| clk | 入力 | clock (always-on) | 1 | rise | PD_AON | - |
| rst_n | 入力 | asynchronous reset, active low | 1 | Low | PD_AON | - |
| sleep_req | 入力 | power-down request (1-cycle pulse) | 1 | High | PD_AON | - |
| wake_req | 入力 | power-up request (1-cycle pulse) | 1 | High | PD_AON | - |
| sw_ack | 入力 | power switch acknowledge (1: switch closed) | 1 | High | PD_AON | - |
| sw_en | 出力 | power switch enable (1: ON) | 1 | High | PD_AON | - |
| iso_en | 出力 | isolation enable (1: isolate / clamp) | 1 | High | PD_AON | - |
| save | 出力 | retention save pulse (active high) | 1 | High | PD_AON | - |
| restore | 出力 | retention restore pulse (active high) | 1 | High | PD_AON | - |
| pwr_on | 出力 | status: domain fully ON and released | 1 | High | PD_AON | - |

### PWR_FSM (u_pmu/u_pwr_fsm_1)

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 | 電源ドメイン | UPF 推定セル |
|---|---|---|---|---|---|---|
| clk | 入力 | clock (always-on) | 1 | rise | PD_AON | - |
| rst_n | 入力 | asynchronous reset, active low | 1 | Low | PD_AON | - |
| sleep_req | 入力 | power-down request (1-cycle pulse) | 1 | High | PD_AON | - |
| wake_req | 入力 | power-up request (1-cycle pulse) | 1 | High | PD_AON | - |
| sw_ack | 入力 | power switch acknowledge (1: switch closed) | 1 | High | PD_AON | - |
| sw_en | 出力 | power switch enable (1: ON) | 1 | High | PD_AON | - |
| iso_en | 出力 | isolation enable (1: isolate / clamp) | 1 | High | PD_AON | - |
| save | 出力 | retention save pulse (active high) | 1 | High | PD_AON | - |
| restore | 出力 | retention restore pulse (active high) | 1 | High | PD_AON | - |
| pwr_on | 出力 | status: domain fully ON and released | 1 | High | PD_AON | - |

### CPU_CORE (u_cpu_core)

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 | 電源ドメイン | UPF 推定セル |
|---|---|---|---|---|---|---|
| clk | 入力 | clock | 1 | rise | PD_CPU | - |
| rst_n | 入力 | asynchronous reset, active low | 1 | Low | PD_CPU | - |
| i_data | 入力 | input data | 8 | High | PD_CPU | - |
| i_vld | 入力 | input data valid | 1 | High | PD_CPU | - |
| cpu_data | 出力 | accumulator value | 8 | High | PD_CPU | ISO ISO_CPU(outside clamp0) |
| cpu_vld | 出力 | cpu_data valid | 1 | High | PD_CPU | ISO ISO_CPU(outside clamp0) |
| cpu_irq_n | 出力 | interrupt, active low (UPF clamp 1) | 1 | Low | PD_CPU | ISO ISO_CPU_IRQ(outside clamp1) |

### DSP_CORE (u_dsp_core)

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 | 電源ドメイン | UPF 推定セル |
|---|---|---|---|---|---|---|
| clk | 入力 | clock | 1 | rise | u_dsp_core/PD_DSP | LS LS_DSP_IN(inside) |
| rst_n | 入力 | asynchronous reset, active low | 1 | Low | u_dsp_core/PD_DSP | LS LS_DSP_IN(inside) |
| isolate_DSP_CORE | 入力 | isolation enable (UPF ISO_DSP_OUT, location self) | 1 | High | u_dsp_core/PD_DSP | LS LS_DSP_IN(inside) |
| ret_save | 入力 | retention save (UPF RET_DSP) | 1 | High | u_dsp_core/PD_DSP | LS LS_DSP_IN(inside) |
| ret_restore | 入力 | retention restore (UPF RET_DSP) | 1 | High | u_dsp_core/PD_DSP | LS LS_DSP_IN(inside) |
| i_data | 入力 | input data (from CPU_CORE) | 8 | High | u_dsp_core/PD_DSP | LS LS_DSP_IN(inside) |
| i_vld | 入力 | input data valid | 1 | High | u_dsp_core/PD_DSP | LS LS_DSP_IN(inside) |
| dsp_data | 出力 | filtered data | 8 | High | u_dsp_core/PD_DSP | ISO ISO_DSP_OUT(inside clamp0), LS LS_DSP_OUT(outside) |
| dsp_vld | 出力 | dsp_data valid | 1 | High | u_dsp_core/PD_DSP | ISO ISO_DSP_OUT(inside clamp0), LS LS_DSP_OUT(outside) |

### OUT_MUX (u_out_mux)

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 | 電源ドメイン | UPF 推定セル |
|---|---|---|---|---|---|---|
| clk | 入力 | clock | 1 | rise | PD_AON | - |
| rst_n | 入力 | asynchronous reset, active low | 1 | Low | PD_AON | - |
| cpu_data | 入力 | from CPU_CORE (isolated, clamp 0) | 8 | High | PD_AON | - |
| cpu_vld | 入力 | from CPU_CORE (isolated, clamp 0) | 1 | High | PD_AON | - |
| dsp_data | 入力 | from DSP_CORE (isolated + level shifted) | 8 | High | PD_AON | - |
| dsp_vld | 入力 | from DSP_CORE (isolated + level shifted) | 1 | High | PD_AON | - |
| o_data | 出力 | output data | 8 | High | PD_AON | - |
| o_vld | 出力 | output data valid | 1 | High | PD_AON | - |

