# UPF の有効な記述

59 UPF statements: 1 not executed, 1 no effect, 1 partly overridden, 56 in effect

凡例: ! エラー / ⊘ 未実行 / ∅ 効果なし / ✕ 上書き / ◐ 一部上書き / ✓ 有効 / ? 未解釈 / · Tcl

Tcl 変数 (UPF 評価後の値): `DSP_RET_STYLE = full`

## design/ip/LP_DEMO/upf/design_rtl.upf

| 行 | 状態 | 記述 | 理由・関係 |
|---:|---|---|---|
| 7 | ✓ 有効 | `upf_version 2.1` | - |
| 14 | ✓ 有効 | `create_supply_port VDD_AON -direction in` | - |
| 15 | ✓ 有効 | `create_supply_port VDD_LV -direction in` | - |
| 16 | ✓ 有効 | `create_supply_port VSS -direction in` | - |
| 19 | ✓ 有効 | `create_supply_net $net` (×5) | - |
| 21 | ✓ 有効 | `connect_supply_net VDD_AON -ports VDD_AON` | - |
| 22 | ✓ 有効 | `connect_supply_net VDD_LV -ports VDD_LV` | - |
| 23 | ✓ 有効 | `connect_supply_net VSS -ports VSS` | - |
| 25 | ✓ 有効 | `create_supply_set SS_AON -function {power VDD_AON} -function {ground VSS}` | - |
| 26 | ∅ 効果なし | `create_supply_set SS_LV -function {power VDD_LV} -function {ground VSS}` | supply set SS_LV is not used by any power domain, strategy or power state |
| 27 | ✓ 有効 | `create_supply_set SS_CPU -function {power VDD_CPU_SW} -function {ground VSS}` | - |
| 32 | ✓ 有効 | `create_power_domain PD_AON -include_scope -supply {primary SS_AON}` | PD_AON covers &lt;top&gt; |
| 33 | ✓ 有効 | `create_power_domain PD_CPU -elements {u_cpu_core} -supply {primary SS_CPU}` | PD_CPU covers u_cpu_core |
| 36 | ✓ 有効 | `load_upf [file join $UPF_DIR ../../DSP_CORE/upf/design_rtl.upf] -scope u_dsp_...` | loads design_rtl.upf into scope u_dsp_core |
| 37 | ✓ 有効 | `connect_supply_net VDD_DSP_SW -ports {u_dsp_core/VDD}` | - |
| 38 | ✓ 有効 | `connect_supply_net VDD_LV -ports {u_dsp_core/VDD_RET}` | - |
| 39 | ✓ 有効 | `connect_supply_net VSS -ports {u_dsp_core/VSS}` | - |
| 44 | ✓ 有効 | `create_power_switch SW_CPU -domain PD_CPU -input_supply_port {vin VDD_AON} -o...` | switches the supply of PD_CPU |
| 52 | ✓ 有効 | `create_power_switch SW_DSP -domain u_dsp_core/PD_DSP -input_supply_port {vin ...` | switches the supply of u_dsp_core/PD_DSP |
| 63 | ◐ 一部上書き | `set_isolation ISO_CPU -domain PD_CPU -applies_to outputs -clamp_value 0 -isol...` | ISO_CPU applies to 2 port(s): u_cpu_core/cpu_data, u_cpu_core/cpu_vld<br>overridden on 1 port(s): u_cpu_core/cpu_irq_n (by ISO_CPU_IRQ)<br>overridden by line 70 |
| 70 | ✓ 有効 | `set_isolation ISO_CPU_IRQ -domain PD_CPU -elements {u_cpu_core/cpu_irq_n} -cl...` | ISO_CPU_IRQ applies to 1 port(s): u_cpu_core/cpu_irq_n<br>takes precedence over line 63 |
| 79 | ✓ 有効 | `set_retention RET_CPU -domain PD_CPU -retention_supply_set SS_AON -save_signa...` | RET_CPU retains u_cpu_core |
| 87 | ✓ 有効 | `set_level_shifter LS_DSP_IN -domain u_dsp_core/PD_DSP -applies_to inputs -rul...` | LS_DSP_IN applies to 7 port(s): u_dsp_core/clk, u_dsp_core/rst_n, u_dsp_core/isolate_DSP_CORE, u_dsp_core/ret_save, u_dsp_core/ret_restore, u_dsp_core/i_data ... (+1) |
| 89 | ✓ 有効 | `set_level_shifter LS_DSP_OUT -domain u_dsp_core/PD_DSP -applies_to outputs -r...` | LS_DSP_OUT applies to 2 port(s): u_dsp_core/dsp_data, u_dsp_core/dsp_vld |
| 95 | ✓ 有効 | `map_power_switch SW_CPU -domain PD_CPU -lib_cells {HDRSW_X4}` | maps the cells of line 44 |
| 96 | ✓ 有効 | `map_power_switch SW_DSP -domain u_dsp_core/PD_DSP -lib_cells {HDRSW_LV_X4}` | maps the cells of line 52 |
| 97 | ✓ 有効 | `map_isolation_cell ISO_CPU -domain PD_CPU -lib_cells {ISO_AND_X1}` | maps the cells of line 63 |
| 98 | ✓ 有効 | `map_isolation_cell ISO_CPU_IRQ -domain PD_CPU -lib_cells {ISO_OR_X1}` | maps the cells of line 70 |
| 99 | ✓ 有効 | `map_retention_cell RET_CPU -domain PD_CPU -lib_cells {RDFF_X1}` | maps the cells of line 79 |
| 100 | ✓ 有効 | `map_level_shifter_cell LS_DSP_IN -domain u_dsp_core/PD_DSP -lib_cells {LS_HL_X1}` | maps the cells of line 87 |
| 101 | ✓ 有効 | `map_level_shifter_cell LS_DSP_OUT -domain u_dsp_core/PD_DSP -lib_cells {LS_LH...` | maps the cells of line 89 |
| 106 | ✓ 有効 | `add_port_state VDD_AON -state {ON 0.90}` | - |
| 107 | ✓ 有効 | `add_port_state VDD_LV -state {ON 0.72}` | - |
| 108 | ✓ 有効 | `add_port_state SW_CPU/vout -state {ON 0.90} -state {OFF off}` | - |
| 109 | ✓ 有効 | `add_port_state SW_DSP/vout -state {ON 0.72} -state {OFF off}` | - |
| 111 | ✓ 有効 | `create_pst PST_LP_DEMO -supplies {VDD_AON VDD_CPU_SW VDD_DSP_SW}` | - |
| 112 | ✓ 有効 | `add_pst_state RUN -pst PST_LP_DEMO -state {ON ON ON }` | - |
| 113 | ✓ 有効 | `add_pst_state CPU_ONLY -pst PST_LP_DEMO -state {ON ON OFF}` | - |
| 114 | ✓ 有効 | `add_pst_state SLEEP -pst PST_LP_DEMO -state {ON OFF OFF}` | - |
| 120 | ✓ 有効 | `add_power_state SS_CPU -supply -state {ON -supply_expr {power == FULL_ON && g...` | - |
| 124 | ✓ 有効 | `add_power_state PD_CPU -domain -state {RUN -logic_expr {SS_CPU == ON && u_pmu...` | - |

