# Design Intent Viewer (intentview)

設計意図 (design intent) を書いたファイルを、RTL と OSS で表示できる波形 (VCD / FST / GHW) と組み合わせて「読める・見える・チェックできる・どの記述が効いているか分かる」ようにする Python のビューア集です。今は次の 2 つのビューアが入っていて、RTL の読み込み・波形リーダ・ブロック図・タイムライン・記述の状態の表示を共用しています。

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
| 波形が無いとき | UPF + RTL から疑似波形を作って確認 | 理想クロック波形だけで確認 |
| GUI の表示 | 日本語 (メニュー・ツールバー・パネル・記述の詳細と理由・ポートごとの strategy の決定・チェック結果・シナリオ・カバレッジ・ヘルプ) | 日本語 (メニュー・ツールバー・パネル・記述の詳細と理由・パス / ポート / クロックの表・チェック結果・ヘルプ) |
| 設定値の決め方 | - | ヘルプ (F1) に SDC のコマンドごとの「何を決めるか・決め方 (式)・例・確かめること・根拠」。記述を選ぶと、チップの中に使える時間 (周期 − 入出力ディレイ − uncertainty)、周期に対する割合、multicycle の結果の setup / hold などを計算して表示。HTML レポートにも同じ説明 |
| 日本語の説明 (マウスを合わせる) | UPF の記述 (意味・各オプション・状態の理由)、ブロック図の isolation セル / レベルシフタ / PSW・RET バッジ / モジュール / ポート / 配線 / 紫のタグ、タイムチャートの行。GUI では時刻カーソルの状態 (例: isolation が有効) も表示 | SDC の記述、ブロック図のタグ (`CLK` / `IN` / `FP` / `MCn` / `CDC` ...) / バッジ / モジュール / ポート / 配線、タイムチャートの行 |
| 連動表示 | UPF ツリー・ブロック図・記述のダブルクリックで相互に移動 | タイムチャートのクロックの行をクリック → そのクロックの記述・SDC オブジェクト・配線と CLK タグ・行を強調。記述やオブジェクトからも同じ |
| 出力 | GUI / HTML / draw.io / SVG / WaveDrom / 端子表 / CI 用の終了コード | GUI / HTML / draw.io / SVG / テキスト・Markdown・JSON / 端子表 / CI 用の終了コード |

共用している部品:

```mermaid
flowchart TB
  subgraph COMMON["共用の部品 (intentview/)"]
    DESIGN["design/<br/>RTL の階層とポート<br/>(pyslang / 内蔵パーサ)"]
    WAVE["wave/<br/>VCD / FST / GHW リーダ"]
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

Python 3.9 以上 (3.13 で動作確認)。必須の依存パッケージはありません。

| パッケージ | 用途 | 必須 |
|---|---|---|
| PySide6-Essentials | GUI | GUI を使う場合 |
| pywellen | VCD / FST / GHW の高速読み込み | 任意 (無ければ純 Python VCD + `fst2vcd`) |
| pyslang | SystemVerilog の完全エラボレーション | 任意 (無ければ内蔵パーサ) |
| wavedrom | WaveDrom JSON → SVG | 任意 |
| tclsh または tkinter | UPF / SDC を実 Tcl で評価 | 任意 (無ければ内蔵 MiniTcl) |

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
├── pyproject.toml                パッケージ定義 (intentview / upfview / sdcview コマンド)
├── requirements.txt              任意依存のまとめ
├── intentview/                   Python パッケージ (Design Intent Viewer)
│   ├── cli.py                    intentview コマンド (upf / sdc に振り分け)
│   ├── upf/                      UPF: cli (upfview コマンド), tcllist, minitcl (内蔵 Tcl), backends (tkinter / tclsh / mini), model, builder, source (UPF ソースの文の分割)
│   ├── sdc/                      SDC: cli (sdcview コマンド), rtlgraph (RTL のレジスタ・依存), objects (オブジェクト表・問い合わせ), tcleval (Tcl 評価), model, builder, clocks (波形・関係), analysis (伝搬・優先順位・チェック), effect, schematic, session
│   ├── session.py                UPF: 入力一式の読み込み (波形 or 疑似波形) とビュー生成
│   ├── power/                    UPF: supply (電源網), expr (UPF 論理式), signals, analyzer (時間解析), cells (セル推定・strategy の優先順位), coverage, effect (記述の有効性。SDC も表示部品を共用)
│   ├── pseudo/                   UPF: planner (手順・経路探索), scenario (.pseq), wavedb (疑似波形 DB・VCD 出力)
│   ├── design/                   共通: model (+ .f パーサ), verilog (内蔵パーサ), slang_loader (pyslang)
│   ├── wave/                     共通: base, vcd (純 Python), wellen (pywellen), fst2vcd 変換
│   ├── schematic/                共通: layout (階層レイアウト・配線), build (スコープ / 電源網ビュー)
│   ├── render/                   共通: style, svg, drawio
│   ├── ja/                       共通: 日本語の説明 — commands (コマンドとオプションの意味), reasons (状態の理由の和訳), statements (記述), schematic (ブロック図の部品), timeline (タイムチャートの行), findings (チェックのメッセージ), gui (GUI の表・詳細の文), help (ヘルプ), sdc_guide (SDC の設定値の決め方)
│   ├── report/                   html, wavedrom, upf_effect (UPF)、sdc_text, sdc_html (SDC)
│   └── gui/                      app, upf_source (UPF)、sdc_app (SDC)、schematic_view, timeline, panels, help (共通)
├── examples/
│   ├── lp_demo/                  UPF のサンプル (RTL / 階層 UPF / TB / 波形 / 疑似シナリオ / ドキュメント)
│   └── sdc_demo/                 SDC のサンプル (RTL / SDC 3 ファイル / TB / 正常・バグ注入波形 / ドキュメント)
├── docs/images/                  説明書用のスクリーンショット
└── tests/                        pytest
```

