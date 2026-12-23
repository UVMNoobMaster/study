# LP_DEMO サンプル設計 (UPF Power Viewer 用)

3 つの電源ドメインを持つ小さな低消費電力設計です。UPF Power Viewer の動作確認と使い方の例を兼ねています。

> Design Intent Viewer (`intentview`) の UPF Power Viewer (`upfview`) 用のサンプルです。ツールの説明は [UPFVIEW.md](../../UPFVIEW.md)、パッケージ全体は [README.md](../../README.md) にあります。

- **PD_AON** (0.90V 常時 ON): トップ `LP_DEMO`、電源制御 `PMU`、出力段 `OUT_MUX`
- **PD_CPU** (0.90V、power switch `SW_CPU`): `CPU_CORE`。出力は親側 (`-location parent`) で isolation (clamp 0、`cpu_irq_n` のみ clamp 1)、retention あり
- **PD_DSP** (0.72V、power switch `SW_DSP`): 別 IP として納品される想定の `DSP_CORE`。**ブロック UPF** を `load_upf -scope u_dsp_core` で読み込み、出力 isolation は自ブロック内 (`-location self`)。電圧が違うため level shifter (入力: self、出力: parent)

PST は `RUN` / `CPU_ONLY` / `SLEEP` のみ合法で、「CPU が OFF で DSP が ON」(DSP_ONLY) は意図的に不正状態にしています。

## 1. ブロック図

下図は UPF Power Viewer が RTL と UPF から生成したブロック図です。draw.io ファイル [doc/lp_demo_schematic.drawio](doc/lp_demo_schematic.drawio) (ページ: LP_DEMO / PMU / Power network) と同じ配置を SVG にしたものです。

![LP_DEMO block diagram](doc/svg/LP_DEMO.svg)

- 白い箱がモジュール (デジタル)、縁取りの色が電源ドメインです。モジュール名はインスタンス名付きで左上に 1 行で表示しています。
- 線の色: clock = 緑、データ (多ビット) = 青、リセット・その他 = 黒、分岐点 = 丸。
- `ISO 0` / `ISO 1` は isolation cell、`LS` は level shifter、`PSW` / `RET` は power switch / retention です。
- 紫のタグは RTL 上は未接続で UPF のセルだけが使うネットです (例: `cpu_pwr_ack ◂ SW_CPU ack` は power switch の ack が駆動、`isolate_CPU_CORE ▸ ISO_CPU, ISO_CPU_IRQ` は isolation enable)。

下の階層まで描いた図 (`--depth 2`、draw.io は [doc/lp_demo_schematic_depth2.drawio](doc/lp_demo_schematic_depth2.drawio))。PMU の箱を開き、中の 2 つの PWR_FSM と配線を描いています。箱の左右の縁の名前が PMU のポート、箱の外の線が LP_DEMO の配線、箱の中の線が PMU の中の配線です。GUI ではブロック図の上の **階層 +**、HTML レポート ([doc/lp_demo_report.html](doc/lp_demo_report.html)、`--depth max` で出力) では **Depth − / +** で切り替えられます。

![LP_DEMO depth 2](doc/svg_depth2/LP_DEMO.svg)

バグ注入波形の 1.15 us 時点 (PD_CPU が OFF でクランプ中、PD_DSP が RAMP_UP なのに isolation 解除):

![LP_DEMO at 1.15us](doc/svg_t1150ns/LP_DEMO.svg)

電源ネットワーク (supply port → power switch → domain):

![Power network](doc/svg/Power_network.svg)

| インスタンス | モジュール | ドメイン | 電圧 | UPF |
|---|---|---|---|---|
| (top) | LP_DEMO | PD_AON | 0.90V | `create_power_domain PD_AON -include_scope` |
| u_pmu | PMU | PD_AON | 0.90V | 電源制御 (u_pwr_fsm_0: PD_CPU、u_pwr_fsm_1: PD_DSP) |
| u_cpu_core | CPU_CORE | PD_CPU | 0.90V | SW_CPU、ISO_CPU / ISO_CPU_IRQ (parent)、RET_CPU |
| u_dsp_core | DSP_CORE | u_dsp_core/PD_DSP | 0.72V | SW_DSP、ISO_DSP_OUT (self)、RET_DSP、LS_DSP_IN (self) / LS_DSP_OUT (parent) |
| u_out_mux | OUT_MUX | PD_AON | 0.90V | - |

