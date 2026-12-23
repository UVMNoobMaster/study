# SDC_DEMO: SDC Viewer (sdcview) のサンプル設計

3 つのクロックを持つ小さな設計と、その SDC (3 ファイル) です。SDC には「よくある間違い」をわざと入れてあり、sdcview でそれが見えることを確かめられます。

> Design Intent Viewer (`intentview`) の SDC Viewer (`sdcview`) 用のサンプルです。ツールの説明は [SDCVIEW.md](../../SDCVIEW.md)、パッケージ全体は [README.md](../../README.md) にあります。

| クロック | ソース | 周期 | 使う所 |
|---|---|---|---|
| CLK_SYS | ポート `clk_sys` | 5 ns (200 MHz) | CORE / MAC / SYNC2 / CLKDIV |
| CLK_DIV2 | `u_clkdiv/clk_out` (generated, CLK_SYS / 2) | 10 ns | SLOW_CTRL |
| CLK_EXT | ポート `clk_ext` | 30 ns (33 MHz)、CLK_SYS と非同期 | RX_IF |
| VCLK_SLOW | なし (virtual) | 10 ns | `slow_out` の出力ディレイの基準 |

```mermaid
flowchart LR
  clk_sys(["clk_sys<br/>CLK_SYS 5 ns"]) --> CLKDIV["CLKDIV<br/>u_clkdiv"]
  clk_sys --> CORE["CORE + MAC<br/>u_core"]
  clk_sys --> SYNC2["SYNC2<br/>u_sync2"]
  CLKDIV -->|"clk_out = CLK_DIV2 10 ns"| SLOW["SLOW_CTRL<br/>u_slow_ctrl"]
  clk_ext(["clk_ext<br/>CLK_EXT 30 ns"]) --> RX["RX_IF<br/>u_rx_if"]
  RX -->|"rx_tgl (CDC)"| SYNC2
  RX -->|"rx_data [4] (CDC)"| CORE
  SYNC2 -->|sync_tgl| CORE
  CORE -->|"coef_out [8] (fast → slow)"| SLOW
```

---

## 目次

