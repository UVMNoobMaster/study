# 疑似電源シーケンス (design_rtl.upf)

UPF + RTL から生成した疑似波形の手順です (シミュレーションなし)。シナリオ: `auto`

| 時刻 | シナリオ | 生成された動作 | 信号 = 値 |
|---|---|---|---|
| 0 ns | init RUN |  |  |
| 200 ns | goto CPU_ONLY |  |  |
| 200 ns |  | isolation on: ISO_DSP_OUT (PD_DSP power-down) | `u_dsp_core/isolate_DSP_CORE = 1` |
| 210 ns |  | retention save pulse: RET_DSP (10 ns) | `u_dsp_core/ret_save = 1` |
| 230 ns |  | switch SW_DSP off (u_pmu/dsp_sw_en=0) | `u_pmu/dsp_sw_en = 0` |
| 280 ns |  | SW_DSP ack: dsp_pwr_ack = 0 | `dsp_pwr_ack = 0` |
| 490 ns | goto SLEEP |  |  |
| 490 ns |  | isolation on: ISO_CPU, ISO_CPU_IRQ (PD_CPU power-down) | `u_pmu/isolate_CPU_CORE = 1` |
| 500 ns |  | retention save pulse: RET_CPU (10 ns) | `u_pmu/cpu_save = 1` |
| 520 ns |  | switch SW_CPU off (u_pmu/cpu_sw_en=0) | `u_pmu/cpu_sw_en = 0` |
| 570 ns |  | SW_CPU ack: cpu_pwr_ack = 0 | `cpu_pwr_ack = 0` |
| 780 ns | goto RUN |  |  |
| 780 ns |  | switch SW_CPU on (u_pmu/cpu_sw_en=1) | `u_pmu/cpu_sw_en = 1` |
| 830 ns |  | SW_CPU ack: cpu_pwr_ack = 1 | `cpu_pwr_ack = 1` |
| 840 ns |  | retention restore pulse: RET_CPU (10 ns) | `u_pmu/cpu_restore = 1` |
| 860 ns |  | isolation off: ISO_CPU, ISO_CPU_IRQ | `u_pmu/isolate_CPU_CORE = 0` |
| 870 ns |  | switch SW_DSP on (u_pmu/dsp_sw_en=1) | `u_pmu/dsp_sw_en = 1` |
| 920 ns |  | SW_DSP ack: dsp_pwr_ack = 1 | `dsp_pwr_ack = 1` |
| 930 ns |  | retention restore pulse: RET_DSP (10 ns) | `u_dsp_core/ret_restore = 1` |
| 950 ns |  | isolation off: ISO_DSP_OUT | `u_dsp_core/isolate_DSP_CORE = 0` |

## 電源状態カバレッジ

```
  PST          PST_LP_DEMO              3/3  RUN  CPU_ONLY  SLEEP
  power state  SS_CPU                   2/2  ON  OFF
  power state  PD_CPU                   3/3  RUN  ISOLATED  SHUTDOWN
  transition   PST_LP_DEMO              RUN -> CPU_ONLY  x1  first 230 ns
  transition   PST_LP_DEMO              CPU_ONLY -> SLEEP  x1  first 520 ns
  transition   PST_LP_DEMO              SLEEP -> CPU_ONLY  x1  first 780 ns
  transition   PST_LP_DEMO              CPU_ONLY -> RUN  x1  first 870 ns
  transition   SS_CPU                   ON -> OFF  x1  first 520 ns
  transition   SS_CPU                   OFF -> ON  x1  first 780 ns
  transition   PD_CPU                   RUN -> ISOLATED  x1  first 490 ns
  transition   PD_CPU                   ISOLATED -> SHUTDOWN  x1  first 520 ns
  transition   PD_CPU                   SHUTDOWN -> ISOLATED  x1  first 780 ns
  transition   PD_CPU                   ISOLATED -> RUN  x1  first 860 ns
```