## design/ip/DSP_CORE/upf/design_rtl.upf

| 行 | 状態 | 記述 | 理由・関係 |
|---:|---|---|---|
| 6 | ✓ 有効 | `upf_version 2.1` | - |
| 8 | ✓ 有効 | `create_supply_port VDD -direction in` | - |
| 9 | ✓ 有効 | `create_supply_port VDD_RET -direction in` | - |
| 10 | ✓ 有効 | `create_supply_port VSS -direction in` | - |
| 11 | ✓ 有効 | `create_supply_net VDD` | - |
| 12 | ✓ 有効 | `create_supply_net VDD_RET` | - |
| 13 | ✓ 有効 | `create_supply_net VSS` | - |
| 14 | ✓ 有効 | `connect_supply_net VDD -ports VDD` | - |
| 15 | ✓ 有効 | `connect_supply_net VDD_RET -ports VDD_RET` | - |
| 16 | ✓ 有効 | `connect_supply_net VSS -ports VSS` | - |
| 18 | ✓ 有効 | `create_supply_set SS_DSP -function {power VDD} -function {ground VSS}` | - |
| 19 | ✓ 有効 | `create_supply_set SS_DSP_RET -function {power VDD_RET} -function {ground VSS}` | - |
| 21 | ✓ 有効 | `create_power_domain PD_DSP -include_scope -supply {primary SS_DSP}` | u_dsp_core/PD_DSP covers u_dsp_core |
| 24 | ✓ 有効 | `set_isolation ISO_DSP_OUT -domain PD_DSP -applies_to outputs -clamp_value 0 -...` | ISO_DSP_OUT applies to 2 port(s): u_dsp_core/dsp_data, u_dsp_core/dsp_vld |
| 40 | ⊘ 未実行 | `set_retention RET_DSP -domain PD_DSP -elements {x_d1} -retention_supply_set S...` | branch not taken: condition {$DSP_RET_STYLE eq "partial"} of the if on line 39 was false (DSP_RET_STYLE = full) |
| 45 | ✓ 有効 | `set_retention RET_DSP -domain PD_DSP -retention_supply_set SS_DSP_RET -save_s...` | RET_DSP retains u_dsp_core |
| 51 | ✓ 有効 | `map_isolation_cell ISO_DSP_OUT -domain PD_DSP -lib_cells {ISO_AND_LV_X1}` | maps the cells of line 24 |
| 52 | ✓ 有効 | `map_retention_cell RET_DSP -domain PD_DSP -lib_cells {RDFF_LV_X1}` | maps the cells of line 45 |

