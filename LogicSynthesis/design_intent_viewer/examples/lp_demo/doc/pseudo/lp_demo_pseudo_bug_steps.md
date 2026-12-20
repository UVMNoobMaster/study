# 疑似電源シーケンス (design_rtl.upf)

UPF + RTL から生成した疑似波形の手順です (シミュレーションなし)。シナリオ: `pseudo/lp_demo_bug.pseq`

| 時刻 | シナリオ | 生成された動作 | 信号 = 値 |
|---|---|---|---|
| 0 ns | init RUN |  |  |
| 150 ns | goto SLEEP |  |  |
| 150 ns |  | isolation on: ISO_DSP_OUT (PD_DSP power-down) | `u_dsp_core/isolate_DSP_CORE = 1` |
| 160 ns |  | retention save pulse: RET_DSP (10 ns) | `u_dsp_core/ret_save = 1` |
| 180 ns |  | switch SW_DSP off (u_pmu/dsp_sw_en=0) | `u_pmu/dsp_sw_en = 0` |
| 230 ns |  | SW_DSP ack: dsp_pwr_ack = 0 | `dsp_pwr_ack = 0` |
| 240 ns |  | isolation on: ISO_CPU, ISO_CPU_IRQ (PD_CPU power-down) | `u_pmu/isolate_CPU_CORE = 1` |
| 250 ns |  | retention save pulse: RET_CPU (10 ns) | `u_pmu/cpu_save = 1` |
| 270 ns |  | switch SW_CPU off (u_pmu/cpu_sw_en=0) | `u_pmu/cpu_sw_en = 0` |
| 320 ns |  | SW_CPU ack: cpu_pwr_ack = 0 | `cpu_pwr_ack = 0` |
| 480 ns | bug: CPU より先に DSP を起こし、ack を待たずに isolation を解除 |  |  |
| 480 ns | set u_pmu/dsp_sw_en = 1 |  | `u_pmu/dsp_sw_en = 1` |
| 480 ns | wait 20 ns |  |  |
| 500 ns | set u_dsp_core/isolate_DSP_CORE = 0 |  | `u_dsp_core/isolate_DSP_CORE = 0` |
| 500 ns | wait 100 ns |  |  |
| 530 ns |  | SW_DSP ack: dsp_pwr_ack = 1 | `dsp_pwr_ack = 1` |
| 600 ns | pulse u_dsp_core/ret_restore (10 ns) |  | `u_dsp_core/ret_restore = 1` |
| 610 ns | wait 50 ns |  |  |
| 660 ns | domain PD_CPU on |  |  |
| 660 ns |  | switch SW_CPU on (u_pmu/cpu_sw_en=1) | `u_pmu/cpu_sw_en = 1` |
| 710 ns |  | SW_CPU ack: cpu_pwr_ack = 1 | `cpu_pwr_ack = 1` |
| 720 ns |  | retention restore pulse: RET_CPU (10 ns) | `u_pmu/cpu_restore = 1` |
| 740 ns |  | isolation off: ISO_CPU, ISO_CPU_IRQ | `u_pmu/isolate_CPU_CORE = 0` |

## 電源状態カバレッジ

```
  PST          PST_LP_DEMO              3/3  RUN  CPU_ONLY  SLEEP
  power state  SS_CPU                   2/2  ON  OFF
  power state  PD_CPU                   3/3  RUN  ISOLATED  SHUTDOWN
  transition   PST_LP_DEMO              RUN -> CPU_ONLY  x1  first 180 ns
  transition   PST_LP_DEMO              CPU_ONLY -> SLEEP  x1  first 270 ns
  transition   PST_LP_DEMO              SLEEP -> RUN  x1  first 660 ns
  transition   SS_CPU                   ON -> OFF  x1  first 270 ns
  transition   SS_CPU                   OFF -> ON  x1  first 660 ns
  transition   PD_CPU                   RUN -> ISOLATED  x1  first 240 ns
  transition   PD_CPU                   ISOLATED -> SHUTDOWN  x1  first 270 ns
  transition   PD_CPU                   SHUTDOWN -> ISOLATED  x1  first 660 ns
  transition   PD_CPU                   ISOLATED -> RUN  x1  first 740 ns
```

## 検出結果

| 時刻 | 重要度 | 発生源 | コード | 内容 |
|---|---|---|---|---|
| 480 ns | error | pseudo-wave | PST_ILLEGAL | supply combination is not a state of PST_LP_DEMO (VDD_AON=ON, VDD_CPU_SW=OFF, VDD_DSP_SW=ON) |
| 500 ns | error | pseudo-wave | ISO_NOT_ENABLED | isolation ISO_DSP_OUT inactive while u_dsp_core/PD_DSP is RAMP_UP |