---

## 6. テスト

```bash
cd design_intent_viewer
pytest -q tests
```

全 83 件です。

| 対象 | 件数 | 内容 |
|---|---:|---|
| UPF Power Viewer | 49 | UPF の記述の有効性、strategy の優先順位、ブロック図ズーム、MiniTcl と tclsh の差分、VCD / FST リーダの一致、疑似波形など ([UPFVIEW.md の 14 章](UPFVIEW.md#14-サンプル設計とテスト)) |
| SDC Viewer | 14 | RTL の走査と case analysis、オブジェクトの照合規則、tclsh と MiniTcl の記録の一致、波かっこなしのバスのビット、setup / hold と multicycle、`-add_delay`、例外の優先順位、波形との比較、CLI、GUI ([SDCVIEW.md](SDCVIEW.md)) |
| 日本語の説明・表示 (`tests/test_ja_hover.py`) | 10 | スコープのポート名・スタブ・セルの文字が重ならない (UPF / SDC の全階層)、isolation セル / レベルシフタの説明、SVG の title がすべて日本語、SVG ファイルと draw.io には GUI の操作 (クリック) を書かない、UPF / SDC の全記述の説明と理由の和訳、HTML の浮き出し、タイムチャートのクロックのクリックで SDC のクロックを強調 (GUI)、時刻カーソルに追従するツールチップ (GUI) |
| GUI の日本語化・SDC の設定値の決め方 (`tests/test_ja_gui.py`) | 9 | サンプルのチェック結果がすべて日本語、ポートの決定・パスの決定・状態のタグの和訳、両ビューアの GUI (メニュー・ツールバー・ドック・タブ・表の見出し・ラベル・ボタン) に日本語でない文が無い、記述の詳細の日本語、ガイドの全項目に式・例・根拠がある、記述ごとの計算 (例: 5 − 1.5 − 0.2 = 3.3 ns)、RTL なしの SDC、F1 / 「値の決め方」 / 詳細のリンクでヘルプの該当項目を開く、ポートの表のツールチップ、HTML レポートのガイド |
| 共通 | 1 | `intentview` コマンドと `python -m intentview.upf` / `python -m intentview.sdc` の起動 |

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

SDC の設定値の決め方 (ヘルプ) の根拠は [SDCVIEW.md の 13 章](SDCVIEW.md#13-根拠-外部エビデンス-と生成物の対応表) にまとめています。GUI の作りの根拠です。

| 外部エビデンス | 参照した内容 | 生成物の該当箇所 |
|---|---|---|
| [Qt: QTextBrowser](https://doc.qt.io/qt-6/qtextbrowser.html) | 文書のアンカーの位置へスクロールできる。`openExternalLinks` を有効にすると、外部のリンク (file / qrc 以外) を `QDesktopServices::openUrl()` で開く (既定は無効) | `intentview/gui/help.py` (`HelpDialog`: 左の項目を選ぶと `<a name>` の位置へ移動、根拠のリンクはブラウザで開く) |
| [Qt: QKeySequence (標準のキー割り当て)](https://doc.qt.io/qt-6/qkeysequence.html) | HelpContents は Windows / KDE Plasma / GNOME で F1 (Apple は Ctrl+?) | `intentview/gui/sdc_app.py` / `app.py` (ヘルプ(&H) メニューの F1) |
| [Qt: QToolTip](https://doc.qt.io/qt-6/qtooltip.html) | ツールチップにはリッチテキストを使える | `intentview/gui/panels.py` (チェック結果の行の日本語の説明と原文)、`sdc_app.py` (ポートの表: チップ内に使える時間) |