1. [ブロック図](#1-ブロック図)
2. [端子表](#2-端子表)
3. [代表信号の動作 (WaveDrom)](#3-代表信号の動作-wavedrom)
4. [SDC](#4-sdc)
5. [シミュレーション (波形の作り直し)](#5-シミュレーション-波形の作り直し)
6. [ビューアで確認する](#6-ビューアで確認する)
7. [ドキュメントの作り直し](#7-ドキュメントの作り直し)
8. [ファイル構成](#8-ファイル構成)

---

## 1. ブロック図

sdcview が RTL と SDC から生成したブロック図です。draw.io ファイル [doc/sdc_demo_schematic.drawio](doc/sdc_demo_schematic.drawio) (ページ: `SDC_DEMO` / `CORE [u_core]`) と同じ配置を SVG にしたものです。

![SDC_DEMO block diagram](doc/svg/top.svg)

| 表示 | 意味 |
|---|---|
| 配線の色 (SVG・HTML・GUI) | クロックごとの色: CLK_SYS 緑、CLK_EXT 橙、CLK_DIV2 紫。データのバスは青、1 ビットのデータは黒 |
| モジュールの縁取り・副題 | 中のレジスタのクロック (CORE は CLK_SYS、RX_IF は CLK_EXT、SLOW_CTRL は CLK_DIV2) |
| ポートのタグ | `CLK` クロックソース、`GEN` generated clock、`IN` / `OUT` 入出力ディレイ (基準クロックの色。`OUT` が灰色の `slow_out` は virtual clock 基準)、`=0` case analysis、`FP` false path、`!` 出力ディレイなし |
| バッジ | `GEN` (generated clock の定義点がある)、`MCP` (multicycle の終点がある)、`CDC` (別ソースのクロックからのデータが入る)、`CASE` (case analysis で消えたパスがある) |

draw.io ファイルはプロジェクトの作図規則に合わせて、クロック = 緑、データパス = 青、その他 = 黒で出力しています (クロックごとの色分けは SVG・HTML・GUI のみ)。

CORE の中 (MAC は multicycle の終点):

![u_core](doc/svg/u_core.svg)

トップから下の階層まで描いた図 (`--depth 2`、draw.io は [doc/sdc_demo_schematic_depth2.drawio](doc/sdc_demo_schematic_depth2.drawio))。CORE の箱を開き、中の MAC と配線を描いています。箱の中の `clk` も CLK_SYS の色で、`rx_data` の `CDC` タグは箱の縁の内側にあります。GUI ではブロック図の上の **階層 +**、HTML レポート ([doc/sdc_demo_report.html](doc/sdc_demo_report.html)、`--depth max` で出力) では **Depth − / +** で切り替えられます。

![SDC_DEMO depth 2](doc/svg_depth2/top.svg)

---

## 2. 端子表

`sdcview pins -c sdcview.json -o doc/sdc_demo_pins.md` の出力です ([doc/sdc_demo_pins.md](doc/sdc_demo_pins.md))。「信号仕様」は RTL のポートのコメント、「クロック (SDC)」はそのポートに SDC 上どのクロックが届くか (クロック / データ / 定数)、「SDC の制約」はそのポートに掛かる制約とクロック乗り換えです。

### SDC_DEMO (top)

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 | クロック (SDC) | SDC の制約 |
|---|---|---|---|---|---|---|
| clk_sys | 入力 | system clock 200 MHz (CLK_SYS) | 1 | rise | クロック CLK_SYS | create_clock CLK_SYS: primary, period 5 ns |
| clk_ext | 入力 | external interface clock 33 MHz (CLK_EXT) | 1 | rise | クロック CLK_EXT | create_clock CLK_EXT: primary, period 30 ns |
| rst_n | 入力 | asynchronous reset, active low | 1 | low | データ (CLK_SYS) | set_input_delay 1.5/0.5 @CLK_SYS on rst_n; FP (exceptions.sdc:8): decides 22 path check(s), overridden on 6 |
| test_mode | 入力 | test mode, 0 in functional mode | 1 | high | 定数 0 | set_case_analysis 0 test_mode (constant in timing); set_input_delay 1.5/0.5 @CLK_SYS on test_mode |
| cfg_mode | 入力 | static configuration | 2 | high | データ (CLK_SYS) | set_input_delay 1.5/0.5 @CLK_SYS on cfg_mode; FP (exceptions.sdc:9): decides 4 path check(s), overridden on 0 |
| din | 入力 | input data | 8 | high | データ (CLK_SYS) | set_input_delay 1.5/0.5 @CLK_SYS on din |
| din_vld | 入力 | input data valid | 1 | high | データ (CLK_SYS) | set_input_delay 1.5/0.5 @CLK_SYS on din_vld |
| ext_din | 入力 | external data (clk_ext) | 4 | high | データ (CLK_EXT) | set_input_delay 6/1 @CLK_EXT on ext_din |
| ext_vld | 入力 | external data valid (clk_ext) | 1 | high | データ (CLK_EXT) | set_input_delay 6/1 @CLK_EXT on ext_vld |
| dout | 出力 | output data | 8 | high | データ (CLK_SYS) | set_output_delay 1/-0.2 @CLK_SYS on dout |
| dout_vld | 出力 | output data valid | 1 | high | データ (CLK_SYS) | set_output_delay 1/-0.2 @CLK_SYS on dout_vld |
| slow_out | 出力 | slow control output (CLK_DIV2) | 8 | high | データ (CLK_DIV2) | set_output_delay 3 @VCLK_SLOW on slow_out |
| ext_ack | 出力 | external acknowledge (clk_ext) | 1 | high | データ (CLK_EXT) | set_output_delay 2 @CLK_EXT on ext_ack |
| led | 出力 | status LED | 1 | high | データ (CLK_SYS) | FP (exceptions.sdc:10): decides 0 path check(s), overridden on 2 |
| dbg_out | 出力 | debug output | 1 | high | データ (CLK_SYS) | output dbg_out has timed paths but no set_output_delay |

### CLKDIV (u_clkdiv)

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 | クロック (SDC) | SDC の制約 |
|---|---|---|---|---|---|---|
| clk_in | 入力 | master clock (CLK_SYS) | 1 | rise | クロック CLK_SYS | - |
| rst_n | 入力 | asynchronous reset, active low | 1 | low | データ (CLK_SYS) | - |
| clk_out | 出力 | divided clock | 1 | rise | クロック CLK_DIV2 | create_generated_clock CLK_DIV2: generated from CLK_SYS / 2, period 10 ns |

### CORE (u_core)

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 | クロック (SDC) | SDC の制約 |
|---|---|---|---|---|---|---|
| clk | 入力 | clock (CLK_SYS) | 1 | rise | クロック CLK_SYS | - |
| rst_n | 入力 | asynchronous reset, active low | 1 | low | データ (CLK_SYS) | - |
| test_mode | 入力 | test mode (set_case_analysis 0) | 1 | high | 定数 0 | - |
| cfg_mode | 入力 | static configuration (false path) | 2 | high | データ (CLK_SYS) | - |
| din | 入力 | input data | 8 | high | データ (CLK_SYS) | - |
| din_vld | 入力 | input data valid | 1 | high | データ (CLK_SYS) | - |
| rx_data | 入力 | data from RX_IF (CLK_EXT domain) | 4 | high | データ (CLK_EXT) | clock crossing CLK_EXT -> CLK_SYS: u_rx_if/rx_data_reg -> u_core/rx_q_reg (asynchronous clocks (set_clock_groups ASYNC_EXT)) |
| sync_tgl | 入力 | toggle from SYNC2 (synchronized) | 1 | high | データ (CLK_SYS) | - |
| dout | 出力 | output data | 8 | high | データ (CLK_SYS) | - |
| dout_vld | 出力 | output data valid | 1 | high | データ (CLK_SYS) | - |
| coef_out | 出力 | coefficient to SLOW_CTRL (CLK_DIV2) | 8 | high | データ (CLK_SYS) | - |
| led | 出力 | status LED (false path) | 1 | high | データ (CLK_SYS) | - |
| dbg_out | 出力 | debug output | 1 | high | データ (CLK_SYS) | - |

### MAC (u_core/u_mac)

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 | クロック (SDC) | SDC の制約 |
|---|---|---|---|---|---|---|
| clk | 入力 | clock (CLK_SYS) | 1 | rise | クロック CLK_SYS | - |
| rst_n | 入力 | asynchronous reset, active low | 1 | low | データ (CLK_SYS) | - |
| en | 入力 | accumulate enable (every 2nd cycle) | 1 | high | データ (CLK_SYS) | - |
| a | 入力 | operand a | 8 | high | データ (CLK_SYS) | - |
| b | 入力 | operand b | 4 | high | データ (CLK_SYS) | - |
| acc | 出力 | accumulator (2-cycle path) | 8 | high | データ (CLK_SYS) | - |

### SLOW_CTRL (u_slow_ctrl)

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 | クロック (SDC) | SDC の制約 |
|---|---|---|---|---|---|---|
| clk | 入力 | clock (CLK_DIV2) | 1 | rise | クロック CLK_DIV2 | - |
| rst_n | 入力 | asynchronous reset, active low | 1 | low | データ (CLK_SYS) | - |
| coef_in | 入力 | coefficient from CORE (CLK_SYS) | 8 | high | データ (CLK_SYS) | - |
| slow_out | 出力 | filtered coefficient | 8 | high | データ (CLK_DIV2) | - |

### RX_IF (u_rx_if)

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 | クロック (SDC) | SDC の制約 |
|---|---|---|---|---|---|---|
| clk | 入力 | clock (CLK_EXT) | 1 | rise | クロック CLK_EXT | - |
| rst_n | 入力 | asynchronous reset, active low | 1 | low | データ (CLK_SYS) | clock crossing CLK_SYS -> CLK_EXT: rst_n -> u_rx_if/ext_ack_reg (asynchronous clocks (set_clock_groups ASYNC_EXT)) |
| ext_din | 入力 | external data | 4 | high | データ (CLK_EXT) | - |
| ext_vld | 入力 | external data valid | 1 | high | データ (CLK_EXT) | - |
| rx_data | 出力 | captured data (to CORE, CDC) | 4 | high | データ (CLK_EXT) | - |
| rx_tgl | 出力 | toggles on every capture (to SYNC2) | 1 | high | データ (CLK_EXT) | - |
| ext_ack | 出力 | acknowledge to the external device | 1 | high | データ (CLK_EXT) | - |

### SYNC2 (u_sync2)

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 | クロック (SDC) | SDC の制約 |
|---|---|---|---|---|---|---|
| clk | 入力 | destination clock (CLK_SYS) | 1 | rise | クロック CLK_SYS | - |
| rst_n | 入力 | asynchronous reset, active low | 1 | low | データ (CLK_SYS) | - |
| d | 入力 | asynchronous input | 1 | high | データ (CLK_EXT) | clock crossing CLK_EXT -> CLK_SYS: u_rx_if/rx_tgl_reg -> u_sync2/ff_reg (asynchronous clocks (set_clock_groups ASYNC_EXT)) |
| q | 出力 | synchronized output | 1 | high | データ (CLK_SYS) | - |

---

## 3. 代表信号の動作 (WaveDrom)

GitHub は WaveDrom の JSON をそのままでは描画しないため、`wavedrom` (Python) で事前に SVG 化した画像を貼り、元の JSON も同じディレクトリに置いています。公開リポジトリであれば `![](https://svg.wavedrom.com/github/<USER>/<REPO>/<BRANCH>/<PATH>/<FILE>.json5)` の形式でサーバ描画もできます。図はシミュレーション波形 (`wave/sdc_demo.vcd`) を [doc/make_wavedrom.py](doc/make_wavedrom.py) で切り出したものです。

### 3.1 CLKDIV: 2 分周 (create_generated_clock)

`clk_out` は `clk_in` の立ち上がりごとに反転するレジスタ出力です。マスタ (CLK_SYS) のエッジ 1 で立ち上がり、3 で立ち下がり、5 で次の立ち上がりなので `-divide_by 2` (= `-edges {1 3 5}`) です。レジスタ出力はクロックとして SDC 上は伝わらないため、`create_generated_clock` が無いと SLOW_CTRL のレジスタは「クロックの届かないレジスタ」になります。

![CLKDIV](doc/wavedrom/clkdiv.svg)

JSON: [doc/wavedrom/clkdiv.json](doc/wavedrom/clkdiv.json)

### 3.2 CORE / MAC: 2 サイクルパス (set_multicycle_path 2 / 1)

`mac_en` は 2 サイクルに 1 回だけ立ち、`acc` はそのときだけ更新されます。`acc` へのパスは 2 サイクル使えるので setup 2 / hold 1 の multicycle にしています (setup 10 ns / hold 0 ns)。`test_mode` は機能モードでは 0 (`set_case_analysis 0`) です。

![CORE / MAC](doc/wavedrom/core_mac.svg)

JSON: [doc/wavedrom/core_mac.json](doc/wavedrom/core_mac.json)

### 3.3 SLOW_CTRL: 速いクロックから遅いクロックへ (multicycle -start)

`coef_in` は CLK_SYS で変化し、CLK_DIV2 で取り込まれます。データは CLK_SYS の 2 サイクル保持されるので `set_multicycle_path 2 -setup -start` (launch エッジを 1 周期前へ) で setup 10 ns にしています。ただし hold を戻していないため hold が +5 ns になります (4.3 節)。

![SLOW_CTRL](doc/wavedrom/slow_ctrl.svg)

JSON: [doc/wavedrom/slow_ctrl.json](doc/wavedrom/slow_ctrl.json)

### 3.4 RX_IF: 外部インタフェース (CLK_EXT 基準の入力ディレイ)

`ext_din` / `ext_vld` はテストベンチで `clk_ext` の立ち上がりの 4 ns 後に変化します (SDC: `set_input_delay -max 6 -min 1 -clock CLK_EXT`)。取り込むたびに `rx_tgl` が反転し、SYNC2 で CLK_SYS 側に知らせます。

![RX_IF](doc/wavedrom/rx_if.svg)

JSON: [doc/wavedrom/rx_if.json](doc/wavedrom/rx_if.json)

### 3.5 SYNC2: 2 段同期化 (set_clock_groups -asynchronous)

CLK_EXT の `rx_tgl` を CLK_SYS の 2 段のフリップフロップで受けます。CLK_EXT と CLK_SYS は `set_clock_groups -asynchronous` で切ってあり、このパスはタイミング検証されません (sdcview では `CDC` の灰色のタグ)。

![SYNC2](doc/wavedrom/sync2.svg)

JSON: [doc/wavedrom/sync2.json](doc/wavedrom/sync2.json)

---

## 4. SDC

### 4.1 ファイルと読み込み順

`clocks.sdc` → `io.sdc` → `exceptions.sdc` の順に 1 つの Tcl インタプリタで読みます (`sdcview.json` の `sdc` の順)。Tcl 変数 `SDC_MODE` (既定 `func`) で機能モード / スキャンモードを切り替えます。

| ファイル | 内容 |
|---|---|
| [clocks.sdc](design/ip/SDC_DEMO/sdc/clocks.sdc) | CLK_SYS / CLK_EXT、CLK_DIV2 (`-divide_by 2`)、VCLK_SLOW (virtual)、uncertainty / latency / transition、`set_clock_groups -asynchronous` (CLK_EXT と CLK_SYS・CLK_DIV2) |
| [io.sdc](design/ip/SDC_DEMO/sdc/io.sdc) | `remove_from_collection [all_inputs] $clk_ports` で全データ入力に CLK_SYS 基準の入力ディレイ、外部インタフェースは CLK_EXT 基準、出力ディレイ、`set_load` / `set_driving_cell` |
| [exceptions.sdc](design/ip/SDC_DEMO/sdc/exceptions.sdc) | `set_case_analysis 0 test_mode`、false path (rst_n / cfg_mode / led)、MAC の multicycle、CLK_SYS → CLK_DIV2 の multicycle、古い multicycle、`if {$SDC_MODE eq "scan"}` の分岐 |

### 4.2 機能の確認に使っているもの

| SDC の書き方 | どこ | sdcview での見え方 |
|---|---|---|
| Tcl 変数・`if` | clocks.sdc:6-9、exceptions.sdc:22-25 | 評価後の変数 (`SDC_MODE = func`)、実行されなかった分岐は ⊘ 未実行 |
| コレクション演算 | io.sdc:4-5 | `$data_in` = clk 以外の全入力 (rst_n, test_mode, cfg_mode, din, din_vld, ext_din, ext_vld) |
| generated clock | clocks.sdc:16 | CLK_DIV2 = CLK_SYS / 2、周期 10 ns、u_slow_ctrl の 2 レジスタに届く |
| virtual clock | clocks.sdc:20 | `slow_out` の出力ディレイの基準 (配線は灰色) |
| クロックグループ | clocks.sdc:29 | CLK_EXT ⇔ CLK_SYS の 5 パスを切断 |
| case analysis | exceptions.sdc:5 | `test_mode ? din : mac_acc` の din 側が消え、`din → u_core/dout_q_reg` など 2 パスが「case analysis で無効」 |

### 4.3 わざと入れた問題

| 場所 | 書いてあること | sdcview の表示 |
|---|---|---|
| io.sdc:8-9 | 全データ入力に CLK_SYS 基準のディレイ | ◐ 一部上書き: `ext_din` / `ext_vld` は io.sdc:11 (CLK_EXT、`-add_delay` なし) で消える (意図どおりの「置き換え」だが、消えたことが分かる) |
| io.sdc:18 | `set_output_delay ... [get_ports d_out]` (正しくは `dout`) | ∅ 効果なし、SDC_NO_MATCH |
| (なし) | `dbg_out` に出力ディレイが無い | UNCONSTRAINED_OUTPUT、ブロック図の `!` |
| exceptions.sdc:10 | `set_false_path -to [get_ports led]` | ✕ 上書き: `led` へのパスは `cfg_mode` からだけで、より具体的な `-from cfg_mode` (exceptions.sdc:9) が先に切っている |
| exceptions.sdc:17 | CLK_SYS → CLK_DIV2 の `set_multicycle_path 2 -setup -start` (hold の行なし) | ◐ 一部上書き (cfg_mode からのパスは FP が優先)、MCP_HOLD_NOT_ADJUSTED: hold が +5 ns |
| exceptions.sdc:20 | 古い `set_multicycle_path 3` CLK_EXT → CLK_SYS | ✕ 上書き: クロックグループ ASYNC_EXT が先に切っている |
| exceptions.sdc:22-25 | `if {$SDC_MODE eq "scan"}` | ⊘ 未実行 (func)。`--sdc-var SDC_MODE=scan` で実行すると、`set_case_analysis 1` が exceptions.sdc:5 を上書きし、`-from din -to dout` は ∅ 効果なし (din → dout は直接の組み合わせパスではない) |

バグ注入波形 (`wave/sdc_demo_bug.vcd`、テストベンチの `+BUG`) では、さらに次の 3 つが出ます。

| 波形の変更 | 指摘 |
|---|---|
| `clk_ext` の周期 25 ns (SDC は 30 ns) | CLOCK_PERIOD_MISMATCH (error) |
| `test_mode` が 952 ns から 300 ns の間 1 (SDC は `set_case_analysis 0`) | CASE_ANALYSIS_VIOLATED (error) |
| `din` / `din_vld` が `clk_sys` の立ち上がりの 3.2 ns 後に変化 (SDC は `-max 1.5`) | INPUT_DELAY_EXCEEDED (warning) |

### 4.4 期待される出力

| 出力 | 内容 |
|---|---|
| [doc/sdc_demo_sdc_statements.md](doc/sdc_demo_sdc_statements.md) | 31 記述: 未実行 2、効果なし 1、上書き 2、一部上書き 3、有効 23 |
| [doc/sdc_demo_paths.md](doc/sdc_demo_paths.md) | 47 のパスと、setup / hold のそれぞれを決めた記述 (タイミング検証 23、false path 13、クロックグループ 5、multicycle 5、未制約 1)。case analysis で無効 2 |
| [doc/sdc_demo_bug_check.txt](doc/sdc_demo_bug_check.txt) | バグ注入波形での `sdcview check`: error 2、warning 5 (終了コード 1) |
| [doc/sdc_demo_report.html](doc/sdc_demo_report.html) | HTML レポート (正常波形)。ブラウザで開く |
| [doc/sdc_demo_bug_report.html](doc/sdc_demo_bug_report.html) | HTML レポート (バグ注入波形) |

正常波形 (`wave/sdc_demo.vcd`) での `sdcview check` は error 0、warning 3 (SDC_NO_MATCH、UNCONSTRAINED_OUTPUT、MCP_HOLD_NOT_ADJUSTED) で終了コード 0 です。

---

## 5. シミュレーション (波形の作り直し)

`sim/` で実行します。波形は `wave/` に出力されます。

```mermaid
flowchart LR
  F["sim/design_rtl.f<br/>+ tb/tb_sdc_demo.sv"] --> V["iverilog -g2012"]
  V --> N["vvp (+WAVE=...)"]
  N --> W1["wave/sdc_demo.vcd"]
  N -->|"-fst"| W2["wave/sdc_demo.fst"]
  N -->|"+BUG"| W3["wave/sdc_demo_bug.vcd"]
```

### 正常波形 (VCD) を作る

```bash
make -C sim iverilog
```

### 正常波形 (FST) を作る

```bash
make -C sim iverilog_fst
```

### バグ注入波形を作る

`clk_ext` 25 ns、`test_mode` のパルス、`din` の遅れを入れた波形です。

```bash
make -C sim iverilog_bug
```

### 3 つとも作る

```bash
make -C sim waves
```

### Cadence Xcelium で SHM を作る

Tcl (`sim/xcelium_shm.tcl`) の `database -open -shm` と `probe -create` で、テストベンチ全体を SHM に書きます。テストベンチの `$dumpvars` (VCD) は `+NOVCD` で止めます。見るときは `sdcview gui -c sdcview_xcelium.json` です (ビューアが Xcelium の `simvisdbutil` で一度 VCD にしてから読みます)。

```bash
make -C sim xcelium_shm      # wave/sdc_demo_xlm.shm
```

バグ注入版を SHM で作る場合:

```bash
make -C sim xcelium_shm XRUN_ARGS=+BUG
```

### Cadence Xcelium で VCD を作る

Cadence のツールが無い計算機で見る場合は、Tcl (`sim/xcelium_vcd.tcl`) の `database -open -vcd` で VCD を直接書きます。

```bash
make -C sim xcelium_vcd      # wave/sdc_demo_xlm.vcd
```

> この環境には Xcelium が無いため、Xcelium のターゲットは実行していません (Icarus で、`+NOVCD` を付けないときの波形が前と同じことは確認しています)。

### RTL を lint する

```bash
make -C sim lint
```

ファイル名 (小文字) とモジュール名 (大文字) が違うことの警告 (DECLFILENAME) だけを外した `verilator --lint-only -Wall` です。

---

## 6. ビューアで確認する

このディレクトリ (`examples/sdc_demo`) で実行します。`sdcview.json` は SDC 3 ファイル、`sim/design_rtl.f`、トップ `SDC_DEMO`、正常波形を指定したセッションです。

### GUI で見る

```bash
sdcview gui -c sdcview.json
```

右の SDC の記述パネルで記述を選ぶと、詳細の下に「値の決め方」と、その記述の数値を当てはめた計算 (例: io.sdc:8 の入力ディレイ max 1.5 ns → チップの中に使える時間 = 5 − 1.5 − 0.2 = 3.3 ns) が出ます。F1 で SDC の設定値の決め方のヘルプを開きます。

### バグ注入波形を GUI で見る

```bash
sdcview gui -c sdcview.json --wave wave/sdc_demo_bug.vcd
```

### 効いていない SDC 記述を一覧する

```bash
sdcview sdc -c sdcview.json --only problems
```

### スキャンモード (SDC_MODE=scan) で見る

```bash
sdcview sdc -c sdcview.json --sdc-var SDC_MODE=scan --only problems
```

### クロックとクロック間の関係を見る

```bash
sdcview clocks -c sdcview.json
```

### 特定のパスにどの制約が効いているか見る

```bash
sdcview paths -c sdcview.json --from 'u_core/u_mac/*' --to 'u_slow_ctrl/*'
```

### CI でチェックする

```bash
sdcview check -c sdcview.json --fail-on warning
```

---

## 7. ドキュメントの作り直し

このディレクトリで実行します。それぞれ独立しているので、必要なものだけ実行します。

HTML レポート (正常波形、ブロック図の深さを 1 〜 2 で切り替えられる):

```bash
sdcview report -c sdcview.json -o doc/sdc_demo_report.html --depth max
```

ブロック図 (draw.io / SVG、1 階層ずつのページ):

```bash
sdcview report -c sdcview.json -o /tmp/r.html --drawio doc/sdc_demo_schematic.drawio --svg-dir doc/svg
```

ブロック図 (draw.io / SVG、下の階層まで描いたページ):

```bash
sdcview report -c sdcview.json -o /tmp/r.html --depth 2 --drawio doc/sdc_demo_schematic_depth2.drawio --svg-dir doc/svg_depth2
```

HTML レポート (バグ注入波形):

```bash
sdcview report -c sdcview.json --wave wave/sdc_demo_bug.vcd -o doc/sdc_demo_bug_report.html --depth max
```

SDC の記述の状態 (Markdown):

```bash
sdcview sdc -c sdcview.json --format md -o doc/sdc_demo_sdc_statements.md
```

パスの一覧 (Markdown):

```bash
sdcview paths -c sdcview.json --format md -o doc/sdc_demo_paths.md
```

端子表 (Markdown) と、この README の 2 章への貼り付け:

```bash
sdcview pins -c sdcview.json -o doc/sdc_demo_pins.md
```

バグ注入波形でのチェック結果 (終了コード 1):

```bash
sdcview check -c sdcview.json --wave wave/sdc_demo_bug.vcd -o doc/sdc_demo_bug_check.txt
```

WaveDrom (JSON + SVG、`pip install wavedrom` が必要):

```bash
python3 doc/make_wavedrom.py
```

---

## 8. ファイル構成

```
examples/sdc_demo/
├── README.md                          本書
├── sdcview.json                       セッションファイル (SDC / RTL / トップ / 波形)
├── sdcview_xcelium.json               Xcelium の SHM (make -C sim xcelium_shm で作る wave/sdc_demo_xlm.shm) のセッションファイル
├── design/ip/SDC_DEMO/
│   ├── hdl/                           sdc_demo.sv (トップ), clkdiv.sv, core.sv, mac.sv, slow_ctrl.sv, rx_if.sv, sync2.sv
│   └── sdc/                           clocks.sdc, io.sdc, exceptions.sdc
├── sim/                               design_rtl.f, Makefile (iverilog / iverilog_fst / iverilog_bug / waves / lint / xcelium_shm / xcelium_vcd), xcelium_shm.tcl / xcelium_vcd.tcl
├── tb/                                tb_sdc_demo.sv (+WAVE=<file>, +BUG, +NOVCD)
├── wave/                              sdc_demo.vcd, sdc_demo.fst, sdc_demo_bug.vcd
└── doc/
    ├── sdc_demo_schematic.drawio      ブロック図 (draw.io)
    ├── sdc_demo_schematic_depth2.drawio  ブロック図 (draw.io、下の階層まで描いたページ)
    ├── svg/                           top.svg, u_core.svg (ブロック図)
    ├── svg_depth2/                    top.svg, u_core.svg (下の階層まで描いたブロック図)
    ├── wavedrom/                      clkdiv / core_mac / slow_ctrl / rx_if / sync2 (.json + .svg)
    ├── make_wavedrom.py               WaveDrom の生成スクリプト
    ├── sdc_demo_report.html           HTML レポート (正常波形)
    ├── sdc_demo_bug_report.html       HTML レポート (バグ注入波形)
    ├── sdc_demo_sdc_statements.md     SDC の記述の状態
    ├── sdc_demo_paths.md              パスの一覧
    ├── sdc_demo_pins.md               端子表
    └── sdc_demo_bug_check.txt         バグ注入波形のチェック結果
```
