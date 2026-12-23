# SDC Viewer (sdcview)

SDC (Synopsys Design Constraints) を、UPF Power Viewer と同じ考え方で「読める・見える・チェックできる・どの記述が効いているか分かる」ようにするツールです。Design Intent Viewer (`intentview` パッケージ) に UPF Power Viewer と一緒に入っていて、コマンドは `sdcview` (= `intentview sdc`) です。パッケージ全体の説明は [README.md](README.md)、UPF 用のビューアは [UPFVIEW.md](UPFVIEW.md) を見てください。

- **読める**: SDC は Tcl です。実際の Tcl (tclsh / tkinter、無ければ内蔵 MiniTcl) で実行し、`get_ports` / `get_pins` / `get_cells` / `get_nets` / `all_registers` / `foreach_in_collection` などのオブジェクト問い合わせは **RTL から作ったオブジェクト表** に対して本当に動かします。
- **見える**: RTL のブロック図の上に、クロック (クロックごとに色分けした配線)、入出力ディレイ、例外 (FP / MCP / MAX)、case analysis、クロックをまたぐデータ (CDC) を表示します。理想クロック波形の上に launch → capture の setup / hold 関係を矢印で描きます。
- **チェックできる**: 未制約の入出力、クロックの届かないレジスタ、まだタイミング検証されているクロック乗り換え、hold を戻していない multicycle などを静的に指摘します。波形 (VCD / FST、Cadence の SHM / VWDB) を渡すと、クロック周期・デューティ、generated clock のエッジ、case analysis の値、入力の到着時刻を SDC と比べます。
- **どの記述が効いているか**: SDC の各記述に「有効 / 一部上書き / 上書き / 効果なし / 未実行 / エラー」を付け、理由 (どの記述に負けたか、どのパスを決めたか) を示します。
- **日本語の説明**: SDC の記述、ブロック図のタグ・バッジ・モジュール・ポート・配線、タイムチャートの行にマウスを合わせると、意味と状態を日本語で表示します。タイムチャートのクロックの行をクリックすると、そのクロックの記述・SDC オブジェクトの項目・配線・行をまとめて強調表示します ([5.1 節](#51-gui))。
- **GUI は日本語**: メニュー・ツールバー・パネル・記述の詳細と理由・パス / ポート / クロックの表・チェック結果 (メッセージと対処)・ヘルプを日本語で表示します。
- **設定値の決め方 (ヘルプ、F1)**: SDC のコマンドごとに「何を決めるか・決め方 (式)・例・このビューアで確かめること・根拠」をヘルプに出します。記述を選ぶと、その記述の数値を当てはめた計算 (チップの中に使える時間 = 周期 − 入出力ディレイ − uncertainty、周期に対する割合、multicycle の結果の setup / hold など) も表示します ([5.1 節](#sdc-の設定値の決め方-ヘルプf1))。

![SDC Viewer GUI](docs/images/sdc_gui_main.png)

*サンプル `examples/sdc_demo` をバグ注入波形と開いたところ。上がブロック図 (クロックの色: CLK_SYS 緑、CLK_EXT 橙、CLK_DIV2 紫)、中央が理想クロックと測定クロック、右が SDC の記述の状態です。CLK_SYS → CLK_DIV2 の multicycle (exceptions.sdc:17) を選ぶと、setup 10 ns (青の矢印) と、hold を戻していないため +5 ns になった hold (橙の破線) が表示されます。*

---

## 目次

1. [できること](#1-できること)
2. [全体構成と処理の流れ](#2-全体構成と処理の流れ)
3. [インストールと起動](#3-インストールと起動)
4. [使い方 (ケース別)](#4-使い方-ケース別)
5. [画面の見方](#5-画面の見方)
6. [解析の仕組み](#6-解析の仕組み)
7. [チェック項目](#7-チェック項目)
8. [サンプル (sdc_demo) で分かること](#8-サンプル-sdc_demo-で分かること)
9. [対応コマンド](#9-対応コマンド)
10. [セッションファイル](#10-セッションファイル)
11. [制限事項](#11-制限事項)
12. [追加したファイル](#12-追加したファイル)
13. [根拠 (外部エビデンス) と生成物の対応表](#13-根拠-外部エビデンス-と生成物の対応表)

---

## 1. できること

| 機能 | 内容 |
|---|---|
| SDC の読み込み | 複数ファイルを順に評価 (`read_sdc a.sdc b.sdc` と同じく 1 つのインタプリタ)。`source`、変数、`proc`、`if` / `foreach`、`current_instance` に対応。Tcl エンジンは tkinter → tclsh → 内蔵 MiniTcl の順に自動選択し、どれでも同じ結果 (テストで比較) |
| オブジェクト問い合わせ | `get_ports` / `get_pins` / `get_cells` / `get_nets` / `get_clocks` / `get_generated_clocks` / `all_inputs` / `all_outputs` / `all_clocks` / `all_registers`。`-hierarchical`・`-regexp`・`-nocase`・`-filter`・`-of_objects`・`-quiet`、バスのビット指定 (`{din[3]}`、`{din[7:4]}`、`{din[*]}`。波かっこなしの `din[3]` も Vivado / Quartus と同じくビット指定として読む)、コレクション (`foreach_in_collection`、`sizeof_collection`、`get_object_name`、`add_to_collection`、`remove_from_collection`、`filter_collection`、`get_attribute` ...) |
| RTL 解析 | モジュール本体からレジスタ (`always_ff` / `always @( posedge ... )`)・クロック・非同期リセット・データの依存 (代入ごとの条件付き) と組み合わせ回路を抽出し、階層を通して 1 つのタイミンググラフにします。レジスタは `<変数>_reg` というセルとしてピン CK / D / Q を持ちます |
| クロック | create_clock / create_generated_clock (`-divide_by`・`-multiply_by`・`-edges`・`-edge_shift`・`-invert`・`-duty_cycle`・`-combinational`)、virtual clock、`-add`、上書き・置き換え。RTL 上の伝搬 (組み合わせ回路を通り、レジスタで止まり、別のクロックが定義された点で止まる) |
| 例外と優先順位 | set_clock_groups > set_false_path > set_max_delay / set_min_delay > set_multicycle_path。同じ種類では -from オブジェクト > -to オブジェクト > -through > -from クロック > -to クロック、同等なら後の記述。`-through` (複数・順序付き) |
| setup / hold の関係 | 理想クロックの共通周期から launch / capture エッジを求め、multicycle の `-start` / `-end`、hold の戻し (N-1) を反映 |
| case analysis | `set_case_analysis 0/1` と RTL のタイオフ定数を伝搬し、`sel ? a : b` や `if( sel )` の死んだ枝を消して、そのモードで存在しないパスを「無効」として示します |
| 入出力ディレイ | `-add_delay` の有無による置き換え、`-max` / `-min` / `-rise` / `-fall` / `-clock_fall`、バスの一部ビットだけの制約 |
| 波形との比較 | クロックの周期・デューティ、generated clock のエッジがマスタのエッジに乗っているか、case analysis の値、入力がクロックエッジから何 ns 後に変化するか (`set_input_delay -max` との比較) |
| 記述の有効性 | 記述ごとに有効 / 一部上書き / 上書き / 効果なし / 未実行 / エラー / 未解析。理由と関連する記述へのリンク、その記述が決めたパス・負けたパスの一覧 |
| 日本語の説明 | マウスを合わせると、記述 (何をする記述か、各オプションの意味と評価後の値、問い合わせの意味、状態の理由、値の決め方の要点)、ブロック図の部品、タイムチャートの行を日本語で説明。GUI・HTML・SVG・draw.io |
| GUI の日本語化 | メニュー・ツールバー・ドック・タブ・表の見出し・記述の詳細 (状態・理由・関係する記述)・パスの決定 (例: マルチサイクル 2 -start: setup 10 ns)・ポートの状態・クロックの種類・チェック結果 (日本語のメッセージと対処、ツールチップに原文) |
| 設定値の決め方 | ヘルプ (F1) にコマンドごとのガイド (create_clock / create_generated_clock / set_clock_uncertainty / set_clock_latency / set_clock_transition / set_input_delay / set_output_delay / set_clock_groups / set_false_path / set_multicycle_path / set_max_delay / set_case_analysis と、このビューアのセッションファイル)。記述の詳細・ツールチップ・ポートの表に、その記述の数値を当てはめた計算。HTML レポートにも同じガイド |
| クロックの強調表示 | タイムチャートのクロックの行 (理想クロック・測定クロック) をクリックすると、そのクロックの create_clock / create_generated_clock の記述を選び、SDC オブジェクトの項目、ブロック図の配線と CLK / GEN タグ、タイムチャートの 2 行を強調。記述やオブジェクトでクロックを選んだときも同じ |
| 出力 | GUI、HTML レポート (1 ファイル)、draw.io、SVG、テキスト / Markdown / JSON、端子表 (Markdown / CSV)、`check` の終了コード (CI 用) |

---

## 2. 全体構成と処理の流れ

```mermaid
flowchart LR
  subgraph IN["入力"]
    SDC["SDC<br/>clocks.sdc / io.sdc /<br/>exceptions.sdc"]
    RTL["RTL<br/>design_rtl.f"]
    WAVE["波形 (任意)<br/>VCD / FST<br/>Cadence SHM / VWDB"]
  end
  RTL --> LOAD["階層とポート<br/>(pyslang / 内蔵パーサ)"]
  RTL --> SCAN["モジュール本体の走査<br/>レジスタ・クロック・依存"]
  LOAD --> GRAPH["タイミンググラフ<br/>(ノード = u_core/rx_q など)"]
  SCAN --> GRAPH
  GRAPH --> ODB["オブジェクト表<br/>port / pin / cell / net"]
  SDC --> TCL["実 Tcl で評価<br/>(問い合わせは ODB に対して実行)"]
  ODB --> TCL
  TCL --> MODEL["SDC モデル<br/>クロック・I/O ディレイ・例外・<br/>クロックグループ・case analysis"]
  MODEL --> AN["解析<br/>クロック伝搬 → 定数 → パス →<br/>例外の優先順位 → チェック"]
  GRAPH --> AN
  WAVE --> AN
  AN --> EFF["記述の状態<br/>(有効 / 上書き / ...)"]
  AN --> OUT["GUI / HTML / draw.io / SVG /<br/>テキスト・Markdown・JSON / 端子表"]
  EFF --> OUT
```

パスの扱い (RTL レベル):

```mermaid
flowchart LR
  P1["入力ポート<br/>(set_input_delay の<br/>クロックで launch)"] --> C1["組み合わせ<br/>(assign / always_comb)"]
  R1["レジスタ Q<br/>(CK のクロックで launch)"] --> C1
  C1 --> R2["レジスタ D<br/>(CK のクロックで capture)"]
  C1 --> P2["出力ポート<br/>(set_output_delay の<br/>クロックで capture)"]
  RST["非同期リセット"] -.->|recovery / removal| R2
```

---

## 3. インストールと起動

UPF Power Viewer と同じパッケージです。インストールの詳細 (以前の版 `upfview` を入れていた場合を含む) は [README.md の 3 章](README.md#3-インストール) にあります。

```bash
pip install -e .[all]        # GUI (PySide6)、pyslang、pywellen、wavedrom
sdcview --help               # または intentview sdc --help、python -m intentview.sdc --help
```

Tcl は `tclsh` (無ければ内蔵 MiniTcl) を使います。RTL は pyslang があれば完全エラボレーション、無ければ内蔵パーサです。

Python 3.6 以上で動きます (3.6.8 と 3.13 で確認)。Python 3.6 (RHEL 8 の標準の python3) で使う場合の手順は [README.md の 3 章](README.md#python-36-rhel-8-の標準の-python3-で使う場合) にあります。

---

## 4. 使い方 (ケース別)

以下はサンプル `examples/sdc_demo` での例です。各ケースは独立していて、必要なものだけ実行します。

### ケース S1: GUI で見る

```bash
cd examples/sdc_demo
sdcview gui -c sdcview.json
```

`sdcview.json` は SDC 3 ファイル、RTL のファイルリスト、トップ、正常波形を指定したセッションです。

### ケース S2: 自分の設計を GUI で見る (SDC + RTL、波形は任意)

```bash
sdcview gui top.sdc io.sdc exc.sdc -f design_rtl.f --top MY_TOP --wave sim.vcd
```

SDC は書いた順に読みます。波形が無いときは理想クロックだけを表示します。

### ケース S3: CI で SDC をチェックする

```bash
sdcview check -c sdcview.json                   # error があれば終了コード 1
sdcview check -c sdcview.json --fail-on warning  # warning でも 1
sdcview check -c sdcview.json --json -o findings.json
```

### ケース S4: どの SDC 記述が効いていないか見る

```bash
sdcview sdc -c sdcview.json --only problems      # 有効でない記述だけ
sdcview sdc -c sdcview.json --why                # すべての記述と全理由
sdcview sdc -c sdcview.json --format md -o sdc_statements.md   # ドキュメント用 (日本語)
sdcview sdc -c sdcview.json --fail-on problems   # 有効でない記述があれば終了コード 1
```

出力例 (サンプル):

```
== examples/sdc_demo/design/ip/SDC_DEMO/sdc/exceptions.sdc
   10 ✕  set_false_path -to [get_ports led]
          - overridden on 2 check(s) by FP at exceptions.sdc:9 (more specific: -from object beats -to object): cfg_mode -> led
   17 ◐  set_multicycle_path 2 -setup -start -from [get_clocks CLK_SYS] -to [get_clocks CLK_DIV2]
          - sets the multicycle on 1 setup check(s): u_core/u_mac/acc_reg -> u_slow_ctrl/coef_q_reg
          - overridden on 1 check(s) by FP at exceptions.sdc:9 (false path has precedence over multicycle): cfg_mode -> u_slow_ctrl/coef_q_reg
   20 ✕  set_multicycle_path 3 -setup -from [get_clocks CLK_EXT] -to [get_clocks CLK_SYS]
          - overridden on 2 check(s) by set_clock_groups -asynchronous ASYNC_EXT (clocks.sdc:29): ...
   23 ⊘  set_case_analysis 1 [get_ports test_mode]
          - branch not taken: condition {$SDC_MODE eq "scan"} of the if on line 22 was false (SDC_MODE = func)
```

### ケース S5: クロックとクロック間の関係を見る

```bash
sdcview clocks -c sdcview.json
sdcview clocks -c sdcview.json --format json
```

クロックの一覧 (周期・波形・ソース・届くレジスタ数・uncertainty / latency、波形があれば測定値) と、launch → capture の組ごとのパス数と扱い (timed / multicycle / false path / clock groups) を出します。

### ケース S6: パスごとに、どの制約が効いているか見る

```bash
sdcview paths -c sdcview.json                                # 全パス
sdcview paths -c sdcview.json --status multicycle,clock_groups
sdcview paths -c sdcview.json --clock CLK_EXT
sdcview paths -c sdcview.json --from 'u_core/u_mac/*' --to 'u_slow_ctrl/*'
sdcview paths -c sdcview.json --format md -o paths.md
```

```
u_core/u_mac/acc_reg       -> u_slow_ctrl/coef_q_reg     CLK_SYS -> CLK_DIV2
                               setup: multicycle     multicycle 2 -start: setup 10 ns  <- MCP 2 (exceptions.sdc:17)
                               hold : timed          hold 5 ns
```

### ケース S7: 波形と SDC を比べる

```bash
sdcview check -c sdcview.json --wave wave/sdc_demo_bug.vcd
```

```
error   CLOCK_PERIOD_MISMATCH        19.8 ns    clock CLK_EXT: tb_sdc_demo.u_sdc_demo.clk_ext has period 25 ns in the waveform, the SDC says 30 ns  -> the constraint is slower (optimistic) than the clock in the simulation
error   CASE_ANALYSIS_VIOLATED       952 ns     set_case_analysis 0 test_mode: the waveform has test_mode = 1 for 300 ns  -> the timing analysis assumes the constant; paths through test_mode are not checked in this mode
warning INPUT_DELAY_EXCEEDED         55.7 ns    input din changes 3.2 ns after the rising edge of CLK_SYS in the waveform; set_input_delay -max is 1.5 ns  -> the external delay in the testbench is larger than the constraint
...
2 error(s), 5 warning(s), 0 info
```

終了コードは 1 です (error あり)。

波形の階層 (テストベンチ) は自動で見つけます。合わないときは `--wave-scope tb.u_dut` や `--map clk_sys=tb.clk` で指定します。

### ケース S8: モード (Tcl 変数) を切り替える

```bash
sdcview sdc -c sdcview.json --sdc-var SDC_MODE=scan --only problems
```

SDC の前に Tcl 変数を設定します。サンプルでは scan モードの `if` の中が実行され、`set_case_analysis 0` は上書き、`set_false_path -from din -to dout` は効果なし (din → dout は直接の組み合わせパスではない) になります。

### ケース S9: HTML レポート・draw.io・SVG を出す

```bash
sdcview report -c sdcview.json -o report.html                       # HTML (1 ファイル)
sdcview report -c sdcview.json --drawio schematic.drawio --svg-dir svg   # draw.io (階層ごとのページ) と SVG
sdcview report -c sdcview.json --json sdc.json                     # 解析結果すべて
sdcview pins -c sdcview.json --depth 1 -o pins.md                  # 端子表 (SDC のクロック・制約付き)
```

draw.io はプロジェクトの作図規則どおり、クロック = 緑、データ = 青、その他 = 黒で出力します (GUI と HTML ではクロックごとに色分け)。

### ケース S10: RTL なしで SDC だけ見る

```bash
sdcview sdc clocks.sdc io.sdc exceptions.sdc
```

RTL が無いと、オブジェクト名は書かれたとおりに受け付けます (存在の確認・パス解析はしません)。クロックの定義・generated clock の波形・記述の状態 (上書き・未実行など) は見られます。

### ケース S11: セッションファイルを作る

```bash
sdcview init a.sdc b.sdc -f design_rtl.f --top MY_TOP --wave sim.vcd -o my_session.json
```

### ケース S12: ブロック図で下の階層まで見る

子の箱の中に下の階層を描いて、クロックの色・タグ・バッジごと掘り下げます (操作は UPF Power Viewer と同じです。[UPFVIEW.md の 7.4 節](UPFVIEW.md#74-下の階層まで表示する-階層の深さ))。

GUI で見る場合: ブロック図の上のバーの **階層 +** (`]`) / **−** (`[`)、**すべて展開** (Ctrl+])、**1 階層** (Ctrl+[)。一つの箱だけ開くときは箱の左下の **＋**、たたむときは左上の **−**。

```bash
sdcview gui -c sdcview.json
```

HTML レポートで深さを切り替えたい場合: `--depth` (数か `max`) を付けて出し、ブラウザで **Depth − / +** を押します。

```bash
sdcview report -c sdcview.json --depth max -o report.html
```

draw.io / SVG を下の階層まで描きたい場合:

```bash
sdcview report -c sdcview.json --depth 2 --drawio schematic_depth2.drawio --svg-dir svg_depth2
```

![SDC Viewer の深さ 2](docs/images/sdc_gui_depth.png)

*すべて展開 (この設計では深さ 2) にしたところ。CORE の箱の中に MAC と配線が出ています。CORE の中の `clk` の配線も CLK_SYS の色で、`rx_data` の `CDC` タグは箱の縁の内側 (ポート名の手前) にあります。タイムチャートのクロックの行をクリックしたときの強調表示は、箱の中の配線にも効きます。*

### ケース S13: Cadence Xcelium の SHM / VWDB と比べる

`--wave` (またはセッションファイルの `"wave"`) に SHM (`waves.shm` フォルダ、またはその中の `.trn`) や VWDB (`.vwdb` フォルダ) を指定します。Cadence に付属の `simvisdbutil` / `vwdb2vcd` で一度 VCD にし、波形が変わらない間は変換した VCD を再利用します。ツールの探し方・設定 (`"wave_convert"`)・うまくいかないときの直し方は [README.md の 4 章「Cadence (Xcelium) の波形を使う」](README.md#cadence-xcelium-の波形を使う) にあります。

自分の設計の SHM と比べる場合:

```bash
sdcview check -c sdcview.json --wave sim/waves.shm
```

サンプルを Xcelium で動かして見る場合:

```bash
cd examples/sdc_demo/sim
make xcelium_shm
cd ..
sdcview gui -c sdcview_xcelium.json
```

---

## 5. 画面の見方

### 5.1 GUI

| 場所 | 内容 | 操作 |
|---|---|---|
| ブロック図 (上) | 1 階層ずつのブロック図 (**階層 +** で子の箱の中に下の階層も描く)。SDC クロックが通る配線はクロックの色 (灰色 = クロックらしい名前なのに SDC クロックが届かない)。モジュールの縁取り・副題 = 中のレジスタのクロック | ダブルクリックで下位へ。タグ・バッジのダブルクリックでその SDC 記述へ。ズームと階層 − / +・箱の ＋ / − は UPF 版と同じ (ケース S12) |
| タグ | `CLK` / `GEN` クロックソース、`IN` / `OUT` 入出力ディレイ (クロックの色)、`=0` / `=1` case analysis、`FP` / `MCn` / `MAX` 例外、`CDC` 別ソースのクロックからのデータ (灰色 = 切断済み、赤 = まだタイミング検証される)、`!` 未制約 | マウスを乗せると詳細 |
| バッジ (モジュール右上) | `GEN`、`MCP` / `FP` (中に例外の端点がある)、`CDC`、`CASE` (case analysis で無効になったパスがある) | ダブルクリックで記述へ |
| タイムライン (中) | 理想クロック (SDC の時刻原点を共有)、波形があれば測定クロック・case analysis の信号・遅れて到着した入力、違反 | クロックの組 / パスを選ぶと、setup (青) と hold (橙の破線) の矢印。クロックの行をクリックするとそのクロックを強調表示 (下の図)、case analysis / 入力の行をクリックするとその記述へ |
| SDC オブジェクト (左) | クロック (周期・種類・ソース・レジスタ数・不確かさ・レイテンシ・遷移時間・波形で測った周期)、クロックグループ、例外、case analysis、ポート | ダブルクリックで記述とブロック図へ |
| SDC の記述 (右、F2) | SDC のソースに状態の印 (✓ ◐ ✕ ∅ ⊘ !)。詳細に状態・理由・関係する記述と **値の決め方** (その記述の数値を当てはめた計算)。パスのタブは選んだ記述が決めたパス / 負けたパス | Shift+F2 で次の「有効でない」記述へ。マウスを合わせると記述の日本語の説明。「値の決め方」ボタン / F1 でヘルプの該当項目 |
| 下のタブ | チェック結果 (指摘)、クロック (送り × 受けの行列)、パス (全パス、状態で絞り込み)、ポート (入出力ディレイ)、ログ | チェック結果 / パスのダブルクリックで記述へ。ポートの表はマウスを合わせるとチップの中に使える時間 |
| メニュー | ファイル(&F)・表示(&V)・ヘルプ(&H) | ヘルプ: SDC の設定値の決め方 (F1)、画面の見方、キー操作 |

![クロックのタブ](docs/images/sdc_gui_clocks.png)

*クロックのタブの行列と、u_core 階層のブロック図。MAC の multicycle (setup 10 ns / hold 0 ns) の矢印を表示しています。*

![SDC の記述パネル](docs/images/sdc_gui_statements.png)

*io.sdc:8 は「一部上書き」。`ext_din` / `ext_vld` の CLK_SYS のディレイは、`-add_delay` の無い io.sdc:11 (CLK_EXT) で消えています。詳細の下に、この記述の値の決め方が続きます (次の節)。*

#### SDC の設定値の決め方 (ヘルプ、F1)

SDC の値 (周期・不確かさ・入出力ディレイ・multicycle の倍数など) をどう決めるかを、ヘルプと記述の詳細で示します。

```mermaid
flowchart LR
  F1["F1 / ヘルプ(&H) ><br/>SDC の設定値の決め方"] --> HELP["ヘルプのウィンドウ<br/>(左: 項目、右: 説明)"]
  BTN["記述パネルの「値の決め方」<br/>ツールバーの「値の決め方 (F1)」"] --> HELP
  LINK["記述の詳細の<br/>「ヘルプで詳しく (F1)」"] --> HELP
  SEL["記述を選ぶ"] --> CTX["記述の詳細: 値の決め方<br/>(要点 + この記述の値の計算)"]
  SEL --> TOPIC["F1 で開く項目 =<br/>選んだ記述の種類"]
  TOPIC --> HELP
  HOV["記述にマウスを合わせる"] --> TIP["ツールチップの最後に<br/>値の決め方の要点"]
  PORT["ポートの表にマウスを合わせる"] --> BUD["チップの中に使える時間"]
```

| ヘルプの項目 | 決めるもの | 決め方 (要点) | 記述を選んだときの計算 |
|---|---|---|---|
| create_clock | 周期・波形・ソース | 周期 = 1 / 周波数 (仕様・発振器・PLL の出力)。外部デバイス用は仮想クロック。余裕は周期でなく uncertainty で足す | 周期 → MHz、デューティ、届くレジスタの数 |
| create_generated_clock | -source・-divide_by / -multiply_by / -edges | RTL の分周器・MUX・ゲートの出力に定義。-divide_by は RTL の分周比 | 周期 = マスタの周期 ÷ N (× N) |
| set_clock_uncertainty | -setup / -hold | setup = ジッタ + スキューの見込み (CTS 前) + 余裕、hold = スキューの見込み + 余裕。CTS 後はスキュー分を外す | 周期に対する割合 |
| set_clock_latency | ソース / ネットワークのレイテンシ | ソース = クロックの元から定義点まで (early / late)、ネットワーク = CTS 前の挿入遅延の見込み | クロックごとの値 |
| set_clock_transition / set_propagated_clock | 遷移時間 / 実際のクロックツリーを使うか | CTS 前は目標の遷移時間、CTS 後は set_propagated_clock | 周期に対する割合 |
| set_input_delay | -clock・-max・-min | max = Tco(max) + 配線(max) − クロック差、min = Tco(min) + 配線(min) − クロック差 | チップ内 = 周期 − max − uncertainty (立ち下がり基準は半周期)。0 以下・周期の 2 割未満は注意。同じ値のポートはまとめて表示 |
| set_output_delay | -clock・-max・-min | max = Tsu + 配線(max) + クロック差、min = 配線(min) − Th + クロック差 (負になることが多い) | チップ内 = 周期 − max − uncertainty、min の意味 (エッジの何 ns 後まで保つか) |
| set_clock_groups | -asynchronous / -logically_exclusive / -physically_exclusive | 位相の関係が無い = 非同期、MUX で選ぶ = 論理的に排他、モード別に同じピン = 物理的に排他。上限が要る乗り換えは false path + max delay | グループと、元のクロック (ソース) |
| set_false_path | 切るパス | 同期化回路の乗り換え・ほぼ固定の設定・リセットやテスト論理だけ。緩めたいだけなら multicycle | 切ったクロックの組とパスの数 |
| set_multicycle_path | N・-setup / -hold・-start / -end | setup に N を書いたら同じ -from / -to で hold に N−1。遅い → 速いは -end、速い → 遅いは -start | 結果の setup / hold の関係、hold の戻し忘れ |
| set_max_delay / set_min_delay | 値・-datapath_only | CDC のバスは -datapath_only で送り側の周期 | 値と送り / 受けのクロックの周期 |
| set_case_analysis | 0 / 1 | モードで固定される信号に、そのモードの値 | 無効になったパスの数 |
| このビューアの設定 | sdcview.json の各キー | SDC の読む順、ファイルリスト、トップ、波形、モードの変数など ([10 章](#10-セッションファイル)) | - |

![SDC の設定値の決め方 (ヘルプ)](docs/images/sdc_help_guide.png)

*io.sdc:8 (set_input_delay) を選んで F1 を押したところ。左の一覧で「入力ディレイ」が選ばれ、決めるもの・決め方 (式)・例・このビューアで確かめること・根拠 (AMD / Intel のドキュメントへのリンク。クリックでブラウザが開く) が出ます。*

![記述の詳細の値の決め方](docs/images/sdc_gui_value_guide.png)

*記述の詳細の下の「値の決め方」。io.sdc:8 の入力ディレイ max 1.5 ns に対して、CLK_SYS の周期 5 ns と setup の uncertainty 0.2 ns から、チップの中 (入力ポート → 最初のレジスタ) に使える時間 3.3 ns を計算しています。同じ値のポートはまとめて表示し、あとの記述で置き換えられた制約にはその記述を示します。*

- 計算は理想クロック (遅延・スキュー 0) で、レイテンシは含めません。STA の代わりではなく、値の桁や式の当てはめを確かめるためのものです。
- ガイドの数値の例はサンプル (examples/sdc_demo) に合わせた説明用の値です。実際の値は、外部デバイスのデータシート、ボードの配線、PLL のジッタ、クロックツリーの目標などから決めてください。
- RTL を読み込んでいないときは、例外の値と -from / -to のクロックの周期だけを表示します。

#### クロックの強調表示

タイムチャートのクロックの行 (SDC clocks / Waveform clocks のどちらでも、名前の欄でも波形の上でも) をクリックすると、そのクロックを次の 4 か所でまとめて強調表示します。

```mermaid
flowchart LR
  CL["タイムチャートの<br/>クロックの行をクリック"] --> H["クロックを強調表示"]
  ST["create_clock の記述を選ぶ"] --> H
  OB["SDC objects のクロックを<br/>ダブルクリック"] --> H
  H --> A["SDC statements: 定義した記述を選んで<br/>理由を表示"]
  H --> B["SDC objects: クロックの項目を選択"]
  H --> C["ブロック図: クロックが通る配線を太く、<br/>CLK / GEN タグを太枠に"]
  H --> D["タイムチャート: 理想クロックと<br/>測定クロックの行を黄色に"]
```

![クロックの強調表示](docs/images/sdc_gui_clock_click.png)

*CLK_DIV2 の行 (赤丸) をクリックしたところ。右のパネルで create_generated_clock (clocks.sdc:16) が選ばれ、SDC objects の CLK_DIV2、ブロック図の `clk_div2` の配線 (CLKDIV → SLOW_CTRL の太い紫線)、タイムチャートの `CLK_DIV2` と `clk_out (CLK_DIV2)` の行が強調されています。下のステータスバーに周期とレジスタ数が出ます。*

- 仮想クロック (ピンに定義しないクロック、例: VCLK_SLOW) は配線が無いので、記述・オブジェクト・行だけを強調し、ステータスバーにその旨を出します。
- いま開いている階層にそのクロックの配線が無いときもステータスバーに出します。強調は残るので、クロックが使われている階層を開くとその配線が太くなります。
- 例外やポートなど、クロック以外の記述を選ぶと強調を消します。

#### マウスを合わせて日本語の説明を見る

![CDC タグの説明](docs/images/sdc_gui_tooltip.png)

*SYNC2 の入力 `d` の `CDC` タグにマウスを合わせたところ。どのクロックからどのクロックへの乗り換えか、始点と終点のレジスタ、扱い (クロックグループで切られている)、それを決めている記述 (`set_clock_groups ASYNC_EXT`、clocks.sdc:29) が出ます。*

| 場所 | 説明が出るもの |
|---|---|
| ブロック図 | タグ (`CLK` / `GEN` クロックソース、`IN` / `OUT` 入出力ディレイ、`=0` / `=1` case analysis、`FP` / `MCn` / `MAX` 例外、`CDC`、`!` 未制約)、バッジ、モジュールの箱と縁取り (中のレジスタのクロック)、ポート名、配線 (どのクロックが通るか)、中から出る線、フレームの名前 |
| SDC の記述パネル | 記述の行: 状態と意味、オプションごとの意味と評価後の値 (例: `$SYS_PERIOD` → 5.0、`[get_ports clk_sys]` → ポート clk_sys)、使った問い合わせの意味、状態の理由、関係する記述、値の決め方の要点 |
| チェック結果の表 | 日本語のメッセージと対処、重要度と出所、コード、原文 (英語) |
| ポートの表 | チップの中に使える時間 (入出力ディレイと基準クロックの周期・uncertainty から) |
| タイムチャート | 行の名前 (理想クロック / 測定クロック / case analysis / 遅れて到着した入力、グループの見出し、違反の行)、波形の上 (その時刻の値)、違反の印 |

HTML レポート・SVG・draw.io にも同じ説明が入ります (出力ごとの違いは [UPFVIEW.md の 7.2 節](UPFVIEW.md#72-マウスを合わせて日本語の説明を見る) と同じです。HTML レポートではタグ・バッジのダブルクリックで記述へ移動します)。

### 5.2 HTML レポート

1 ファイルで、指摘、クロック表と理想波形、クロック間の関係の行列 (セルをクリックすると最も厳しいパスの launch / capture エッジを矢印で表示)、波形との比較 (全体と最初の違反付近の拡大)、ブロック図 (階層タブ・ズーム。`--depth` を付けると Depth − / + で深さを切り替え)、パス表 (状態で絞り込み)、ポート表、SDC の記述の状態 (クリックで理由)、**SDC の設定値の決め方** (クリックで開く。GUI のヘルプと同じ内容) を含みます。記述の行にマウスを合わせると日本語の説明 (最後に値の決め方の要点) が浮き出し、ブロック図の部品と理想クロック波形の行にはブラウザのツールチップで日本語の説明が出ます。

![relationship](docs/images/sdc_report_relationship.png)

![waveform comparison](docs/images/sdc_report_wave.png)

![statements](docs/images/sdc_report_statements.png)

---

## 6. 解析の仕組み

### 6.1 SDC の評価とオブジェクト名

SDC の制約コマンドは記録だけを行う Tcl の proc に置き換え、`info frame` でファイルと行を取ります。オブジェクト問い合わせは本当に実行し、種類付きの名前 (`port:din`、`pin:u_core/rx_data`、`cell:u_core/rx_q_reg`、`clock:CLK_SYS`) のリストを返すので、`foreach_in_collection` や `sizeof_collection` で計算するスクリプトも動きます。

| 種類 | 名前の例 | 元 |
|---|---|---|
| port | `din`、`din[3]` | トップのポート |
| cell | `u_core`、`u_core/u_mac` | 階層インスタンス |
| cell | `u_core/rx_q_reg` (ref_name = REG) | RTL のレジスタ (変数 `rx_q`) |
| pin | `u_core/din`、`u_core/rx_q_reg/CK`・`/D`・`/Q` | 階層ピン、レジスタのピン |
| net | `coef`、`u_core/mac_acc` | 各階層の信号 |
| clock | `CLK_SYS` | create_clock / create_generated_clock |

照合規則: ワイルドカードは `*` と `?` だけで、階層の区切り `/` をまたぎません (`get_pins */clk` は 1 段下だけ、`-hierarchical` で全階層)。角かっこはそのまま (`{din[3]}` はビット 3)。末尾のビット指定は `[3]`、`[7:4]`、`[*]` に対応します。

波かっこなしの `get_ports din[3]` は、標準の Tcl では `[3]` がコマンド置換になり `invalid command name "3"` で失敗します。一方 Vivado や Quartus (natural bus naming) はバスのビットとして読むため、そのように書かれた SDC はよくあります。sdcview は後者に合わせてビット指定として読み (`3`、`7:4`、`*` という名前の未知コマンドだけ)、info の SDC_BUS_INDEX_UNBRACED で「波かっこで囲めばどのツールでも通る」と知らせます。

### 6.2 RTL から作るタイミンググラフ

| 抽出するもの | 例 (サンプル) |
|---|---|
| レジスタ、クロック信号とエッジ、非同期リセット | `CORE.rx_q`: clk、posedge、非同期 rst_n |
| 代入ごとのデータ依存 (条件を含む) | `rx_q <= rx_data` (条件 `sync_tgl != tgl_q`) → rx_data、sync_tgl、tgl_q |
| 組み合わせ回路 | `assign coef_out = mac_acc ^ {...cfg_mode}` |
| 階層の接続 | `u_core/rx_data` ← `rx_data` ← `u_rx_if/rx_data` |

非同期リセットの分岐 (`if( !rst_n ) ... else ...` の最初の分岐) はデータ依存から外し、リセット端子への recovery / removal パスとして扱います。

### 6.3 クロックの伝搬と generated clock

- クロックはソース (ポート / ピン / ネット) から組み合わせ回路と階層接続を前方にたどり、レジスタで止まります。
- 別のクロックが定義された点では止まります (`-add` のときは通過)。後から同じソースに `-add` なしで定義したクロックは前のクロックを置き換え、同じ名前は再定義します。
- generated clock のマスタは `-master_clock`、無ければ `-source` の点に届いているクロックです。波形は `-edges {1 3 5}` = マスタのエッジ 1 で立ち上がり、3 で立ち下がり、5 で次の立ち上がり (エッジは最初の立ち上がりから数える)、`-divide_by N` = エッジ {1, N+1, 2N+1}、`-multiply_by M` = 周期 / M (`-duty_cycle` 既定 50 %)、`-invert`、`-edge_shift` です。
- レジスタのクロック端子にクロックが届かないときは、駆動元をたどって「分周器のレジスタ出力なので create_generated_clock が必要」のように理由を示します。

### 6.4 定数 (case analysis) とパスの無効化

`set_case_analysis 0 [get_ports test_mode]` の値はポート → 下位ピン → `assign` を通って伝わります (レジスタは通りません)。条件が定数になった `test_mode ? din : mac_acc` は片方の枝が消えるため、そのモードでは `din -> u_core/dout_q_reg` のパスが存在しません。sdcview は定数あり / なしでパスを 2 回求め、差分を「case analysis で無効になったパス」として記述と結び付けます。

### 6.5 例外の優先順位

| 優先度 | 種類 |
|---:|---|
| 1 | `set_clock_groups` (例外ではないが最優先。両方向を切る) |
| 2 | `set_false_path` |
| 3 | `set_max_delay` (setup) / `set_min_delay` (hold) |
| 4 | `set_multicycle_path` |

同じ種類のあいだでは、パスに当てはまった条件で比べます (点数が高い方が勝ち、同点なら後の記述)。

| 条件 | 点数 |
|---|---:|
| `-from` の端点オブジェクト (ポート / セル / ピン) | 16 |
| `-to` の端点オブジェクト | 8 |
| `-through` (個数によらない) | 4 |
| `-from` のクロック | 2 |
| `-to` のクロック | 1 |

`set_case_analysis` / `set_disable_timing` で消えたパスには例外は掛かりません。記述の状態では、false path がクロックグループや別の false path に負けた場合は「どちらでも切れる (冗長)」として一部上書きに数えません。multicycle / max / min がリセット (recovery) パスで false path に負けた場合も同じです。

### 6.6 setup / hold の関係と multicycle

```mermaid
flowchart LR
  A["launch エッジ L<br/>(launch クロック、<br/>レジスタのエッジ)"] -->|"setup = C - L<br/>(L より後で最も近い C、<br/>共通周期内で最小)"| B["capture エッジ C"]
  B --> H1["hold 1 = (C の 1 つ前) - L"]
  A --> H2["hold 2 = C - (L の次)"]
  H1 --> HOLD["hold = max(hold 1, hold 2)"]
  H2 --> HOLD
```

| 記述 | 動き | 例 (CLK_SYS 5 ns → CLK_SYS) |
|---|---|---|
| (なし) | setup 1 / hold 0 | setup 5 ns / hold 0 ns |
| `-setup N` (既定 `-end`) | capture エッジを N-1 周期後ろへ。hold も一緒に動く | N=2: setup 10 ns / hold **5 ns** |
| `-setup N -start` | launch エッジを N-1 周期前へ | CLK_SYS → CLK_DIV2 (10 ns) で N=2: setup 10 ns / hold **5 ns** |
| `-hold M` (既定 `-start`) | hold の launch エッジを M 周期後ろへ | N=2、M=1: hold 0 ns |
| `-hold M -end` | hold の capture エッジを M 周期前へ | |

hold を戻していない multicycle (hold > 0) は `MCP_HOLD_NOT_ADJUSTED` で指摘します。

### 6.7 入出力ディレイの置き換え (-add_delay)

- `-add_delay` なしの `set_input_delay` / `set_output_delay` は、そのポートの **別の** (クロック, クロックエッジ, reference pin) のディレイを消します。
- 同じ (クロック, エッジ, reference pin) なら、指定した `-max` / `-min` / `-rise` / `-fall` の値だけを上書きします (`-max` の後の `-min` は両方残る)。
- `-max` だけ (または `-min` だけ) を指定したときは、もう一方にも同じ値を使います。

### 6.8 記述の状態

| 状態 | 意味 (SDC) |
|---|---|
| ✓ 有効 | 書いたとおりに効いている |
| ◐ 一部上書き | 一部のポート / パスで別の記述に取られた (例: 一部のポートのディレイが後の記述で消えた、一部のパスでより強い例外が勝った) |
| ✕ 上書き | すべて別の記述に取られた (クロックグループ、より具体的 / 後の例外、後の記述で値が置き換わった、クロックが再定義された) |
| ∅ 効果なし | 実行されたが何にも当てはまらない (問い合わせが空、例外に当てはまるパスが無い、どこにも届かないクロック) |
| ⊘ 未実行 | Tcl が評価しなかった (`if` の分岐、呼ばれない proc、エラー後) |
| ! エラー | Tcl エラー、未知のコマンド、解釈できない引数 |
| ? 未解析 | 記録するが解析しないコマンド |

---

## 7. チェック項目

| コード | 重大度 | 内容 | 直し方の例 |
|---|---|---|---|
| SDC_TCL_ERROR | error | SDC の Tcl エラー | エラーの行を直す |
| SDC_UNKNOWN_COMMAND | error | 未知のコマンド (綴り違い、別ツールのコマンド、`din[3]` を波かっこで囲んでいない) | コマンド名・`{din[3]}` |
| SDC_BAD_ARGS | error | 引数を解釈できない (`-period` なし、`-edges` が偶数個 ...) | 引数を直す |
| SDC_NO_MATCH | warning | 問い合わせが何にも一致しない | 名前・パターンを直す |
| SDC_OBJECT_NOT_FOUND / SDC_CLOCK_NOT_FOUND | warning | 名前で書いたオブジェクト / クロックが無い (定義順の誤りを含む) | 定義を先に・名前を直す |
| SDC_OBJECT_KIND | warning | 種類の違うオブジェクト (例: `-clock` にポート、`set_input_delay` にセル) | 問い合わせを直す |
| SDC_EMPTY_OBJECTS | warning | 対象が空で何も制約しない | 対象を指定する |
| SDC_IO_DIRECTION | warning | 出力ポートに `set_input_delay` (またはその逆) | ポート・コマンドを直す |
| SDC_CLOCK_REPLACED | warning | `-add` なしの定義で既存クロックのソースが奪われた / 置き換えられた | 意図どおりか確認、`-add` |
| SDC_DESIGN | warning | `current_design` が RTL のトップと違う | `--top` か SDC を直す |
| SDC_BUS_INDEX_UNBRACED | info | 波かっこなしの `din[3]` をビット指定として読んだ (標準 Tcl では失敗) | `{din[3]}` |
| SDC_NOT_EVALUATED | info | `all_fanin` / `all_fanout` は評価しない (空を返す) | |
| CLOCK_SOURCE_NOT_IN_RTL | warning | クロックのソースが RTL のグラフに無い (伝搬しない) | ソース名を確認 |
| EXCEPTION_OBJECT | warning | 例外の -from / -to に始点 / 終点にならないもの (階層ピンなど) | `-through` にする・レジスタを指定する |
| UNCONSTRAINED_INPUT / UNCONSTRAINED_OUTPUT | warning | タイミングパスがあるのに入出力ディレイが無い | `set_input_delay` / `set_output_delay` か false path |
| PARTIALLY_CONSTRAINED_PORT | warning | バスの一部のビットだけにディレイ | バス全体を指定 |
| UNCLOCKED_REGISTER | warning | クロックの届かないレジスタ (理由付き) | create_clock / create_generated_clock |
| MULTIPLE_CLOCKS_ON_REGISTER | warning | 1 つのレジスタに排他でない複数のクロック | `set_clock_groups -logically_exclusive` か clock mux の case analysis |
| CLOCK_REACHES_NO_REGISTER | warning | どのレジスタにも届かず I/O ディレイにも使われないクロック | ソースを確認 |
| VIRTUAL_CLOCK_UNUSED | info | 使われていない virtual clock | 削除 |
| GENERATED_CLOCK_NO_MASTER / _MASTER_AMBIGUOUS / _ERROR | error / warning | マスタが見つからない・複数ある・波形を作れない | `-source` / `-master_clock` |
| CDC_TIMED | warning | 別ソースのクロックの間のパスがまだタイミング検証されている | `set_clock_groups -asynchronous`、false path、max delay |
| MCP_HOLD_NOT_ADJUSTED | warning | setup の multicycle に対応する hold の戻しが無い (hold > 0) | `set_multicycle_path N-1 -hold` (同じ -start / -end) |
| CASE_ANALYSIS_CONFLICT | warning | 同じ点に異なる case analysis (後が勝つ) | どちらかを削除 |
| RTL_MODULE_NOT_SCANNED | warning | 本体の無いモジュール (ブラックボックス) | ファイルを追加 |
| CLOCK_PERIOD_MISMATCH (波形) | error | 波形のクロック周期が SDC と違う | SDC か TB を直す |
| CLOCK_DUTY_MISMATCH (波形) | warning | デューティが `-waveform` と違う | |
| CLOCK_NOT_TOGGLING (波形) | warning | クロックが動いていない | |
| SIGNAL_NOT_FOUND (波形) | info | クロックのソースが波形に無い (比較しない) | `--wave-scope` / `--map` |
| GENERATED_CLOCK_EDGE_MISMATCH (波形) | warning | generated clock のエッジがマスタのエッジに乗っていない | 分周比・ソースを確認 |
| CASE_ANALYSIS_VIOLATED (波形) | error | case analysis の値と違う値になっている区間 | モード設定を確認 |
| INPUT_DELAY_EXCEEDED (波形) | warning | 入力がクロックエッジから `-max` より遅れて変化している | 外部条件か SDC を確認 |

---

## 8. サンプル (sdc_demo) で分かること

サンプルの詳細 (ブロック図、端子表、WaveDrom、シミュレーション手順) は [examples/sdc_demo/README.md](examples/sdc_demo/README.md) にあります。SDC には次の「よくある間違い」を意図的に入れています。

| 場所 | 書いてあること | sdcview の表示 |
|---|---|---|
| io.sdc:8-9 | 全入力に CLK_SYS 基準のディレイ | ◐ 一部上書き: `ext_din` / `ext_vld` は io.sdc:11 (CLK_EXT、`-add_delay` なし) で消える |
| io.sdc:18 | `set_output_delay ... [get_ports d_out]` (綴り違い) | ∅ 効果なし、SDC_NO_MATCH |
| (なし) | `dbg_out` に出力ディレイが無い | UNCONSTRAINED_OUTPUT、ブロック図の `!` |
| exceptions.sdc:5 | `set_case_analysis 0 test_mode` | ✓ 有効: `din -> u_core/dout_q_reg` など 2 パスを無効化 |
| exceptions.sdc:10 | `set_false_path -to led` | ✕ 上書き: より具体的な `-from cfg_mode` (exceptions.sdc:9) が同じパスを切っている |
| exceptions.sdc:13-14 | MAC の multicycle 2 / hold 1 | ✓ 有効: setup 10 ns / hold 0 ns |
| exceptions.sdc:17 | CLK_SYS → CLK_DIV2 の multicycle 2 `-start` (hold なし) | ◐ 一部上書き (cfg_mode のパスは FP)、MCP_HOLD_NOT_ADJUSTED (hold +5 ns) |
| exceptions.sdc:20 | 古い multicycle 3 CLK_EXT → CLK_SYS | ✕ 上書き: set_clock_groups ASYNC_EXT が先に切っている |
| exceptions.sdc:22-25 | `if {$SDC_MODE eq "scan"}` | ⊘ 未実行 (SDC_MODE = func)。`--sdc-var SDC_MODE=scan` で実行され、`-from din -to dout` は ∅ 効果なし |
| バグ注入波形 | clk_ext 25 ns、test_mode = 1 の区間、din が 3.2 ns 後に変化 | CLOCK_PERIOD_MISMATCH、CASE_ANALYSIS_VIOLATED、INPUT_DELAY_EXCEEDED |

---

## 9. 対応コマンド

| 分類 | コマンド | 解析 |
|---|---|---|
| クロック | create_clock、create_generated_clock、remove_clock、set_clock_groups、set_clock_uncertainty、set_clock_latency、set_clock_transition、set_propagated_clock | 伝搬・波形・関係・グループ・値の上書き |
| 入出力 | set_input_delay、set_output_delay | 置き換え規則、未制約、波形の到着時刻 |
| 例外 | set_false_path、set_multicycle_path、set_max_delay、set_min_delay (`-from` / `-to` / `-through`、`-rise_*` / `-fall_*`、`-setup` / `-hold`、`-start` / `-end`) | 優先順位、パスごとの決定 |
| モード | set_case_analysis (0 / 1) | 定数伝搬・パスの無効化 |
| 環境・DRC | set_load、set_driving_cell、set_drive、set_input_transition、set_max_transition、set_max_capacitance、set_max_fanout、set_dont_touch ... | 値の記録と上書き (ポート表・端子表に表示) |
| 設計 | set_units (`-time`)、set_operating_conditions、set_wire_load_model / mode、group_path、set_timing_derate ... | 記録 (`set_units -time` は時間の単位に反映) |
| 記録のみ | set_disable_timing、set_logic_zero / set_logic_one / set_logic_dc、set_sense / set_clock_sense、set_data_check、all_fanin、all_fanout | 記録 (値の上書きは追う。パスには反映しない) |
| 問い合わせ | get_ports / get_pins / get_cells / get_nets / get_clocks / get_generated_clocks / get_lib_cells、all_inputs / all_outputs / all_clocks / all_registers、current_design、current_instance | 実行 (6.1 節) |

---

## 10. セッションファイル

サンプルの `examples/sdc_demo/sdcview.json`:

```json
{
  "sdc": ["design/ip/SDC_DEMO/sdc/clocks.sdc", "design/ip/SDC_DEMO/sdc/io.sdc", "design/ip/SDC_DEMO/sdc/exceptions.sdc"],
  "filelist": ["sim/design_rtl.f"],
  "top": "SDC_DEMO",
  "wave": "wave/sdc_demo.vcd"
}
```

Xcelium の波形を使うセッションの例は `examples/sdc_demo/sdcview_xcelium.json` (`"wave": "wave/sdc_demo_xlm.shm"`) です。

パスはセッションファイルの場所からの相対です。コマンドラインの指定はセッションファイルより優先します。

| キー | 内容 | 既定 |
|---|---|---|
| `sdc` | SDC ファイル (この順に読む) | |
| `rtl` / `filelist` / `defines` / `incdirs` | RTL ファイル、ファイルリスト (.f)、マクロ、インクルードディレクトリ | |
| `top` | RTL のトップ (= `current_design`) | 自動 |
| `wave` / `wave_scope` / `signal_map` | 波形 (VCD / FST / GHW、Cadence の SHM / VWDB)、波形内のトップの階層、SDC 名 → 波形の変数名 | なし / 自動 / なし |
| `wave_convert` | Cadence の SHM / VWDB を VCD にする設定 (`simvisdbutil` / `vwdb2vcd` / `signals` / `vwdb2vcd_args` / `cache_dir` / `timeout` / `max_cache`)。コマンドでは `--wave-convert KEY=VALUE` | なし |
| `sdc_vars` | SDC の前に設定する Tcl 変数 (例: `{"SDC_MODE": "scan"}`) | なし |
| `sdc_search_path` | `source` の検索パス | |
| `sdc_backend` | `auto` / `tkinter` / `tclsh` / `mini` | `auto` |
| `rtl_backend` / `wave_reader` | `auto` / `slang` / `builtin`、`auto` / `wellen` / `python` | `auto` |
| `bundle_buses` | ブロック図でバスを 1 本にまとめる | `true` |
| `align_ideal` | 理想クロックを波形の最初のエッジに合わせて描く | `false` (SDC の時刻 0) |

---

## 11. 制限事項

- **静的タイミング解析 (STA) ではありません**: 遅延・スラックは計算しません。分かるのは「どのパスに、どのクロック関係と制約が掛かるか」です。
- **RTL レベルのパス**: レジスタは変数単位 (バスの各ビットを区別しない)、組み合わせ回路は信号単位です。合成後のネットリスト名 (`acc_reg_3_` など) とは異なる場合があります。インバータによるクロックの反転は追いません。
- **case analysis**: 0 / 1 のみ伝搬します (rising / falling は記録のみ)。伝搬は continuous assign とポート接続を通り、`always_comb` は通りません (枝の削除は行います)。
- **set_disable_timing**: 記録のみでパスは消しません。
- **バスは 1 つのオブジェクト**: `get_ports din[*]` や `get_ports din` はバス `din` を 1 つ返します (実ツールはビットごとに 8 個)。`sizeof_collection` の値が実ツールと違うことがあります。ビット指定 (`{din[3]}`) は区別します。
- **`-add` なしの別名クロック**: sdcview は Vivado / Synopsys と同じく、同じ対象の既存クロックを置き換えます。Quartus は別名のクロックを `-add` なしで定義すると新しい定義を無視します ([Quartus メッセージ 332083](https://resources.altera.com/quartushelp/23.1/msgs/msgs/wsta_clock_source_error.htm))。
- **クロックグループと false path の優先順位**はツールによって表現が異なります (sdcview は Vivado の順: クロックグループが上)。どちらもパスを切るので結果は同じです。
- **未知のクロック同士**: 別ソースのクロックは非同期とみなして CDC_TIMED を出します (同じ発振器から作られている場合は無視してください)。virtual clock は対象外です。
- **波形の比較**: ゼロ遅延の RTL シミュレーションなので、出力ディレイ側は比べません。入力の到着時刻はテストベンチのモデルを測っています。
- **Cadence の SHM / VWDB**: Cadence の変換ツール (`simvisdbutil` / `vwdb2vcd`) が要ります。この環境には Cadence のツールが無いため、同じコマンドラインを受け付ける代わりのツールでテストしています。

---

## 12. 追加したファイル

```
intentview/sdc/
├── __init__.py, __main__.py   python -m intentview.sdc
├── rtlgraph.py                RTL の走査 (レジスタ・クロック・依存・定数) と階層グラフ
├── objects.py                 オブジェクト表 (port / pin / cell / net) と問い合わせ・照合規則
├── tcleval.py                 Tcl の prelude (tclsh / tkinter) と MiniTcl 版の問い合わせ
├── model.py                   クロック・I/O ディレイ・例外・クロックグループ・case analysis
├── builder.py                 評価結果 → モデル (置き換え規則)
├── clocks.py                  理想波形・generated clock・setup / hold の関係
├── analysis.py                クロック伝搬・定数・パス・優先順位・チェック・波形比較
├── effect.py                  記述の状態 (UPF 版と同じ表示部品で表示)
├── schematic.py               ブロック図の色・タグ・バッジ
├── session.py                 入力一式の読み込み
└── cli.py                     sdcview コマンド
intentview/report/sdc_text.py     テキスト / Markdown / JSON
intentview/report/sdc_html.py     HTML レポート
intentview/gui/sdc_app.py         GUI
intentview/gui/help.py            ヘルプのウィンドウ (UPF と共通)
intentview/ja/sdc_guide.py        SDC の設定値の決め方 (項目・式・例・根拠と、記述ごとの計算)
examples/sdc_demo/             サンプル (RTL / SDC / TB / 波形 / ドキュメント)
tests/test_sdc.py              テスト 14 件
tests/test_ja_hover.py         日本語の説明・ラベル配置・クロックの強調表示のテスト 10 件 (UPF と共通)
tests/test_ja_gui.py           GUI の日本語化と SDC の設定値の決め方のテスト 9 件 (UPF と共通)
tests/test_hierarchy_depth.py  ブロック図の階層の深さのテスト 11 件 (UPF と共通)
tests/test_no_overlap.py       ブロック図の重なり (配線・名前・フレームの表題) のテスト 18 件 (UPF と共通)
tests/test_cadence_wave.py     Cadence の波形 (SHM / VWDB) のテスト 20 件 (UPF と共通、tests/cadence_fakes.py は変換ツールの代わり)
```

日本語の説明は `intentview/ja/` (UPF と共通) にあります: `commands.py` (SDC / UPF のコマンド・オプション・問い合わせの意味)、`reasons.py` (状態の理由の和訳)、`statements.py` (記述の説明)、`schematic.py` (ブロック図の部品)、`timeline.py` (タイムチャートの行)、`findings.py` (チェックのメッセージと対処)、`gui.py` (パスの決定・ポートの状態・クロックの種類など GUI の表の文)、`help.py` (画面の見方・キー操作)、`sdc_guide.py` (設定値の決め方)。SDC のタグ・バッジの説明は `intentview/sdc/schematic.py` で作ります。

UPF 版の部品も共通化しました (UPF 版の動作は変わりません): 記述の分割 (`upf/source.py` に追跡するコマンドの指定と `foreach_in_collection`)、MiniTcl の `info frame` (proc の本体は定義したファイルの行を返す)、ブロック図の線の色の上書きとタグ / バッジ、タイムラインの矢印と色、HTML の記述セクション。

---

## 13. 根拠 (外部エビデンス) と生成物の対応表

日本語の説明 (マウスを合わせたときの表示)、GUI の作り (ヘルプのウィンドウ、F1)、ブロック図の階層の深さ、Cadence の波形 (SHM / VWDB) の根拠 (Qt のツールチップ・QTextBrowser・QAction・QGraphicsView、SVG の title、draw.io の tooltip、入れ子のグラフのレイアウト、ドッグレッグ配線、simvisdbutil、Xcelium の Tcl など) は、UPF Power Viewer と共通なので [README.md の 7 章](README.md#7-根拠-外部エビデンス-と生成物の対応表) にまとめています。

**SDC の設定値の決め方** (ヘルプ・記述の詳細の計算) の根拠です。

| 外部エビデンス | 参照した内容 | 生成物の該当箇所 |
|---|---|---|
| [AMD UG949: Defining Input Delays](https://docs.amd.com/r/2023.1-English/ug949-vivado-design-methodology/Defining-Input-Delays) | 入力ディレイ max = Tco(max) + データ配線(max) + クロック → 外部デバイス(max) − クロック → FPGA(min)、min も同様 | `intentview/ja/sdc_guide.py` (入力ディレイの項目の式)、5.1 節の表 |
| [AMD UG1387: Defining Input Delays](https://docs.amd.com/r/2025.2-English/ug1387-acap-hardware-ip-platform-dev-methodology/Defining-Input-Delays) | クロックのレイテンシを別に指定した場合は、クロックの配線の項を入れない | 同上 (「set_clock_latency で別に書いた場合は…」) |
| [AMD UG1387: Defining Output Delays](https://docs.amd.com/r/en-US/ug1387-acap-hardware-ip-platform-dev-methodology/Defining-Output-Delays) | 出力ディレイ max = Tsu + データ配線(max) + クロック → FPGA(max) − クロック → 外部デバイス(min)、min = データ配線(min) − Th + クロック → FPGA(min) − クロック → 外部デバイス(max) | `sdc_guide.py` (出力ディレイの項目の式、min の意味の説明) |
| [AMD UG949: Defining Output Delays](https://docs.amd.com/r/en-US/ug949-vivado-design-methodology/Defining-Output-Delays) | 配線長がそろっていればクロックとデータの配線の項は打ち消し合う | 同上 (max ≒ Tsu、min ≒ −Th) |
| [Intel Timing Analyzer Cookbook: System Synchronous Input](https://www.intel.com/content/www/us/en/docs/programmable/683081/22-2/system-synchronous-input.html) / [Output](https://intel.com/content/www/us/en/docs/programmable/683081/22-2/system-synchronous-output.html) | 同じクロックで動く外部デバイスとの入出力の制約の作り方 (仮想クロックとボードの遅延) | `sdc_guide.py` (入出力ディレイの例、仮想クロック) |
| [Altera Community: 出力の制約の確認 (6.4 − 2.25 = 4.15 ns の例)](https://community.altera.com/discussions/fpga-device/need-help-to-verify-timing-constraints-on-output-pins-to-external-device/227306/replies/227311) | 周期から出力ディレイを引いた残りが FPGA の中に使える時間 | `sdc_guide.py` (`io_budget`: チップ内 = 周期 − max − uncertainty)、ポートの表のツールチップ |
| [Intel: Set Clock Uncertainty](https://resources.altera.com/quartushelp/19.3/analyze/sta/sta_db_set_clock_uncertainty.htm) | uncertainty はジッタ・スキュー・ガードバンドを表す | `sdc_guide.py` (不確かさの項目、周期に対する割合) |
| [AMD UG835: set_clock_uncertainty](https://docs.amd.com/r/2021.2-English/ug835-vivado-tcl-commands/set_clock_uncertainty) / [UG949: Additional Uncertainty](https://docs.amd.com/r/en-US/ug949-vivado-design-methodology/Additional-Uncertainty) | -setup / -hold を別に指定できる。余裕は周期を変えずに uncertainty で足す | 同上 (create_clock の項目の「余裕は uncertainty で」) |
| [Cadence Community: preCTS の latency / skew の設定](https://community.cadence.com/cadence_technology_forums/f/digital-implementation/47264/purpose-of-prects-stage-latency-skew-setting) | CTS 前は理想クロックなので、挿入遅延・スキューの見込みを与える | `sdc_guide.py` (レイテンシ・遷移時間・不確かさの CTS 前 / 後) |
| [Intel: Set Clock Latency](https://www.intel.com/content/www/us/en/docs/programmable/683243/22-1/set-clock-latency-set-clock-latency.html) / [AMD UG903: Clock Latency](https://docs.amd.com/r/2023.1-English/ug903-vivado-using-constraints/Clock-Latency) | ソースレイテンシ (early / late) とネットワークレイテンシ | `sdc_guide.py` (レイテンシの項目) |
| [AMD UG903: Example One (Division by 2)](https://docs.amd.com/r/2025.2-English/ug903-vivado-using-constraints/Example-One-Simple-Division-by-2) / [Intel Cookbook: Clock Divider](https://intel.com/content/www/us/en/docs/programmable/683081/22-2/basic-clock-divider-using-divide-by.html) | 分周レジスタの出力に create_generated_clock、-source はマスタのクロックピン | `sdc_guide.py` (生成クロックの項目、マスタの周期 ÷ N の計算) |
| [Intel: Set Clock Groups](https://www.intel.com/content/www/us/en/docs/programmable/683068/18-1/set-clock-groups-set-clock-groups.html) / [CLK-30042](https://www.intel.com/content/www/us/en/programmable/quartushelp/21.1/da_rules/clk_30042.htm) | 非同期 / 論理的に排他 / 物理的に排他の使い分け | `sdc_guide.py` (クロックグループの項目) |
| [AMD UG903: False Paths](https://docs.amd.com/r/2025.1-English/ug903-vivado-using-constraints/False-Paths) / [Constraining Asynchronous Signals](https://docs.amd.com/r/2022.1-English/ug903-vivado-using-constraints/Constraining-Asynchronous-Signals) | 検証しなくてよいパスだけを切る。非同期の乗り換えの扱い | `sdc_guide.py` (フォルスパスの項目) |
| [AMD UG903: set_multicycle_path Syntax](https://docs.amd.com/r/2023.2-English/ug903-vivado-using-constraints/set_multicycle_path-Syntax) / [Example Two (Setup=3 / Hold=2 -end)](https://docs.amd.com/r/en-US/ug903-vivado-using-constraints/Example-Two-Setup-3/Hold-2-end) / [Intel: Relaxing Setup with Multicycle](https://intel.com/content/www/us/en/docs/programmable/683243/22-1/relaxing-setup-with-multicycle-set-multicyle.html) | setup を N にしたら hold を N−1 で戻す。-start / -end の使い分け | `sdc_guide.py` (マルチサイクルの項目、結果の setup / hold と戻し忘れの表示) |
| [AMD UG949: Constraints on Individual CDC Paths](https://docs.amd.com/r/en-US/ug949-vivado-design-methodology/Constraints-on-Individual-CDC-Paths) / [UG835: set_max_delay](https://docs.amd.com/r/2024.1-English/ug835-vivado-tcl-commands/set_max_delay) | CDC のバスは set_max_delay -datapath_only で、値は送り側のクロックの周期 | `sdc_guide.py` (最大遅延の項目、送り側の周期との比較) |
| [AMD UG903: Case Analysis](https://docs.amd.com/r/2022.1-English/ug903-vivado-using-constraints/Case-Analysis) / [UG949: Case Analysis](https://docs.amd.com/r/2021.2-English/ug949-vivado-design-methodology/Case-Analysis) | モードで固定される信号に set_case_analysis。固定した信号を通るパスは解析されない | `sdc_guide.py` (case analysis の項目、無効になったパスの数) |

その他の根拠です。

| 外部エビデンス | 参照した内容 | 生成物の該当箇所 |
|---|---|---|
| [AMD UG903: Exceptions Priority](https://docs.amd.com/r/2022.1-English/ug903-vivado-using-constraints/Exceptions-Priority) | 重なったときの優先順位: Clock Groups > False Path > Max / Min Delay > Multicycle。クロックを使う例外はポート・ピン・セルを使う例外より常に低い | `intentview/sdc/analysis.py` (`_decide`、`_match` の点数)、本書 6.5 節 |
| [AMD UG906: Report Exceptions](https://docs.amd.com/r/2025.2-English/ug906-vivado-design-analysis/Report-Exceptions) | 上書きされて無視された例外を「部分 / 完全に上書き」として報告する考え方 | `intentview/sdc/effect.py` (一部上書き / 上書き)、本書 6.8 節 |
| [AMD UG949: Timing Exceptions Precedence and Priority Rules](https://docs.amd.com/r/en-US/ug949-vivado-design-methodology/Timing-Exceptions-Precedence-and-Priority-Rules) | より具体的な制約が優先。set_clock_groups は例外より上、set_case_analysis / set_disable_timing は例外より上 | `analysis.py` (定数で消えたパスには例外を掛けない)、本書 6.4〜6.5 節 |
| [Intel: Timing Exception Precedence](https://www.intel.com/content/www/us/en/docs/programmable/683243/25-3/timing-exception-precedence.html) | 同じ種類では -from ノード > -to ノード > -thru ノード > -from クロック > -to クロック、残りは順序依存 | `analysis.py` (`_match`: 16 / 8 / 4 / 2 / 1)、`effect.py` (`score_text`)、本書 6.5 節 |
| [AMD UG903: Exceptions Priority Example](https://docs.amd.com/r/2023.2-English/ug903-vivado-using-constraints/Exceptions-Priority-Example) | `-through` の個数は優先順位に影響しない | `analysis.py` (`-through` は個数によらず 4 点) |
| [AMD UG835: set_multicycle_path](https://docs.amd.com/r/2024.1-English/ug835-vivado-tcl-commands/set_multicycle_path) | hold は setup から導かれ、setup を N 周期動かすと hold は N-1 周期動く | `intentview/sdc/clocks.py` (`relationship`)、`analysis.py` (MCP_HOLD_NOT_ADJUSTED) |
| [AMD UG903: set_multicycle_path Syntax](https://docs.amd.com/r/2023.2-English/ug903-vivado-using-constraints/set_multicycle_path-Syntax) | 既定は setup 1 / hold 0、hold の関係は 2 つ (前の capture エッジ / 次の launch エッジ) | `clocks.py` (`relationship` の hold 1 / hold 2)、本書 6.6 節 |
| [AMD UG903: Setup=3 (-start) / Hold=2](https://docs.amd.com/r/2025.2-English/ug903-vivado-using-constraints/Example-Setup-3-start/Hold-2) | `-start` の setup は launch エッジを前へ、`-hold` の既定 `-start` は launch エッジを後ろへ | `clocks.py` (`setup_start`、`hold_end`)、`tests/test_sdc.py` (`test_clock_relationships`) |
| [AMD UG903: Setup=3 / Hold=2 (-end)](https://docs.amd.com/r/en-US/ug903-vivado-using-constraints/Example-Two-Setup-3/Hold-2-end) | `-hold -end` は capture エッジを前へ。`-end` なしの hold は launch エッジを後ろへ動かす | `clocks.py` (`hold_end`) |
| [Intel: Multicycle Paths](https://www.intel.com/content/www/us/en/docs/programmable/683243/25-1/multicycle-paths.html) | setup の multicycle の既定は `-end` | `builder.py` (`ex.start` / `ex.end`)、本書 6.6 節 |
| [Intel: create_generated_clock](https://www.intel.com/content/www/us/en/docs/programmable/683432/21-4/tcl_pkg_sdc_ver_1.5_cmd_create_generated_clock.html) | マスタのエッジは最初の立ち上がりを 1 として数え、`-divide_by 2` と `-edges {1 3 5}` は同じ | `clocks.py` (`derive`)、本書 6.3 節 |
| [AMD UG903: Division by 2 With the -edges Option](https://docs.amd.com/r/2023.2-English/ug903-vivado-using-constraints/Example-Two-Division-by-2-With-the-edges-Option) | `-edges` はマスタのエッジ番号のリストで、立ち上がりから始まる | `clocks.py` (`derive`) |
| [AMD UG835: create_generated_clock](https://docs.amd.com/r/2023.1-English/ug835-vivado-tcl-commands/create_generated_clock) | `-multiply_by` / `-duty_cycle` (既定 50) / `-invert` / `-edge_shift` / `-combinational`、マスタが複数なら `-master_clock` | `builder.py` (`_c_create_generated_clock`)、`analysis.py` (`_master_of`) |
| [AMD UG903: About Clock Groups](https://docs.amd.com/r/2025.2-English/ug903-vivado-using-constraints/About-Clock-Groups) | set_clock_groups はグループ間のタイミングを両方向とも無視し、同じグループ内は無視しない | `intentview/sdc/model.py` (`ClockGroups.separates`) |
| [AMD UG835: set_clock_groups](https://docs.amd.com/r/en-US/ug835-vivado-tcl-commands/set_clock_groups) | `-group` が 1 つだけなら、そのグループのクロックは他のすべてのクロックと非同期 / 排他 | `model.py` (`ClockGroups.separates` の単一グループ) |
| [AMD UG894: A Brief Overview of Tcl](https://docs.amd.com/r/en-US/ug894-vivado-tcl-scripting/A-Brief-Overview-of-Tcl) | Vivado はオブジェクト名の一部と考えられる角かっこを評価しない (`get_pins a[0]/b[*]` と波かっこ付きが同じ) | `tcleval.py` (`BUS_INDEX_RE`、`::unknown`)、本書 6.1 節 |
| [Intel: enable_natural_bus_naming](https://www.intel.com/content/www/us/en/docs/programmable/683432/21-3/tcl_pkg_misc_ver_1.0_cmd_enable_natural_bus_naming.html) | `a[0]`、`a[*]` をエスケープなしでバス名として扱う | 同上 |
| [AMD UG835: General Tcl Syntax Guidelines](https://docs.amd.com/r/en-US/ug835-vivado-tcl-commands/General-Tcl-Syntax-Guidelines) | ビット指定のバスは波かっこで囲む (Tcl の規則) | `builder.py` (SDC_BUS_INDEX_UNBRACED の案内) |
| [Intel: Set Clock Groups](https://www.intel.com/content/www/us/en/docs/programmable/683243/21-3/set-clock-groups-set-clock-groups.html) | 共通の親を持たないクロックは無関係だが、グループに入れない限り乗り換えは検証される (8 ns と 10 ns なら 2 ns の setup) | `analysis.py` (CDC_TIMED) |
| [Intel: Exclusive Clock Groups](https://www.intel.com/content/www/us/en/docs/programmable/683243/25-1/exclusive-clock-groups-logically-exclusive.html) | -logically_exclusive は同時に使われないクロック (mux)、-physically_exclusive は同時に存在しないクロック | `analysis.py` (MULTIPLE_CLOCKS_ON_REGISTER の対処の案内) |
| [Quartus Help: Create Clock](https://resources.altera.com/quartushelp/18.0/analyze/sta/sta_db_create_clock.htm) | 既にクロックがある対象には `-add` なしで上書き。別のクロックの下流に定義したクロックはその点から前のクロックを止める | `builder.py` (`_define_clock`)、`analysis.py` (`_propagate` のブロック) |
| [Intel: create_clock](https://intel.com/content/www/us/en/docs/programmable/683432/21-3/tcl_pkg_sdc_ver_1.5_cmd_create_clock.html) | 同じ名前のクロックは上書き。`-name` が無ければ最初の対象の名前 | `builder.py` (`_c_create_clock`)、`tcleval.py` (`reg_clock`) |
| [Intel: set_input_delay](https://intel.com/content/www/us/en/docs/programmable/683432/21-4/tcl_pkg_sdc_ver_1.5_cmd_set_input_delay.html) | `-add_delay` なしでは同じ -clock / -clock_fall / -reference_pin 以外のディレイを消す。-min / -max の一方だけなら両方に同じ値 | `builder.py` (`_io_delay`)、本書 6.7 節 |
| [Quartus Help: set_input_delay](https://quartushelp.altera.com/current/tafs/tafs/tcl_pkg_sdc_ver_1.5_cmd_set_input_delay.htm) | 別クロックの `-add_delay` なしの指定で前のディレイが消える「よくある間違い」の例 | サンプル io.sdc:8-11、`effect.py` (`_io_status`) |
| [Tcl info manual](https://tcl.tk/man/tcl9.0/TclCmd/info.html) / [TIP 280](https://tip.tcl.tk/280) | `info frame` の辞書 (type / file / line)。ファイルで定義した proc の本体は、そのファイルの行を type source で返す | `tcleval.py` (`::sdcview::emit`)、`intentview/upf/minitcl.py` (`current_frame_file`) |
| [WaveDrom (svg.wavedrom.com)](https://cdn.jsdelivr.net/npm/wavedrom@3.6.1/README.md) / [wavedrom (PyPI)](https://pypi.org/project/wavedrom/1.9.0rc1/) | GitHub で JSON を画像表示する方法、Python で SVG 化 | `examples/sdc_demo/doc/make_wavedrom.py`、サンプルの README |
| [draw.io file format](https://www.drawio.com/docs/reference/file-format/) | mxfile → diagram → mxGraphModel | `intentview/render/drawio.py` (タグの追加) |
