# SDC の有効な記述

31 SDC statements: 2 not executed, 1 no effect, 2 overridden, 3 partly overridden, 23 in effect

凡例: ! エラー / ⊘ 未実行 / ∅ 効果なし / ✕ 上書き / ◐ 一部上書き / ✓ 有効 / ? 未解釈 / · Tcl

Tcl 変数 (SDC 評価後の値): `SDC_MODE = func`

## design/ip/SDC_DEMO/sdc/clocks.sdc

| 行 | 状態 | 記述 | 理由・関係 |
|---:|---|---|---|
| 12 | ✓ 有効 | `create_clock -name CLK_SYS -period $SYS_PERIOD [get_ports clk_sys]` | CLK_SYS: primary, period 5 ns, waveform {0 2.5}<br>clocks 9 register(s): u_clkdiv/cnt_reg, u_clkdiv/clk_q_reg, u_core/mac_en_reg, u_core/tgl_q_reg, u_core/rx_q_reg ... (+4)<br>reference of the I/O delays of cfg_mode, din, din_vld, dout, dout_vld, rst_n ... (+1)<br>uncertainty setup 0.2 ns; uncertainty hold 0.05 ns; source latency 0.5 ns; transition 0.1 ns |
| 13 | ✓ 有効 | `create_clock -name CLK_EXT -period 30.0 -waveform {0 15} [get_ports clk_ext]` | CLK_EXT: primary, period 30 ns, waveform {0 15}<br>clocks 3 register(s): u_rx_if/rx_data_reg, u_rx_if/rx_tgl_reg, u_rx_if/ext_ack_reg<br>reference of the I/O delays of ext_ack, ext_din, ext_vld<br>uncertainty setup 0.3 ns; uncertainty hold 0.3 ns; transition 0.1 ns |
| 16 | ✓ 有効 | `create_generated_clock -name CLK_DIV2 -source [get_ports clk_sys] -divide_by ...` | CLK_DIV2: generated from CLK_SYS / 2, period 10 ns, waveform {0 5}<br>clocks 2 register(s): u_slow_ctrl/coef_q_reg, u_slow_ctrl/slow_out_reg<br>uncertainty setup 0.2 ns; uncertainty hold 0.05 ns; transition 0.1 ns |
| 20 | ✓ 有効 | `create_clock -name VCLK_SLOW -period 10.0` | VCLK_SLOW: virtual, period 10 ns, waveform {0 5}<br>reference of the I/O delays of slow_out<br>transition 0.1 ns |
| 22 | ✓ 有効 | `set_clock_uncertainty -setup 0.20 [get_clocks {CLK_SYS CLK_DIV2}]` | uncertainty setup 0.2 ns on CLK_SYS<br>uncertainty setup 0.2 ns on CLK_DIV2 |
| 23 | ✓ 有効 | `set_clock_uncertainty -hold 0.05 [get_clocks {CLK_SYS CLK_DIV2}]` | uncertainty hold 0.05 ns on CLK_SYS<br>uncertainty hold 0.05 ns on CLK_DIV2 |
| 24 | ✓ 有効 | `set_clock_uncertainty 0.30 [get_clocks CLK_EXT]` | uncertainty setup 0.3 ns on CLK_EXT<br>uncertainty hold 0.3 ns on CLK_EXT |
| 25 | ✓ 有効 | `set_clock_latency -source 0.5 [get_clocks CLK_SYS]` | latency source 0.5 ns on CLK_SYS |
| 26 | ✓ 有効 | `set_clock_transition 0.10 [all_clocks]` | transition 0.1 ns on CLK_SYS<br>transition 0.1 ns on CLK_EXT<br>transition 0.1 ns on CLK_DIV2<br>transition 0.1 ns on VCLK_SLOW |
| 29 | ✓ 有効 | `set_clock_groups -asynchronous -name ASYNC_EXT -group [get_clocks CLK_EXT] -g...` | asynchronous groups: {CLK_EXT} \| {CLK_SYS CLK_DIV2}<br>cuts 5 path(s): CLK_EXT -&gt; CLK_SYS (2), CLK_SYS -&gt; CLK_EXT (3)<br>takes precedence over MCP 3 at exceptions.sdc:20 on 2 check(s)<br>makes FP at exceptions.sdc:8 redundant on 6 check(s) (both cut the path)<br>overrides exceptions.sdc:20<br>makes redundant exceptions.sdc:8 |

## design/ip/SDC_DEMO/sdc/io.sdc