## ポートごとの strategy の決定

| ポート | 種類 | ドメイン | 有効な strategy | 優先度 | 上書きされた strategy | 対象外の strategy (理由) | セル |
|---|---|---|---|---|---|---|---|
| u_cpu_core/cpu_data | ISO | PD_CPU | ISO_CPU (design_rtl.upf:63) | domain | - | ISO_CPU_IRQ (not in -elements) | あり |
| u_cpu_core/cpu_vld | ISO | PD_CPU | ISO_CPU (design_rtl.upf:63) | domain | - | ISO_CPU_IRQ (not in -elements) | あり |
| u_cpu_core/cpu_irq_n | ISO | PD_CPU | ISO_CPU_IRQ (design_rtl.upf:70) | port | ISO_CPU (ISO_CPU_IRQ wins: port beats domain) | - | あり |
| u_dsp_core/clk | LS | u_dsp_core/PD_DSP | LS_DSP_IN (design_rtl.upf:87) | domain | - | LS_DSP_OUT (-applies_to outputs (the port is an input)) | あり |
| u_dsp_core/rst_n | LS | u_dsp_core/PD_DSP | LS_DSP_IN (design_rtl.upf:87) | domain | - | LS_DSP_OUT (-applies_to outputs (the port is an input)) | あり |
| u_dsp_core/isolate_DSP_CORE | LS | u_dsp_core/PD_DSP | LS_DSP_IN (design_rtl.upf:87) | domain | - | LS_DSP_OUT (-applies_to outputs (the port is an input)) | あり |
| u_dsp_core/ret_save | LS | u_dsp_core/PD_DSP | LS_DSP_IN (design_rtl.upf:87) | domain | - | LS_DSP_OUT (-applies_to outputs (the port is an input)) | あり |
| u_dsp_core/ret_restore | LS | u_dsp_core/PD_DSP | LS_DSP_IN (design_rtl.upf:87) | domain | - | LS_DSP_OUT (-applies_to outputs (the port is an input)) | あり |
| u_dsp_core/i_data | LS | u_dsp_core/PD_DSP | LS_DSP_IN (design_rtl.upf:87) | domain | - | LS_DSP_OUT (-applies_to outputs (the port is an input)) | あり |
| u_dsp_core/i_vld | LS | u_dsp_core/PD_DSP | LS_DSP_IN (design_rtl.upf:87) | domain | - | LS_DSP_OUT (-applies_to outputs (the port is an input)) | あり |
| u_dsp_core/dsp_data | ISO | u_dsp_core/PD_DSP | ISO_DSP_OUT (design_rtl.upf:24) | domain | - | - | あり |
| u_dsp_core/dsp_data | LS | u_dsp_core/PD_DSP | LS_DSP_OUT (design_rtl.upf:89) | domain | - | LS_DSP_IN (-applies_to inputs (the port is an output)) | あり |
| u_dsp_core/dsp_vld | ISO | u_dsp_core/PD_DSP | ISO_DSP_OUT (design_rtl.upf:24) | domain | - | - | あり |
| u_dsp_core/dsp_vld | LS | u_dsp_core/PD_DSP | LS_DSP_OUT (design_rtl.upf:89) | domain | - | LS_DSP_IN (-applies_to inputs (the port is an output)) | あり |

