# Design Intent Viewer (intentview)

設計意図 (design intent) を書いたファイルを、RTL とシミュレーションの波形 (OSS の VCD / FST / GHW、Cadence の SHM / VWDB) と組み合わせて「読める・見える・チェックできる・どの記述が効いているか分かる」ようにする Python のビューア集です。今は次の 2 つのビューアが入っていて、RTL の読み込み・波形リーダ・ブロック図・タイムライン・記述の状態の表示を共用しています。

| ビューア | 対象の設計意図 | コマンド | 説明書 | サンプル |
|---|---|---|---|---|
| **UPF Power Viewer** | UPF (IEEE 1801): 電源の意図 (power intent) | `upfview` (= `intentview upf`) | [UPFVIEW.md](UPFVIEW.md) | [examples/lp_demo](examples/lp_demo/README.md) |
| **SDC Viewer** | SDC: タイミング制約 (timing constraints) | `sdcview` (= `intentview sdc`) | [SDCVIEW.md](SDCVIEW.md) | [examples/sdc_demo](examples/sdc_demo/README.md) |

| UPF Power Viewer | SDC Viewer |
|---|---|
| ![UPF Power Viewer](docs/images/gui_main_bug.png) | ![SDC Viewer](docs/images/sdc_gui_main.png) |
| 電源ドメインの ON / OFF、isolation / retention の動作、挿入セル (isolation cell など) のブロック図 | クロックごとに色分けしたブロック図、入出力ディレイ・例外・case analysis のタグ、setup / hold の矢印 |
| ![isolation セルの説明](docs/images/gui_tooltip_iso.png) | ![クロックの強調表示](docs/images/sdc_gui_clock_click.png) |
| ブロック図の記号にマウスを合わせると、何を表しているかを日本語で説明 (図は出力ポートの isolation セル) | タイムチャートのクロックの行をクリックすると、create_clock の記述・オブジェクト・配線をまとめて強調表示 |
| ![UPF Power Viewer のヘルプ](docs/images/gui_help_upf.png) | ![SDC の設定値の決め方](docs/images/sdc_help_guide.png) |
| GUI は日本語 (メニュー・パネル・記述の詳細・チェック結果・ヘルプ)。F1 で画面の見方のヘルプ | ヘルプ (F1) で **SDC の設定値の決め方** (式・例・根拠)。記述を選ぶと、その記述の数値を当てはめた計算も表示 |
| ![階層の深さ 2 (UPF)](docs/images/schematic_depth2_1150ns.png) | ![階層の深さ 2 (SDC)](docs/images/sdc_schematic_depth2.png) |
| **階層 +** で、子の箱の中に一つ下の階層のモジュールと配線を描きます (図は深さ 2: PMU の中の 2 つの PWR_FSM)。箱の左下の ＋ / 左上の − でその箱だけ開閉 | 同じく深さ 2 (CORE の中の MAC)。箱の中の配線もクロックの色、`CDC` などのタグは箱の縁の内側に描きます |

---

## 目次