| 行 | 状態 | 記述 | 理由・関係 |
|---:|---|---|---|
| 8 | ◐ 一部上書き | `set_input_delay -max 1.5 -clock CLK_SYS $data_in` | input delay 1.5/0.5 @CLK_SYS on rst_n, test_mode, cfg_mode, din, din_vld<br>ext_din: removed by io.sdc:11 (no -add_delay, other clock / edge)<br>ext_vld: removed by io.sdc:11 (no -add_delay, other clock / edge)<br>replaced by line 11 |
| 9 | ◐ 一部上書き | `set_input_delay -min 0.5 -clock CLK_SYS $data_in` | input delay 1.5/0.5 @CLK_SYS on rst_n, test_mode, cfg_mode, din, din_vld<br>ext_din: removed by io.sdc:11 (no -add_delay, other clock / edge)<br>ext_vld: removed by io.sdc:11 (no -add_delay, other clock / edge)<br>replaced by line 11 |
| 11 | ✓ 有効 | `set_input_delay -max 6.0 -clock CLK_EXT [get_ports {ext_din* ext_vld}]` | input delay 6/1 @CLK_EXT on ext_din, ext_vld<br>replaces line 8<br>replaces line 9 |
| 12 | ✓ 有効 | `set_input_delay -min 1.0 -clock CLK_EXT [get_ports {ext_din* ext_vld}]` | input delay 6/1 @CLK_EXT on ext_din, ext_vld |
| 14 | ✓ 有効 | `set_output_delay -max 1.0 -clock CLK_SYS [get_ports {dout dout_vld}]` | output delay 1/-0.2 @CLK_SYS on dout, dout_vld |
| 15 | ✓ 有効 | `set_output_delay -min -0.2 -clock CLK_SYS [get_ports {dout dout_vld}]` | output delay 1/-0.2 @CLK_SYS on dout, dout_vld |
| 16 | ✓ 有効 | `set_output_delay 2.0 -clock CLK_EXT [get_ports ext_ack]` | output delay 2 @CLK_EXT on ext_ack |
| 17 | ✓ 有効 | `set_output_delay 3.0 -clock VCLK_SLOW [get_ports slow_out]` | output delay 3 @VCLK_SLOW on slow_out |
| 18 | ∅ 効果なし | `set_output_delay 1.0 -clock CLK_SYS [get_ports d_out]` | get_ports d_out matched nothing |
| 21 | ✓ 有効 | `set_load 0.05 [all_outputs]` | sets load on 6 object(s) |
| 22 | ✓ 有効 | `set_driving_cell -lib_cell BUFX2 $data_in` | sets driving_cell on 7 object(s) |

## design/ip/SDC_DEMO/sdc/exceptions.sdc

| 行 | 状態 | 記述 | 理由・関係 |
|---:|---|---|---|
| 5 | ✓ 有効 | `set_case_analysis 0 [get_ports test_mode]` | test_mode = 0; propagates to u_core/test_mode<br>disables 2 path(s): din -&gt; u_core/dout_q_reg, test_mode -&gt; u_core/dout_q_reg |
| 8 | ✓ 有効 | `set_false_path -from [get_ports rst_n]` | cuts 11 setup check(s), 11 hold check(s): rst_n -&gt; u_clkdiv/clk_q_reg, u_clkdiv/cnt_reg, u_core/dout_q_reg, u_core/mac_en_reg ... (+7)<br>6 check(s) already cut by set_clock_groups ASYNC_EXT (clocks.sdc:29): rst_n -&gt; u_rx_if/ext_ack_reg, rst_n -&gt; u_rx_if/rx_data_reg, rst_n -&gt; u_rx_if/rx_tgl_reg<br>redundant with clocks.sdc:29 |
| 9 | ✓ 有効 | `set_false_path -from [get_ports cfg_mode]` | cuts 2 setup check(s), 2 hold check(s): cfg_mode -&gt; led, u_slow_ctrl/coef_q_reg<br>overrides line 10<br>overrides line 17 |
| 10 | ✕ 上書き | `set_false_path -to [get_ports led]` | overridden on 2 check(s) by FP at exceptions.sdc:9 (more specific: -from object beats -to object): cfg_mode -&gt; led<br>overridden by line 9 |
| 13 | ✓ 有効 | `set_multicycle_path 2 -setup -to [get_cells u_core/u_mac/acc_reg*]` | sets the multicycle on 4 setup check(s): din, u_core/mac_en_reg, u_core/rx_q_reg, u_core/u_mac/acc_reg -&gt; u_core/u_mac/acc_reg<br>relationship: setup 10 ns<br>1 check(s) reset (recovery) paths cut by FP at exceptions.sdc:8: rst_n -&gt; u_core/u_mac/acc_reg |
| 14 | ✓ 有効 | `set_multicycle_path 1 -hold -to [get_cells u_core/u_mac/acc_reg*]` | sets the multicycle on 4 hold check(s): din, u_core/mac_en_reg, u_core/rx_q_reg, u_core/u_mac/acc_reg -&gt; u_core/u_mac/acc_reg<br>relationship: hold 0 ns<br>1 check(s) reset (recovery) paths cut by FP at exceptions.sdc:8: rst_n -&gt; u_core/u_mac/acc_reg |
| 17 | ◐ 一部上書き | `set_multicycle_path 2 -setup -start -from [get_clocks CLK_SYS] -to [get_clock...` | sets the multicycle on 1 setup check(s): u_core/u_mac/acc_reg -&gt; u_slow_ctrl/coef_q_reg<br>relationship: setup 10 ns<br>overridden on 1 check(s) by FP at exceptions.sdc:9 (false path has precedence over multicycle): cfg_mode -&gt; u_slow_ctrl/coef_q_reg<br>2 check(s) reset (recovery) paths cut by FP at exceptions.sdc:8: rst_n -&gt; u_slow_ctrl/coef_q_reg, rst_n -&gt; u_slow_ctrl/slow_out_reg<br>overridden by line 9 |
| 20 | ✕ 上書き | `set_multicycle_path 3 -setup -from [get_clocks CLK_EXT] -to [get_clocks CLK_SYS]` | overridden on 2 check(s) by set_clock_groups -asynchronous ASYNC_EXT (clocks.sdc:29): u_rx_if/rx_data_reg -&gt; u_core/rx_q_reg, u_rx_if/rx_tgl_reg -&gt; u_sync2/ff_reg<br>overridden by clocks.sdc:29 |
| 23 | ⊘ 未実行 | `set_case_analysis 1 [get_ports test_mode]` | branch not taken: condition {$SDC_MODE eq "scan"} of the if on line 22 was false (SDC_MODE = func) |
| 24 | ⊘ 未実行 | `set_false_path -from [get_ports din] -to [get_ports dout]` | branch not taken: condition {$SDC_MODE eq "scan"} of the if on line 22 was false (SDC_MODE = func) |