## 2. 端子表

`upfview pins -c upfview_lp_demo.json --depth 1` で生成しています (信号仕様は RTL のポートコメント、極性は信号名から推定)。全階層は [doc/lp_demo_pins.md](doc/lp_demo_pins.md) を参照してください。

#### LP_DEMO (top)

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

#### PMU (u_pmu)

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

#### CPU_CORE (u_cpu_core)

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 | 電源ドメイン | UPF 推定セル |
|---|---|---|---|---|---|---|
| clk | 入力 | clock | 1 | rise | PD_CPU | - |
| rst_n | 入力 | asynchronous reset, active low | 1 | Low | PD_CPU | - |
| i_data | 入力 | input data | 8 | High | PD_CPU | - |
| i_vld | 入力 | input data valid | 1 | High | PD_CPU | - |
| cpu_data | 出力 | accumulator value | 8 | High | PD_CPU | ISO ISO_CPU(outside clamp0) |
| cpu_vld | 出力 | cpu_data valid | 1 | High | PD_CPU | ISO ISO_CPU(outside clamp0) |
| cpu_irq_n | 出力 | interrupt, active low (UPF clamp 1) | 1 | Low | PD_CPU | ISO ISO_CPU_IRQ(outside clamp1) |

#### DSP_CORE (u_dsp_core)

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

#### OUT_MUX (u_out_mux)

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


## 3. 代表信号の動作 (WaveDrom)

GitHub は WaveDrom の JSON をそのままでは描画しないため、`wavedrom` (Python) で事前に SVG 化した画像を貼り、元の JSON も同じディレクトリに置いています。公開リポジトリであれば `![](https://svg.wavedrom.com/github/<USER>/<REPO>/<BRANCH>/<PATH>/<FILE>.json5)` の形式でサーバ描画もできます。

### 3.1 PMU / PWR_FSM: 電源断と再投入のシーケンス

電源断: `sleep_req` → isolation 有効 → retention save → switch OFF → ack 低下待ち。再投入: `wake_req` → switch ON → ack 上昇待ち → restore → isolation 解除。

![PWR_FSM](doc/wavedrom/pwr_fsm.svg)

```mermaid
sequenceDiagram
  participant P as PWR_FSM (PD_AON)
  participant S as Power switch
  participant D as Switchable domain
  Note over P,D: power-down
  P->>D: iso_en = 1 (outputs clamped)
  P->>D: save pulse (retention)
  P->>S: sw_en = 0
  S-->>P: sw_ack = 0 (after OFF delay)
  Note over P,D: power-up
  P->>S: sw_en = 1
  S-->>P: sw_ack = 1 (after ON delay)
  P->>D: restore pulse
  P->>D: iso_en = 0
```

JSON: [doc/wavedrom/pwr_fsm.json](doc/wavedrom/pwr_fsm.json)

### 3.2 システム全体の電源シーケンス (シミュレーション波形から生成)

正常波形 `wave/lp_demo.vcd` から `upfview report ... --wavedrom` で生成しました。1 ステップ = 1 電源イベントです。

![power sequence](doc/wavedrom/lp_demo_power_sequence.svg)

### 3.3 CPU_CORE

![CPU_CORE](doc/wavedrom/cpu_core.svg)

### 3.4 DSP_CORE

![DSP_CORE](doc/wavedrom/dsp_core.svg)

### 3.5 OUT_MUX

![OUT_MUX](doc/wavedrom/out_mux.svg)

### 3.6 疑似電源シーケンス (シミュレーションなし、UPF + RTL から生成)

波形を使わずに `upfview pseudo` で生成しました。PST の全状態 (RUN → CPU_ONLY → SLEEP → RUN) を巡回し、SLEEP → RUN は PST に無い DSP_ONLY を避けて CPU_ONLY を経由します。各ドメインの手順 (isolation → save → switch off → ack / switch on → ack → restore → isolation 解除) は UPF から決めています。手順の一覧は [doc/pseudo/lp_demo_pseudo_steps.md](doc/pseudo/lp_demo_pseudo_steps.md)、シナリオは [pseudo/lp_demo_tour.pseq](pseudo/lp_demo_tour.pseq) です。