1. [できること](#1-できること)
2. [名前と構成 (旧名からの変更)](#2-名前と構成-旧名からの変更)
3. [インストール](#3-インストール)
4. [使い方 (ケース別)](#4-使い方-ケース別)
5. [ディレクトリ構成](#5-ディレクトリ構成)
6. [テスト](#6-テスト)
7. [根拠 (外部エビデンス) と生成物の対応表](#7-根拠-外部エビデンス-と生成物の対応表)

---

## 1. できること

| | UPF Power Viewer (`upfview`) | SDC Viewer (`sdcview`) |
|---|---|---|
| 読める | UPF を実 Tcl で評価 (階層 UPF、`load_upf -scope`、変数・`proc`・`if`) | SDC を実 Tcl で評価し、`get_ports` / `get_pins` / `all_registers` などを RTL に対して実行 |
| 見える | 電源 ON / OFF・RAMP のタイムライン、isolation / level shifter / retention / power switch をポート上に描いたブロック図 | クロックごとに色分けした配線、`IN` / `OUT` / `FP` / `MCn` / `=0` / `CDC` のタグ、理想クロック波形と setup / hold の矢印 |
| チェックできる | 波形 (または疑似波形) で isolation・retention の手順違反、PST に無い状態など | 未制約ポート、クロックの届かないレジスタ、タイミング検証が残っているクロック乗り換え、hold を戻していない multicycle、波形とのクロック周期・case analysis の食い違い |
| どの記述が効いているか | strategy の優先順位 (IEEE 1801) でポートごとの勝ち負け、時刻カーソルの位置で効いている節 | 例外の優先順位 (クロックグループ > false path > max / min > multicycle) でパスごとの決定 |
| 波形 | VCD / FST / GHW (OSS のシミュレータ)、Cadence Xcelium / SimVision の SHM、Verisium Debug の VWDB。SHM / VWDB は Cadence に付属の変換ツール (simvisdbutil / vwdb2vcd) で一度 VCD にしてキャッシュし、2 回目からは変換しない ([4 章](#cadence-xcelium-の波形を使う)) | 同じ |
| 波形が無いとき | UPF + RTL から疑似波形を作って確認 | 理想クロック波形だけで確認 |
| GUI の表示 | 日本語 (メニュー・ツールバー・パネル・記述の詳細と理由・ポートごとの strategy の決定・チェック結果・シナリオ・カバレッジ・ヘルプ) | 日本語 (メニュー・ツールバー・パネル・記述の詳細と理由・パス / ポート / クロックの表・チェック結果・ヘルプ) |
| 設定値の決め方 | - | ヘルプ (F1) に SDC のコマンドごとの「何を決めるか・決め方 (式)・例・確かめること・根拠」。記述を選ぶと、チップの中に使える時間 (周期 − 入出力ディレイ − uncertainty)、周期に対する割合、multicycle の結果の setup / hold などを計算して表示。HTML レポートにも同じ説明 |
| 日本語の説明 (マウスを合わせる) | UPF の記述 (意味・各オプション・状態の理由)、ブロック図の isolation セル / レベルシフタ / PSW・RET バッジ / モジュール / ポート / 配線 / 紫のタグ、タイムチャートの行。GUI では時刻カーソルの状態 (例: isolation が有効) も表示 | SDC の記述、ブロック図のタグ (`CLK` / `IN` / `FP` / `MCn` / `CDC` ...) / バッジ / モジュール / ポート / 配線、タイムチャートの行 |
| 連動表示 | UPF ツリー・ブロック図・記述のダブルクリックで相互に移動 | タイムチャートのクロックの行をクリック → そのクロックの記述・SDC オブジェクト・配線と CLK タグ・行を強調。記述やオブジェクトからも同じ |
| 階層を掘り下げる | ブロック図の **階層 − / +** で表示する深さを変え、子の箱の中に下の階層を描く (箱ごとの ＋ / −、右クリックで下をすべて展開)。開いた箱でも電源の状態の色・isolation セル・ツールチップが出る。HTML レポート (Depth − / +)・draw.io・SVG も `--depth` で同じ図 | 同じ操作。開いた箱の中でもクロックの色・タグ・バッジが出て、クロックの強調表示は箱の中の配線にも効く |
| 出力 | GUI / HTML / draw.io / SVG / WaveDrom / 端子表 / CI 用の終了コード | GUI / HTML / draw.io / SVG / テキスト・Markdown・JSON / 端子表 / CI 用の終了コード |

共用している部品:

```mermaid
flowchart TB
  subgraph COMMON["共用の部品 (intentview/)"]
    DESIGN["design/<br/>RTL の階層とポート<br/>(pyslang / 内蔵パーサ)"]
    WAVE["wave/<br/>VCD / FST / GHW リーダ<br/>Cadence SHM / VWDB → VCD"]
    SCH["schematic/ + render/<br/>ブロック図のレイアウト<br/>SVG / draw.io"]
    GUI["gui/<br/>ブロック図ビュー・タイムライン・<br/>記述の状態パネル"]
    EFF["power/effect.py<br/>記述の状態の表示 (EffectReport)"]
    JA["ja/<br/>日本語の説明<br/>(記述・ブロック図・タイムチャート)"]
  end
  subgraph UPF["UPF Power Viewer"]
    U1["upf/ (Tcl 評価・cli)"] --> U2["power/ (電源網・セル推定・時間解析)"]
    U2 --> U3["pseudo/ (疑似波形)"]
  end
  subgraph SDC["SDC Viewer"]
    S1["sdc/tcleval (Tcl 評価)"] --> S2["sdc/analysis<br/>(クロック伝搬・パス・優先順位)"]
  end
  DESIGN --> U2
  DESIGN --> S2
  WAVE --> U2
  WAVE --> S2
  U2 --> SCH
  S2 --> SCH
  SCH --> GUI
  EFF --> GUI
  EFF --> JA
  JA --> GUI
  JA --> SCH
```

ブロック図の階層の深さ (両方のビューアで共通、`schematic/` と `gui/schematic_view.py`) は、下の階層から順に図を作り、その大きさを一つ上の階層の箱の大きさにします。

```mermaid
flowchart TB
  E["表示する深さ (Expansion)<br/>深さ N + 箱ごとに開いた / たたんだ箱"] --> B["ScopeView: 表示する階層の子を箱にする<br/>開く子は、その中の ScopeView (nested) を作る"]
  B --> R["一番下の開いた箱から順にレイアウト<br/>ポートは箱の左右の縁 (port_in / port_out)<br/>AXI などは箱の外と同じようにまとめる"]
  R --> S["中の図の幅・高さ = 箱の大きさ<br/>中のポートの高さ = 箱のピンの高さ"]
  S --> P["一つ上の階層をレイアウト<br/>(箱のピンにそろえて配線)"]
  P --> M["中の図を箱の位置へ移して 1 枚に合わせる (embed)"]
  M --> O1["GUI: 箱の ＋ / −、右クリック、階層 − / +<br/>開閉した箱は画面の同じ位置に残す"]
  M --> O2["HTML: 深さごとの図を Depth − / + で切り替え"]
  M --> O3["draw.io / SVG: --depth の深さで描く"]
```

日本語の説明は `ja/` にまとめていて、GUI のツールチップ、HTML レポート、SVG、draw.io が同じ文を使います。解析の結果 (理由・チェックのメッセージ) は英語のまま持ち (CLI・JSON・テストが使う)、GUI に出すときに `ja/` で日本語にします。

```mermaid
flowchart LR
  subgraph SRC["説明のもと"]
    C["ja/commands.py<br/>コマンドとオプションの意味<br/>(UPF / SDC / 問い合わせ)"]
    R["ja/reasons.py<br/>状態の理由 (英語) → 日本語"]
    P["ブロック図の部品<br/>(セル・タグ・ポート・配線)"]
    T["時刻カーソルの状態<br/>(GUI のみ)"]
  end
  C --> ST["ja/statements.py<br/>記述の説明"]
  R --> ST
  P --> SC["ja/schematic.py<br/>ブロック図の説明"]
  T --> SC
  P --> TL["ja/timeline.py<br/>タイムチャートの行の説明"]
  ST --> G1["GUI: 記述パネルの行のツールチップ"]
  ST --> H1["HTML: 記述の行の浮き出し"]
  SC --> G2["GUI: ブロック図のツールチップ"]
  SC --> H2["SVG / HTML: title 要素"]
  SC --> D["draw.io: tooltip 属性"]
  TL --> G3["GUI: タイムチャートの行"]
  TL --> H2
  F["ja/findings.py<br/>チェックのメッセージ・対処"] --> G4["GUI: チェック結果の表"]
  GU["ja/gui.py<br/>ポートの決定・パスの決定・<br/>状態のタグ・要約"] --> G5["GUI: パネル・表・詳細"]
  SG["ja/sdc_guide.py<br/>SDC の設定値の決め方<br/>(式・例・根拠と記述ごとの計算)"] --> G6["GUI: ヘルプ (F1)・記述の詳細・<br/>ツールチップ・ポートの表"]
  SG --> H3["HTML: SDC の設定値の決め方"]
  HP["ja/help.py<br/>画面の見方・キー操作"] --> G6
```

---

## 2. 名前と構成 (旧名からの変更)

UPF も SDC も、論理合成・配置配線・検証のツールに渡す「設計意図」を書くファイルです。IEEE 1801 は UPF を電源の意図 (power intent) を表す形式と定めており、SDC はタイミングと面積の制約として設計意図を指定する形式です (7 章の根拠)。そこで、両方を含む一段上の概念として、フォルダを `design_intent_viewer`、Python パッケージを `intentview` (Design Intent Viewer) にしました。各ビューアのコマンド名 (`upfview` / `sdcview`) は対象のファイル形式を表しているので、そのまま残しています。

| 以前 | 現在 |
|---|---|
| フォルダ `upf_power_viewer/` | `design_intent_viewer/` |
| Python パッケージ `upfview/` | `intentview/` |
| `upfview/cli.py` (UPF のコマンド) | `intentview/upf/cli.py` (SDC は `intentview/sdc/cli.py`、まとめは `intentview/cli.py`) |
| `import upfview` / `from upfview.xxx import ...` | `import intentview` / `from intentview.xxx import ...` |
| `python -m upfview ...` | `python -m intentview.upf ...` (または `intentview upf ...`) |
| `python -m upfview.sdc ...` | `python -m intentview.sdc ...` (または `intentview sdc ...`) |
| pip のパッケージ名 `upfview` | `intentview` (3 章の「以前の版を入れていた場合」を参照) |
| README.md (UPF の説明) | README.md = 全体の説明、UPF の説明は [UPFVIEW.md](UPFVIEW.md)、SDC の説明は [SDCVIEW.md](SDCVIEW.md) |
| コマンド `upfview` / `sdcview` | 変わらない。まとめのコマンド `intentview` を追加 |

セッションファイル (`upfview_lp_demo.json`、`sdcview.json`)、UPF / SDC のファイル、生成されるレポートの形式は変わっていません。

---

## 3. インストール

Python 3.6 以上 (3.6.8 と 3.13 で動作確認)。必須の依存パッケージはありません (Python 3.6 だけは dataclasses のバックポートが要り、pip で入れると一緒に入ります)。

| パッケージ | 用途 | 必須 | Python 3.6 |
|---|---|---|---|
| PySide6-Essentials | GUI | GUI を使う場合 | 6.3 系 (6.3 が 3.6 に対応する最後の版。pip が自動で選びます) |
| pywellen | VCD / FST / GHW の高速読み込み | 任意 (無ければ純 Python VCD + `fst2vcd`) | 使えない (3.8 以上) |
| pyslang | SystemVerilog の完全エラボレーション | 任意 (無ければ内蔵パーサ) | 使えない (3.8 以上) |
| wavedrom | WaveDrom JSON → SVG | 任意 | 使える |
| tclsh または tkinter | UPF / SDC を実 Tcl で評価 | 任意 (無ければ内蔵 MiniTcl) | 使える |

### すべての機能を入れる場合

```bash
cd design_intent_viewer
pip install -e ".[all]"
```

### 依存なし (CLI のレポート / チェックのみ) で入れる場合

```bash
cd design_intent_viewer
pip install -e .
```

### 以前の版 (パッケージ名 upfview) を入れていた場合

pip のパッケージ名が変わったため、古い版を残したまま入れると `upfview` / `sdcview` コマンドが重複します。古い版を外してから入れ直します。

```bash
pip uninstall upfview
cd design_intent_viewer
pip install -e ".[all]"
```

インストールすると `intentview`、`upfview`、`sdcview` の 3 つのコマンドが使えます。

### 画面が英語のまま、タイトルが「UPF Power Viewer 1.0.0」のままの場合

以前の版 (パッケージ名 upfview) が起動しています。今の版はメニューが日本語で、ウィンドウのタイトルに今の版数 (この説明書の時点で 1.4.1) が出ます。1.0.0 では、子インスタンスの無いモジュール (例: `u_cpu_core`) の中を開くと、入力と出力の点線と名前が狭いフレームの中で重なっていました。今の版では入力を左、出力を右に分けて描きます ([UPFVIEW.md の 7 章](UPFVIEW.md#7-gui-の操作と見方))。

```mermaid
flowchart TD
  S["タイトルが UPF Power Viewer 1.0.0<br/>メニューが英語"] --> V["intentview --version"]
  V -->|"command not found"| N["今の版が入っていない"]
  V -->|"版数と場所だけ"| P["今の版は入っている<br/>upfview が別の Python / PATH の<br/>古い版を起動している"]
  V -->|"注意: 以前の版も入っています"| O["古い版が残っている"]
  N --> R["design_intent_viewer で<br/>pip install -e #quot;.[all]#quot;"]
  O --> U["pip uninstall upfview"] --> R
  P --> W["which upfview で起動するファイルを確かめ、<br/>その Python の pip で upfview を外す"] --> R
```

まず、どの版が入っているかを確かめます。

```bash
intentview --version
```

| 出力 | 意味 |
|---|---|
| `intentview: command not found` | 今の版が入っていない (下の「入れ直す」へ) |
| `intentview 1.4.1 (upfview, sdcview)` と `場所: .../intentview` | 今の版が入っている。場所が使いたいフォルダか確かめる |
| 上に続けて「注意: 以前の版 (パッケージ名 upfview) も入っています」 | 古い版も残っている。`upfview` コマンドが古い版を起動することがある (下の「入れ直す」へ) |

`upfview` / `sdcview` コマンドも、古い版が残っていると起動のたびに同じ注意を出します。

#### 入れ直す (pip で入れていた場合)

```bash
pip uninstall upfview
cd design_intent_viewer
pip install -e ".[all]"
```

#### 入れ直す (Python 3.6 に --user で入れていた場合)

```bash
python3.6 -m pip uninstall upfview
cd design_intent_viewer
python3.6 -m pip install --user ".[gui]"
```

#### intentview は今の版なのに、upfview コマンドが古い版を起動する場合

`upfview` コマンドが、別の Python (または PATH の前にある別の場所) に入った古い版を指しています。起動するファイルと、その 1 行目 (`#!`) の Python を確かめます。

```bash
which upfview
head -1 "$(which upfview)"
```

1 行目に出た Python の pip で古い版を外し、シェルが覚えているコマンドの場所を消します (例は 1 行目が `#!/usr/bin/python3` のとき)。

```bash
/usr/bin/python3 -m pip uninstall upfview
hash -r
```

#### pip uninstall の後も、which upfview が古いファイルを指す場合

`python setup.py develop` で入れた版のコマンド (ラッパースクリプト) は pip では消えません。まず中身を見ます。

```bash
cat "$(which upfview)"
```

`intentview` の文字が無ければ古い版のファイルです。そのときだけ削除して、シェルが覚えている場所を消します (`sdcview` も同じ)。

```bash
rm "$(which upfview)"
hash -r
```

#### 古いフォルダの中で python -m upfview を実行していた場合

インストールしていないので外すものはありません。新しいフォルダから起動します。

```bash
cd design_intent_viewer
python -m intentview upf gui -c examples/lp_demo/upfview_lp_demo.json
```

### Python 3.6 (RHEL 8 の標準の python3) で使う場合

RHEL 8 の python3 (3.6.8) で動きます。GUI 以外の結果 (HTML レポート・draw.io・SVG・チェック) は、同じバックエンドなら 3.13 と同じファイルになります (下の確認結果)。違いは次のとおりです。

| 項目 | Python 3.6 での動き |
|---|---|
| GUI | PySide6 6.3 系で動きます (6.3.2 で確認)。ただし RHEL 8 に入っている pip (9.0.3) は、PySide6 6.3 の wheel (manylinux_2_28) を見つけられないため、先に pip を 21.3.1 に上げます (pip 22 以降は Python 3.6 に対応していません) |
| RTL の読み込み | pyslang が使えないため内蔵パーサです (サンプルでは pyslang と同じ結果になることをテストで確かめています) |
| 波形の読み込み | pywellen が使えないため純 Python の VCD リーダです。FST は GTKWave の `fst2vcd` が PATH にあれば読めます。大きな VCD は遅くなります |
| ロケール | Python 3.6 は LANG=C (POSIX) だと出力が ASCII になり、日本語を print すると止まります。コマンドの出力はこの場合だけ UTF-8 に切り替えています。日本語のファイル名・フォルダ名を使う場合は LANG=ja_JP.UTF-8 (または C.UTF-8) にしてください |

#### GUI まで使う場合

```bash
python3.6 -m pip install --user --upgrade "pip<22"
cd design_intent_viewer
python3.6 -m pip install --user ".[gui]"
```

日本語の表示には日本語のフォント (例: google-noto-sans-cjk-ttc-fonts) が要ります。

#### CLI (レポート / チェック) だけ使う場合

RHEL 8 の pip (9.0.3) のままでも入ります。dataclasses も一緒に入ります。

```bash
cd design_intent_viewer
pip3.6 install --user .
```

#### インストールせずにソースのまま使う場合

```bash
python3.6 -m pip install --user dataclasses
cd design_intent_viewer
PYTHONPATH=$PWD python3.6 -m intentview upf --help
```

#### Python 3.6.8 で確かめたこと

| 確認したこと | 結果 |
|---|---|
| テスト (pytest 7.0.1) | 135 件が通り、2 件 (pyslang・pywellen との比較) はスキップ |
| UPF / SDC の HTML レポート、draw.io、SVG、`sdcview check` の出力 (`--depth` で下の階層まで描いたものを含む) | 同じバックエンド (tclsh・内蔵 RTL パーサ・純 Python VCD) なら Python 3.13 とバイト単位で同じ (HTML は生成日時の行を除く) |
| GUI (PySide6 6.3.2) | 両ビューアが起動し、日本語の表示・ヘルプ・値の決め方・ツールチップ・ブロック図の階層 − / + と箱の ＋ / − が 3.13 と同じように動く (テストとスクリーンショット) |
| `pip install .` (RHEL 8 の pip 9.0.3 + setuptools 39.2) | 入る (dataclasses も入る)。PySide6 6.3 は pip を 21.3.1 に上げると入る |
| `pip install ".[gui,test]"` (pip 21.3.1) | dataclasses 0.8 と PySide6-Essentials 6.3.2 が選ばれて入る |
| LANG=C (POSIX) での CLI | 日本語や ✓ ◐ などの記号を出力しても止まらない |

Python 3.6 はサポートが終わっている版です。RHEL 8 では python3.11 / python3.12 も入れられる (`dnf install python3.12`) ので、使える場合はそちらを勧めます (最新の PySide6・pyslang・pywellen が使えます)。

---

## 4. 使い方 (ケース別)

ここでは代表的なケースだけを示します。すべてのケースは [UPFVIEW.md の 4 章](UPFVIEW.md#4-使い方-ケース別) (UPF) と [SDCVIEW.md の 4 章](SDCVIEW.md#4-使い方-ケース別) (SDC) にあります。

### UPF のサンプルを GUI で見る

```bash
cd examples/lp_demo
upfview gui -c upfview_lp_demo.json
```

### SDC のサンプルを GUI で見る

```bash
cd examples/sdc_demo
sdcview gui -c sdcview.json
```

### まとめのコマンド intentview から起動する

`intentview upf` は `upfview` と、`intentview sdc` は `sdcview` と同じです。どのビューアがあるかは `intentview --help` で分かります。

```bash
intentview --help
intentview upf gui -c examples/lp_demo/upfview_lp_demo.json
intentview sdc gui -c examples/sdc_demo/sdcview.json
```

### ブロック図で下の階層まで見る

GUI で見る場合: ブロック図の上のバーの **階層 +** (キー `]`) で 1 階層ずつ深くします。**すべて展開** (Ctrl+]) で一番下まで、**1 階層** (Ctrl+[) でもとの表示に戻ります。一つの箱だけ開くときは、その箱の左下の **＋** をクリックします (たたむときは左上の **−**)。

HTML レポートで切り替えたい場合: `--depth` に深さ (または `max` = 一番下まで) を付けて出力し、ブラウザで図の上の **Depth − / +** を押します。レポートは 1 からその深さまでの図を持ち、最初はその深さで表示します。

UPF のレポートの場合:

```bash
upfview report -c examples/lp_demo/upfview_lp_demo.json --depth max -o upf_report.html
```

SDC のレポートの場合:

```bash
sdcview report -c examples/sdc_demo/sdcview.json --depth max -o sdc_report.html
```

draw.io / SVG を下の階層まで描きたい場合: 同じ `--depth` で、各ページ (階層) をその深さで描きます (`--depth` を付けなければ、いままでどおり 1 階層ずつのページ)。

```bash
upfview report -c examples/lp_demo/upfview_lp_demo.json --depth 2 --drawio schematic_depth2.drawio --svg-dir svg_depth2
```

詳しくは [UPFVIEW.md の 7.4 節](UPFVIEW.md#74-下の階層まで表示する-階層の深さ) にあります。

### Cadence (Xcelium) の波形を使う

Xcelium / SimVision の **SHM** (`waves.shm` フォルダの `.trn` / `.dsn`) と Verisium Debug の **VWDB** (`*.vwdb` フォルダ) も、VCD / FST と同じように `--wave`、セッションファイルの `"wave"`、GUI の「波形を開く」で読めます。どちらも形式が公開されていないため、Cadence のインストールに付属の変換ツールで一度 VCD にしてから読みます (7 章の根拠)。UPF Power Viewer と SDC Viewer のどちらも同じです。

```mermaid
flowchart LR
  SHM["waves.shm<br/>(.trn + .dsn)"] -->|"simvisdbutil DB -vcd -output OUT -overwrite<br/>(-signal 名前 ...)"| VCD["VCD<br/>(キャッシュ)"]
  VWDB["waves.vwdb"] -->|"vwdb2vcd<br/>(引数は自動で試すか指定)"| VCD
  VCD --> R["VCD リーダ<br/>(pywellen / 純 Python)"]
  R --> V["UPF Power Viewer / SDC Viewer<br/>(GUI・check・report)"]
  K["~/.cache/intentview/waves"] -.->|"波形のファイルが変わらない間は<br/>変換せずに再利用"| VCD
```

| 項目 | 内容 |
|---|---|
| 読める形 | `.shm` フォルダ、その中の `.trn` / `.dsn`、`.vwdb` フォルダ (その中のファイルでも可)、`.vwdb` だけが入った `.shm` フォルダ |
| 使うツール | SHM は `simvisdbutil`、VWDB は `vwdb2vcd` (Xcelium のインストール先の `tools/bin`) |
| ツールを探す順 | 設定の `"wave_convert"` → 環境変数 `INTENTVIEW_SIMVISDBUTIL` / `INTENTVIEW_VWDB2VCD` → PATH → `$XCELIUM_HOME` / `$XLM_ROOT` / `$CDS_INST_DIR` / `$VERISIUM_DEBUG_ROOT` / `$VERISIUM_DEBUG_HOME` の `tools/bin` → `xrun` の場所 |
| 変換した VCD | `~/.cache/intentview/waves` (環境変数 `INTENTVIEW_CACHE` で変更)。波形のファイルの名前・大きさ・更新時刻が同じ間は再利用します。新しいものから 8 個を残します |
| 設定 `"wave_convert"` | `simvisdbutil` / `vwdb2vcd` (ツールのパス)、`signals` (SHM から変換する信号だけ)、`vwdb2vcd_args` (vwdb2vcd の引数のひな形)、`simvisdbutil_args` (追加の引数)、`cache_dir`、`timeout` (秒)、`max_cache` |

#### Xcelium のある計算機で SHM をそのまま開く場合

```bash
upfview gui -c session.json --wave sim/waves.shm
```

GUI では、ファイル > 波形を開く で `.shm` の中の `.trn` を選ぶか、ファイル > Cadence の波形フォルダを開く で `waves.shm` を選びます。初回は変換に時間がかかり、2 回目からは変換済みの VCD を使います。

#### サンプルを Xcelium で動かす場合

```bash
cd examples/lp_demo/sim
make xcelium_shm
cd ..
upfview gui -c upfview_lp_demo_xcelium.json
```

`make xcelium_shm` は、Tcl (`sim/xcelium_shm.tcl`) の `database -open -shm` と `probe -create` でテストベンチ全体を `wave/lp_demo_xlm.shm` に書きます (テストベンチの `$dumpvars` は `+NOVCD` で止めます)。バグ入りのシナリオは `make xcelium_shm XRUN_ARGS=+BUG` です。SDC のサンプルも同じで、`examples/sdc_demo/sim` で `make xcelium_shm` のあと、`examples/sdc_demo` で `sdcview gui -c sdcview_xcelium.json` です。

#### simvisdbutil が PATH に無い場合

Xcelium のインストール先を環境変数で教える場合:

```bash
export XCELIUM_HOME=/tools/cadence/XCELIUM2409
```

ツールを環境変数で直接指定する場合:

```bash
export INTENTVIEW_SIMVISDBUTIL=/tools/cadence/XCELIUM2409/tools/bin/simvisdbutil
```

コマンドで指定する場合:

```bash
upfview check -c session.json --wave sim/waves.shm --wave-convert simvisdbutil=/tools/cadence/XCELIUM2409/tools/bin/simvisdbutil
```

セッションファイルに書く場合:

```json
"wave_convert": {"simvisdbutil": "/tools/cadence/XCELIUM2409/tools/bin/simvisdbutil"}
```

#### VWDB (Verisium Debug) を開く場合

```bash
upfview gui -c session.json --wave sim/waves.vwdb
```

`vwdb2vcd` の引数は公開されていないため、よくある形 (`DB -output OUT`、`DB -o OUT`、`-vwdb DB -vcd OUT` など) を順に試し、VCD を書き出せた形を覚えます。どれも合わないときは、試したコマンドと `vwdb2vcd -help` の出力が表示されるので、それを見て引数のひな形を指定します (`{db}` が VWDB、`{vcd}` が書き出す VCD に置き換わります)。

```bash
upfview gui -c session.json --wave sim/waves.vwdb --wave-convert "vwdb2vcd_args={db} -o {vcd}"
```

#### 大きな SHM を速く読みたい場合

ビューアで使う信号だけを変換します。名前は波形の階層を "." でつないだフルパスです。

```json
"wave_convert": {"signals": ["tb_lp_demo.u_lp_demo.u_pmu.cpu_pwr_on", "tb_lp_demo.u_lp_demo.isolate_CPU_CORE"]}
```

#### Cadence のツールが無い計算機で見る場合

Xcelium で VCD も書き出すか (サンプルでは `make xcelium_vcd` = Tcl の `database -open -vcd`)、Xcelium のある計算機で変換した VCD を持っていきます。

```bash
intentview wave sim/waves.shm --vcd waves.vcd
```

#### 変換の結果を確かめる場合

使ったツール・コマンド・変換した VCD・信号の数を表示します (`--no-cache` で変換し直し、`--list` で信号の名前の一覧)。

```bash
intentview wave sim/waves.shm
```

変換できないときは、理由と直し方 (ツールの場所の指定のしかたなど) を GUI では別の画面に、CLI では標準エラーに出します。変換はできたがツールがメッセージ (`*E,` など) を出したときは、チェック結果に `WAVE_CONVERT` の警告として出します。

> この環境には Cadence のツールが無いため、変換は同じコマンドラインを受け付ける代わりのツール (`tests/cadence_fakes.py`) でテストしています。`simvisdbutil` のコマンドラインは Cadence のフォーラムなどの例 (7 章) に合わせています。

### CI で UPF をチェックする (error があれば終了コード 1)

```bash
upfview check -c examples/lp_demo/upfview_lp_demo.json
```

### CI で SDC をチェックする (error があれば終了コード 1)

```bash
sdcview check -c examples/sdc_demo/sdcview.json
```

### インストールせずに使う

`PYTHONPATH` にこのフォルダを入れ、モジュールとして実行します。

```bash
export PYTHONPATH=/path/to/design_intent_viewer
python -m intentview.upf check -c examples/lp_demo/upfview_lp_demo.json
python -m intentview.sdc check -c examples/sdc_demo/sdcview.json
```

---

## 5. ディレクトリ構成

```
design_intent_viewer/
├── README.md                     本書 (全体の説明)
├── UPFVIEW.md                    UPF Power Viewer の説明
├── SDCVIEW.md                    SDC Viewer の説明
├── setup.cfg                     パッケージ定義 (intentview / upfview / sdcview コマンド、Python 3.6 用の依存の条件)
├── setup.py / pyproject.toml     ビルドの設定 (setup.py は PEP 517 に対応していない古い pip 用)
├── requirements.txt              任意依存のまとめ
├── intentview/                   Python パッケージ (Design Intent Viewer)
│   ├── cli.py                    intentview コマンド (upf / sdc / wave に振り分け)
│   ├── upf/                      UPF: cli (upfview コマンド), tcllist, minitcl (内蔵 Tcl), backends (tkinter / tclsh / mini), model, builder, source (UPF ソースの文の分割)
│   ├── sdc/                      SDC: cli (sdcview コマンド), rtlgraph (RTL のレジスタ・依存), objects (オブジェクト表・問い合わせ), tcleval (Tcl 評価), model, builder, clocks (波形・関係), analysis (伝搬・優先順位・チェック), effect, schematic, session
│   ├── session.py                UPF: 入力一式の読み込み (波形 or 疑似波形) とビュー生成
│   ├── power/                    UPF: supply (電源網), expr (UPF 論理式), signals, analyzer (時間解析), cells (セル推定・strategy の優先順位), coverage, effect (記述の有効性。SDC も表示部品を共用)
│   ├── pseudo/                   UPF: planner (手順・経路探索), scenario (.pseq), wavedb (疑似波形 DB・VCD 出力)
│   ├── design/                   共通: model (+ .f パーサ), verilog (内蔵パーサ), slang_loader (pyslang)
│   ├── wave/                     共通: base, vcd (純 Python), wellen (pywellen), fst2vcd 変換, cadence (Cadence SHM / VWDB → VCD の変換とキャッシュ), cli (intentview wave)
│   ├── schematic/                共通: layout (階層レイアウト・配線・箱の中の図の埋め込み), build (スコープ / 電源網ビュー、表示する階層の深さ)
│   ├── render/                   共通: style, svg, drawio
│   ├── ja/                       共通: 日本語の説明 — commands (コマンドとオプションの意味), reasons (状態の理由の和訳), statements (記述), schematic (ブロック図の部品), timeline (タイムチャートの行), findings (チェックのメッセージ), gui (GUI の表・詳細の文), help (ヘルプ), sdc_guide (SDC の設定値の決め方)
│   ├── report/                   html, wavedrom, upf_effect (UPF)、sdc_text, sdc_html (SDC)
│   └── gui/                      app, upf_source (UPF)、sdc_app (SDC)、schematic_view, timeline, panels, help, wavefile (波形・Cadence のフォルダを開く) (共通)
├── examples/
│   ├── lp_demo/                  UPF のサンプル (RTL / 階層 UPF / TB / 波形 / 疑似シナリオ / ドキュメント / Xcelium の Tcl)
│   └── sdc_demo/                 SDC のサンプル (RTL / SDC 3 ファイル / TB / 正常・バグ注入波形 / ドキュメント / Xcelium の Tcl)
├── docs/images/                  説明書用のスクリーンショット
└── tests/                        pytest (tests/data/deep_hier.sv / .upf は 4 階層のテスト用の RTL と UPF、cadence_fakes.py は Cadence の変換ツールの代わり)
```

---

## 6. テスト

```bash
cd design_intent_viewer
pytest -q tests
```

全 137 件です。Python 3.6.8 (PySide6 6.3.2) でも全部実行し、135 件が通り、2 件 (pyslang・pywellen との比較) は 3.6 では入らないパッケージのためスキップされます。

| Python | 結果 |
|---|---|
| 3.13 (PySide6 6.12) | 137 件すべて通る |
| 3.6.8 (PySide6 6.3.2) | 135 件が通り、2 件スキップ |

| 対象 | 件数 | 内容 |
|---|---:|---|
| UPF Power Viewer | 49 | UPF の記述の有効性、strategy の優先順位、ブロック図ズーム、MiniTcl と tclsh の差分、VCD / FST リーダの一致、疑似波形など ([UPFVIEW.md の 14 章](UPFVIEW.md#14-サンプル設計とテスト)) |
| SDC Viewer | 14 | RTL の走査と case analysis、オブジェクトの照合規則、tclsh と MiniTcl の記録の一致、波かっこなしのバスのビット、setup / hold と multicycle、`-add_delay`、例外の優先順位、波形との比較、CLI、GUI ([SDCVIEW.md](SDCVIEW.md)) |
| 日本語の説明・表示 (`tests/test_ja_hover.py`) | 10 | スコープのポート名・スタブ・セルの文字が重ならない (UPF / SDC の全階層)、isolation セル / レベルシフタの説明、SVG の title がすべて日本語、SVG ファイルと draw.io には GUI の操作 (クリック) を書かない、UPF / SDC の全記述の説明と理由の和訳、HTML の浮き出し、タイムチャートのクロックのクリックで SDC のクロックを強調 (GUI)、時刻カーソルに追従するツールチップ (GUI) |
| GUI の日本語化・SDC の設定値の決め方 (`tests/test_ja_gui.py`) | 9 | サンプルのチェック結果がすべて日本語、ポートの決定・パスの決定・状態のタグの和訳、両ビューアの GUI (メニュー・ツールバー・ドック・タブ・表の見出し・ラベル・ボタン) に日本語でない文が無い、記述の詳細の日本語、ガイドの全項目に式・例・根拠がある、記述ごとの計算 (例: 5 − 1.5 − 0.2 = 3.3 ns)、RTL なしの SDC、F1 / 「値の決め方」 / 詳細のリンクでヘルプの該当項目を開く、ポートの表のツールチップ、HTML レポートのガイド |
| ブロック図の階層の深さ (`tests/test_hierarchy_depth.py`) | 11 | 深さ・箱ごとの開閉の規則 (4 階層のテスト用 RTL: AXI のまとめ・定数・ブラックボックス・inout・generate を含む)、深さ 1 はいままでと同じ図、開いた箱の決まり (中身が箱の中・タイトルの帯の下にある、縁のポートが箱のピンと同じ高さ、外の配線が箱に入らない、配線・名前・セルが重ならない) を深さ 1 〜 4 とサンプル (UPF / SDC) で確認、isolation セル (テスト用 UPF の `-location self`) や SDC のタグが箱の縁の内側へ移る、開いた箱の帯の電源の状態、ツールチップ、SVG / draw.io、`--depth` (HTML の切り替え)、GUI の 階層 − / + / すべて展開 / 1 階層・箱の ＋ / −・右クリック・大きすぎる図を表示しない |
| ブロック図の重なり (`tests/test_no_overlap.py`) | 18 | UPF / SDC の両サンプルのすべての階層 (子インスタンスの無いモジュール・中身の無いモジュールを含む) を深さ 1 と最大で、電源ネットワーク図、4 階層のテスト用 RTL の深さ 1 〜 4、乱数で作った階層設計 12 個 (AXI のまとめ・定数・未接続・inout を含む) について、別のネットの配線・点線が重ならない、配線がモジュールの箱を通らない、名前が線・セル・箱・他の名前と重ならない、フレームが表題より狭くならず、中の線・名前・箱がフレームから出ない。CPU_CORE の中で入力と出力が左右に分かれる、UPF の紫のタグがフレームの中、画面のフォントが広いときに文字を確保した幅に縮める (GUI) |
| Cadence の波形 (`tests/test_cadence_wave.py`) | 20 | SHM / VWDB の見分け (`.shm`・`.trn` / `.dsn`・SST2 の対・`.vwdb` とその中・`.vwdb` だけの `.shm`)、ツールを探す順 (設定 → 環境変数 → PATH → `$XCELIUM_HOME` などの `tools/bin` → `xrun` の場所)、見つからないときの説明、SHM を変換して VCD と同じ信号・値・終了時刻 (pywellen / 純 Python)、キャッシュ (変わらない間は変換しない・変わったら変換し直す・新しい順に残す)、`signals` で一部だけ、ツールが `*E` を出して 0 で終わるときの警告とエラー、VCD を書いたが終了コードが 0 でないときの警告、止まった変換の残りを消す、途中まで書いた VCD を残さない、vwdb2vcd の引数の形を試して覚える・指定する・合わないときにヘルプを出す、UPF / SDC のセッションで VCD と同じチェック結果、セッションファイルの保存、`intentview wave` と `--wave-convert`、GUI (フォルダを開く・`.trn` を開く・読めないときの画面)、ヘルプ |
| Python 3.6 対応 (`tests/test_py36_compat.py`) | 4 | パッケージに Python 3.7 以降の API (`capture_output` など) と構文 (`:=` など) が無い、setup.cfg が 3.6 に対応 (python_requires、dataclasses、PySide6 6.3)、LANG=C 相当の ASCII 出力でも日本語を UTF-8 で出す |
| 共通 | 2 | `intentview` コマンドと `python -m intentview.upf` / `python -m intentview.sdc` の起動、以前の版 (パッケージ名 upfview) が残っているときの注意と `intentview --version` の場所の表示 |

---

## 7. 根拠 (外部エビデンス) と生成物の対応表

各ビューアの根拠は [UPFVIEW.md の 15 章](UPFVIEW.md#15-根拠-外部エビデンス-と生成物の対応表) (UPF) と [SDCVIEW.md の 13 章](SDCVIEW.md#13-根拠-外部エビデンス-と生成物の対応表) (SDC) にあります。ここではパッケージの名前の根拠をまとめます。

| 外部エビデンス | 参照した内容 | 生成物の該当箇所 |
|---|---|---|
| [IEEE 1801-2024 (IEEE SA)](https://standards.ieee.org/ieee/1801/7466/) | UPF は電源の意図 (power intent) を表す形式 | パッケージ名 `intentview`、本書 2 章、`intentview/__init__.py` |
| [IEEE 1801 (UPF) 1801-2018 のページ](https://standards.ieee.org/ieee/1801/6767) | HDL に依存しない形で設計に電源の意図を付ける | 同上 |
| [Microchip: Synopsys Design Constraint (SDC)](https://onlinedocs.microchip.com/oxy/GUID-6BACC19D-0959-4B51-87AC-AD97B0E07E35-en-US-1/GUID-2A341BA9-E681-4CF8-8FBC-DD14275D66A2.html) | SDC はタイミング・面積の制約を含む設計意図を指定する Tcl ベースの形式 | 同上 |
| [Springer: SDC Extensions Through Tcl](https://link.springer.com/10.1007/978-1-4614-3269-2_4) | SDC はタイミング・電力・面積の設計要件を書く、合成・STA・配置配線で最も使われる形式 | 同上 |

日本語の説明 (マウスを合わせたときの表示) とクロックの強調表示の根拠です。

| 外部エビデンス | 参照した内容 | 生成物の該当箇所 |
|---|---|---|
| [Qt: QGraphicsSceneHelpEvent](https://doc.qt.io/qt-6/qgraphicsscenehelpevent.html) | QGraphicsView が受けた ToolTip イベントは QGraphicsSceneHelpEvent としてシーンに渡り、`setToolTip()` したアイテムのツールチップが出る | `intentview/gui/schematic_view.py` (ブロック図の各部品の `setToolTip`、時刻カーソルで書き換える `dyn_tips` / `apply_state`) |
| [Qt のソース: QGraphicsScene::helpEvent (codebrowser.dev)](https://codebrowser.dev/qt5/qtbase/src/widgets/graphicsview/qgraphicsscene.cpp.html) | マウス位置のアイテムを上から順に見て、ツールチップを持つ最初のアイテムの文を出す | `schematic_view.py` (図形の上に重ねた文字 (`0` / `1` / `LS` / モジュール名) にはツールチップを付けず、下の図形の時刻つきの説明が出るようにした) |
| [Qt: QToolTip](https://doc.qt.io/qt-6/qtooltip.html) | QEvent::ToolTip の QHelpEvent を受けて `QToolTip::showText()` を呼ぶと領域ごとに違うツールチップを出せる。リッチテキストを使える。項目ビューでは `viewportEvent()` で受ける | `intentview/gui/upf_source.py` (`UpfCodeView.viewportEvent` / `show_line_tip`: 記述パネルの行ごとの説明。UPF / SDC 共通) |
| [MDN: SVG の title 要素](https://developer.mozilla.org/en-US/docs/Web/SVG/Reference/Element/title) | title の文は描画されず、ブラウザはツールチップとして表示する | `intentview/render/svg.py` (ブロック図・タイムチャートの各部品の `<title>`)、`intentview/report/sdc_html.py` (理想クロック波形) |
| [MDN: pointer-events](https://developer.mozilla.org/en-us/docs/Web/CSS/pointer-events) | `none` の要素はポインタイベントの対象にならない | `svg.py` (モジュール名・副題・状態の文字を `pointer-events='none'` にして、下の箱の説明を出す) |
| [MDN: mouseleave](https://developer.mozilla.org/en/docs/Web/Events/mouseleave) | mouseleave はバブリングしない (mouseout との違い) | `intentview/report/html.py` (記述の行の浮き出し `#jtip`: mouseenter で表示、mouseleave で消す。UPF / SDC の HTML 共通) |
| [draw.io: The .drawio file format (2.6 UserObject and object)](https://www.drawio.com/docs/reference/file-format/) | カスタムプロパティ・リンク・ツールチップ・タグを持つセルは UserObject か object で包む | `intentview/render/drawio.py` (`_Writer._cell`: `<object label=... tooltip=...><mxCell .../></object>`) |
| [draw.io: Tooltips](https://www.drawio.com/doc/faq/tooltips) | ツールチップはエディタやライトボックスでマウスを合わせると表示される | 同上 (draw.io ではクリック操作の行を省く) |

**Python 3.6 対応** の根拠です。

| 外部エビデンス | 参照した内容 | 生成物の該当箇所 |
|---|---|---|
| [Qt for Python 6.3 のリリース (Qt ブログ)](https://www.qt.io/blog/qt-for-python-details-on-the-new-6.3-release) | 6.3 系が Python 3.6 に対応する最後の版で、6.4 から 3.7 以上 | `setup.cfg` (`PySide6-Essentials>=6.3,<6.4; python_version < "3.7"`)、3 章の表 |
| [pip 20.3 のリリース告知](https://discuss.python.org/t/announcement-pip-20-3-release/5948) | PEP 600 (manylinux_2_x のタグ) に対応したのは pip 20.3 から | 3 章 (RHEL 8 の pip 9.0.3 では PySide6 6.3 の manylinux_2_28 の wheel が入らない → pip を上げる) |
| [pip 22.0 のリリース告知](https://discuss.python.org/t/announcement-pip-22-0-release/13422) | pip 22.0 で Python 3.6 のサポートを終了 | 3 章の `"pip<22"` |
| [RHEL 8: Installing and using dynamic programming languages](https://docs.redhat.com/en/documentation/red_hat_enterprise_linux/8/html/configuring_basic_system_settings/installing-and-using-dynamic-programming-languages_configuring-basic-system-settings) | RHEL 8 の標準は Python 3.6 (python3 / python36)。3.8 / 3.9 / 3.11 / 3.12 も入れられる | 3 章 (3.6 の手順と、python3.11 / python3.12 を勧める注記) |
| [Python 3.6 rides into the sunset](https://discuss.python.org/t/python-3-6-rides-into-the-sunset/12964) | Python 3.6 は 2021-12-23 にサポート終了 | 3 章の注記 |
| [What's New In Python 3.7 (PEP 538 / PEP 540)](https://docs.python.org/3/whatsnew/3.7.html) | 3.7 から C / POSIX ロケールでも UTF-8 を使う (3.6 は ASCII) | `intentview/__init__.py` の `ensure_utf8_stdio()` (3 つのコマンドの最初に呼ぶ) |
| [dataclasses (PyPI)](https://pypi.org/project/dataclasses/) | Python 3.6 向けの dataclasses のバックポート | `setup.cfg` (`dataclasses; python_version < "3.7"`)、`intentview/__init__.py` の確認 |

**ブロック図の階層の深さ** (箱の中に下の階層を描く) の根拠です。

| 外部エビデンス | 参照した内容 | 生成物の該当箇所 |
|---|---|---|
| [Eclipse Layout Kernel: Hierarchy Handling](https://eclipse.dev/elk/reference/options/org-eclipse-elk-hierarchyHandling.html) | 入れ子のグラフの描き方には、子を別々にレイアウトして、その結果を親のレイアウトに使う方法 (SEPARATE_CHILDREN、既定) と、全体を一度にレイアウトする方法 (INCLUDE_CHILDREN) がある | `intentview/schematic/build.py` (`ScopeView.geometry`: 開いた子の図を先に作る)、`schematic/layout.py` (`nested=True` のレイアウト、`embed`)。ポートの階層をまたぐ配線は、箱の縁のポートで上下の階層の配線に分けるので、別々のレイアウトで足りる |
| [hwtGraph: HierarchyHandling (ELK の説明)](https://hwtgraph.readthedocs.io/en/latest/hwtGraph.elk.containers.html) | SEPARATE_CHILDREN では、子のノードを親とは別にレイアウトし、その結果を親のレイアウトに使う | 同上 (中の図の幅・高さを箱の大きさに、中のポートの高さを箱のピンの高さにする) |
| [Xerox PARC: 非端子ドッグレッグによる循環制約の解消](https://xeroxparcarchive.computerhistory.org/_cd6_/autolayout/documentation/EDACFullPageBlueandWhite.tioga!1) | チャネル配線で縦の制約が循環したら、配線の一部を 2 つに分けて、ドッグレッグ (折れ線) でつなぐ | `schematic/layout.py` (`_dogleg`: 2 本の配線が左右で上下を入れ替えるとき、片方を左の縦線と右の縦線に分けて空いた高さでつなぐ。以前は横線が一部重なっていた) |
| [特許 US6477693: チャネル配線の縦制約グラフ](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/6477693) | 縦制約グラフに循環があれば、トラックを決める前にドッグレッグで取り除く (Deutsch, "A dogleg channel router", DAC 1976) | 同上 (`_assign_tracks`: 先に置く配線が決まらないときに `_dogleg`) |
| [Qt: QAction (text / iconText)](https://doc.qt.io/qt-6/qaction.html) | iconText はツールボタンの表示、text はメニューの項目の表示 | `intentview/gui/schematic_view.py` (階層の 4 つの操作: バーのボタンは −、+、すべて展開、1 階層、表示(&V) メニューは「1 階層深く (箱の中を描く)」など。同じアクションを両方で使う) |
| [Qt: QGraphicsView (alignment / sceneRect / centerOn)](https://doc.qt.io/qt-6/qgraphicsview.html) | 図の全体が見えているときは alignment (既定は中央) で置かれる。sceneRect はスクロールで動ける範囲。centerOn はその点を中央に表示する | `schematic_view.py` (`keep_in_place`: 箱を開閉したあと、sceneRect を見えていた範囲まで広げてから centerOn し、その箱を画面の同じ位置に残す) |

**ブロック図の重なりの修正と、以前の版が起動していないかの確認** (1.4.1) の根拠です。

| 外部エビデンス | 参照した内容 | 生成物の該当箇所 |
|---|---|---|
| [Qt: QTransform (fromScale)](https://doc.qt.io/qt-6/qtransform.html) | `fromScale(sx, sy)` で拡大・縮小の変換を作り、アイテムに設定できる | `intentview/gui/schematic_view.py` (`_text(..., max_w)`: 画面のフォントがレイアウトの想定より広く、文字がレイアウトで確保した幅を超えるときだけ、横方向に縮めて重ならないようにする) |
| [Python: importlib (find_spec)](https://docs.python.org/3/library/importlib.html) | モジュールを読み込まずに、見つかる場所 (spec) を調べる。見つからなければ None | `intentview/__init__.py` (`old_install_note()`: 以前の版のパッケージ `upfview` が読み込める場所にあれば、その場所と外し方を出す)、`intentview --version` |
| [PyPA: Entry points specification (console_scripts)](https://packaging.python.org/specifications/entry-points/) | pip などのインストーラは console_scripts のエントリポイントごとにコマンドのラッパーを作り、エントリポイントの名前がコマンド名になる | 3 章「画面が英語のまま…」(同じコマンド名 `upfview` を古い版と今の版が作るため、後から入れた方・PATH の前にある方が起動する) |
| [pip uninstall](https://pip.pypa.io/en/latest/cli/pip_uninstall/) | ほとんどのパッケージを外せる。例外は `python setup.py install` で入れた純 distutils のパッケージと、`python setup.py develop` で入れたラッパースクリプト | 同上 (`pip uninstall upfview`、外した後も残ったコマンドのファイルを消す手順) |
| [POSIX: hash](https://www.man7.org/linux/man-pages/man1/hash.1p.html) | `hash -r` でシェルが覚えているコマンドの場所をすべて忘れる | 同上 (`hash -r`) |

**Cadence の波形 (SHM / VWDB)** (1.5.0) の根拠です。

| 外部エビデンス | 参照した内容 | 生成物の該当箇所 |
|---|---|---|
| [The CAD Forums: SST2 specification](https://www.thecadforums.com/threads/sst2-specification.36519/) | SST2 (SHM) の形式は非公開で、仕様は出ていない | `intentview/wave/cadence.py` (自前では読まず、Cadence の変換ツールで VCD にする)、4 章「Cadence (Xcelium) の波形を使う」 |
| [Cadence Community: print to text file](https://community.cadence.com/cadence_technology_forums/f/functional-verification/9493/print-to-text-file) | SST2 のデータベースから VCD を書き出すのは `simvisdbutil` (`-vcd`、`-range`) | `cadence.py` (`to_vcd`: SHM は simvisdbutil) |
| [bknpk: GTKWave と SimVision (simvisdbutil の例)](http://bknpk.dynu.com/my_web/wave_util/gtk_simvision.html) | `simvisdbutil -vcd -OUTPUT gtk.vcd -OVERWRITE ncsim.shm/ncsim.trn -signal 名前 ...` で、必要な信号だけの VCD にできる | `cadence.py` (`DB -vcd -output OUT -overwrite`、`signals` の設定を `-signal` に) |
| [EDAboard: RTL → VCD (NCSIM)](https://www.edaboard.com/threads/problem-simulation-rtl-vcd-file-using-ncsim.143097/) | `simvisdbutil ../wave/wave.shm -output ... -vcd -overwrite` (.shm のフォルダを渡せる) | `cadence.py` (`detect`: .trn / .dsn を選んでも .shm のフォルダを渡す) |
| [Cadence Community: SimVision の波形の書き出し](https://community.cadence.com/cadence_technology_forums/f/custom-ic-design/42299/capturing-data-transition-time-stamp-of-the-a-wave-viewed-in-simvision) | SimVision の書き出しに相当するコマンド `simvisdbutil ... waves.shm/waves.trn -signal "mytop.bigbus[107]"` (信号は "." でつないだフルパス) | `cadence.py` (`signals` の "/" を "." に)、4 章 |
| [psf_utils (GitHub)](https://github.com/KenKundert/psf_utils) | SST のファイルは .dsn と .trn の対で、simvisdbutil で変換できる | `cadence.py` (`detect`: .dsn を選んだら対の .trn、`fingerprint` は対の両方) |
| [Cadence Community: forcing the creation of a VCD file](https://community.cadence.com/cadence_technology_forums/f/functional-verification/22794/forcing-the-creation-of-a-vcd-file) | Tcl の `database -open 名前 -vcd -into ファイル` と `probe -create -database 名前 信号` で VCD を直接書ける | `examples/*/sim/xcelium_vcd.tcl`、4 章「Cadence のツールが無い計算機で見る場合」 |
| [Cadence Community: Enabling UVM debug in SimVision](https://community.cadence.com/cadence_technology_forums/f/functional-verification/36996/enabling-uvm-debug-in-simvision) | `database -open -shm -into waves.shm waves -default` と `probe -create -database waves top -all -depth all` | `examples/*/sim/xcelium_shm.tcl` (`make xcelium_shm`) |
| [ケイデンス: The Sound of Cadence (Xcelium の高速化)](https://www.cadence.com/ja_JP/home/soc/2024/dec/volume41/issue3.html) | VWDB (Verisium Waveform Database) は Verisium Debug の波形データベースで、SHM より小さく速い次世代の形式 | 4 章、ヘルプの「Cadence の波形 (SHM / VWDB)」 |
| [Cadence Blog: Verisium Debug for Palladium](https://community.cadence.com/cadence_blogs_8/b/fv/posts/verisium-debug-for-palladium) | Verisium Waveform DB (VWDB) は Cadence の統一の波形データベース | 同上 |
| [wave-mcp (dv365lab, GitHub)](https://github.com/dv365lab/dv365-wave-mcp) | simvisdbutil と vwdb2vcd は Xcelium のインストール先の tools/bin にある。PATH・`$XCELIUM_HOME` / `$XLM_ROOT` / `$CDS_INST_DIR` / `$VERISIUM_DEBUG_HOME` の tools/bin・xrun の場所で探す。`.vwdb` だけの `.shm` (`waves.shm/waves_ida.vwdb`)。信号やスコープが無くても終了コードが 0 のことがあるので `*E,` / `*F,` を調べる | `cadence.py` (`find_tool` の探す順、`detect`、`_diagnostics`、VCD に信号が無ければ失敗) |
| [Cadence Blog: Accelerate Your Debug with Verisium](https://community.cadence.com/cadence_blogs_8/b/fv/posts/accelerate-your-debug-with-verisium---cadence-s-next-generation-debug-solution) | Verisium Debug のインストール先は `VERISIUM_DEBUG_ROOT` で設定する | `cadence.py` (`ROOT_VARS` に `VERISIUM_DEBUG_ROOT`) |

SDC の設定値の決め方 (ヘルプ) の根拠は [SDCVIEW.md の 13 章](SDCVIEW.md#13-根拠-外部エビデンス-と生成物の対応表) にまとめています。GUI の作りの根拠です。

| 外部エビデンス | 参照した内容 | 生成物の該当箇所 |
|---|---|---|
| [Qt: QTextBrowser](https://doc.qt.io/qt-6/qtextbrowser.html) | 文書のアンカーの位置へスクロールできる。`openExternalLinks` を有効にすると、外部のリンク (file / qrc 以外) を `QDesktopServices::openUrl()` で開く (既定は無効) | `intentview/gui/help.py` (`HelpDialog`: 左の項目を選ぶと `<a name>` の位置へ移動、根拠のリンクはブラウザで開く) |
| [Qt: QKeySequence (標準のキー割り当て)](https://doc.qt.io/qt-6/qkeysequence.html) | HelpContents は Windows / KDE Plasma / GNOME で F1 (Apple は Ctrl+?) | `intentview/gui/sdc_app.py` / `app.py` (ヘルプ(&H) メニューの F1) |
| [Qt: QToolTip](https://doc.qt.io/qt-6/qtooltip.html) | ツールチップにはリッチテキストを使える | `intentview/gui/panels.py` (チェック結果の行の日本語の説明と原文)、`sdc_app.py` (ポートの表: チップ内に使える時間) |
