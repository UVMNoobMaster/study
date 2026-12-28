# SDC の例

サンプルに入っている SDC 25 個の一覧と、書き方の説明です。段階とモードで読み分ける例、テストのモードを足す例、標準セルや SRAM に関係する例があります。周期や遅れの数値は、違いが分かるように決めたものです。

## どこに何があるか

| サンプル | SDC | 分け方 |
|---|---|---|
| SoC (`sample/sdc/`) | 1 個 (`soc_top.sdc`) | 分けずに、1 つのファイルに全部書く |
| 段階とモード (`sample/flow/sdc/`) | 11 個 | [モードと段階で分ける](#段階とモードで読み分ける) |
| DFT 挿入後 (`sample/dft/sdc/`) | 7 個 | [テストのモードごとに分ける](#テストのモードを足す-dft-挿入後)。通常動作の分は上の 11 個から読む |
| 標準セルと SRAM (`sample/cells/sdc/`) | 6 個 | [種類で 4 つに分け、段階の分を足す](#標準セルと-sram) |

```sh
# 1 個だけ読む
rtlsch --top soc_top sample/rtl --sdc sample/sdc/soc_top.sdc -o out/soc.html
# 段階とモードで読み分ける
rtlsch sample/flow/rtl --flow sample/flow/isp_top_flow.tcl -o out/isp.html
# テストのモードを足す (DFT 挿入後の回路)
rtlsch -F sample/dft/sim/dft.f --top isp_top --flow sample/dft/isp_dft_flow.tcl -o out/dft.html
# 種類で分けて読む
rtlsch sample/cells/rtl --flow sample/cells/cell_examples_flow.tcl -o out/cells.html
```

画面では「記述」の「SDC」を押すと本文が出ます。SDC が複数あるときは、ファイル名の前に `1/5` のように「何番目に読むか / 全部で何個か」が付き、押すとほかのファイルに切り替わります。どの段階で何を読むかは「段階」タブの表にあります。

## 書くことの 4 つの種類

| 種類 | 主なコマンド | 決めること | 値のもとになるもの | 段階で変わるか |
|---|---|---|---|---|
| global | `set_units`、`set_max_transition`、`set_max_fanout`、`set_load` | 単位、信号の傾きや負荷の上限 | セルライブラリと、その使い方の指針 | 上限の値を変えることがある |
| clock | `create_clock`、`create_generated_clock`、`set_clock_groups`、`set_clock_latency`、`set_clock_uncertainty`、`set_propagated_clock` | 周期、できる場所、互いの関係、ツリーの遅れとばらつき | クロックの構成、PLL のジッタ、クロックツリーの見込み | **変わる**。ツリーができる前は見込みの値、できたあとは実際の遅れ |
| delay | `set_input_delay`、`set_output_delay` | 周期のうち、外側の回路が使う時間 | つながる相手との時間の分け方 | 変わらない |
| exception | `set_false_path`、`set_multicycle_path`、`set_max_delay`、`set_case_analysis` | 確認しない経路、2 サイクル以上かけてよい経路、固定する端子 | RTL の動作。回路を設計した人に確かめる | 変わらない。モードでは変わる |

「図に反映」の「SDC」を押したときの切り替え (クロック、入出力遅延、例外と固定値、負荷など) も、この 4 つに対応します。

## 段階とモードで読み分ける

`sample/flow` は、共通のファイルにモードの分と段階の分を足していく形です。○ はその段階のすべてのモードで、モードの名前があるものはそのモードだけで読みます。

| ファイル | 種類 | 内容 | 論理合成 | DFT 挿入 | P&R (CTS 前) | P&R (CTS 後) | STA |
|---|---|---|---|---|---|---|---|
| `clocks.sdc` | clock | 通常動作のクロック | ○ | 通常動作 | 通常動作 | 通常動作 | 通常動作 |
| `io.sdc` | delay | 隣のブロックとの入出力 | ○ | 通常動作 | 通常動作 | 通常動作 | 通常動作 |
| `exceptions.sdc` | exception | 通常動作の例外 | ○ | 通常動作 | 通常動作 | 通常動作 | 通常動作 |
| `func.sdc` | exception | テスト用の端子を 0 に固定 | ○ | 通常動作 | 通常動作 | 通常動作 | 通常動作 |
| `scan.sdc` | clock | スキャンのクロックと固定値 |  | シフト、キャプチャ | シフト、キャプチャ | シフト、キャプチャ | シフト、キャプチャ |
| `scan_shift.sdc` | exception | `scan_en` を 1 に固定 |  | シフト | シフト | シフト | シフト |
| `scan_capture.sdc` | delay | `scan_en` を 0 に固定、テスターとの入出力 |  | キャプチャ | キャプチャ | キャプチャ | キャプチャ |
| `syn.sdc` | clock | クロックツリーの見込み (合成用の余裕を含む) | ○ | ○ |  |  |  |
| `pre_cts.sdc` | clock | クロックツリーの見込み |  |  | ○ |  |  |
| `post_cts.sdc` | clock | できたツリーの遅れ |  |  |  | ○ |  |
| `signoff.sdc` | clock | できたツリーの遅れと、サインオフの余裕 |  |  |  |  | ○ |

どの段階で何を読むかは、定義ファイル `isp_top_flow.tcl` に書いてあります。論理合成の分は次のとおりです (ほかの段階と書き方は [`README.md`](../README.md) の 2.5)。

```tcl
# 論理合成: クロックは理想。スキューの見込みと余裕を uncertainty に入れる
stage syn {論理合成} {
  tool Genus
  upf  $upf/isp_top.upf
  mode func {
    sdc $sdc/clocks.sdc $sdc/io.sdc $sdc/exceptions.sdc $sdc/func.sdc
    sdc $sdc/syn.sdc
  }
}
```

### モードで変わるもの

| モード | クロック | 固定する端子 | 入出力の遅延 | 例外 |
|---|---|---|---|---|
| 通常動作 | `clk_ref` 25 MHz、PLL が作る `clk_sys` 400 MHz | `test_mode` = 0、`scan_en` = 0 | 隣のブロックとの間 | リセット、PLL の `lock`、2 サイクルの経路 |
| スキャンシフト | `clk_test` 50 MHz | `test_mode` = 1、`scan_en` = 1 | なし (スキャンの端子は DFT 挿入でできる) | リセット |
| スキャンキャプチャ | `clk_test` 50 MHz | `test_mode` = 1、`scan_en` = 0 | テスターとの間 | リセット |

同じ回路でも、通常動作とスキャンでは次のように変わります (どちらも STA の段階)。`test_mode` の固定値に合わせて、`clk_sys` に通るクロックが 400 MHz から 50 MHz に変わります。

![通常動作のモード](isp_top_func.svg)

![スキャンシフトのモード](isp_top_scan.svg)

#### 通常動作

```tcl
# clocks.sdc : clocks of the normal operation (all stages)
create_clock -name clk_ref -period 40.0 [get_ports clk_ref]
# the PLL makes 400 MHz of 25 MHz
create_generated_clock -name clk_sys -source [get_ports clk_ref] -multiply_by 16 \
  [get_pins u_clk_rst_ctrl/u_pll_ip/clk_out]
# clock of the blocks around this one. It enters nowhere (virtual clock), only
# the input and output delays refer to it
create_clock -name vclk_io -period 2.5
```

- PLL の出力には `create_generated_clock` を書きます。周期は 40 ns ÷ 16 = 2.5 ns と計算されます
- `vclk_io` は、設計の中のどこにも入らない**仮想クロック**です。入出力の遅延は、これに対して書きます。`clk_sys` に対して書くと、クロックツリーができたあとは中のクロックだけがツリーの分遅れるため、入力は甘く、出力は厳しく見えてしまいます

```tcl
# io.sdc : what the blocks around take of the period of 2.5 ns (all stages)
set stream_in  [get_ports {s_axis_tvalid s_axis_tdata[*] s_axis_tlast m_axis_tready}]
set stream_out [get_ports {m_axis_tvalid m_axis_tdata[*] m_axis_tlast s_axis_tready}]
set apb_in     [get_ports {s_apb_psel s_apb_penable s_apb_pwrite s_apb_paddr[*] s_apb_pwdata[*]}]
set apb_out    [get_ports {s_apb_prdata[*] s_apb_pready s_apb_pslverr}]

set_input_delay  -clock vclk_io -max 1.00 $stream_in
set_input_delay  -clock vclk_io -min 0.10 $stream_in
set_output_delay -clock vclk_io -max 0.75 $stream_out
set_output_delay -clock vclk_io -min 0.00 $stream_out
set_input_delay  -clock vclk_io -max 1.25 $apb_in
set_input_delay  -clock vclk_io -min 0.10 $apb_in
set_output_delay -clock vclk_io -max 1.25 $apb_out
set_output_delay -clock vclk_io -min 0.00 $apb_out
```

- `-max` は setup、`-min` は hold の確認に使います。`-max 1.00` は、2.5 ns のうち 1.00 ns を外側が使い、中で使えるのは残りの 1.50 ns という意味です ([波形](#delay))

```tcl
# exceptions.sdc : paths of the normal operation that need not be fast (all stages)
set_false_path -from [get_ports rst_ext_n]
# lock changes once, and a synchronizer takes it. No path starts at an output of
# a macro, so it is named with -through
set_false_path -through [get_pins u_clk_rst_ctrl/u_pll_ip/lock]
# the coefficient is written while no picture runs. The second line takes the
# check of hold back to where it was
set_multicycle_path 2 -setup -from [get_cells u_isp_csr/coef_q_reg*]
set_multicycle_path 1 -hold  -from [get_cells u_isp_csr/coef_q_reg*]
```

- `-from` に書けるのは、入力ポート、クロック、FF やラッチです。マクロやブロックの出力ピンは経路の始点にならないので、`-through` に書きます
- `set_multicycle_path 2 -setup` だけを書くと、hold の確認も 1 サイクル後ろへずれ、変化が 1 サイクル以上遅れることを求めてしまいます。`-hold 1` で元の位置に戻します

![2 サイクルの経路](sdc_wave.svg)

`coef_q` の新しい値が、受ける側の FF に届いてよい時期です。setup の行が 1 の間に届けばよく、hold の行が 1 の間は届いてはいけません。`-hold 1` を書くと、届いてはいけない期間が無くなります (クロックの立ち上がり直後の hold 時間だけが残ります)。

```wavedrom
{"signal":[
  {"name":"clk_sys","wave":"p......"}
 ,{"name":"coef_q","wave":"=.=....","data":["前の値","新しい値"]}
 ,{"name":"setup: -setup 2","wave":"0.1.0.."}
 ,{"name":"hold: -setup 2 だけ","wave":"0.10..."}
 ,{"name":"hold: -hold 1 も書く","wave":"0......"}
 ],"config":{"hscale":1.5}}
```

```tcl
# func.sdc : pins of the test in the normal operation
set_case_analysis 0 [get_ports test_mode]
set_case_analysis 0 [get_ports scan_en]
```

#### スキャン

```tcl
# scan.sdc : clocks of the scan test, 50 MHz, for shift and capture
create_clock -name clk_test -period 20.0 [get_ports clk_test]
# clock of the tester, which drives the inputs and reads the outputs (virtual clock)
create_clock -name vclk_io -period 20.0
set_case_analysis 1 [get_ports test_mode]
set_false_path -from [get_ports rst_ext_n]
```

```tcl
# scan_shift.sdc : the chains are shifted. Their ports come with the DFT insertion
set_case_analysis 1 [get_ports scan_en]
```

```tcl
# scan_capture.sdc : one pulse of the clock takes the answer of the logic. The
# exceptions of the normal operation are not read here: every path has one cycle
set_case_analysis 0 [get_ports scan_en]
# the tester changes the inputs 5 ns after the edge of the clock, and reads the
# outputs 5 ns before the next one
set not_data [get_ports {clk_ref clk_test rst_ext_n test_mode scan_en}]
set data_in  [remove_from_collection [all_inputs] $not_data]
set_input_delay  -clock vclk_io 5.0 $data_in
set_output_delay -clock vclk_io 5.0 [all_outputs]
```

- `exceptions.sdc` は読みません。答えを取り込むクロックは 1 回なので、どの経路も 1 サイクルで見ます。通常動作で 2 サイクル (5 ns) かかる経路も、50 MHz の 20 ns には収まります
- 実際の速度で取り込むテスト (at-speed) をするときは、false path と multicycle path を ATPG にも伝える必要があります。その SDC の例は[次の章](#テストのモードを足す-dft-挿入後)にあります

### 段階で変わるもの

主に変わるのは、クロックツリーに関係する値です。ツリーができる前は遅れとスキューを見込みで入れ、できたあとは実際の遅れを使って、`set_clock_uncertainty` からスキューの分を除きます。

| | 論理合成と DFT 挿入 (`syn.sdc`) | P&R、CTS の前 (`pre_cts.sdc`) | P&R、CTS の後 (`post_cts.sdc`) | STA (`signoff.sdc`) |
|---|---|---|---|---|
| 実際のクロックの遅れ | 0.50 ns と見込む | 0.50 ns と見込む | ツリーから計算 | ツリーから計算 |
| 仮想クロックの遅れ | 0.50 ns | 0.50 ns | 0.50 ns | 0.47 ns |
| ばらつき (setup) | 0.35 ns | 0.25 ns | 0.12 ns | 0.08 ns |
| ばらつき (hold) | 0.05 ns | 0.05 ns | 0.05 ns | 0.03 ns |
| クロックの傾き | 0.08 ns | なし | なし | なし |
| 信号の傾きの上限 | 0.25 ns | 0.20 ns | 0.20 ns | 0.20 ns |
| 遅延の補正 (derate) | なし | なし | なし | 1.04 / 0.96 |

```tcl
# syn.sdc : only for the synthesis. The clock tree does not exist yet, so its
# delay and skew are estimated, with a margin for what the P&R adds.
set_clock_latency     0.50 [all_clocks]
set_clock_uncertainty -setup 0.35 [all_clocks]
set_clock_uncertainty -hold  0.05 [all_clocks]
set_clock_transition  0.08 [get_clocks clk_*]
set_max_transition 0.25 [current_design]
set_max_fanout     24   [current_design]
```

```tcl
# pre_cts.sdc : P&R before the clock tree. The skew is still an estimate.
set_clock_latency     0.50 [all_clocks]
set_clock_uncertainty -setup 0.25 [all_clocks]
set_clock_uncertainty -hold  0.05 [all_clocks]
set_max_transition 0.20 [current_design]
```

```tcl
# post_cts.sdc : P&R with the clock tree. Delay and skew come from the tree,
# the uncertainty only holds jitter and a margin.
set_propagated_clock [get_clocks clk_*]
# a virtual clock has no tree. It keeps the delay that was planned
set_clock_latency 0.50 [get_clocks vclk_io]
set_clock_uncertainty -setup 0.12 [all_clocks]
set_clock_uncertainty -hold  0.05 [all_clocks]
set_max_transition 0.20 [current_design]
```

```tcl
# signoff.sdc : STA with extracted wires
set_propagated_clock [get_clocks clk_*]
# mean delay of the clock tree that the P&R has built
set_clock_latency 0.47 [get_clocks vclk_io]
set_clock_uncertainty -setup 0.08 [all_clocks]
set_clock_uncertainty -hold  0.03 [all_clocks]
set_max_transition 0.20 [current_design]
set_timing_derate -late  1.04
set_timing_derate -early 0.96
```

- 仮想クロックにはツリーが無いので、`set_propagated_clock` の対象から外し、遅れを `set_clock_latency` で与えます
- クロックゲートまでの遅れは、この例では省いています。書き方は[標準セルと SRAM](#clock) にあります

P&R の 2 つの段階は、Innovus の MMMC ファイルからそのまま読みます。モードごとの SDC は、`create_constraint_mode` に並んでいます。

```tcl
create_constraint_mode -name func \
  -sdc_files [list $sdc/clocks.sdc $sdc/io.sdc $sdc/exceptions.sdc $sdc/func.sdc $sdc/pre_cts.sdc]
create_constraint_mode -name scan_shift \
  -sdc_files [list $sdc/scan.sdc $sdc/scan_shift.sdc $sdc/pre_cts.sdc]
create_constraint_mode -name scan_capture \
  -sdc_files [list $sdc/scan.sdc $sdc/scan_capture.sdc $sdc/pre_cts.sdc]
```

CTS のあとは、`innovus/post_cts.tcl` の `update_constraint_mode` で `post_cts.sdc` に替えます。

## テストのモードを足す (DFT 挿入後)

`sample/dft` は、同じ回路に JTAG、SRAM の BIST、圧縮したスキャンチェーン、実速度のテストのためのクロック制御を入れたものです ([`isp_top_dft.md`](../sample/dft/doc/isp_top_dft.md))。テストの種類ごとにモードを分け、通常動作の SDC は `sample/flow/sdc` のものをそのまま使います。

| ファイル | 種類 | 内容 | 通常動作 | スキャンシフト | 低速キャプチャ | 実速度キャプチャ | SRAM の BIST |
|---|---|---|---|---|---|---|---|
| `func_dft.sdc` | exception | テスト用の端子を全部 0 に固定 | ○ |  |  |  |  |
| `jtag.sdc` | clock、delay | JTAG のクロックと端子 |  | ○ | ○ | ○ | ○ |
| `scan_clock.sdc` | clock、exception | スキャンのクロックと、テストへの切り替え |  | ○ | ○ |  |  |
| `scan_shift.sdc` | exception、delay | `scan_en` を 1 に固定、スキャンデータの端子 |  | ○ |  |  |  |
| `scan_capture.sdc` | exception、delay | `scan_en` を 0 に固定、低速のキャプチャ |  |  | ○ |  |  |
| `scan_fast.sdc` | exception | PLL の 2 発で行うキャプチャ |  |  |  | ○ |  |
| `mbist.sdc` | exception | BIST が動いている状態 |  |  |  |  | ○ |
| `../flow/sdc/clocks.sdc` | clock | 通常動作のクロック | ○ |  |  | ○ | ○ |
| `../flow/sdc/io.sdc` | delay | 隣のブロックとの入出力 | ○ |  |  |  |  |
| `../flow/sdc/exceptions.sdc` | exception | 通常動作の例外 | ○ |  |  | ○ | ○ |
| `../flow/sdc/syn.sdc` | clock | クロックツリーの見込み (STA では `signoff.sdc`) | ○ | ○ | ○ | ○ | ○ |

| モード | `test_mode` | `scan_en` | `pad_mode` | 動くクロック |
|---|---|---|---|---|
| 通常動作 | 0 | 0 | 0 | PLL 400 MHz |
| スキャンシフト | 1 | 1 | 1 | `clk_test` 50 MHz、`clk_tck` 10 MHz |
| 低速キャプチャ | 1 | 0 | 1 | `clk_test` 50 MHz、`clk_tck` 10 MHz |
| 実速度キャプチャ | 1 | 0 | 1 | PLL 400 MHz、`clk_tck` 10 MHz |
| SRAM の BIST | 0 | 0 | 0 | PLL 400 MHz、`clk_tck` 10 MHz |

rtlsch は、このモードによる違いから、テスト用の信号を見つけます ([`dft.md`](dft.md))。`pad_mode` のように、名前ではテスト用と分からないものも見つかります。

### 通常動作で止める端子

```tcl
# func_dft.sdc : pins of the test in the normal operation, after the DFT insertion
set_case_analysis 0 [get_ports {test_mode scan_en pad_mode}]
# the JTAG is held in reset, so that all settings of the test are 0, too
set_case_analysis 0 [get_ports {trst_n tck tms tdi}]
```

- DFT 挿入で増えた端子を、すべて止めます。JTAG をリセットしたままにすると、テストの設定 (`mbist_run`、`fast_capture`、`chain_mask`) も 0 のままです

### どのテストでも読む SDC

```tcl
# jtag.sdc : clock and pins of the JTAG, 10 MHz (every mode of the test, because
# the settings of the test come through it)
create_clock -name clk_tck -period 100.0 [get_ports tck]
# the tester changes tms and tdi 5 ns after the falling edge, and reads tdo 20 ns
# before the rising one. The period is so long that the delay of the clock tree
# hardly counts, so a virtual clock is not needed here
set_input_delay  -clock clk_tck -clock_fall 5.0 [get_ports {tms tdi}]
set_output_delay -clock clk_tck 20.0 [get_ports {tdo tdo_en}]
set_false_path -from [get_ports trst_n]
```

- `tms` と `tdi` は、テスターが `tck` の立下りで変え、回路が立上りで受けます。使えるのは周期の半分なので、`-clock_fall` を付けて書きます

### スキャンの SDC

```tcl
# scan_clock.sdc : clock of the scan test, 50 MHz, for shift and slow capture
create_clock -name clk_test -period 20.0 [get_ports clk_test]
# clock of the tester, which drives the inputs and reads the outputs (virtual clock)
create_clock -name vclk_io -period 20.0
set_case_analysis 1 [get_ports {test_mode pad_mode}]
set_false_path -from [get_ports rst_ext_n]
# the settings do not change while a pattern runs
set_clock_groups -asynchronous -group [get_clocks clk_tck] -group [get_clocks {clk_test vclk_io}]
```

```tcl
# scan_shift.sdc : the chains are shifted through the decompressor and the
# compactor. Their channels share two pins with the picture
set_case_analysis 1 [get_ports scan_en]
# the tester changes the input 5 ns after the edge of the clock, and reads the
# output 5 ns before the next one
set_input_delay  -clock vclk_io 5.0 [get_ports s_axis_tlast]
set_output_delay -clock vclk_io 5.0 [get_ports m_axis_tlast]
```

- スキャンデータは、画素の `tlast` と端子を共用しています。そのため `s_axis_tlast` と `m_axis_tlast` には、通常動作 (`io.sdc`) とシフトの両方で、別の値の遅延が付きます

```tcl
# scan_capture.sdc : one pulse of the slow clock takes the answer of the logic
# (stuck-at patterns). Every path has one cycle
set_case_analysis 0 [get_ports scan_en]
set_case_analysis 0 [get_pins u_test_data_reg/fast_capture]
set not_data [get_ports {clk_ref clk_test rst_ext_n test_mode scan_en pad_mode tck tms trst_n tdi}]
set_input_delay  -clock vclk_io 5.0 [remove_from_collection [all_inputs] $not_data]
set_output_delay -clock vclk_io 5.0 [remove_from_collection [all_outputs] [get_ports {tdo tdo_en}]]
```

```tcl
# scan_fast.sdc : two pulses of the PLL launch and capture (transition patterns).
# Read after clocks.sdc and exceptions.sdc of the normal operation
set_case_analysis 1 [get_ports {test_mode pad_mode}]
set_case_analysis 0 [get_ports scan_en]
set_case_analysis 1 [get_pins u_test_data_reg/fast_capture]
# the pins of the chip stand still during the two pulses
set not_data [get_ports {clk_ref clk_test rst_ext_n test_mode scan_en pad_mode tck tms trst_n tdi}]
set_false_path -from [remove_from_collection [all_inputs] $not_data]
set_false_path -to   [remove_from_collection [all_outputs] [get_ports {tdo tdo_en}]]
set_clock_groups -asynchronous -group [get_clocks clk_tck] -group [get_clocks {clk_ref clk_sys vclk_io}]
```

- クロックは通常動作と同じ 400 MHz です。`clocks.sdc` と `exceptions.sdc` を先に読み、固定値だけをテスト用にします
- 2 サイクルかけてよい経路 (`coef_q`) も、通常動作のまま残します。1 サイクルでは間に合わない経路なので、ATPG にも同じ例外を渡し、その経路で受けた値は見ないようにします

### BIST の SDC

```tcl
# mbist.sdc : the BIST tests the SRAM with the clock of the PLL. Read after
# clocks.sdc and exceptions.sdc of the normal operation
set_case_analysis 0 [get_ports {test_mode scan_en pad_mode}]
set_case_analysis 1 [get_pins u_mbist_ctrl/bist_en]
# start and result cross to the JTAG: a synchronizer takes the start, and the
# result stands still when it is read
set_clock_groups -asynchronous -group [get_clocks clk_tck] -group [get_clocks {clk_ref clk_sys vclk_io}]
```

- `bist_en` を 1 に固定すると、SRAM の入力が BIST の側に切り替わった状態で確認できます

定義ファイルの DFT 挿入の段階は、次のとおりです。

```tcl
# DFT 挿入: クロックツリーはまだ無いので、クロックは理想とし、余裕を見込む
stage dft {DFT 挿入} {
  tool Genus
  upf  ../flow/upf/isp_top.upf
  # DFT ツールの設定。テスト用のピンを指定するコマンドを読む
  source genus/dft_setup.tcl
  sdc -mode func         $func/clocks.sdc $func/io.sdc $func/exceptions.sdc $sdc/func_dft.sdc $func/syn.sdc
  sdc -mode scan_shift   $sdc/jtag.sdc $sdc/scan_clock.sdc $sdc/scan_shift.sdc $func/syn.sdc
  sdc -mode scan_capture $sdc/jtag.sdc $sdc/scan_clock.sdc $sdc/scan_capture.sdc $func/syn.sdc
  sdc -mode scan_fast    $sdc/jtag.sdc $func/clocks.sdc $func/exceptions.sdc $sdc/scan_fast.sdc $func/syn.sdc
  sdc -mode mbist        $sdc/jtag.sdc $func/clocks.sdc $func/exceptions.sdc $sdc/mbist.sdc $func/syn.sdc
}
```

## 標準セルと SRAM

`sample/cells` は、全段階で読む SDC を種類ごとに 4 つに分け、段階の分 (`syn.sdc` か `sta.sdc`) を最後に足す形です。RTL とラッパーの書き方は [`cells.md`](cells.md) にあります。

```tcl
# 全段階で読む SDC。種類ごとに 4 つに分けてある
sdc sdc/global.sdc sdc/clock.sdc sdc/delay.sdc sdc/exception.sdc

# クロックツリーの前と後で変わる値だけを、段階ごとに足す
stage syn {論理合成} {
  tool Genus
  sdc  sdc/syn.sdc
}
stage sta {STA} {
  tool Tempus
  sdc  sdc/sta.sdc
}
```

| 例 | SDC に書くこと | 書かなくてよいこと |
|---|---|---|
| クロックゲート (`EX_ICG_X4`) | CTS の前だけ、`CK` までの遅れ | イネーブルの setup と hold (ライブラリにある)、出力の `create_generated_clock` |
| クロックの切り替え (`EX_CKMUX2_X4`) | 2 つのクロックが同時には使われないこと。モードを分けるなら `set_case_analysis` | 出力の `create_generated_clock` (切り替える前に FF が無いとき) |
| クロックバッファ (`EX_CKBUF_X8`) | なし | クロックはそのまま通る |
| 同期化 (`EX_SYNC2_X1`) | 1 段目の `D` までの false path | 1 段目と 2 段目の間 (1 つのセルの中にある) |
| SRAM (`EX_SRAM_1RW_1024X32`) | なし | setup、hold、クロックから `Q` までの遅れ (ライブラリにある) |
| 予備のゲート (`EX_NAND2_X1`) | なし | 消さない指定は SDC ではなく、合成のスクリプトに書く (`set_dont_touch` など) |

![SDC を反映した図](cells_sdc.svg)

編集用は `cells_sdc.drawio` です。破線と `⟨FP⟩` が確認しない経路、`⟨in 0.1〜1 ns @vclk_io⟩` が外側の使う時間です。`EX_SYNC2_X1` の `D` は RTL の図には無いので、ラッパー `u_sync_bits` の端子 `d` に示しています。「`SYNTHESIS ...` の RTL」をチェックすると、セルのピンそのものに出ます。

### global

```tcl
# global.sdc : units, and limits of the whole block
set_units -time ns -capacitance pF
set_max_transition 0.25 [current_design]
set_max_fanout     24   [current_design]
set_load 0.02 [all_outputs]
```

### clock

```tcl
# clock.sdc : clocks
create_clock -name clk_ref  -period 2.5  [get_ports clk_ref]
create_clock -name clk_test -period 20.0 [get_ports clk_test]
# clock of the blocks around this one. It enters nowhere (virtual clock), only
# the input and output delays refer to it
create_clock -name vclk_io -period 2.5

# EX_CKMUX2_X4: both clocks reach the registers behind it, but never at the same
# time. Paths from one to the other do not exist
set_clock_groups -logically_exclusive \
  -group {clk_ref vclk_io} \
  -group {clk_test}
```

- 切り替えたあとの FF には、2 つのクロックがどちらも届きます。`set_clock_groups -logically_exclusive` で、片方からもう片方への経路は無いと伝えます。切り替える前の `clk_ref` と `clk_test` で動く FF が互いにつながっているときは、この書き方だとその経路も見なくなるため、切り替えの出力に `create_generated_clock` を 2 つ作って、そちらを組にします

論理合成だけで読む `syn.sdc`:

```tcl
# syn.sdc : before the clock tree exists. Its delay and skew are estimated
set_clock_latency 0.50 [all_clocks]
# EX_ICG_X4 sits in the middle of the tree. The clock gets there earlier than to
# the registers, and its enable has less time
set_clock_latency 0.25 [get_pins u_clk_gate/u_ex_icg_x4/CK]
# a delay at a pin also holds for what is behind it: the SRAM gets 0.50 again
set_clock_latency 0.50 [get_pins u_clk_gate/u_ex_icg_x4/GCK]
set_clock_uncertainty -setup 0.30 [all_clocks]
set_clock_uncertainty -hold  0.05 [all_clocks]
```

- クロックゲートはツリーの途中にあるので、クロックは FF より先に着きます。その分だけ、イネーブルに使える時間が短くなります
- ピンに書いた遅れは、その先にある FF や SRAM にも引き継がれます。出力の `GCK` で 0.50 に戻さないと、SRAM まで 0.25 になります

![クロックゲートのイネーブル](sdc_wave2.svg)

```wavedrom
{"signal":[
  {"name":"クロックの入口","wave":"l.h....l....h....l...."}
 ,{"name":"FF のクロック (0.50)","wave":"l...h....l....h....l.."}
 ,{"name":"u_ex_icg_x4/CK (0.25)","wave":"l..h....l....h....l..."}
 ,{"name":"mem_en","wave":"=.......=.............","data":["前の値","今の値"]}
 ,{"node":"....A...B....C"}
 ,{"node":"........D.....E"}
 ],"edge":["A<->B 外側 1.00 ns", "B<->C イネーブルは 1.25 ns", "D<->E FF に届く信号なら 1.50 ns"],"config":{"hscale":1}}
```

STA で読む `sta.sdc` では、どれもツリーから計算されるので、クロックゲートの行は要りません。

```tcl
# sta.sdc : with the clock tree. Delay and skew come from the tree
set_propagated_clock [get_clocks {clk_ref clk_test}]
# a virtual clock has no tree. It gets the mean delay of the real one
set_clock_latency 0.47 [get_clocks vclk_io]
set_clock_uncertainty -setup 0.08 [all_clocks]
set_clock_uncertainty -hold  0.03 [all_clocks]
set_timing_derate -late  1.04
set_timing_derate -early 0.96
```

### delay

```tcl
# delay.sdc : what the blocks around take of the period of 2.5 ns
set mem_in  [get_ports {mem_en mem_ce mem_we mem_addr[*] mem_wdata[*]}]
set reg_in  [get_ports {reg_we reg_waddr[*] reg_wdata[*] reg_raddr[*] trace_we trace_addr[*]}]
set all_out [get_ports {mem_rdata[*] reg_rdata[*] trace_rdata[*] mode[*]}]

set_input_delay  -clock vclk_io -max 1.00 $mem_in
set_input_delay  -clock vclk_io -min 0.10 $mem_in
set_input_delay  -clock vclk_io -max 0.75 $reg_in
set_input_delay  -clock vclk_io -min 0.10 $reg_in
set_output_delay -clock vclk_io -max 0.75 $all_out
set_output_delay -clock vclk_io -min 0.00 $all_out
```

![入出力の遅延](sdc_wave3.svg)

```wavedrom
{"signal":[
  {"name":"vclk_io (外側)","wave":"l.h....l....h....l..."}
 ,{"name":"mem_addr[*] (入力)","wave":"=.....=.........=....","data":["前の値","今の値","次の値"]}
 ,{"node":"..A...B.....C"}
 ,{"name":"mem_rdata[*] (出力)","wave":"=........=.........=.","data":["前の値","今の値","次"]}
 ,{"node":"..D......E..F"}
 ],"edge":["A<->B 外側 1.00 ns", "B<->C 中で使える 1.50 ns", "D<->E 中で使える 1.75 ns", "E<->F 外側 0.75 ns"],"config":{"hscale":1}}
```

入力は、外側が 1.00 ns 使ったあとに届くので、中で使えるのは次の立ち上がりまでの 1.50 ns です。出力は、外側に 0.75 ns 残すために、1.75 ns までに出します。

### exception

```tcl
# exception.sdc : paths that are not checked
# EX_SYNC2_X1: a signal of an unknown clock arrives at D. The wrapper gives the
# cell a fixed name, so one line finds all of them
set_false_path -to [get_pins -hierarchical *u_ex_sync2_x1/D]
# reset, and inputs that stand still while the block works
set_false_path -from [get_ports {rst_n test_mode scan_en}]
```

- ラッパーの中のセルの名前をそろえておくと、`-hierarchical` と `*` で一度に指せます。広すぎるパターンはほかの経路まで外してしまうので、セルの種類が分かる名前にします
- 同期化で外すのは、1 段目の `D` までだけです

## 書き忘れを見つける

読めない記述や書き忘れらしいものは、「制約」タブの「確認事項」に行番号付きで出ます。

| 出るもの | 例 |
|---|---|
| 設計に見つからない名前 | 名前の書き間違い、合成で名前が変わったもの |
| hold の指定が無い multicycle | `set_multicycle_path 2 -setup` だけを書いた |
| 始点にならない端子を `-from` に書いた | マクロの出力ピン。`-through` に書く |
| 対応していないコマンド | ツールだけのコマンド |

## 自分の設計に使うとき

| 変えるところ | 考え方 |
|---|---|
| クロックの名前、周期、場所 | 入力ポートは `create_clock`、PLL や分周の出力は `create_generated_clock`。ピンの名前は、合成したあとのネットリストの名前で書く |
| 入出力の遅延 | 相手のブロックと、周期をどう分けるかを決めてから書く |
| クロックの遅れとばらつき | ツリーの見込みは P&R の担当者に、ジッタは PLL の担当者に聞いて決める。この例の値は使わない |
| 例外 | 1 行ごとに、なぜ見なくてよいのかをコメントに残す |
| `EX_` で始まる名前 | 架空のセルなので、使うライブラリのセルとピンの名前に替える |

`[0]` や `[*]` の付く名前は `{ }` で囲みます。囲まないと、Tcl が角括弧の中をコマンドとして実行しようとします (囲まなくても読めるようにしているツールもありますが、囲めば確実です)。

## 確認したこと、していないこと

- 確認した: rtlsch で 4 つのサンプルの全段階と全モードを読み、名前がすべて設計にあり、SDC の「確認事項」が出ない
- 確認した: コマンドとオプションの書き方が、OpenSTA の文書にある書式と合っている
- **していない**: Genus、Innovus、Tempus などの実際のツールに読ませること

## エビデンスと該当箇所

| エビデンス | 使った内容 | 該当箇所 |
|---|---|---|
| [Virtual clock (VLSI Universe)](https://vlsiuniverse.blogspot.com/2016/06/virtual-clock.html)、[Virtual Clocks (AMD UG903)](https://docs.amd.com/r/en-US/ug903-vivado-using-constraints/Virtual-Clocks) | 入出力の遅延を仮想クロックに対して書く理由と、仮想クロックの作り方 | `clocks.sdc`、`io.sdc`、`clock.sdc`、`delay.sdc` |
| [set_multicycle_path (AMD UG835)](https://docs.amd.com/r/2024.1-English/ug835-vivado-tcl-commands/set_multicycle_path) | setup を N サイクルにすると hold が N-1 サイクル動くこと、`-hold` で戻すこと | `exceptions.sdc`、確認事項 (`src/sdc.js` の pairs) |
| [OpenSTA の文書](https://github.com/parallaxsw/OpenSTA/blob/master/doc/Commands.md)、[Sdc.cc](https://github.com/parallaxsw/OpenSTA/blob/master/sdc/Sdc.cc)、[Search.cc](https://github.com/parallaxsw/OpenSTA/blob/master/search/Search.cc) | 各コマンドの書式。`-from` に書ける端子 (`isExceptionStartpoint`)。ピンに書いた遅れが、その先に引き継がれること | 全部の SDC、`exceptions.sdc`、確認事項 (`src/sdc.js` の outputs)、`cells/sdc/syn.sdc` |
| [Clock latency (Columbia University)](https://blogs.cuit.columbia.edu/p/update_clock_latency/) | CTS の前は理想クロック、あとは実際の遅れを使うこと | `syn.sdc`、`pre_cts.sdc`、`post_cts.sdc`、`signoff.sdc` |
| [ICG cells (Eternal Learning)](https://eternallearning.github.io/ICG-part2)、[ICG methodology (同)](https://eternallearning.github.io/clock-gating-methodology) | クロックゲートには FF より早くクロックが着くこと、CTS の前に遅れの値を足すこと、setup と hold はライブラリにあること | `cells/sdc/syn.sdc`、早見表 |
| [クロックの切り替え (AMD UG1387)](https://docs.amd.com/r/2022.2-English/ug1387-acap-hardware-ip-platform-dev-methodology/Overlapping-Clocks-Driven-by-a-Clock-Multiplexer) | 切り替えのあとでだけ出会うクロックに `-logically_exclusive` を使えること | `cells/sdc/clock.sdc` |
| [同期化の制約 (Intel)](https://www.intel.com/content/www/us/en/docs/programmable/683243/25-3/constraining-synchronizers-in-cdcs.html)、[名前で指す例と注意 (Intel)](https://www.intel.com/content/www/us/en/docs/programmable/683236/25-3/entity-based-sdc-on-rtl-constraints-example.html) | 1 段目までを false path にすること、`*` で全部を指すときの注意 | `cells/sdc/exception.sdc` |
| [at-speed テストの制約 (Electronic Design)](https://www.electronicdesign.com/home/article/21201283/using-timing-constraints-for-generating-at-speed-test-patterns) | 実際の速度のテストでは、ATPG にも例外を伝えること | `scan_capture.sdc` の説明、`dft/sdc/scan_fast.sdc` |
| [DATE 2005: 実速度テストのクロック生成](https://www.arxiv.org/pdf/0710.4763) | シフトはテスターの遅いクロック、キャプチャは内部の PLL のパルスで行うこと | `dft/sdc/scan_clock.sdc`、`dft/sdc/scan_fast.sdc` |
| [MMMC の例 (MacroPlacement)](https://github.com/TILOS-AI-Institute/MacroPlacement/blob/main/Flows/NanGate45/ariane133/scripts/cadence/mmmc_iSpatial_setup.tcl)、[Hammer](https://github.com/ucb-bar/hammer/blob/master/hammer/common/cadence/__init__.py) | `create_timing_condition` を使うコーナーの書き方 | `sample/flow/innovus/mmmc.tcl` |

画像の波形は、上の WaveJSON から `tools/make_waves.py` で作った SVG です (GitHub でも表示されます)。