![pseudo power sequence](doc/pseudo/wavedrom/lp_demo_pseudo_tour.svg)

JSON: [doc/pseudo/wavedrom/lp_demo_pseudo_tour.json](doc/pseudo/wavedrom/lp_demo_pseudo_tour.json)

バグ注入シナリオ [pseudo/lp_demo_bug.pseq](pseudo/lp_demo_bug.pseq) (CPU より先に DSP を起こし、ack 前に DSP の isolation を解除) の疑似波形です。PST_ILLEGAL と ISO_NOT_ENABLED が検出されます ([手順と検出結果](doc/pseudo/lp_demo_pseudo_bug_steps.md))。

![pseudo bug sequence](doc/pseudo/wavedrom/lp_demo_pseudo_bug.svg)

## 4. UPF

| ファイル | 内容 |
|---|---|
| [design/ip/LP_DEMO/upf/design_rtl.upf](design/ip/LP_DEMO/upf/design_rtl.upf) | チップレベル: supply port / net / set、PD_AON・PD_CPU、DSP ブロック UPF の `load_upf -scope u_dsp_core` と supply 接続、power switch、isolation / retention / level shifter、map_*、port state / PST、add_power_state |
| [design/ip/DSP_CORE/upf/design_rtl.upf](design/ip/DSP_CORE/upf/design_rtl.upf) | ブロックレベル: DSP_CORE 自身の supply port (VDD / VDD_RET / VSS)、PD_DSP (`-include_scope`)、出力 isolation (self)、retention (`DSP_RET_STYLE` で full / partial を選ぶ IP の設定) |

ブロック UPF の相対パスは `[file join [file dirname [info script]] ...]` で UPF ファイルの位置から解決しているため、ツールの実行ディレクトリに依存しません。

### 4.1 どの記述が有効か

`upfview upf` で UPF の各記述の状態を確認できます (全記述の一覧は [doc/lp_demo_upf_statements.md](doc/lp_demo_upf_statements.md))。サンプルには、状態の見え方を確かめられる記述が 3 つあります。

| 記述 | 状態 | 理由 |
|---|---|---|
| `set_isolation ISO_CPU` (LP_DEMO 63 行) | ◐ 一部上書き | `cpu_irq_n` だけは、ポートを指定した `ISO_CPU_IRQ` (70 行、clamp 1) が優先される |
| `create_supply_set SS_LV` (LP_DEMO 26 行) | ∅ 効果なし | どのドメイン・strategy・電源状態からも使われていない (VDD_LV は SW_DSP の入力と DSP の VDD_RET に直接つながっている) |
| `set_retention RET_DSP -elements {x_d1}` (DSP_CORE 40 行) | ⊘ 未実行 | `DSP_RET_STYLE` が既定の `full` なので、`partial` 側の分岐を通らない |

`DSP_RET_STYLE` を `partial` にすると、40 行が有効になり、45 行 (全レジスタを保持する側) が未実行になります。

## 5. シミュレーション (波形の作り直し)

OSS シミュレータは UPF を実行しないため、テストベンチは電源要求の発行と power switch の ack のモデル化だけを行います。ack は RTL 上は駆動元の無いネット (`cpu_pwr_ack` / `dsp_pwr_ack`) で、テストベンチから `force` しています。

### Icarus Verilog で VCD を作る

```bash
cd sim
make iverilog          # ../wave/lp_demo.vcd
```

### Icarus Verilog で FST を作る

```bash
cd sim
make iverilog_fst      # ../wave/lp_demo.fst  (vvp -fst)
```

### バグ注入版を作る

`+BUG` で (1) CPU が OFF のまま DSP を起動 (不正 PST)、(2) DSP の ack 前に isolation を 3 サイクル解除、の 2 つを注入します。

```bash
cd sim
make iverilog_bug      # ../wave/lp_demo_bug.vcd
```

### Verilator で FST を作る

```bash
cd sim
make verilator_fst     # ../wave/lp_demo_verilator.fst  (--binary --timing --trace-fst)
```

Verilator は 2 値シミュレーションのため、リセットが効く最初のクロックまでの 5 ns に「ドメイン OFF・isolation 無効」が見えます。チェック時は `--ignore-before 10ns` を付けてください。

