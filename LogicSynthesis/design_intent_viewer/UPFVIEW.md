# UPF Power Viewer (upfview)

> Design Intent Viewer (`intentview` パッケージ) の UPF 用ビューアです。パッケージ全体 (インストール、ディレクトリ構成、テスト) は [README.md](README.md)、SDC 用のビューアは [SDCVIEW.md](SDCVIEW.md) を見てください。

UPF (IEEE 1801) の電源設計意図を、OSS で表示できる波形データベース (VCD / FST / GHW) や Cadence の波形 (Xcelium の SHM、Verisium Debug の VWDB) と組み合わせて可視化する Python アプリケーションです。

- **電源 ON/OFF のグラフィカル表示**: UPF の power switch / supply / domain 定義と波形中の制御信号から、ドメイン毎の ON / OFF / RAMP 区間、isolation・retention の動作、PST 状態を時間軸で表示します。
- **UPF で挿入されるセルの Schematic**: RTL の階層とポートを読み込み、`set_isolation` / `set_level_shifter` / `set_retention` / `create_power_switch` から論理合成で挿入されるセル (isolation cell, level shifter, retention, power switch) をモジュールのポート上に描画します。時刻カーソルを動かすと、OFF ドメインのグレー表示やクランプ中の isolation cell (オレンジ) が連動します。
- **波形が無いときの疑似確認**: シミュレーション波形が無くても、UPF と RTL から電源制御の手順 (isolation → save → switch off → ack / switch on → ack → restore → isolation 解除) と PST の正当な遷移経路を求めて **疑似波形** を生成し、波形と同じタイムライン・Schematic・チェックで確認できます ([5 章](#5-波形なしで確認する-疑似波形モード))。
- **GUI は日本語**: メニュー・パネル・記述の詳細・チェック結果・ヘルプ (F1) を日本語で表示し、マウスを合わせると記述やブロック図の記号を日本語で説明します ([7 章](#7-gui-の操作と見方))。
- **UPF のどの記述が有効か**: UPF のソースの各記述に「有効 / 一部上書き / 上書き / 効果なし / 未実行 / エラー」を表示し、時刻カーソルの位置で効いている節 (スイッチ状態、isolation enable、save / restore、PST・電源状態) を強調します。strategy の優先順位 (IEEE 1801) で、ポートごとにどの記述が勝ったかも分かります ([6 章](#6-upf-のどの記述が有効かを見る))。

![GUI](docs/images/gui_main_bug.png)

*サンプル設計 (バグ注入版) の 1.15 us 時点。PD_CPU は OFF で isolation がクランプ中 (オレンジ)、PD_DSP は RAMP_UP 中なのに isolation が解除されている (= 検出された違反)。右のパネルは UPF の各記述の状態で、黄色がその時刻に効いている節です (`SW_CPU` の `-off_state` など)。*

---

## 目次

1. [できること](#1-できること)
2. [全体構成と処理の流れ](#2-全体構成と処理の流れ)
3. [インストール](#3-インストール)
4. [使い方 (ケース別)](#4-使い方-ケース別)
5. [波形なしで確認する (疑似波形モード)](#5-波形なしで確認する-疑似波形モード)
6. [UPF のどの記述が有効かを見る](#6-upf-のどの記述が有効かを見る)
7. [GUI の操作と見方](#7-gui-の操作と見方)
8. [UPF からのセル推定ルール](#8-upf-からのセル推定ルール)
9. [チェック項目](#9-チェック項目)
10. [対応 UPF コマンド](#10-対応-upf-コマンド)
11. [セッションファイル](#11-セッションファイル)
12. [制限事項](#12-制限事項)
13. [ディレクトリ構成](#13-ディレクトリ構成)
14. [サンプル設計とテスト](#14-サンプル設計とテスト)
15. [根拠 (外部エビデンス) と生成物の対応表](#15-根拠-外部エビデンス-と生成物の対応表)

---

## 1. できること

| 機能 | 内容 |
|---|---|
| UPF 読み込み | Tcl として実行 (変数 / foreach / proc / `[file join ...]` / `load_upf -scope` / `set_scope`)。Tcl エンジンは tkinter → tclsh → 内蔵 MiniTcl の順に自動選択 |
| 波形読み込み | VCD (純 Python / pywellen)、FST (pywellen または GTKWave の `fst2vcd`)、GHW (pywellen) |
| RTL 読み込み | pyslang (SystemVerilog 完全エラボレーション) または内蔵パーサ (依存なし)。`.f` ファイルリスト、`+incdir+`、`+define+` 対応 |
| 電源タイムライン | Power domains / Power states (PST, add_power_state) / Isolation / Retention / Power switches / Supply nets / 制御信号 / 違反 |
| Schematic | 1 階層ずつ表示、ダブルクリックで下位へ。ISO (AND/OR 形状)、LS (三角)、PSW / RET バッジ、UPF 専用ネット (switch ack・isolation enable など) のタグ。ブロック図だけを拡大・縮小でき、縮小すると空いた高さが波形側に回る (GUI・HTML とも) |
| 電源ネットワーク図 | supply port → power switch → power domain の接続と ON/OFF |
| チェック | isolation 未有効化、save/restore タイミング、不正 PST 状態、禁止された状態遷移 (`describe_state_transition -illegal`)、制御信号 X、isolation / level shifter 漏れ (構造)、制御信号の供給元ドメイン、スイッチ状態定義の重なり / 抜け |
| 疑似波形 (波形なし) | UPF から制御値と手順を求め、PST の正当な経路で全状態を巡回する疑似波形を生成。シナリオ (`.pseq`) で任意の遷移・バグ注入。VCD / WaveDrom / 手順書 (Markdown) に出力 |
| 電源状態カバレッジ | PST / add_power_state の各状態に入った回数・初回時刻・滞在時間、状態遷移の回数 (波形・疑似波形の両方) |
| UPF の記述の有効性 | 記述ごとに有効 / 一部上書き / 上書き / 効果なし / 未実行 (if の分岐・proc) / エラーを判定し、ソース上に表示。時刻カーソルで効いている節を強調。ポートごとの strategy の決定 (IEEE 1801 の優先順位) |
| 日本語の説明 | マウスを合わせると日本語で説明。UPF の記述 (何をする記述か、各オプションの意味と評価後の値、状態の理由)、ブロック図の isolation セル / レベルシフタ / PSW・RET バッジ / モジュール / ポート / 配線 / 紫のタグ、タイムチャートの行。GUI では時刻カーソルの状態も出る。HTML・SVG・draw.io にも同じ説明が入る ([7.2 節](#72-マウスを合わせて日本語の説明を見る)) |
| GUI の日本語表示 | メニュー・ツールバー・パネル・記述の詳細と理由・ポートごとの strategy の決定・チェック結果 (メッセージと対処)・シナリオ・カバレッジ・信号の対応・ヘルプ (F1) を日本語で表示 ([7.3 節](#73-gui-の日本語表示とヘルプ)) |
| 出力 | HTML レポート (時刻スライダで再着色)、draw.io、SVG、PNG、WaveDrom (JSON+SVG)、端子表 (Markdown/CSV)、`check` の終了コード (CI 用) |
| SDC Viewer | `sdcview` コマンド。SDC の評価 (RTL へのオブジェクト問い合わせ)、クロックの伝搬と generated clock、例外の優先順位とパスごとの決定、setup / hold の関係、記述の有効性、静的チェックと波形との比較。GUI / HTML / draw.io / SVG / テキスト ([SDCVIEW.md](SDCVIEW.md)) |

---

## 2. 全体構成と処理の流れ

```mermaid
flowchart LR
  subgraph IN["入力"]
    UPF["UPF<br/>design_rtl.upf<br/>(load_upf -scope)"]
    RTL["RTL<br/>*.sv / design_rtl.f"]
    WAVE["波形<br/>VCD / FST / GHW<br/>Cadence SHM / VWDB"]
    CFG["session.json"]
  end
  subgraph CORE["upfview コア"]
    TCL["Tcl 実行<br/>tkinter / tclsh / MiniTcl"]
    MODEL["電源意図モデル<br/>domain / supply / switch / strategy"]
    NET["電源網解析<br/>supply group / 電圧"]
    DES["RTL 構造<br/>pyslang / builtin"]
    PLAN["挿入セル推定<br/>ISO / LS / RET / PSW"]
    WR["波形読み込み<br/>pywellen / python / fst2vcd"]
    PS["疑似プランナ<br/>(波形が無いとき)"]
    AN["時間解析<br/>ON/OFF / iso / ret / PST"]
    EFF["記述の有効性<br/>有効 / 上書き / 未実行"]
    LAY["Schematic レイアウト"]
  end
  subgraph OUT["出力"]
    GUI["PySide6 GUI"]
    HTML["HTML レポート"]
    DIO["draw.io / SVG / PNG"]
    WD["WaveDrom"]
    PIN["端子表"]
    CHK["check (CI) / upf"]
  end
  UPF --> TCL --> MODEL --> NET
  RTL --> DES
  MODEL --> PLAN
  NET --> PLAN
  DES --> PLAN --> LAY
  WAVE --> WR --> AN
  MODEL --> PS
  PLAN --> PS
  PS -. 疑似波形 .-> AN
  MODEL --> AN
  NET --> AN
  LAY --> GUI
  LAY --> HTML
  LAY --> DIO
  AN --> GUI
  AN --> HTML
  AN --> WD
  AN --> CHK
  PLAN --> PIN
  TCL --> EFF
  PLAN --> EFF
  AN --> EFF
  EFF --> GUI
  EFF --> HTML
  CFG -.-> CORE
```

```mermaid
sequenceDiagram
  participant U as ユーザー
  participant S as Session
  participant T as Tcl エンジン
  participant A as Analyzer
  U->>S: upfview gui -c session.json
  S->>T: UPF を評価 (load_upf / set_scope を記録)
  T-->>S: UPF コマンド列 (ファイル名・行番号付き)
  S->>S: 電源網・ドメイン所属・挿入セルを推定
  S->>A: UPF が参照する制御信号を波形から読み込み
  A-->>S: 区間 (ON/OFF, ISO, RET, PST) と違反
  U->>S: タイムラインをクリック (時刻 t)
  S-->>U: Schematic を時刻 t の状態で再着色
```

UPF の制御信号 (例: `u_pmu/isolate_CPU_CORE`) は UPF の design top からの相対パスです。波形中では `tb_lp_demo.u_lp_demo.u_pmu.isolate_CPU_CORE` (Verilator では `TOP.` 付き) になるため、各スコープで解決できる参照数を数えて **UPF design top に対応する波形スコープを自動検出** します。

---

## 3. インストール

Python 3.6 以上 (3.6.8 と 3.13 で動作確認)。Python 3.6 (RHEL 8 の標準の python3) で使う場合の手順と違い (PySide6 は 6.3 系、pyslang・pywellen は使えない) は [README.md の 3 章](README.md#python-36-rhel-8-の標準の-python3-で使う場合) にあります。

| パッケージ | 用途 | 必須 |
|---|---|---|
| PySide6-Essentials | GUI | GUI を使う場合 |
| pywellen | VCD / FST / GHW の高速読み込み | 任意 (無ければ純 Python VCD + `fst2vcd`) |
| Cadence の `simvisdbutil` / `vwdb2vcd` | SHM / VWDB を VCD に変換して読む | SHM / VWDB を使う場合 (Xcelium のインストール先の `tools/bin`。[README.md の 4 章](README.md#cadence-xcelium-の波形を使う)) |
| pyslang | SystemVerilog の完全エラボレーション | 任意 (無ければ内蔵パーサ) |
| wavedrom | WaveDrom JSON → SVG | 任意 |
| tclsh または tkinter | UPF を実 Tcl で評価 | 任意 (無ければ内蔵 MiniTcl) |

### ケース A: すべての機能を入れる

GUI・高速波形読み込み・SV エラボレーション・WaveDrom SVG を全部使う場合です。

```bash
cd design_intent_viewer
pip install -e ".[all]"
```

### ケース B: 依存なし (CLI のレポート / チェックのみ)

社内サーバでバイナリ wheel が入れられない場合などです。VCD は純 Python、UPF は MiniTcl (または tclsh)、RTL は内蔵パーサで動きます。

```bash
cd design_intent_viewer
pip install -e .
```

インストールすると `upfview` コマンドが使えます (`intentview upf`、`python -m intentview.upf` でも同じ)。同じパッケージに SDC Viewer (`sdcview`) も入っています ([SDCVIEW.md](SDCVIEW.md))。以前の `upfview` パッケージを入れていた場合は、先に `pip uninstall upfview` を実行してください ([README.md の 3 章](README.md#3-インストール))。

---

## 4. 使い方 (ケース別)

共通オプション: `--upf` (UPF)、`--wave` (波形)、`-f` (ファイルリスト、複数可)、`--rtl` (RTL ファイル)、`--top`、`-c` (セッションファイル)。セッションファイルとコマンドラインを併用した場合はコマンドラインが優先されます。`--wave` を省略すると UPF + RTL から疑似波形を作ります (`--scenario`、`--pseudo`、`--pseudo-opt` は [5 章](#5-波形なしで確認する-疑似波形モード))。

### ケース 1: サンプル設計を GUI で見る

同梱の LP_DEMO (3 電源ドメイン、階層 UPF、バグ注入波形) を開きます。

```bash
cd examples/lp_demo
upfview gui -c upfview_lp_demo.json
```

起動時に最初の違反時刻へカーソルが移動します。→ キーで次の電源イベント、Space で再生します。

### ケース 2: 自分の設計を GUI で見る (UPF + RTL + 波形)

UPF の design top のファイル、RTL のファイルリスト、シミュレーション波形を指定します。

```bash
upfview gui --upf design/ip/DUT_TOP/upf/design_rtl.upf \
            -f verif/project/sim/bulid/design_rtl.f --top DUT_TOP \
            --wave verif/project/sim/tests/DUT_TOP__sample/wave.fst
```

同じ設定を繰り返し使う場合は、GUI の File → Save session で JSON に保存し、次回から `-c` で開きます。

`--wave` には Cadence Xcelium の SHM (`waves.shm` フォルダ、またはその中の `.trn`) や Verisium Debug の VWDB (`.vwdb` フォルダ) も指定できます ([ケース 14](#ケース-14-cadence-xcelium-の-shm--vwdb-を使う))。

### ケース 3: CI で電源シーケンスをチェックする

違反があると終了コード 1 になります。レグレッションの後処理に入れる想定です。

```bash
upfview check -c upfview_lp_demo.json                       # error があれば exit 1
upfview check -c upfview_lp_demo.json --fail-on warning     # warning でも exit 1
upfview check -c upfview_lp_demo.json --json > result.json  # 機械可読
```

### ケース 4: HTML レポート・draw.io・SVG・WaveDrom を出力する

レビュー資料やドキュメント用です。HTML は 1 ファイル完結で、時刻スライダで Schematic が再着色されます。Schematic の上の Zoom バー (− / + / Fit / Fit width / 100% / Auto height) でブロック図だけを拡大・縮小でき、縮小すると下の Power timeline が上に詰まります ([7.1 節](#71-ブロック図だけを拡大縮小する))。

```bash
upfview report -c upfview_lp_demo.json -o doc/report.html \
       --drawio doc/schematic.drawio \
       --svg-dir doc/svg --svg-time 1.15us \
       --wavedrom doc/power_sequence.json --wavedrom-window 0:2us
```

### ケース 5: 端子表を作る

RTL ポートのコメント (`// ...`) を信号仕様として、電源ドメインと推定セル付きの端子表を Markdown / CSV で出力します。

```bash
upfview pins -c upfview_lp_demo.json --depth 1 -o doc/pins.md
upfview pins -c upfview_lp_demo.json --module CPU_CORE --format csv --lang en
```

### ケース 6: UPF だけを確認する (RTL・波形なし)

電源ドメイン・supply・strategy の解釈結果を確認します。GUI では電源ネットワーク図と、UPF だけから作った疑似波形のタイムラインが表示されます。

```bash
upfview info --upf design/ip/LP_DEMO/upf/design_rtl.upf
upfview gui  --upf design/ip/LP_DEMO/upf/design_rtl.upf
```

### ケース 7: 波形スコープ・信号の対応付けを手動で指定する

自動検出がうまくいかない場合 (同名信号が多い、UPF のネットが波形にダンプされていない等) です。GUI の「信号の対応」タブでも編集できます (波形の変数の欄を書き換えて「対応を適用」)。

```bash
upfview gui -c session.json --wave-scope TOP.tb_top.u_dut \
            --map u_pmu/isolate_CPU_CORE=TOP.tb_top.u_dut.u_pmu.iso_q
```

### ケース 8: Verilator の FST (2 値シミュレーション) を使う

Verilator は X を持たないため、リセット前の数サイクルで「ドメイン OFF なのに isolation 無効」と判定されることがあります。リセット解除前のチェックを無視します。

```bash
upfview check -c upfview_lp_demo.json --wave wave/lp_demo_verilator.fst --ignore-before 10ns
```

### ケース 9: supply を波形の信号で ON/OFF させる

テストベンチで外部電源 (トップの supply port) を落とす場合、その状態を表す信号を対応付けます (1 = ON)。

```bash
upfview gui -c session.json --supply-map VDD_AON=tb_top.vdd_aon_on
```

### ケース 10: Tcl エンジン・RTL パーサを指定する

既定は自動選択です。社内環境で tkinter が無い場合は tclsh、どちらも無い場合は MiniTcl が使われます。

```bash
upfview info -c session.json --upf-backend tclsh     # 実 Tcl で評価
upfview info -c session.json --upf-backend mini      # 内蔵 MiniTcl
upfview gui  -c session.json --rtl-backend builtin   # pyslang を使わない
```

### ケース 11: 波形が無い段階で RTL と UPF だけで確認する

`--wave` を付けずに起動すると疑似波形モードになります。詳しい使い方は [5 章](#5-波形なしで確認する-疑似波形モード) を参照してください。

```bash
upfview gui --upf design/ip/DUT_TOP/upf/design_rtl.upf -f verif/project/sim/bulid/design_rtl.f --top DUT_TOP
```

### ケース 12: UPF のどの記述が有効かを確認する

上書きされた strategy、効果の無い記述、通らなかった if の分岐を一覧します。詳しい使い方は [6 章](#6-upf-のどの記述が有効かを見る) を参照してください。

```bash
upfview upf -c upfview_lp_demo.json --only problems
```

### ケース 13: ブロック図で下の階層まで見る

ブロック図は 1 つの階層 (子のモジュール) ずつ表示しますが、子の箱の中に下の階層を描いて掘り下げられます ([7.4 節](#74-下の階層まで表示する-階層の深さ))。

GUI で見る場合: ブロック図の上のバーの **階層 +** (キー `]`) で 1 階層ずつ深く、**−** (`[`) で浅くします。**すべて展開** (Ctrl+]) で一番下まで、**1 階層** (Ctrl+[) でもとの表示です。一つの箱だけ開くときは箱の左下の **＋**、たたむときは左上の **−** をクリックします。

```bash
upfview gui -c upfview_lp_demo.json
```

HTML レポートで深さを切り替えたい場合: `--depth` (数か `max`) を付けて出力し、ブラウザで Schematic の上の **Depth − / +** (キー `[` / `]`) を押します。

```bash
upfview report -c upfview_lp_demo.json --depth max -o doc/report.html
```

draw.io / SVG を下の階層まで描きたい場合: 同じ `--depth` で、すべてのページ (階層) をその深さで描きます。

```bash
upfview report -c upfview_lp_demo.json --depth 2 --drawio doc/schematic_depth2.drawio --svg-dir doc/svg_depth2
```

### ケース 14: Cadence Xcelium の SHM / VWDB を使う

SHM / VWDB は形式が公開されていないため、Cadence に付属の `simvisdbutil` (SHM) / `vwdb2vcd` (VWDB) で一度 VCD にしてから読みます。変換した VCD はキャッシュに置き、波形が変わらない間は再利用します。ツールの探し方・設定 (`"wave_convert"`)・うまくいかないときの直し方は [README.md の 4 章「Cadence (Xcelium) の波形を使う」](README.md#cadence-xcelium-の波形を使う) にあります。

自分の設計の SHM を GUI で見る場合:

```bash
upfview gui -c session.json --wave sim/waves.shm
```

CI でチェックする場合 (simvisdbutil が PATH に無いときはツールを指定):

```bash
upfview check -c session.json --wave sim/waves.shm --wave-convert simvisdbutil=$XCELIUM_HOME/tools/bin/simvisdbutil
```

サンプルを Xcelium で動かして見る場合:

```bash
cd examples/lp_demo/sim
make xcelium_shm
cd ..
upfview gui -c upfview_lp_demo_xcelium.json
```

変換の結果 (使ったツール・コマンド・変換した VCD) を確かめる場合:

```bash
intentview wave examples/lp_demo/wave/lp_demo_xlm.shm
```

RTL シミュレーションの波形から電源の状態を再構成する点は、OSS のシミュレータの波形と同じです (UPF の低電力シミュレーション `-lps_1801` の結果を使う機能ではありません)。

---

## 5. 波形なしで確認する (疑似波形モード)

シミュレーション波形がまだ無い段階でも、UPF と RTL だけで電源シーケンスを疑似的に確認できます。`--wave` を指定しない (またはセッションの `wave` が空) と、upfview は UPF から **疑似波形** を生成し、通常の波形と同じ時間解析・タイムライン・Schematic・チェックにかけます。

![pseudo GUI](docs/images/gui_pseudo.png)

*疑似波形モード (サンプルの自動シナリオ、600 ns = SLEEP)。タイムライン先頭の「疑似シナリオ」に、シナリオのコマンドと UPF から生成した動作が並びます。下のシナリオのタブは手順の一覧です (生成された動作は日本語で表示)。*

### 5.1 何をしているか

```mermaid
flowchart LR
  UPF["UPF"] --> M["電源意図モデル"]
  RTL["RTL (.f)"] --> P["セル推定・接続<br/>(入力 isolation の送り側)"]
  M --> PL
  P --> PL["疑似プランナ<br/>制御値の求解 / 手順の生成<br/>PST の正当な経路探索"]
  SC["シナリオ .pseq<br/>(省略時は全 PST 状態を自動巡回)"] --> PL
  PL --> PW["疑似波形<br/>制御信号・ack"]
  PW --> AN["時間解析<br/>(波形と同じチェック)"]
  M --> AN
  AN --> OUT["GUI / HTML / WaveDrom / VCD<br/>手順書・カバレッジ・検出結果"]
```

1. **切り替えられる電源を洗い出す**: `create_power_switch` の出力と、`add_port_state` で `off` 状態を持つ (または PST で OFF になる) トップの supply port。
2. **スイッチの制御値を求める**: `-on_state` / `-off_state` / `-on_partial_state` の論理式を制御ポートの全組み合わせで評価し、ON / OFF になる値を決めます (例: `{sw_en}` → ON は `u_pmu/cpu_sw_en = 1`)。on と off が同時に真になる組み合わせ (`SWITCH_STATE_OVERLAP`) や、どの状態にもならない組み合わせ (`SWITCH_STATE_GAP`) もここで報告します。
3. **手順を生成する**: 1 回の電源切替で落ちるドメインと上がるドメインを求め (スイッチの直列接続も考慮)、次の順序で制御信号を変えます。

```mermaid
sequenceDiagram
  participant P as 疑似 PMU (upfview)
  participant D as 電源ドメイン
  Note over P,D: 電源断 (goto / domain off)
  P->>D: isolation 有効 (set_isolation の信号と sense)
  P->>D: retention save (パルス、posedge/negedge 1 本の場合は保持)
  P->>D: power switch OFF (-off_state を満たす値)
  D-->>P: ack (-ack_port、遅延は -ack_delay または option ack_delay)
  Note over P,D: 電源投入 (goto / domain on)
  P->>D: power switch ON (-on_state を満たす値)
  D-->>P: ack
  P->>D: retention restore
  P->>D: isolation 解除 (その信号を使う全 strategy の送り側が ON のとき)
```

4. **PST の正当な経路を通る**: 複数ドメインが変わる `goto` は、電源を 1 つずつ切り替え、途中の組み合わせもすべて PST の状態に一致する経路を幅優先探索で選びます。サンプルでは SLEEP → RUN を SLEEP → CPU_ONLY → RUN の順にし、PST に無い DSP_ONLY を避けます。`describe_state_transition ... -illegal` で禁止された PST 状態間の遷移も避けます。経路が無いときは直接の順序で実行し、`PSEUDO_NO_LEGAL_PATH` を出します。
5. **add_power_state の状態へ行く**: `goto PD_CPU.ISOLATED` のように指定すると、`-supply_expr` / `-logic_expr` を満たす電源と論理信号の組み合わせを探索してから同じ手順で移ります (論理信号は式に出てくるものだけ、値は 0/1 と式中の定数)。
6. **入力側 isolation の送り側**: `-applies_to inputs` の isolation は、RTL の接続からその入力を駆動するドメインを求め、そのドメインが落ちるときだけ有効にします。RTL が無い場合は「他の電源断可能ドメインのどれかが落ちるとき」として扱います。
7. **自動シナリオ**: 初期状態は ON の supply が最も多い PST 状態 (PST が無ければ全 ON)。PST の状態を定義順に巡回して初期状態に戻り、PST に無いスイッチ / supply port は 1 回ずつ OFF→ON します。巡回で通らなかった add_power_state の状態は `goto` を追加してもう一度実行します。

### 5.2 使い方 (ケース別)

#### ケース P1: GUI で疑似波形を見る

サンプル設計を波形なしで開きます。

```bash
cd examples/lp_demo
upfview gui -c upfview_lp_demo_pseudo.json
```

自分の設計では `--wave` を付けずに UPF と RTL を指定します。

```bash
upfview gui --upf design/ip/DUT_TOP/upf/design_rtl.upf \
            -f verif/project/sim/bulid/design_rtl.f --top DUT_TOP
```

GUI の「疑似波形(&P)」メニュー:

| メニュー | 内容 |
|---|---|
| 疑似波形を使う (UPF + RTL から生成、シミュレーションなし) | 波形を読み込んでいても疑似波形に切り替える |
| 自動シナリオ (PST のすべての状態) | 自動シナリオ (全 PST 状態の巡回) で作り直す |
| シナリオを開く (.pseq) | シナリオファイルを実行する |
| シナリオの編集・実行 (Ctrl+R) | シナリオを編集して「実行 (Ctrl+Enter)」。結果は即座にタイムライン・ブロック図・チェック結果に反映。編集画面の上にコマンドの説明 (日本語) |
| シナリオを保存 / 展開したシナリオを保存 | シナリオ / 展開済みシナリオ (1 行 = 1 信号変化) を保存 |
| 疑似波形を書き出す (VCD) | 疑似波形を VCD で保存 (GTKWave で表示可) |

下部の **シナリオ** のタブは手順 (ダブルクリックでその時刻へ)、**カバレッジ** のタブは電源状態と遷移のカバレッジです。

#### ケース P2: CI で UPF の電源シーケンスをチェックする

波形が無いと疑似波形で全 PST 状態を巡回し、error があれば終了コード 1 になります。RTL ができる前の UPF レビューや、UPF 変更時の回帰チェック向けです。

```bash
upfview check -c upfview_lp_demo_pseudo.json
```

#### ケース P3: 手順の一覧とカバレッジを端末で見る

```bash
upfview pseudo -c upfview_lp_demo_pseudo.json
```

時刻・シナリオのコマンド・生成された動作・信号値の表と、電源状態カバレッジ、検出結果を表示します。

#### ケース P4: 自動シナリオを編集して任意の遷移を試す

自動シナリオを書き出し、`goto` / `domain` / `set` などを書き換えて実行します。

```bash
upfview pseudo -c upfview_lp_demo_pseudo.json --quiet --template my.pseq
# my.pseq を編集
upfview pseudo -c upfview_lp_demo_pseudo.json --scenario my.pseq
```

#### ケース P5: 信号のタイミングをずらしてバグを注入する

展開済みシナリオは 1 行 = 1 信号変化 (絶対時刻 `at`) なので、行の時刻や値を変えるだけで順序違反を試せます。`at` だけのファイルは時刻順に並べ替えて実行するため、行を移動する必要はありません。

```bash
upfview pseudo -c upfview_lp_demo_pseudo.json --quiet --expand expanded.pseq
# 例: "at 950ns set u_dsp_core/isolate_DSP_CORE 0" を "at 880ns ..." に変更 (ack 前に解除)
upfview check -c upfview_lp_demo_pseudo.json --scenario expanded.pseq     # ISO_NOT_ENABLED を検出
```

バグ注入の例はサンプルの [`pseudo/lp_demo_bug.pseq`](examples/lp_demo/pseudo/lp_demo_bug.pseq) にあります (バグ注入シミュレーション波形と同じ PST_ILLEGAL と ISO_NOT_ENABLED を、波形なしで再現します)。

#### ケース P6: 疑似波形をファイルに出力する

VCD・WaveDrom (JSON+SVG)・手順書 (Markdown)・HTML レポートを出力します。PMU の設計仕様やレビュー資料の電源シーケンス図として使えます。

```bash
upfview pseudo -c upfview_lp_demo_pseudo.json --quiet \
       --vcd wave/lp_demo_pseudo.vcd \
       --wavedrom doc/pseudo/wavedrom/lp_demo_pseudo_tour.json \
       --steps doc/pseudo/lp_demo_pseudo_steps.md \
       --report doc/pseudo/lp_demo_pseudo_report.html
```

VCD は通常の波形として upfview に読み込むこともできます。トップの supply port を疑似的に落とす設計では、出力時に表示される `--supply-map` を付けてください。

#### ケース P7: タイミングの前提を変える

ack 遅延・信号変化の間隔・パルス幅・各状態の保持時間を変えます (シナリオ内の `option` でも指定可)。

```bash
upfview pseudo -c upfview_lp_demo_pseudo.json --pseudo-opt ack_delay=200ns --pseudo-opt hold=1us
```

#### ケース P8: 波形があっても疑似波形で確認する

シミュレーション波形と UPF 上の正しい手順を見比べたいときなどです。

```bash
upfview check -c upfview_lp_demo.json --pseudo
```

### 5.3 シナリオファイル (.pseq)

1 行 1 コマンド、`#` 以降はコメント、時間の単位を省略すると ns です。

| コマンド | 内容 |
|---|---|
| `option step\|ack_delay\|pulse\|hold <時間>` | 制御信号を変える間隔 (既定 10 ns)、ack 遅延 (50 ns)、save/restore パルス幅 (10 ns)、各状態の保持時間 (200 ns) |
| `option auto_ack on\|off` | ack をスイッチのモデルで自動駆動するか (既定 on) |
| `init <状態>` | t = 0 の初期状態 (PST 状態名、`OBJ.STATE`、`all_on`) |
| `goto <状態>` | PST 状態 / `PD_CPU.ISOLATED` などの add_power_state 状態 / `all_on` へ、正当な経路と正しい手順で移る |
| `domain <ドメイン> on\|off` | そのドメインの電源 (スイッチ / supply port) だけを正しい手順で切り替える (PST の経路は探さない) |
| `supply <port> on\|off\|<状態名>\|<電圧>` | トップの supply port を切り替える (`add_port_state` の状態名で電圧も指定可) |
| `set <信号> <値>` | 制御信号を直接変える (手順なし、バグ注入用)。値は `0` `1` `1'b0` `'h3` `x` など |
| `pulse <信号> [幅]` | 信号を反転して幅の後に戻す |
| `wait <時間>` / `hold [時間]` | 時間を進める |
| `label <文字列>` | タイムラインに注釈を付ける |
| `at <時間> <コマンド>` | 絶対時刻で実行。`at` だけのファイルは時刻順に並べ替えて実行 |

```text
# 例: CPU より先に DSP を起こし、ack を待たずに isolation を解除 (pseudo/lp_demo_bug.pseq)
option hold 150ns
init RUN
goto SLEEP                              # 正しい手順: DSP -> CPU の順に電源断
set   u_pmu/dsp_sw_en 1                 # CPU OFF / DSP ON は PST に無い  -> PST_ILLEGAL
wait  20ns
set   u_dsp_core/isolate_DSP_CORE 0     # ack (50 ns 後) より前に解除    -> ISO_NOT_ENABLED
wait  100ns
pulse u_dsp_core/ret_restore 10ns
wait  50ns
domain PD_CPU on
```

### 5.4 出力例

自動シナリオ (サンプル) の疑似電源シーケンスです (`upfview pseudo --wavedrom` で生成)。

![pseudo power sequence](examples/lp_demo/doc/pseudo/wavedrom/lp_demo_pseudo_tour.svg)

バグ注入シナリオを GUI で開いたところです。CPU が OFF のまま DSP が RAMP_UP になり (PST は ILLEGAL)、DSP の isolation がクランプしていません。

![pseudo bug](docs/images/gui_pseudo_bug.png)

### 5.5 疑似モードで分かること・分からないこと

| 分かること | 分からないこと |
|---|---|
| UPF 自体の一貫性 (スイッチの on/off 定義、PST の到達性と正当な遷移経路、isolation / retention 制御信号の有無、禁止遷移) | PMU の RTL が実際にその順序で信号を出すか (RTL はシミュレーションしません) |
| UPF が要求する正しい電源シーケンス (PMU 設計の仕様・WaveDrom として使える) | データ値の変化・X 伝搬・OFF ドメインの値破壊 |
| 手順を崩したときに何が違反になるか (シナリオ・展開済みシナリオの編集) | 実際の ack 遅延・クロック周期 (option の値は仮定) |
| 構造チェック (isolation / level shifter 漏れ、制御信号の供給元ドメイン、RTL に無い制御信号) | add_power_state の状態間の禁止遷移を避けた経路選び (経路は PST だけで選び、禁止遷移は解析で検出) |

RTL は、Schematic とセル推定、入力 isolation の送り側ドメインの決定、制御信号のビット幅、制御信号が RTL に存在するかの確認に使います。

---

## 6. UPF のどの記述が有効かを見る

UPF の記述 (コマンド 1 つ) ごとに「有効か」を判定し、UPF のソースの上に表示します。判定には Tcl の実行記録、RTL のポート、波形 (または疑似波形) を使います。同じ結果を次の 3 か所で見られます。

- GUI の右側の **UPF の記述** パネル (F2 で表示切替)
- HTML レポートの **UPF statements** セクション
- `upfview upf` コマンド (テキスト / Markdown / JSON)

GUI のパネルと HTML レポートでは、記述にマウスを合わせると、その記述の意味・各オプションの意味・状態の理由を日本語で表示します ([7.2 節](#72-マウスを合わせて日本語の説明を見る))。

![UPF の記述パネル](docs/images/gui_upf_statements.png)

*バグ注入波形の 1.15 us 時点で、63 行の `set_isolation ISO_CPU` をダブルクリックしたところ。右のパネルの行頭の印が記述の状態、黄色がその時刻に効いている節 (成り立っている `-on_state`、有効な `-isolation_signal`)、行末のタグがその時刻の状態 (`switch ON`、`clamping`、`holding (PD_CPU OFF)`) です。ISO_CPU は `cpu_irq_n` だけ ISO_CPU_IRQ (70 行、ポート指定) に負けるので「◐ 一部上書き」になり、下の欄にその理由が出ます。左の Schematic では、ISO_CPU が効いている `cpu_data` / `cpu_vld` のセルが青枠になります (`cpu_irq_n` の clamp 1 のセルは ISO_CPU_IRQ のもの)。*

```mermaid
flowchart LR
  T["Tcl 実行記録<br/>(コマンドごとのファイル・行)"] --> M["ソースの文と対応付け<br/>(if / foreach / proc の中も)"]
  M --> X{"実行された?"}
  X -- いいえ --> NE["⊘ 未実行<br/>通らなかった分岐・<br/>呼ばれない proc・エラー後"]
  X -- はい --> O["作った / 変えた UPF オブジェクト"]
  O --> P["ポートごとの strategy の決定<br/>(IEEE 1801 の優先順位)"]
  O --> U["使われているか<br/>(supply set / net / switch ...)"]
  P --> S["✓ 有効 / ◐ 一部上書き / ✕ 上書き / ∅ 効果なし / ! エラー"]
  U --> S
  W["波形 / 疑似波形の解析"] --> A["時刻ごとに効いている節<br/>(黄色) と状態タグ"]
  S --> V["GUI / HTML / upfview upf"]
  A --> V
```

### 6.1 状態の意味

| 印 | 状態 | 意味 | サンプルでの例 |
|---|---|---|---|
| ✓ | 有効 (in effect) | 記述どおりに効いている | `ISO_CPU_IRQ` (70 行) は `cpu_irq_n` に適用 |
| ◐ | 一部上書き (partly overridden) | 効いているが、一部のポート / 要素で、より優先度の高い記述に負けている | `ISO_CPU` (63 行) は `cpu_irq_n` だけ `ISO_CPU_IRQ` に負ける |
| ✕ | 上書き (overridden) | 対象のすべてを他の記述に取られている。または、同じ設定を後の記述が置き換えている | (サンプルには無し) 同じ strategy へ `map_isolation_cell` を 2 回書くと 1 回目 |
| ∅ | 効果なし (no effect) | 実行されたが、当てはまる対象が無い (一致するポートが無い、どこからも使われない supply set、ドメインの要素が RTL に無い など) | `create_supply_set SS_LV` (26 行) は、どのドメイン・strategy・電源状態からも使われていない |
| ⊘ | 未実行 (not executed) | Tcl で評価されていない (if の通らなかった分岐、呼ばれない proc、回らなかったループ、Tcl エラーの後) | DSP_CORE のブロック UPF で `DSP_RET_STYLE` が `full` のとき、`partial` 側の `set_retention` (40 行) |
| ! | エラー | Tcl エラー、未知のコマンド (綴り誤りなど)、引数を解釈できない、同じ優先度の strategy が同じポートに当たる | (サンプルには無し) `set_isolaton` のような綴り誤り |
| ? | 未解釈 | upfview が解釈しないコマンド。実行回数だけ数え、効果は判定しない | (サンプルには無し) `bind_checker` など ([10 章](#10-対応-upf-コマンド)) |
| · | Tcl | `set` / `if` / `foreach` などの Tcl。if の行には、通った分岐と通らなかった分岐を表示 | `if {$DSP_RET_STYLE eq "partial"}` (39 行) |

未実行の分岐には、条件に使われている Tcl 変数の値 (UPF を評価し終えた時点の値) を添えます。例えば `branch not taken: condition {$DSP_RET_STYLE eq "partial"} ... was false (DSP_RET_STYLE = full)` です。`--upf-var` で与えた変数には `(--upf-var)` が付きます。

### 6.2 時刻カーソルとの連動 (いま効いている記述)

波形 (または疑似波形) があるときは、時刻カーソルの位置で効いている節を黄色で示し、行末にその時刻の状態タグを出します。

| 記述 | 黄色になる節 | 行末のタグ |
|---|---|---|
| `create_power_switch` | 成り立っている `-on_state` / `-off_state` (`-on_partial_state` / `-error_state` も) | `switch ON` / `switch OFF` |
| `set_isolation` | `-isolation_signal` (enable が有効な間) | `clamping` / `pass-through` / `enable X` |
| `set_retention` | `-save_signal` / `-restore_signal` (パルスの間) | `saving` / `restoring` / `holding (PD_CPU OFF)` |
| `add_port_state` | 今の supply の状態に当たる `-state` | - |
| `add_pst_state` | 今の PST 状態の行 | `create_pst` の行に `PST RUN` / `PST ILLEGAL` |
| `add_power_state` | 今成り立っている `-state` | `state RUN` など |
| `describe_state_transition` / `add_state_transition` | 直前に起きた遷移が一致した節 (次の状態変化まで) | - |
| `create_power_domain` / `create_supply_net` / `create_supply_port` | - | `PD_CPU OFF` / `VDD_CPU_SW OFF` / `RAMP_UP` など |

### 6.3 strategy の優先順位 (どの記述が勝つか)

ドメイン境界のポートごとに、そのドメインの `set_isolation` / `set_level_shifter` を次の順で比べます。順位は IEEE 1801-2018 の 5.7 節 (Precedence) によります。

```mermaid
flowchart TD
  P["ドメイン境界のポート"] --> F{"適用条件<br/>-applies_to / -exclude_elements<br/>-source / -sink / -diff_supply_only<br/>(LS は -rule / -threshold も)"}
  F -- 当てはまらない --> NA["対象外 (理由を表示)"]
  F -- 候補 --> G["1. 要素の細かさ<br/>ポートの一部 > ポート > インスタンス > ドメイン全体"]
  G --> O["2. オプション<br/>-no_isolation / -no_shift > -source と -sink > どちらか一方 > なし"]
  O --> W{"1 つに決まる?"}
  W -- はい --> WIN["その strategy が有効<br/>負けた strategy は ◐ / ✕"]
  W -- いいえ --> AMB["同じ優先度 = エラー (5.7.9)<br/>upfview は後の記述を使い ! 表示"]
```

- retention は、より細かく指定した要素が、その部分を取ります。順位はレジスタ (信号) の指定、インスタンスの指定、ドメイン全体の順で、`-no_retention` が最も優先されます。例えばドメイン全体の `set_retention` と、その中のレジスタを指定した `set_retention` があると、前者は「◐ 一部上書き」になります。
- `-update` 付きの `set_isolation` / `set_retention` / `set_level_shifter` は、`-elements` / `-exclude_elements` を元の strategy に追加します。元の記述と同じ strategy として判定します。
- `map_isolation_cell` などは、対象の strategy が効果なし / 上書きなら「効果なし」になります。同じ strategy への 2 回目のマッピングがあると、1 回目は「上書き」です。

各ポートの決定 (有効な strategy、決め手になった優先度、負けた strategy とその理由、対象外の strategy とその理由、セルの有無) は、GUI のポートのタブ (理由は日本語。例: 「ISO_CPU_IRQ が優先 (ポート指定 > ドメイン指定)」)、HTML の Ports タブ、`upfview upf --ports` で見られます。

### 6.4 使い方 (ケース別)

#### ケース U1: GUI で見る

```bash
cd examples/lp_demo
upfview gui -c upfview_lp_demo.json
```

| 操作 | 内容 |
|---|---|
| F2 / 表示 → UPF の記述パネル | パネルの表示切替 |
| ファイル選択 (上のコンボボックス) | `load_upf` / `source` で読まれた UPF を切り替え。括弧内は「有効でない」記述の数 |
| ◀ / ▶、Shift+F2 | 前 / 次の「有効でない」記述 (◐ ✕ ∅ ⊘ !) へ移動 |
| 状態のチップ (`∅ 1` など) | その状態の記述へ順に移動 |
| 行をクリック | 下の欄に状態・理由・関係する記述 (リンク)・上書きされたポート・対象外のポート・動作している区間 (時刻リンク) を日本語で表示 |
| 行をダブルクリック | ブロック図の該当箇所へ移動し、その strategy のセル / バッジを青枠で強調 |
| ブロック図の ISO / LS セル、RET / PSW バッジをダブルクリック | その記述を開く |
| UPF ツリー (左) をダブルクリック | ブロック図に加えて、その記述も開く |
| 時刻に追従 | 時刻を動かしたとき、黄色になった記述までスクロール |
| ポートのタブ | ポートごとの strategy の決定。ダブルクリックで有効な記述へ |

#### ケース U2: 端末で一覧を見る

```bash
upfview upf -c upfview_lp_demo.json                    # 全記述と状態
upfview upf -c upfview_lp_demo.json --only problems    # 有効でない記述だけ (理由つき)
upfview upf -c upfview_lp_demo.json --why              # 有効な記述の理由も表示
```

`--only problems` の出力例:

```
UPF statements in effect - 59 UPF statements: 1 not executed, 1 no effect, 1 partly overridden, 56 in effect
legend: ! error  ⊘ not executed  ∅ no effect  ✕ overridden  ◐ partly overridden  ✓ in effect  ? not interpreted  · Tcl
Tcl variables used in conditions: DSP_RET_STYLE = full

== design/ip/LP_DEMO/upf/design_rtl.upf
   26 ∅  create_supply_set SS_LV -function {power VDD_LV} -function {ground VSS}
          - supply set SS_LV is not used by any power domain, strategy or power state
   63 ◐  set_isolation ISO_CPU -domain PD_CPU -applies_to outputs -clamp_value 0 -isolation_supply_set...
          - ISO_CPU applies to 2 port(s): u_cpu_core/cpu_data, u_cpu_core/cpu_vld
          - overridden on 1 port(s): u_cpu_core/cpu_irq_n (by ISO_CPU_IRQ)
          - overridden by line 70

== design/ip/DSP_CORE/upf/design_rtl.upf
   40 ⊘  set_retention RET_DSP -domain PD_DSP -elements {x_d1} -retention_supply_set SS_DSP_RET -save_...
          - branch not taken: condition {$DSP_RET_STYLE eq "partial"} of the if on line 39 was false (DSP_RET_STYLE = full)
```

#### ケース U3: ある時刻に効いている記述を見る

```bash
upfview upf -c upfview_lp_demo.json --at 1.15us
```

`>` はその時刻に効いている節がある記述、`[now: ...]` はその時刻の状態です (抜粋)。

```
   44 ✓> create_power_switch SW_CPU -domain PD_CPU ...   [now: switch OFF | active: off state OFF]
   63 ◐> set_isolation ISO_CPU -domain PD_CPU ...        [now: clamping | active: isolation enable]
   79 ✓  set_retention RET_CPU -domain PD_CPU ...        [now: holding (PD_CPU OFF)]
  111 ✓  create_pst PST_LP_DEMO -supplies {...}          [now: PST ILLEGAL]
   21 ✓  create_power_domain PD_DSP -include_scope ...   [now: PD_DSP RAMP_UP]
   24 ✓  set_isolation ISO_DSP_OUT -domain PD_DSP ...    [now: pass-through]
```

波形が無い場合は疑似波形 ([5 章](#5-波形なしで確認する-疑似波形モード)) の時刻で判定します。

#### ケース U4: ポートごとにどの strategy が勝ったか見る

```bash
upfview upf -c upfview_lp_demo.json --ports
```

```
u_cpu_core/cpu_irq_n               ISO PD_CPU               -> ISO_CPU_IRQ (design_rtl.upf:70)  [port]
                                   cell: yes
                                   overridden: ISO_CPU (ISO_CPU_IRQ wins: port beats domain)
```

#### ケース U5: Tcl 変数を変えて、通る分岐を確かめる

IP のブロック UPF にある設定用の変数を外から与えます。サンプルの `DSP_RET_STYLE=partial` では、40 行の `set_retention` (レジスタ `x_d1` だけを保持) が有効になり、45 行が未実行になります。

```bash
upfview upf -c upfview_lp_demo.json --upf-var DSP_RET_STYLE=partial --only problems
upfview gui -c upfview_lp_demo.json --upf-var DSP_RET_STYLE=partial
```

#### ケース U6: ドキュメントや CI に使う

```bash
upfview upf -c upfview_lp_demo.json --format md -o doc/upf_statements.md      # Markdown (見出しは --lang ja/en)
upfview upf -c upfview_lp_demo.json --format json -o upf_statements.json      # 機械可読
upfview upf -c upfview_lp_demo.json --fail-on problems                        # エラー・効果なし・上書き・未実行があれば exit 1
upfview upf -c upfview_lp_demo.json --fail-on error                           # エラーの記述があるときだけ exit 1
```

サンプルの出力: [examples/lp_demo/doc/lp_demo_upf_statements.md](examples/lp_demo/doc/lp_demo_upf_statements.md)

#### ケース U7: HTML レポートで見る

`upfview report` の HTML には **UPF statements** セクションがあり、時刻スライダと連動します。ファイルのタブ、状態のチップ、◀ / ▶、行クリックで理由、Ports タブがあり、GUI と同じ内容です。

![HTML の UPF statements](docs/images/report_upf_statements.png)

### 6.5 分かること・分からないこと

- **未実行の判定**: UPF コマンドが実行されたかは、Tcl の実行記録 (`info frame` のファイル・行番号) で判定します。`set` などの純 Tcl は記録しないため「Tcl」と表示します。ブロック (if の分岐、proc の本体など) の中の UPF コマンドが 1 つも実行されていなければ、そのブロック全体を未実行とします。
- **条件の変数の値**は、UPF を評価し終えた時点の値です。途中で値が変わる書き方では、分岐を評価した時点の値と違うことがあります。
- **ポート単位の判定**です。UPF 3.1 の path-based semantics (`-sink` に応じたネットの分割) は、ポート単位で近似します。`-rule` / `-threshold` は level shifter の適用条件として扱います。
- **「使われているか」の判定**は、upfview が解釈するコマンドからの参照で決めます。ツール独自のコマンドだけが参照する supply set などは「効果なし」と表示されることがあります。
- 波形の時刻で効いている節は、upfview の時間解析 ([8 章](#8-upf-からのセル推定ルール) の決め方) によります。

---

## 7. GUI の操作と見方

![DSP_CORE view](docs/images/gui_dsp_core.png)

*DSP_CORE を開いたところ。ブロック UPF の isolation (location self) はフレームの内側、上位 UPF の level shifter (inputs: self / outputs: parent) は内側と外側に描かれます。ポート名はフレームの外側 (入力は左、出力は右) に書き、内側の isolation / level shifter の記号や、中から出る線の名前と重ならないようにしています。右のパネルでは `LS_DSP_IN` の記述を開いており、適用された 7 ポートと、対象外のポートの理由が出ています。*

![子インスタンスの無いモジュールの中](docs/images/gui_leaf_scope.png)

*子インスタンスの無いモジュール (CPU_CORE) をダブルクリックで開いたところ。中にモジュールの箱が無いので、入力ポート (左) と出力ポート (右) から、その先がこのモジュールの中のロジックであることを表す短い点線と名前を出します。入力と出力の点線と名前は左右に分けて描き (1.0.0 ではフレームの中で重なっていました)、フレームは表題 (`CPU_CORE [u_cpu_core] {PD_CPU 0.90V}`) と中の名前をすべて囲む幅にします。UPF のオブジェクト (power switch の ack など) につながる紫のタグも、フレームの中 (入力ポートの右) に描きます。*

| 操作 | 内容 |
|---|---|
| タイムラインをクリック / ドラッグ | 時刻カーソル移動 (Schematic が連動) |
| Ctrl+ホイール (タイムライン) | 時間方向ズーム |
| Shift+ホイール / 右ドラッグ | 時間方向パン |
| ラベル列をダブルクリック | 全体表示 |
| → / ← | 次 / 前の電源イベント |
| Ctrl+→ / Ctrl+← | 次 / 前の違反 |
| Space | 再生 (電源イベントを順に進める) |
| Ctrl+G | 時刻指定ジャンプ (`1.2us` など) |
| モジュールをダブルクリック | 下位階層を開く (Backspace で上へ、Home でトップ) |
| ブロック図の上のバー / Ctrl+ホイール | ブロック図だけを拡大・縮小 (詳細は 7.1 節)、ドラッグでパン |
| 階層 − / + (`[` / `]`)、すべて展開 (Ctrl+])、1 階層 (Ctrl+[) | 子の箱の中に下の階層を描く深さを変える ([7.4 節](#74-下の階層まで表示する-階層の深さ)) |
| 箱の左下の ＋ / 開いた箱の左上の − | その箱だけ、その場で開く / たたむ (右クリックのメニューで、下をすべて展開) |
| チェック結果をダブルクリック | その時刻へジャンプ |
| UPF ツリーをダブルクリック | 該当ドメイン / セルの位置へ移動し、右の UPF の記述パネルでその記述を開く |
| F2 / 右の UPF の記述パネル | UPF の各記述の状態と、時刻カーソルで効いている節 ([6 章](#6-upf-のどの記述が有効かを見る)) |
| ブロック図の ISO / LS / RET / PSW をダブルクリック | その UPF の記述を開く |
| ブロック図の記号・ポート・配線、記述、タイムチャートの行、チェック結果の行にマウスを合わせる | 日本語の説明 ([7.2 節](#72-マウスを合わせて日本語の説明を見る)) |
| F1 / ヘルプ(&H) | 画面の見方・UPF の記述パネルの見方・疑似波形・キー操作のヘルプ ([7.3 節](#73-gui-の日本語表示とヘルプ)) |

| 表示 | 意味 |
|---|---|
| 白い箱 + 色付きの縁取り (halo) | モジュール (デジタル)。縁取りの色が電源ドメイン |
| 箱がグレー + 斜線 + `OFF` | 時刻カーソルでドメインが OFF |
| 箱が黄色 + `RAMP UP` / `RAMP DOWN` | スイッチ制御と ack が不一致 (立ち上げ / 立ち下げ中) |
| ISO `0` (AND 形状) / ISO `1` (OR 形状) | isolation cell (clamp 0 / clamp 1)。オレンジ = クランプ中 |
| LS (三角) | level shifter |
| 箱の内側 / 外側 | `-location self` / `parent` (`fanout` は受け側に点線で表示) |
| PSW / RET バッジ | power switch (緑 = ON) / retention (SAVE / RSTR で点灯) |
| 紫の点線タグ | RTL 上は未接続で UPF セルだけが使うネット (`cpu_pwr_ack ◂ SW_CPU ack`、`isolate_CPU_CORE ▸ ISO_CPU` など) |
| 線の色 | clock = 緑、データ (多ビット) / バス = 青、リセット・その他 = 黒、分岐点 = 丸 |
| 太線 | AXI / AHB / APB のポート群を 1 本に束ねたバス (`--no-bundle` で無効) |

![Power network](docs/images/gui_power_network.png)

*電源ネットワーク図 (900 ns)。SW_CPU / SW_DSP が OFF で、スイッチ出力の supply がグレー表示になっています。右のパネルの `SW_CPU` の記述では、成り立っている `-off_state` が黄色になり、ON / OFF だった区間が時刻リンクで出ています。*

### 7.1 ブロック図だけを拡大・縮小する

ブロック図の上の **バー** (GUI の表示は「ブロック図」) で、波形 (タイムライン) はそのままにブロック図だけを拡大・縮小します。**高さ自動** (既定で ON) のときは、ブロック図の枠の高さがズーム後の図の高さに追従するため、縮小すると空いた高さがそのまま下のタイムラインに回り、より多くの波形の行が見えます。

![schematic zoom](docs/images/gui_schematic_zoom.png)

*上のトップ画面 (37 %) から 23 % に縮小したところ。ブロック図の枠が低くなり、タイムラインに電源スイッチ / 電源ネットの行まで表示されています。*

```mermaid
flowchart LR
  Z["ズーム操作<br/>− / + / % 入力 / 全体表示 / 幅に合わせる / 100% / Ctrl+ホイール"] --> S["ブロック図だけを拡大縮小"]
  S --> A{"高さ自動"}
  A -- ON --> H["枠の高さ = ズーム後の図の高さ<br/>(上限 = 最大高さ)"]
  A -- OFF --> K["枠の高さは固定<br/>(はみ出た分はスクロール)"]
  H --> T["残りの高さをタイムラインに割り当て"]
  D["境界バー (GUI) / 枠の右下 (HTML) をドラッグ"] --> M["最大高さを変更"]
  M --> H
```

GUI の操作:

| 操作 | 内容 |
|---|---|
| `−` / `+` (Ctrl+- / Ctrl++、Ctrl+=、Ctrl+;) | 1.25 倍ずつ縮小 / 拡大 (ボタンのときは表示中央、Ctrl+ホイールのときはマウス位置を中心) |
| `%` 欄に数値を入力して Enter | 倍率を直接指定 (5 〜 800 %) |
| 全体表示 (F) | 図の全体を最大高さの枠に収める |
| 幅に合わせる (Shift+F) | 図の幅を枠の幅に合わせる (縦はスクロール) |
| 100% (Ctrl+1) | 等倍 |
| 高さ自動 | ON: 枠の高さが図に追従 / OFF: 枠の高さを固定 |
| ブロック図とタイムラインの境界バーをドラッグ | ブロック図の枠の最大高さを変更 (既定は中央エリアの半分) |
| ドラッグ | 図の表示位置を移動 (パン) |

HTML レポートでも、Schematic の上に同じ Zoom バー (表示は英語: Fit / Fit width / Auto height) があります (Ctrl+ホイールはページ全体ではなく図だけを拡大縮小、枠の右下をドラッグすると最大高さを変更、`+` / `-` / `0` キーで拡大 / 縮小 / 全体表示)。タブ (階層) ごとに倍率を覚えています。`--depth` を付けて出したレポートには、隣に **Depth − / +** (階層の深さの切り替え、[7.4 節](#74-下の階層まで表示する-階層の深さ)) も出ます。

![HTML レポートの Depth](docs/images/report_depth.png)

*`--depth max` で出したサンプルのレポート。Depth の「2 / 2」で、PMU の箱の中を描いた図を表示しています。− を押すと深さ 1 の図に切り替わります。*

### 7.2 マウスを合わせて日本語の説明を見る

ブロック図の記号やポート、UPF の記述にマウスを合わせると、何を表しているかを日本語で表示します。ポートの横の小さな記号 (isolation セル、レベルシフタ) は、UPF から論理合成で挿入されると推定したセルです。

![isolation セルの説明](docs/images/gui_tooltip_iso.png)

*1.15 us (PD_CPU が OFF) で、`u_cpu_core` の出力 `cpu_data` の横の記号にマウスを合わせたところ。どの `set_isolation` から推定したセルか、何をするか (PD_CPU の電源断のあいだ 0 に固定)、有効化の信号と論理、置き場所、セルの電源、ライブラリセル、形と色の意味、カーソルの時刻で有効か (固定中) が出ます。*

![記述の説明](docs/images/gui_tooltip_statement.png)

*UPF の記述パネルで 63 行の `set_isolation ISO_CPU` にマウスを合わせたところ。状態 (一部上書き)、この記述がすること、各オプションの意味と値、状態の理由 (`cpu_irq_n` だけ ISO_CPU_IRQ に負ける) が出ます。*

```mermaid
flowchart LR
  M["マウスを合わせる"] --> K{"どこに?"}
  K -- "ISO / LS の記号" --> A["推定したセル<br/>元の strategy・役割・有効化の信号・置き場所<br/>セルの電源・ライブラリセル・形と色の意味<br/>カーソルの時刻の状態 (GUI)"]
  K -- "PSW / RET バッジ" --> B["電源スイッチ / リテンション<br/>制御信号・ack・save / restore<br/>カーソルの時刻の状態 (GUI)"]
  K -- "モジュール・ポート・配線" --> C["インスタンスとモジュール、電源ドメインと電圧<br/>ポートの向き・ビット幅・RTL のコメント<br/>ポートのセル、配線の種類と接続先"]
  K -- "UPF の記述" --> D["状態と意味、オプションごとの意味と評価後の値<br/>状態の理由、関係する記述"]
  K -- "タイムチャートの行" --> E["行が表すもの<br/>(ドメイン・isolation の有効化・save / restore ...)"]
```

| 場所 | 説明が出るもの |
|---|---|
| ブロック図 | isolation セル (`0` / `1` の記号)、レベルシフタ (`LS` の三角)、PSW / RET バッジ、モジュールの箱と縁取り (電源ドメイン)、状態の文字 (OFF / RAMP UP)、ポート名 (モジュール内・スコープのフレーム)、配線と分岐点、紫の点線タグ (UPF だけが使うネット)、中から出る線 (スタブ)、フレームの名前、電源ネットワーク図のスイッチ・ドメイン・電源 |
| UPF の記述パネル | 記述の行 (複数行の記述はどの行でも)。コメント行や空行では出ません |
| タイムチャート | 行の名前 (グループの見出し・違反の行も)、波形の上 (その時刻の値)、違反の印 |
| チェック結果の表 | 日本語のメッセージ、意味、対処、コード、原文 (英語) |
| ポートのタブ・信号の対応のタブ | 理由・使い道の全文 |

出力ごとの違い:

| 出力 | 説明の出し方 | 時刻カーソルの状態 | 操作の案内 |
|---|---|---|---|
| GUI | ツールチップ | 出る (時刻を動かすと更新) | ダブルクリックで記述へ・中の階層を開く |
| HTML レポート | ブロック図: ブラウザのツールチップ (SVG の title)。記述: 行の横に浮き出す枠 | 出ない (色は時刻スライダで変わる) | ISO / LS / PSW / RET のダブルクリックで記述へ (HTML の UPF statements セクションで開く) |
| SVG ファイル | SVG の title (ブラウザなどでマウスを合わせると表示) | 出力した時刻の状態の色だけ | 書かない |
| draw.io | 図形の tooltip (draw.io で図形にマウスを合わせると表示) | 出ない | 書かない |

### 7.3 GUI の日本語表示とヘルプ

GUI の表示 (メニュー・ツールバー・ドック・タブ・表の見出し・ボタン・状態バー・ダイアログ) と説明 (記述の詳細、ポートごとの strategy の決定、チェック結果、シナリオ、カバレッジ、信号の対応、UPF ツリーの詳細) は日本語です。解析の結果は英語のまま持ち (CLI・JSON・テストが使う)、GUI に出すときに `intentview/ja/` で日本語にしています。HTML レポートと CLI の出力はこれまでと同じです (HTML の記述の説明は日本語)。

| 場所 | 日本語で出るもの (例) |
|---|---|
| メニュー | ファイル(&F) / 表示(&V) / 時刻(&T) / 疑似波形(&P) / ヘルプ(&H) |
| UPF の記述パネルの詳細 | 「◐ 一部上書き」、理由 (「1 個のポートでは、ほかの方針に上書きされています」)、関係する記述 (「上書きしている記述 70 行目」)、上書きされたポート (「ISO_CPU_IRQ が優先 (ポート指定 > ドメイン指定)」)、対象外のポート (「-applies_to outputs (このポートは入力)」)、動作している区間 (「isolation の有効化信号がアクティブ」)、時刻の状態 (「クランプ中」) |
| 記述の行の末尾のタグ | スイッチ ON、クランプ中 / 通過、保存中 / 復元中 / 保持中 |
| チェック結果 | 重要度 (エラー / 警告 / 情報)、出所 (波形 / 疑似 / 構造 / UPF)、メッセージ (例: 「isolation ISO_DSP_OUT が無効のまま、u_dsp_core/PD_DSP が RAMP_UP です」)。ツールチップに意味・対処・原文 |
| タイムチャート | グループの見出し (電源ドメイン / パワーステート / isolation / リテンション / 電源スイッチ / 電源ネット / 違反) |
| ヘルプ (F1) | ブロック図、拡大・縮小、タイムチャート、UPF の記述パネル (状態の印の意味)、疑似波形、日本語の説明、キー操作 |

![UPF Power Viewer のヘルプ](docs/images/gui_help_upf.png)

*F1 で開くヘルプ (「UPF の記述パネル」を選んだところ)。左の一覧で項目を選ぶと、右の説明がその位置へ移動します。*

### 7.4 下の階層まで表示する (階層の深さ)

ブロック図はふだん、表示している階層の子のモジュールだけを箱で描きます (深さ 1)。ブロック図の上のバーの **階層** の操作で深さを変えると、子の箱を開いて、その中に一つ下の階層のモジュールと配線を描きます。SoC のトップを開いたまま、サブシステムの中の構成と、どのドメインの箱にどの isolation セルが入るかを一度に見られます。

![階層の深さ 2](docs/images/gui_depth_upf.png)

*階層 + を押して深さ 2 にしたところ (1.15 us)。PMU の箱が開き、中の 2 つの PWR_FSM と配線が出ています。バーには「深さ 2 / 2」(表示している深さ / この階層から下の最大の深さ) が出ます。*

![開いた箱の拡大](docs/images/schematic_depth2_1150ns.png)

*上の図のブロック図だけ (PNG で書き出し)。開いた PMU の箱は、上の帯にモジュール名・ドメイン・状態 (OFF などはここに出ます)、左の縁に入力ポート、右の縁に出力ポートの名前があります。箱の外の線が一つ上 (LP_DEMO) の配線、箱の中の線が PMU の中の配線です。*

![箱の ＋ と右クリック](docs/images/gui_depth_toggle.png)

*深さ 1 のときの PMU の箱。中のある箱には左下に ＋ が出て、クリックするとその箱だけ開きます。右クリックのメニューで「この中を下まですべて展開」もできます。*

```mermaid
flowchart LR
  A["階層 + / − ([ / ])<br/>すべて展開 (Ctrl+]) / 1 階層 (Ctrl+[)"] --> D["表示する深さ N"]
  T["箱の ＋ / −<br/>右クリック: 下をすべて展開"] --> O["箱ごとに開く / たたむ<br/>(深さより優先)"]
  D --> X["Expansion<br/>(深さ + 開いた箱 + たたんだ箱)"]
  O --> X
  X --> G{"モジュールの箱が<br/>2000 個以下?"}
  G -- はい --> L["下の階層から順にレイアウトし、<br/>箱の中に埋め込む"]
  G -- いいえ --> N["表示しない (状態バーに理由)<br/>＋で見たいところだけ開く"]
  L --> V["ブロック図を描き直す<br/>(開閉した箱は画面の同じ位置)"]
```

| 操作 | 内容 |
|---|---|
| 階層 **+** (`]`) | 1 階層深くする。子の箱の中に、その下の階層を描く。個別にたたんだ箱も開く |
| 階層 **−** (`[`) | 1 階層浅くする。個別に開いた箱も閉じる |
| **すべて展開** (Ctrl+]) | 一番下の階層まで描く (箱が多すぎるときは描ける深さまで) |
| **1 階層** (Ctrl+[) | いままでどおり、子の箱だけの表示に戻す |
| 箱の左下の **＋** | その箱だけ、その場で開く (深さはそのまま)。開いた箱は画面の同じ位置に残る |
| 開いた箱の左上の **−** | その箱だけたたむ |
| 箱を右クリック | この中を図の中で展開 / この箱をたたむ / この中を下まですべて展開 / このモジュールの階層へ移動 |
| モジュールのダブルクリック | その階層へ移動 (開いた箱でも同じ)。深さの設定はそのまま使う |
| 表示(&V) → ブロック図の階層 (深さ) | 上の 4 つの操作 |

開いた箱の見方:

| 表示 | 意味 |
|---|---|
| 箱の上の帯 | モジュール名 (インスタンス名)、電源ドメインと電圧、PSW / RET のバッジ。帯の色と斜線・`OFF` の文字がカーソルの時刻のドメインの状態 (閉じた箱では箱全体の色) |
| 箱の中の薄い青の背景 | 開いた箱の中身 (入れ子が深いほど少し濃い) |
| 箱の左 / 右の縁の名前 | そのモジュールの入力 / 出力ポート。AXI / AHB / APB のポート群は、箱の外と同じように 1 本にまとめる |
| 縁の名前の手前の isolation セル / レベルシフタ | `-location self` のセル (箱の内側)。`parent` / `fanout` のセルは、閉じた箱と同じく箱の外側 |
| 「深さ 2 / 3 *」 | 表示している深さ / その階層から下の最大の深さ。`*` = 個別に開いた・たたんだ箱がある |

- 箱の中の配線のネット名は `u_pmu/clk` のように、そのモジュールのインスタンスのパスが付きます (ツールチップ)。
- 同じ箱の中で、2 本の配線が左右で上下を入れ替える (A の出力 0 → B の入力 1、A の出力 1 → B の入力 0 など) ときは、片方を 2 本の縦線に分けて空いた高さでつなぎます (以前は横線の一部が重なっていました)。
- モジュールの箱が 2000 個を超える深さは、描画が重くなるため表示しません。状態バーに理由が出るので、＋で見たいところだけ開いてください。
- HTML レポートは `--depth N` (または `max`) で出すと、深さ 1 〜 N の図を持ち、Schematic の上の **Depth − / +** で切り替えます (最初は N で表示、キー `[` / `]`)。draw.io / SVG は `--depth N` の深さで描きます。GUI の「エクスポート」は、表示中の図の SVG / PNG が見えているとおり、draw.io (全ページ) が今の深さと開いた / たたんだ箱、HTML レポートが今の深さです。

---

## 8. UPF からのセル推定ルール

ドメインの root インスタンス (`create_power_domain -elements` または `-include_scope` のスコープ) のポートを境界ポートとし、親スコープの接続から送り側 / 受け側のドメインを求めて判定します。

| UPF | 判定 | Schematic 上の位置 |
|---|---|---|
| `set_isolation -applies_to outputs/inputs/both` (既定 both) | ポート方向で選択 | - |
| `-elements {inst}` / `{inst/port}` | インスタンス単位 / ポート単位に限定 | - |
| `-exclude_elements`, `-no_isolation` | 除外 | - |
| `-source` / `-sink` | 送り側 / 受け側ドメインの primary supply set で絞り込み | - |
| `-diff_supply_only true` | 送り側と受け側の supply が同じなら挿入しない | - |
| 複数 strategy が該当 | IEEE 1801-2018 5.7 の順: ポートの一部 > ポート > インスタンス > ドメイン全体、次に `-no_isolation` / `-no_shift` > `-source` と `-sink` > どちらか一方 > なし。同順位はエラー (STRATEGY_AMBIGUOUS、upfview は後の記述を使う)。決定の内容は [6.3 節](#63-strategy-の優先順位-どの記述が勝つか) | ツールチップに上書きされた strategy を表示 |
| `-location self` (既定) | 該当ドメイン側 | 箱 / フレームの内側 |
| `-location parent` | 親ドメイン側 | 箱の外側 |
| `-location fanout` | 各受け側入力 | 受け側入力に点線で表示 |
| `-clamp_value 0 / 1 / latch` | AND / OR / ラッチ形状 | `map_isolation_cell` / `use_interface_cell` のセル名をツールチップ表示 |
| `set_level_shifter -rule low_to_high / high_to_low / both` | `add_port_state` の電圧 (switch 出力は入力側の電圧を継承) を比較して必要時のみ | `-location` に従う |
| `set_retention` | `-elements` または root インスタンスに RET バッジ。より細かい指定 (レジスタ > インスタンス > ドメイン全体) がその部分を取る | save / restore 信号、セル名をツールチップ |
| `create_power_switch` | ドメインの root インスタンスに PSW バッジ | 電源ネットワーク図にスイッチとして表示 |

時間解析での電源状態の決め方:

- power switch: `-on_state` の論理式が真 かつ 入力 supply が ON → ON、`-off_state` が真 → OFF、両方真 → ERROR、X を含む → UNKNOWN。
- supply group: `connect_supply_net` で接続されたネット / ポートの集合。switch 出力ならスイッチ状態、トップの supply 入力ポートなら常時 ON (`--supply-map` で上書き可)。
- domain: primary supply set の power / ground が ON なら ON。`-ack_port` の値がスイッチ状態と一致するまでは RAMP_UP / RAMP_DOWN。
- PST: `add_port_state` の状態名 (`off` = OFF) と `add_pst_state` の組み合わせに一致する状態名。どれにも一致しなければ ILLEGAL。
- add_power_state: `-supply_expr` (`power == FULL_ON` 等) と `-logic_expr` (他オブジェクトの状態や論理信号) を評価して有効な状態名を表示。

---

## 9. チェック項目

| コード | 種別 | 内容 |
|---|---|---|
| ISO_NOT_ENABLED | error (波形) | ドメインが OFF / RAMP 中なのに、そのドメインの出力 isolation が無効 |
| ISO_UNKNOWN | warning (波形) | 同上の期間に isolation 制御が X |
| RET_SAVE_WHILE_OFF / RET_RESTORE_WHILE_OFF | error (波形) | OFF 中に save / restore がアサート (`posedge` / `negedge` 指定はエッジが OFF 中に来たとき) |
| RET_NO_SAVE | warning (波形) | 電源 ON 以降に save せずに電源断 |
| RET_NO_RESTORE | warning (波形) | 再投入後、次の電源断までに restore が無い |
| PST_ILLEGAL | error (波形) | supply の組み合わせが PST のどの状態にも一致しない |
| SWITCH_ERROR | error (波形) | on_state と off_state が同時に真 |
| STATE_TRANSITION_ILLEGAL | error (波形) | `describe_state_transition` / `add_state_transition` で `-illegal` とされた状態遷移が起きた (PST・add_power_state の両方) |
| CONTROL_X | warning (波形) | 一度確定した後の switch 制御 / isolation 信号の X |
| SIGNAL_NOT_FOUND | warning | UPF が参照する信号が波形に無い |
| MISSING_ISOLATION | warning (構造) | OFF になり得るドメインの出力が ON の他ドメインへ行くのに isolation が無い (PST があれば PST で判定) |
| MISSING_LEVEL_SHIFTER | warning (構造) | 電圧の異なるドメイン間で level shifter が無い |
| CONTROL_FROM_CONTROLLED_DOMAIN | error (構造) | 制御信号が、自分が制御するドメインの中で生成されている |
| CONTROL_FROM_SWITCHABLE_DOMAIN | warning (構造) | 制御信号が電源断され得るドメインから来ている |
| CONTROL_NOT_IN_RTL / ELEMENT_NOT_FOUND | warning (構造) | UPF の参照先が RTL に見つからない |
| STRATEGY_AMBIGUOUS | error (構造) | 同じポート / 要素に、同じ優先度の strategy が 2 つ以上当たる (IEEE 1801-2018 5.7.9) |
| SWITCH_STATE_OVERLAP | error (疑似) | 制御値のある組み合わせで `-on_state` と `-off_state` が同時に真 |
| SWITCH_STATE_GAP | warning (疑似) | 制御値のある組み合わせで on / off / partial のどれも真にならない |
| PST_STATE_UNREACHABLE | warning (疑似) | 初期状態から、正当な PST 状態だけを通って到達できない PST 状態がある |
| PSEUDO_NO_LEGAL_PATH | warning (疑似) | `goto` の目標へ、正当な PST 状態だけを通る経路が無い (直接の順序で実行) |
| PSEUDO_STATE_UNREACHABLE / PSEUDO_STATE_NOT_IN_PST | error / warning (疑似) | add_power_state の状態を満たす組み合わせが無い / PST に無い組み合わせでしか満たせない |
| PSEUDO_SWITCH_UNSOLVABLE / PSEUDO_UNCONTROLLABLE | error (疑似) | スイッチを ON / OFF にする制御値が無い / 指定した電源を切り替える手段が無い |
| PSEUDO_NO_ISOLATION_SIGNAL / PSEUDO_NO_RETENTION_SIGNAL | warning (疑似) | 電源断で必要な isolation / retention に制御信号の指定が無い |
| PSEUDO_SCENARIO_ERROR / PSEUDO_UNKNOWN_TARGET | error (疑似) | シナリオの書式誤り (行番号付き) / 存在しない状態名 |

「疑似」は疑似波形モード (5 章) で、UPF から手順を組み立てるときに見つかるものです。疑似波形に対しては「波形」のチェックもすべて実行されます (発生源は `pseudo-wave`)。

効果の無い記述・上書きされた記述・未実行の記述は、チェック結果ではなく UPF の記述の表示 ([6 章](#6-upf-のどの記述が有効かを見る)) で確認します。CI では `upfview upf --fail-on problems` を使います。

---

## 10. 対応 UPF コマンド

| 区分 | コマンド |
|---|---|
| スコープ | `upf_version`, `set_design_top`, `set_scope`, `load_upf -scope` (複数スコープ可), `source` |
| supply | `create_supply_port`, `create_supply_net`, `connect_supply_net`, `create_supply_set -function`, `associate_supply_set`, `set_domain_supply_net` |
| ドメイン | `create_power_domain -elements / -include_scope / -supply / -exclude_elements / -update` |
| スイッチ | `create_power_switch` (input / output / control / ack / on / off / partial / error state), `map_power_switch` |
| strategy | `set_isolation`, `set_isolation_control`, `set_retention`, `set_retention_control`, `set_level_shifter`, `map_isolation_cell`, `map_retention_cell`, `map_level_shifter_cell`, `use_interface_cell` |
| 電源状態 | `add_port_state`, `create_pst`, `add_pst_state`, `add_power_state` (`-state {S -supply_expr ...}` と `-state S {...}` の両形式) |
| 状態遷移 | `describe_state_transition <name> -object <obj> -from {..} -to {..} / -paired {{a b} ..} [-legal\|-illegal]`、`add_state_transition <obj> -transition {name -from {..} -to {..} [-illegal]}` (PST・add_power_state のオブジェクト) |
| その他 | IEEE 1801 の他コマンドは記録のみ (`upfview info` の "recorded but not modelled"、UPF statements では「? 未解釈」)、未知コマンドは警告 (UPF statements では「! エラー」) |

UPF は Tcl として実行されるため、`set`, `foreach`, `if`, `proc`, `expr`, `[file join [file dirname [info script]] ...]`, `$env(...)` などがそのまま使えます。`load_upf` / `source` の相対パスは「読み込み元 UPF のディレクトリ → カレント → `--upf-search`」の順に解決します。

---

## 11. セッションファイル

`upfview init ... -o session.json` または GUI の Save session で作成します。相対パスはセッションファイルの場所からの相対です。

```json
{
  "upf": "design/ip/LP_DEMO/upf/design_rtl.upf",
  "wave": "wave/lp_demo_bug.vcd",
  "filelist": ["sim/design_rtl.f"],
  "rtl": [],
  "top": "LP_DEMO",
  "defines": {}, "incdirs": [],
  "wave_scope": "auto",
  "signal_map": {"u_pmu/isolate_CPU_CORE": "tb.u_dut.u_pmu.iso_q"},
  "supply_map": {},
  "ignore_before": "",
  "upf_backend": "auto", "rtl_backend": "auto", "wave_reader": "auto",
  "upf_vars": {}, "upf_search_path": [], "bundle_buses": true, "extra_signals": [],
  "pseudo": "auto",
  "scenario": "",
  "pseudo_options": {"step": "10ns", "ack_delay": "50ns", "pulse": "10ns", "hold": "200ns"},
  "wave_convert": {}
}
```

| キー | 内容 |
|---|---|
| `pseudo` | `"auto"` (既定): `wave` が空なら疑似波形、`true`: 常に疑似波形、`false`: 疑似波形を使わない |
| `scenario` | 疑似シナリオファイル (`.pseq`)。空なら自動シナリオ |
| `pseudo_options` | 疑似波形の時間の前提 (`step` / `ack_delay` / `pulse` / `hold`、`auto_ack`) |
| `wave_convert` | Cadence の SHM / VWDB を VCD にする設定: `simvisdbutil` / `vwdb2vcd` (ツールのパス)、`signals` (SHM から変換する信号だけ、"." でつないだフルパス)、`vwdb2vcd_args` (`"{db} -o {vcd}"` のようなひな形)、`simvisdbutil_args`、`cache_dir`、`timeout`、`max_cache`。コマンドでは `--wave-convert KEY=VALUE` |

---

## 12. 制限事項

- **推定であり実ネットリストではありません**: セル位置は UPF と RTL 接続からの推定です。実際の挿入結果 (Genus 等のネットリスト) とは、ツール依存の `-location automatic` や最適化で異なる場合があります。
- **UPF は電源シミュレーションしません**: OSS シミュレータは UPF を実行しないため、波形中の制御信号から状態を再構成します。OFF ドメインの値の破壊 (corruption) は表示しません。
- **Cadence の SHM / VWDB**: Cadence の変換ツール (`simvisdbutil` / `vwdb2vcd`) が要ります。この環境には Cadence のツールが無いため、同じコマンドラインを受け付ける代わりのツールでテストしています。`vwdb2vcd` の引数は公開されていないため、よくある形を順に試します (合わないときは `vwdb2vcd_args` で指定)。
- **retention 対象レジスタ**: 個々のフリップフロップではなく、インスタンス単位のバッジで表示します。
- **内蔵 RTL パーサ**: generate のループは展開せず、`label[*]/inst` として 1 つにまとめます。完全なエラボレーションには pyslang を使ってください。
- **MiniTcl**: Tcl 8.6 のよく使う部分集合です。namespace の完全なセマンティクス、`trace`、`interp` 等は未対応のため、複雑な Tcl では tclsh / tkinter を使ってください (自動選択では実 Tcl が優先されます)。
- **`find_objects` などの問い合わせコマンド**は空を返します。
- **電圧**: `add_port_state` / `add_pst_state` の公称値で比較します。DVFS の複数 ON 電圧は区別しません (PST の一致判定は ON/OFF 単位)。
- **疑似波形は RTL をシミュレーションしません**: UPF が要求する手順を upfview が組み立てたもので、PMU の RTL が同じ順序で信号を出すことの確認にはなりません (5.5 節)。時間 (ack 遅延・間隔) は `option` の仮定値です。
- **疑似波形の経路選び**: 正当な経路は PST (と PST 上の `-illegal` 遷移) だけで探します。add_power_state の状態間の禁止遷移は経路選びでは避けず、解析で STATE_TRANSITION_ILLEGAL として検出します。探索するスイッチ / supply port は先頭 12 個までです。
- **記述の有効性の判定**: 純 Tcl のコマンドは実行の有無を記録しません。分岐の変数の値は評価後の値、strategy の判定はポート単位 (UPF 3.1 の path-based はポート単位で近似) です ([6.5 節](#65-分かること分からないこと))。

---

## 13. ディレクトリ構成

パッケージ全体の構成は [README.md の 5 章](README.md#5-ディレクトリ構成) にあります。UPF Power Viewer が使う主なモジュールは次のとおりです (`intentview/` の下)。

| モジュール | 内容 |
|---|---|
| `upf/cli.py` | `upfview` コマンド (gui / report / check / pseudo / upf / info / pins / init) |
| `session.py` | 入力一式の読み込み (波形 or 疑似波形) とビュー生成 |
| `upf/` | tcllist, minitcl (内蔵 Tcl), backends (tkinter / tclsh / mini), model, builder, source (UPF ソースの文の分割) |
| `power/` | supply (電源網), expr (UPF 論理式), signals (信号対応), analyzer (時間解析), cells (セル推定・strategy の優先順位), coverage (電源状態カバレッジ), effect (記述の有効性) |
| `pseudo/` | planner (制御値の求解・手順・経路探索), scenario (.pseq と自動シナリオ), wavedb (疑似波形 DB・VCD 出力) |
| `report/` | html (深さごとの図と Depth − / + の切り替えを含む), wavedrom, upf_effect (`upfview upf` のテキスト / Markdown / JSON) |
| `gui/` | app, upf_source (UPF の記述パネル)、help (ヘルプのウィンドウ。SDC と共通) |
| 共通 | design (RTL), wave (波形。cadence は Cadence の SHM / VWDB を VCD にする変換とキャッシュ), schematic (レイアウト、表示する階層の深さ Expansion と箱の中の図の埋め込み), render (SVG / draw.io), gui の schematic_view (階層 − / +、箱の ＋ / −) / timeline / panels (SDC Viewer と共用) |

---

## 14. サンプル設計とテスト

- サンプル設計の説明 (ブロック図・端子表・WaveDrom・シミュレーション手順): [examples/lp_demo/README.md](examples/lp_demo/README.md)
- テスト: `pytest -q tests` (パッケージ全体の件数は [README.md の 6 章](README.md#6-テスト))。UPF Power Viewer のテスト 49 件: UPF の記述の有効性 (Tcl の文の分割・未実行の分岐 / proc / エラー後を MiniTcl と tclsh で判定・strategy の優先順位と同順位エラー・`-update`・retention の優先順位・サンプルの各状態と時刻ごとの節・`--upf-var` での分岐切替・`upfview upf` の出力と終了コード・HTML の JavaScript 構文・GUI パネル)、ブロック図ズーム (縮小でタイムラインが広がる・最大高さ・Auto height・ショートカットの重複なし・HTML の Zoom バーと JavaScript 構文)、MiniTcl と実 tclsh の差分テスト、VCD/FST リーダ間の一致、正常波形で違反 0 件・バグ波形で 2 件、レイアウトの直交配線・重なり無し、CLI の終了コード、疑似波形の手順の順序・PST の正当経路・展開済みシナリオの再現性・バグ注入シナリオで 2 件・VCD 往復・PST の無い UPF / 直列スイッチ / エッジ retention / 入力 isolation / 部分 ON 状態・禁止遷移
- ブロック図の階層の深さのテスト 11 件 (SDC Viewer と共通、`tests/test_hierarchy_depth.py`): 4 階層のテスト用 RTL と UPF (`tests/data/deep_hier.sv` / `deep_hier.upf`) とサンプルで、深さ 1 〜 4 と箱ごとの開閉について、開いた箱の中身が箱の中にある・縁のポートが箱のピンの高さ・外の配線が箱に入らない・配線と名前とセルが重ならないこと、isolation セルが箱の縁の内側へ移ること、開いた箱の帯に電源の状態 (OFF の斜線) が出ること、`--depth` の HTML / draw.io / SVG、GUI の操作
- ブロック図の重なりのテスト 18 件 (SDC Viewer と共通、`tests/test_no_overlap.py`): 両サンプルのすべての階層 (子の無いモジュール・中身の無いモジュールを含む) を深さ 1 と最大で、電源ネットワーク図、4 階層のテスト用 RTL の深さ 1 〜 4、乱数で作った階層設計 12 個について、別のネットの配線・点線が重ならない、配線がモジュールの箱を通らない、名前が線・セル・箱・他の名前と重ならない、フレームが表題より狭くならず、中の線・名前・箱がフレームの外へ出ないこと。CPU_CORE の中で入力と出力の点線と名前が左右に分かれること、紫のタグがフレームの中にあること、画面のフォントがレイアウトの想定より広いときに文字を確保した幅に縮めること
- Cadence の波形のテスト 20 件 (SDC Viewer と共通、`tests/test_cadence_wave.py`): Cadence の変換ツールの代わり (`tests/cadence_fakes.py`) で、SHM / VWDB の見分け、ツールを探す順、変換した VCD が元の VCD と同じ信号・値になること、キャッシュ、`signals`、ツールのメッセージの警告、vwdb2vcd の引数の形、サンプルの UPF のチェック結果が VCD と同じこと、`intentview wave`、GUI
- 日本語の説明・表示のテスト 10 件 (SDC Viewer と共通、`tests/test_ja_hover.py`): スコープのポート名・スタブ・セルの文字が重ならない (全階層)、ポート名がフレームの外側、isolation セル / レベルシフタの説明と時刻の状態、SVG の title がすべて日本語、SVG ファイルと draw.io にはクリック操作を書かない、全記述の説明と理由の和訳、HTML の浮き出しとダブルクリック、時刻カーソルに追従する GUI のツールチップ

---

## 15. 根拠 (外部エビデンス) と生成物の対応表

日本語の説明 (マウスを合わせたときの表示)、ブロック図の階層の深さ (箱の中に下の階層を描く)、Cadence の波形 (SHM / VWDB) の根拠 (Qt のツールチップ、SVG の title、draw.io の tooltip、入れ子のグラフのレイアウト、ドッグレッグ配線、simvisdbutil、Xcelium の Tcl など) は、SDC Viewer と共通なので [README.md の 7 章](README.md#7-根拠-外部エビデンス-と生成物の対応表) にまとめています。

| 外部エビデンス | 参照した内容 | 生成物の該当箇所 |
|---|---|---|
| [OpenROAD: Read UPF Utility](https://openroad.readthedocs.io/en/latest/main/src/upf/README.html) | `set_isolation` の `-applies_to` 既定 both、`-location` 既定 self、`-isolation_sense` 既定 high | `intentview/upf/model.py` (IsolationStrategy 既定値)、`intentview/power/cells.py` (placement_of)、本書 8 章 |
| [UPF Command Cheat Sheet (IEEE 1801)](https://vlsidesignverification.blogspot.com/2026/01/upf-command-cheat-sheet-complete.html) | `create_power_switch` の `-input/-output_supply_port {port net}`、`-control_port`、`-on_state {name port {bool}}`、`-ack_port` | `intentview/upf/builder.py` (`_c_create_power_switch`) |
| [Power Switches (UPF 基本コマンド解説)](https://reverent-northcutt-8163cd.netlify.app/blog/upf3) | スイッチ ON 時に入力 supply を出力へ駆動、OFF 時は OFF 状態 | `intentview/power/analyzer.py` (`switch_state`, `group_state`) |
| [DVCon: Unleashing the Full Power of UPF Power States](https://dvcon-proceedings.org/wp-content/uploads/unleashing-the-full-power-of-upf-power-states.pdf) | `add_power_state -state {ON -simstate ... -supply_expr {power == {FULL_ON 0.8}}}`、`-update` | `intentview/upf/builder.py` (`_c_add_power_state`)、`intentview/power/expr.py` |
| [DVCon: PST から incrementally refinable UPF へ](https://dvcon-proceedings.org/wp-content/uploads/free-yourself-from-the-tyranny-of-power-state-tables-with-incrementally-refinable-upf.pdf) / [同 poster](https://dvcon-proceedings.org/wp-content/uploads/free-yourself-from-the-tyranny-of-power-state-tables-with-incrementally-refinable-upf-poster.pdf) | `add_port_state` / `create_pst` / `add_pst_state` は UPF 2.1 以降 legacy、`-state ON {-logic_expr ...}` 形式 | `builder.py` (両形式の統合)、`analyzer.py` (`pst_state`, `object_states`) |
| [UPF Fundamentals: Power State Tables](https://cnblogs.com/guolongnv/articles/6252690.html) | `add_port_state -state {name nom / min nom max / off}`、PST の意味 | `builder.py` (`_parse_voltage`, `_c_add_pst_state`)、`analyzer.py` (`pst_state`) |
| [Accellera: Low Power with UPF (2013)](https://accellera.org/images/resources/videos/Low_Power_with_UPF_2013.pdf) | UPF は Tcl の拡張、`set_scope` / `load_upf` | `intentview/upf/backends.py`, `intentview/upf/minitcl.py` |
| [階層 UPF の書き方 (block1/PD1、set_retention_control)](https://www.scribd.com/document/431287921/Level-Shifters) | 下位スコープのドメインは `block1/PD1` のような階層名 | `builder.py` (`join_path`, スコープフレーム) |
| [USPTO 9298869 (hierarchical power intent)](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/9298869) | `load_upf "sub1.upf" -scope s1` によるブロック UPF 読み込み | `backends.py` (`load_upf` の PUSH/POP)、サンプルの階層 UPF |
| [isolation cell (AND で 0、OR で 1 にクランプ)](https://astep-to-lowpower.blogspot.com/2008/05/isolation-cell.html?m=1) / [arXiv 2406.00542](https://arxiv.org/pdf/2406.00542) | AND 型 / OR 型 / ラッチ型 isolation | `intentview/render/style.py` (`gate_path`)、`intentview/gui/schematic_view.py` (`gate_qpath`) |
| [Wikipedia: Value change dump](https://en.wikipedia.org/wiki/Value_change_dump) | ヘッダ・変数定義・値変化の 3 部構成、識別子の共有 | `intentview/wave/vcd.py` |
| [pywellen (PyPI)](https://pypi.org/project/pywellen/) | VCD / FST / GHW の高速読み込み | `intentview/wave/wellen.py` |
| [fst2vcd man page](https://manpages.ubuntu.com/manpages/focal/man1/fst2vcd.1.html) | `-f` 入力、`-o` 出力 | `intentview/wave/__init__.py` (`_fst_to_vcd`) |
| [Icarus Verilog vvp flags](https://steveicarus.github.io/iverilog/usage/vvp_flags.html) | `vvp -fst` で FST 出力 | `examples/lp_demo/sim/Makefile` (`iverilog_fst`) |
| [Verilator FAQ (FST)](https://veripool.org/guide/latest/faq.html) | `--trace-fst` で FST 出力 | `examples/lp_demo/sim/Makefile` (`verilator_fst`) |
| [draw.io file format](https://www.drawio.com/docs/reference/file-format/) / [style reference](https://www.drawio.com/doc/faq/drawio-style-reference) | `mxfile` → `diagram` (ページ) → `mxGraphModel`、`mxCell id=0/1` 必須 | `intentview/render/drawio.py` |
| [WaveDrom (svg.wavedrom.com)](https://cdn.jsdelivr.net/npm/wavedrom@3.6.1/README.md) | GitHub 上の JSON5 を画像として表示する URL 形式 | `examples/lp_demo/README.md` (GitHub 表示方法) |
| [wavedrom (PyPI, WaveDromPy)](https://pypi.org/project/wavedrom/1.9.0rc1/) | Python で WaveJSON → SVG | `intentview/report/wavedrom.py` (`write_wavedrom`) |
| [Python-Tcl Interactions (Tcl wiki)](https://wiki.tcl-lang.org/page/Python-Tcl-Interactions?R=0) | `tkinter.Tcl()` で Tk なしの Tcl インタプリタ | `intentview/upf/backends.py` (`run_tkinter`) |
| [Arm Cortex-M3 TRM: Power Management (power down timing sequence)](https://www.manualslib.com/manual/521376/Arm-Cortex-M3.html?page=148) | PMU がドメインを isolation → state retention → power down の順に落とし、復帰後に isolation を外す | `intentview/pseudo/planner.py` (`transition`, `_isolate`, `_retention`, `_release_isolation`)、本書 5.1 節の手順図 |
| [DVCon: State retention (RET を電源断前にアサート、電源有効後に restore)](https://dvcon-proceedings.org/wp-content/uploads/1136-2.pdf) | retention 信号は switch off の前にアサートし、電源が有効になってから restore | `planner.py` (`_retention`: save は switch off 前、restore は ack 後)、`analyzer.py` (`_check_edge_while_off`) |
| [Electronic Design: Solving Six Low-Power Debug Pitfalls](https://www.electronicdesign.com/technologies/power/article/21806593/solving-six-low-power-debug-pitfalls) | `describe_state_transition` (UPF 2.0/2.1) と `add_state_transition` (UPF 3.0) で遷移を legal / illegal と宣言できる | `intentview/upf/builder.py` (`_c_describe_state_transition`, `_c_add_state_transition`)、`analyzer.py` (`_check_transitions`) |
| [Accellera: Low Power with UPF (2013)](https://accellera.org/images/resources/videos/Low_Power_with_UPF_2013.pdf) | `describe_state_transition i1 -object PD_TOP -from {ALLOFF} -to {ALLON} -illegal` の書式 | `builder.py` (`_transition_pairs`)、`tests/test_pseudo.py` |
| [DVCon: PST から incrementally refinable UPF へ](https://dvcon-proceedings.org/wp-content/uploads/free-yourself-from-the-tyranny-of-power-state-tables-with-incrementally-refinable-upf.pdf) | `describe_state_transition` は遷移の正当性の監視用で、`-from` / `-to` は多対多 | `builder.py` (`-from`×`-to` の全組み合わせ)、`intentview/upf/model.py` (`StateTransition.matches`) |
| [DVCon: Let's DisCOVER Power States](https://dvcon-proceedings.org/wp-content/uploads/lets-discover-power-states.pdf) | UPF の電源状態と遷移のカバレッジ (正当な遷移の網羅、禁止遷移の強調) | `intentview/power/coverage.py`、GUI のカバレッジのタブ、HTML レポートの "Power state coverage" |
| [Qt for Python: QGraphicsView](https://doc.qt.io/qtforpython-6.10/PySide6/QtWidgets/QGraphicsView.html) | ズームは `scale()` などの変換で実装し、`AnchorUnderMouse` ではマウス下の点を基準にする | `intentview/gui/schematic_view.py` (`SchematicView.set_zoom`, `wheelEvent`) |
| [Qt: QSplitter](https://doc.qt.io/qt-6.8/qsplitter.html) | 境界のドラッグで子ウィジェットの大きさを変える、`setSizes()` / `splitterMoved` / stretch factor | `intentview/gui/app.py` (`_pane_height_request`, `_expand_pane`, `_splitter_moved`) |
| [MDN: Element wheel event](https://developer.mozilla.org/en-US/docs/Web/API/Element/wheel_event) / [Chrome: Making wheel scrolling fast by default](https://developer.chrome.com/blog/scrolling-intervention-2) | ホイール / トラックパッドのズーム操作は `ctrlKey` 付きの wheel イベント、`{passive: false}` で `preventDefault()` が有効 | `intentview/report/html.py` (`_SCH_JS` の wheel ハンドラ: ページ全体ではなく図だけを拡大縮小) |
| [MDN: resize](https://developer.mozilla.org/ja/docs/Web/CSS/Reference/Properties/resize) | `resize` は overflow が visible / clip の要素には効かない | `html.py` (`.schvp{overflow:auto;resize:vertical}`: 枠の右下で最大高さを変更) |
| [MDN: ResizeObserver](https://developer.mozilla.org/docs/Web/API/ResizeObserver) | 要素の content box / border box の大きさの変化を通知 | `html.py` (ユーザーが枠を伸縮したときに最大高さを更新) |
| [ChipVerify: UPF Debugging Power Intent](https://chipverify.com/unified-power-format/upf-debugging-power-intent) | PST が直接の遷移を許さない場合は正当な PST の経路 (DVFS → STANDBY → POWEROFF) をたどる | `planner.py` (`plan_path`: 正当な PST 状態だけを通る幅優先探索)、本書 5.1 節 |
| [IEEE 1801-2018 (IEEE GET Program で無償公開)](https://standards.ieee.org/ieee/1801/6767/) | 5.7 Precedence: strategy は要素の細かさ (ポートの一部 > ポート > インスタンス > ドメイン) で比べ、同じなら `-no_isolation` / `-no_shift` > `-source` と `-sink` > どちらか一方 > なし。retention はレジスタ > インスタンス > ドメイン。一意に決まらなければエラー (5.7.9) | `intentview/power/cells.py` (`element_match`, `option_rank`, `decide`, `_retention_entries`)、`intentview/power/effect.py`、本書 6.3 節 |
| [IEEE 1801-2018](https://standards.ieee.org/ieee/1801/6767/) | `set_isolation ... -update -elements {...}` で既存の strategy に要素を追加 | `intentview/upf/builder.py` (`_merge_elements`) |
| [DVCon: UPF - how to avoid traps in a hierarchical implementation low power flow](https://dvcon-proceedings.org/wp-content/uploads/upf-how-to-avoid-traps-in-a-hierarchical-implementation-low-power-flow-paper.pdf) | `-diff_supply_only TRUE` は、送り側と受け側の supply set が一致しない (または決まらない) ポートに当てはまる | `cells.py` (適用条件の判定と「対象外」の理由) |
| [DVCon: Path based UPF Strategies Optimally Manage Power on your Designs](https://dvcon-proceedings.org/wp-content/uploads/Path-based-UPF-Strategies-Optimally-Manage-Power-on-your-Designs-1.pdf) | `-sink` 付きの strategy は付いていないものより優先され、UPF 3.1 は path-based で解釈する | `cells.py` (`option_rank`)、本書 6.5 節 (ポート単位で近似) |
| [Tcl info manual (info frame)](https://tcl.tk/man/tcl9.0/TclCmd/info.html) | `info frame` の辞書に type / file / line が入り、source の行番号はファイル先頭から数える | `intentview/upf/backends.py` (`::upfview::emit`)、`intentview/upf/source.py` (`SourceMap.match`)、本書 6.5 節 |
| [Qt for Python: Code Editor Example](https://doc.qt.io/qtforpython-6.2/examples/example_widgets__codeeditor.html) / [Qt: Code Editor Example](https://doc.qt.io/qt-5/qtwidgets-widgets-codeeditor-example.html) | QPlainTextEdit の viewport の左余白に行番号エリアを描き、`updateRequest` でスクロールに追従。`FullWidthSelection` の ExtraSelection で行を強調 | `intentview/gui/upf_source.py` (`UpfCodeView`: 状態の印・黄色の節・行末のタグ) |
| [Wikipedia: Unified Power Format](https://en.wikipedia.org/wiki/Unified_Power_Format) | IEEE 1801 の版の経緯 | 本書の概要 |
| [TIP 280](https://tip.tcl.tk/280) | ファイルで定義した proc の本体の `info frame` は、定義したファイルの行を type source で返す | `intentview/upf/minitcl.py` (`current_frame_file`。UPF / SDC 共通) |