### Cadence Xcelium で SHM を作る

Tcl (`sim/xcelium_shm.tcl`) の `database -open -shm` と `probe -create` で、テストベンチ全体を SHM に書きます。テストベンチの `$dumpvars` (VCD) は `+NOVCD` で止めます。

```bash
cd sim
make xcelium_shm       # ../wave/lp_demo_xlm.shm  (xrun -input xcelium_shm.tcl +NOVCD)
```

バグ注入版を SHM で作る場合:

```bash
cd sim
make xcelium_shm XRUN_ARGS=+BUG
```

SHM はビューアが Xcelium の `simvisdbutil` で一度 VCD にしてから読みます (2 回目からは変換済みの VCD を使います)。見るときは `upfview gui -c upfview_lp_demo_xcelium.json` です (`simvisdbutil` が PATH に無いときの指定のしかたは [README.md の 4 章](../../README.md#cadence-xcelium-の波形を使う))。

### Cadence Xcelium で VCD を作る

Cadence のツールが無い計算機で見る場合は、Tcl (`sim/xcelium_vcd.tcl`) の `database -open -vcd` で VCD を直接書きます。

```bash
cd sim
make xcelium_vcd       # ../wave/lp_demo_xlm.vcd
```

> xrun のオプションは `XRUN_OPTS` (既定 `-sv -access +r -timescale 1ns/1ps`) で変えられます。この環境には Xcelium が無いため、Xcelium のターゲットは実行していません (Icarus で、`+NOVCD` を付けないときの波形が前と同じことは確認しています)。

## 6. ビューアで確認する

### GUI で見る

バグ注入波形を見る場合:

```bash
upfview gui -c upfview_lp_demo.json
```

正常波形を見る場合:

```bash
upfview gui -c upfview_lp_demo.json --wave wave/lp_demo.vcd
```

ブロック図が大きくて波形が見えにくいときは、ブロック図の上のバーで `−` (Ctrl+-) を押すか、ブロック図の上で Ctrl+ホイールを回してください。ブロック図だけが縮小され、空いた高さが波形に回ります (高さ自動)。

右の UPF の記述パネル (F2) には UPF のソースが表示されます。各行の印が記述の状態、黄色がカーソル時刻に効いている節です。

### UPF のどの記述が有効か確認する

有効でない記述 (上書き・効果なし・未実行) だけを理由つきで出す場合:

```bash
upfview upf -c upfview_lp_demo.json --only problems
```

1.15 us (バグ注入波形の PST_ILLEGAL の区間) に効いている記述を見る場合:

```bash
upfview upf -c upfview_lp_demo.json --at 1.15us
```

ポートごとに、どの strategy が勝ったかを見る場合:

```bash
upfview upf -c upfview_lp_demo.json --ports
```

DSP の retention を partial にして分岐を確かめる場合:

```bash
upfview upf -c upfview_lp_demo.json --upf-var DSP_RET_STYLE=partial --only problems
```

### チェックだけ行う

バグ注入波形をチェックする場合 (2 errors、exit 1):

```bash
upfview check -c upfview_lp_demo.json
```

正常波形をチェックする場合 (no findings、exit 0):

```bash
upfview check -c upfview_lp_demo.json --wave wave/lp_demo.vcd
```

### 波形なしで確認する (疑似波形)

セッション [upfview_lp_demo_pseudo.json](upfview_lp_demo_pseudo.json) は `wave` が空なので、UPF + RTL から疑似波形を作って確認します。用途ごとのコマンドです。

GUI で見る場合:

```bash
upfview gui -c upfview_lp_demo_pseudo.json
```

手順の一覧とカバレッジを端末に出す場合:

```bash
upfview pseudo -c upfview_lp_demo_pseudo.json
```

CI でチェックする場合 (自動シナリオは no findings、exit 0):

```bash
upfview check -c upfview_lp_demo_pseudo.json
```

バグ注入シナリオを確認する場合 (PST_ILLEGAL と ISO_NOT_ENABLED、exit 1):

```bash
upfview check -c upfview_lp_demo_pseudo.json --scenario pseudo/lp_demo_bug.pseq
```

信号の時刻をずらして試す場合 (展開済みシナリオ [pseudo/lp_demo_tour_expanded.pseq](pseudo/lp_demo_tour_expanded.pseq) の `at` 行を編集してから実行):

```bash
upfview check -c upfview_lp_demo_pseudo.json --scenario pseudo/lp_demo_tour_expanded.pseq
```

疑似波形を GTKWave で見る場合 (VCD は下の再生成手順で作成済み):

```bash
gtkwave wave/lp_demo_pseudo.vcd
```

### ドキュメント一式を再生成する

```bash
upfview report -c upfview_lp_demo.json -o doc/lp_demo_report.html --depth max
upfview report -c upfview_lp_demo.json -o /tmp/r.html --drawio doc/lp_demo_schematic.drawio --svg-dir doc/svg
upfview report -c upfview_lp_demo.json -o /tmp/r.html --depth 2 \
       --drawio doc/lp_demo_schematic_depth2.drawio --svg-dir doc/svg_depth2
upfview report -c upfview_lp_demo.json -o /tmp/r.html --svg-dir doc/svg_t1150ns --svg-time 1.15us
upfview report -c upfview_lp_demo.json --wave wave/lp_demo.vcd -o /tmp/r.html \
       --wavedrom doc/wavedrom/lp_demo_power_sequence.json
upfview pins -c upfview_lp_demo.json -o doc/lp_demo_pins.md
upfview upf -c upfview_lp_demo.json --quiet --format md -o doc/lp_demo_upf_statements.md
upfview pseudo -c upfview_lp_demo_pseudo.json --quiet \
       --template pseudo/lp_demo_tour.pseq --expand pseudo/lp_demo_tour_expanded.pseq \
       --vcd wave/lp_demo_pseudo.vcd --steps doc/pseudo/lp_demo_pseudo_steps.md \
       --wavedrom doc/pseudo/wavedrom/lp_demo_pseudo_tour.json --report doc/pseudo/lp_demo_pseudo_report.html --depth max
upfview pseudo -c upfview_lp_demo_pseudo.json --quiet --scenario pseudo/lp_demo_bug.pseq \
       --steps doc/pseudo/lp_demo_pseudo_bug_steps.md --wavedrom doc/pseudo/wavedrom/lp_demo_pseudo_bug.json \
       --report doc/pseudo/lp_demo_pseudo_bug_report.html --depth max
upfview report -c upfview_lp_demo_pseudo.json -o /tmp/r.html --svg-dir doc/pseudo/svg_t600ns --svg-time 600ns
```

## 7. ファイル構成

```
examples/lp_demo/
├── README.md                          本書
├── upfview_lp_demo.json               ビューアのセッションファイル (バグ注入波形)
├── upfview_lp_demo_pseudo.json        波形なし (疑似波形) のセッションファイル
├── upfview_lp_demo_xcelium.json       Xcelium の SHM (make xcelium_shm で作る wave/lp_demo_xlm.shm) のセッションファイル
├── pseudo/                            疑似シナリオ: lp_demo_tour.pseq (自動) / lp_demo_tour_expanded.pseq / lp_demo_bug.pseq
├── design/ip/LP_DEMO/hdl/             lp_demo.sv / pmu.sv / pwr_fsm.sv / cpu_core.sv / out_mux.sv
├── design/ip/LP_DEMO/upf/design_rtl.upf
├── design/ip/DSP_CORE/hdl/dsp_core.sv
├── design/ip/DSP_CORE/upf/design_rtl.upf
├── tb/tb_lp_demo.sv                   テストベンチ (+WAVE=, +BUG, +NOVCD)
├── sim/Makefile, sim/design_rtl.f     Icarus / Verilator / Cadence Xcelium
├── sim/xcelium_shm.tcl, xcelium_vcd.tcl  Xcelium で SHM / VCD を書く Tcl (xrun -input)
├── wave/                              lp_demo.vcd / lp_demo.fst / lp_demo_bug.vcd / lp_demo_verilator.fst / lp_demo_pseudo.vcd (疑似)
└── doc/                               ブロック図 (drawio / svg、下の階層まで描いた *_depth2.drawio / svg_depth2)、端子表、UPF の記述の状態 (md)、WaveDrom、HTML レポート
    └── pseudo/                        疑似波形の手順書・WaveDrom・HTML レポート・SVG (600 ns)
```
