# rtlsch: RTL Schematic ビューア 0.6.0

RTL と xrun ログのどちらか、または両方から、ブラウザで操作する Schematic (HTML 1 ファイル) を作ります。UPF と SDC も渡すと、電源とタイミング制約を図に重ねて表示します。
作成した HTML は外部通信をせず、オフラインで開けます。**RTL、UPF、SDC の本文と構造情報が HTML に入る**ため、RTL と同じ扱いで管理してください (RTL の本文は `--no-source` で外せます)。

```mermaid
flowchart LR
  A[RTL ファイル / filelist] --> C[rtlsch.py]
  B[xrun ログ] -->|ファイル一覧 define incdir top| C
  U[UPF / SDC] --> C
  C -->|slang でエラボレーション| D[接続データと電源制御の状態]
  D --> E[schematic.html]
  E --> F[ブラウザで表示 操作]
  F --> G[SVG / PNG / JPEG / PDF / draw.io / PowerPoint / Excel / Word]
  F --> H[表示設定 JSON]
```

![soc_top を 16:9 に収めた図](doc/soc_top.svg)

上図は同梱サンプルを本ツールで描き、DMA の AXI 21 本を手動でまとめて紫にし、16:9 に再配置したものです。編集用は `doc/soc_top.drawio`、端子表は `doc/soc_top_ports.md` です。

### 0.6.0 の変更点

- **枠線の太さ** (3.10): 選んだブロックだけ、または同じモジュール全部の枠線を、太くも細くもできます
- **文字の大きさ** (3.10): 選んだブロックの名前とポート名、選んだ信号の文字だけを、大きくも小さくもできます。大きくした文字が重ならないように、箱と間隔も広がります
- **図の出力** (3.11): SVG、JPEG、PNG、PDF、draw.io、PowerPoint、Excel、Word で保存できます。draw.io と Office の形式では、ブロック、線、文字をそのまま編集できます
- 「色」タブを「見た目」に改め、いくつかのブロックや信号をまとめて変えられるようにしました
- draw.io の出力を作り直しました。ブロックを動かすと、中のポートと、つながる線が付いてきます
- インタフェースの太い線が、同じポートから出る細い線の下に隠れないようにしました
- 枠線と文字を変えていない図の配置は、0.5.0 と同じです
- 0.5.0 までに作った HTML には古い画面が入っています。同じコマンドで作り直してください。保存済みの表示設定 (JSON) はそのまま読めます

## 1. 準備

- Python 3.11 以降と `pyslang` (`pip install pyslang`)。確認した版は 12.3.0
- `dist/` の `rtlsch.py` と `rtlsch_viewer.html` を同じフォルダに置く
- ネットワークの無いサーバでは、接続できる端末で `pip download pyslang --python-version 3.11 --only-binary=:all: --platform manylinux_2_28_x86_64` を実行し、できた whl をコピーして `pip install --no-index --find-links . pyslang`

## 2. 使い方

```sh
# RTL だけ (フォルダ以下の .v .sv をすべて読む)
python3 dist/rtlsch.py --top soc_top ./rtl -o soc.html
# filelist (+incdir+ +define+ -y -v -f を解釈)
python3 dist/rtlsch.py --top soc_top -f rtl.f -o soc.html
# xrun ログだけ (ログに載っている RTL をそのまま読む)
python3 dist/rtlsch.py --log xrun.log -o soc.html
# 両方 (ログの define / incdir / top を使い、RTL は指定フォルダから読む)
python3 dist/rtlsch.py --log xrun.log ./rtl -o soc.html
# UPF と SDC も付ける (同梱サンプル)
python3 dist/rtlsch.py --top soc_top sample/rtl --upf sample/upf/soc_top.upf --sdc sample/sdc/soc_top.sdc -o soc.html
```

| オプション | 内容 |
|---|---|
| `-f FILE` / `-F FILE` | filelist。中に書かれた相対パスの基準は、`-f` が実行したフォルダ、`-F` が filelist のあるフォルダ |
| `--top NAME` | トップ。ログが UVM 環境のものなら DUT 名を指定すると速く、見やすい |
| `--log-cwd DIR` | xrun を起動したフォルダ (既定はログのあるフォルダ) |
| `--path-map OLD=NEW` | ログ中のパスの先頭を置き換える |
| `--upf FILE` | UPF (IEEE 1801)。`load_upf` や `source` で読むファイルも一緒に入る。ログに `-lps_1801 FILE` があれば、指定しなくても読む。複数指定できる |
| `--sdc FILE` | トップに対する SDC。複数指定できる |
| `--no-source` | RTL の本文を HTML に入れない。「RTL」タブは使えなくなる |
| `--blackbox MODULE` | 中身を読まず、HTML にも入れない |
| `-G NAME=VALUE` | トップのパラメータを上書き |
| `--if-def FILE` | 独自インタフェースのまとめ規則を追加 (3.6) |
| `--view FILE` | 画面で保存した表示設定 (まとめ、色、枠など) を、作る HTML の初期表示にする |
| `--json FILE` | 接続データを JSON でも出力 |

**xrun ログだけで描けるのは、ログに書かれた RTL が読める場合だけです。** ログにはファイル名、設計単位名、警告、階層の集計があり、ポート間の接続はありません。RTL が読めないときは理由を表示して終了します。

## 3. 画面の操作

| 要望 | 操作 |
|---|---|
| モジュールの input / output | ポートの矢印が信号の向き。ブロックへ向くのが入力、外へ向くのが出力。選ぶとポート表と接続先を表示。「表示」タブの「ポートの左右」で、入力を左、出力を右に固定できる |
| 階層指定で抽象度を変更 | 上部の「表示階層」。変更すると個別の階層指定は消える |
| 一部分だけ詳細表示 | ブロックを右クリック (スマートフォンは長押し) → 表示階層数 1 / 2 / 3 / 全部 / 数値。右上の ＋ − とダブルクリックでも開閉 |
| 元に戻す、範囲の調整 | 「元に戻す」「やり直す」(Ctrl+Z / Ctrl+Y)、右クリック →「閉じる」、「初期表示」 |
| AMBA などをまとめる | 信号名から分かるものは自動。束ねたポートを右クリック →「まとめ表示をやめて n 本に展開」で 1 本ずつに戻す |
| 自動でまとまらない信号をまとめる | 「まとめる」→ 候補か図の線を選ぶ → 種類、名前、色を決めて「n 本をまとめる」(3.1) |
| 信号の色を変える | 種類ごとは「見た目」、1 本ずつは線かポートを右クリック (3.2) |
| 枠線を太く、細くする | ブロックを右クリック →「枠線の太さ」の − ＋。いくつかをまとめて変えるときは「見た目」(3.10) |
| 文字を大きく、小さくする | ブロック、ポート、線を右クリック →「文字の大きさ」の − ＋。まとめて変えるときは「見た目」(3.10) |
| 図をファイルに出力 | 「出力」→ 形式を選ぶ →「保存」(3.11) |
| クロックとリセットの線 | 「クロック線」「リセット線」で線と名前だけを切り替える (3.3) |
| FF の表示、非表示 | 「FF」タブのチェック、または `*state*` のような絞り込みで一括指定 |
| 再配置 | 「再配置」→ 画面 / 16:9 / 4:3 / 1:1 / A判 横・縦 / 任意の比 / 画面上で描いた範囲。図全体をその枠に収める (3.4) |
| 信号線をまっすぐにする | 自動。まっすぐな線の本数は「再配置」の中に出る。別の案は「別の並びにする」 (3.4) |
| UPF を図に出す | 「図に反映」の「UPF」。表示する内容と電源状態は、その下の行で選ぶ (3.7) |
| SDC を図に出す | 「図に反映」の「SDC」。種類ごとに表示を切り替える (3.8) |
| RTL / UPF / SDC の本文 | 「記述」の「RTL」「UPF」「SDC」。右側にタブで出る。もう一度押すと閉じる (3.9) |
| blackbox | 右クリック → このインスタンス / そのモジュール全部 |
| ビット幅、信号名の非表示 | ポートか線を右クリック。全体の切替は「表示」タブ。個別指定も同タブに並び、× で解除 |

ほかに、検索 (モジュール、FF、ポート)、線を選ぶと階層をまたいで強調、階層ツリーから最上位を変更、分岐の多い信号の名前表示、表示設定の保存があります。「初期表示」で戻るのは階層、枠、表示の指定で、手動のまとめ、色、枠線、文字の指定は残ります。

標準の色: クロックは緑、データは青、インタフェースは青の太線、リセットと 1bit 信号は黒、分岐は丸印。電源は赤の太線、UPF の制御信号は紫。灰色の箱は blackbox、破線の箱はソースなし、斜線の箱は電源 OFF。

### 3.1 手動でまとめる

| まとめる前 (線 40 本) | まとめた後 (線 20 本) |
|---|---|
| ![まとめる前](doc/soc_top_unbundled.svg) | ![まとめた後](doc/soc_top.svg) |

サンプルでの手順 (`sample/soc_top_schematic.html`):

1. 「まとめる」を押し、候補の「u_legacy_dma と u_noc_ss」(21 本) を選ぶ。信号名と接続の形から、種類は AXI になる
2. 外す信号があれば、一覧のチェックか図の線で外す。種類、名前、色、向きも変えられる
3. 「21 本をまとめる」を押す

補足:

- **ほかの始め方**: 線かポートを右クリック →「同じ接続の信号をまとめる」で、同じ接続の信号をまとめて選びます。Shift (または Ctrl) を押しながら線を選ぶと、1 本ずつ選べます
- **つながる階層もまとめる** (既定で有効): 配線の先の階層と、同じモジュールのほかのインスタンスにも効きます。サンプルでは `noc_ss` の中と `axi_arb2` もまとまります
- **対象**: 接続元と接続先のブロックが同じ信号です。向きは混ざっていてもかまいません (AXI の READY など)。クロックとリセットは対象外です
- **修正と解除**: まとめた線を右クリック →「まとめを編集」「まとめを解除」。一覧は「まとめ」タブにあります
- 種類の推定は目安です。AXI としてプロトコルが正しいかは確認しません

同じ略号を使う IP が多い場合は、`--if-def` で規則を足すと自動でまとまります (3.6)。

### 3.2 色の指定

| 単位 | 操作 | 付く範囲 |
|---|---|---|
| 種類 | 「見た目」→ いま表示中の種類 (AXI、AXI-Stream、APB、クロック、データなど) ごとに選ぶ | その種類の線とポートすべて |
| 信号 | 線かポートを右クリックして選ぶ | その信号。階層をまたいで同じ信号なら、つながる先にも付く |
| まとめた信号 | まとめるときに選ぶ。後から右クリックでも変えられる | その束 |

- 用意した 9 色のほか、任意の色を選べます。優先順は、信号 (まとめた信号) → 種類 → 標準です
- 色を変えても配置は動きません。× で標準の色に戻ります
- 出力したファイルにも同じ色が付きます

### 3.3 クロック線とリセット線

![クロックとリセットを線で表示した図](doc/soc_top_clk_rst.svg)

最初は線を引かず、ポートに `clk = clk_sys` のように信号名を出します。「クロック線」「リセット線」を押すと線になり、もう一度押すと名前に戻ります。
1 本だけ切り替えるときは、クロックかリセットのポートを右クリック →「この信号を線で表示」です。「表示」タブでは「隠す」も選べます。

### 3.4 配置と、枠に合わせた再配置

信号線がまっすぐになることを優先して配置します。最初の表示も、枠を指定した再配置も同じ方法です。

```mermaid
flowchart LR
  A[ブロックの列と順序を決める] --> B[ポートを相手のいる側に置く]
  B --> C[線がまっすぐになる高さを、全階層まとめて計算]
  C --> D[線の本数、交差、折れ、大きさを採点]
  D -->|列と順序を変えて繰り返す| A
  D -->|最良の並び| E[線を引き、枠の比に合わせて描く]
```

- **高さ**: ブロックは、ポートの高さが相手とそろうように縦に伸びます。開いた階層の中と外も一緒に計算します
- **まっすぐにできない線**: 1 つのポートから複数の先へ分岐する線は、まっすぐにできるのが 1 本だけです。残りは折れますが、ほとんどは 2 回以内です
- **ポートの左右**: 「入力は左、出力は右」に固定すると、まっすぐな線は減ります (サンプル 1 階層の 16:9 で 33 本から 16 本。`doc/soc_top_fixed_sides.svg`)

| 指定 | 図の縦横比 |
|---|---|
| 画面 | いまの表示領域と同じ。図が画面いっぱいになる |
| 16:9 / 4:3 / 1:1 | 左のとおり |
| A判 横 / A判 縦 | 297:210 / 210:297。保存した SVG の大きさは A4 (mm) になる |
| 幅 : 高さ | 任意の比 (1:20 から 20:1) |
| 画面上で範囲を描いて指定 | 図の上で斜めにドラッグした範囲と同じ。図はその範囲の中に入る |

- 枠は指定したまま残ります。ブロックを開閉しても、同じ枠に収め直します
- 「元に戻す」で再配置前の図に戻ります。枠と並びは表示設定の JSON にも入り、読み込むと同じ図になります
- 「別の並びにする」で別案 (最大 8 通り) に切り替わります。「枠を外す」で枠なしの配置に戻ります
- 保存した draw.io のページは図と同じ大きさです
- 正方形や縦長の枠では、文字の大きさを確保するために、折れる線が少し増えます

まっすぐな線の本数:

| 図 | 線 | 最初の表示 | 16:9 |
|---|---|---|---|
| サンプル 1 階層 | 40 | **33** (交差 7) | **33** (交差 8) |
| 同上、DMA をまとめた後 | 20 | **13** (交差 4) | **13** (交差 7) |
| 同上、UPF を反映 | 41 | **27** (交差 18) | **26** (交差 13) |
| サンプル 2 階層、DMA をまとめた後 | 101 | **45** (交差 36) | **41** (交差 49) |
| Ibex 1 階層 | 78 | **75** (交差 3) | **74** (交差 6) |
| Ibex 2 階層 | 350 | **235** (交差 1,497) | **219** (交差 1,687) |
| Ibex 3 階層 | 899 | **396** (交差 6,033) | **362** (交差 7,056) |

分岐する線は 1 本しかまっすぐにできないため、サンプル 1 階層で理論上まっすぐにできるのは 40 本中 35 本です。所要時間は、サンプルが 0.2 から 3.5 秒、Ibex が 1 から 4 秒でした (2 コアの環境)。

A4 縦と 2 階層の例は `doc/soc_top_A4_portrait.svg` と `doc/soc_top_depth2_16x9.svg` です。

### 3.5 隠した FF と組合せ論理

隠した FF と組合せ論理は消さず、つながっているものを 1 つの破線の記号 (logic) にまとめます。経路が切れて見えるのを防ぐためです。「表示」タブで消せます。

### 3.6 自動でまとめる対象

AXI (AXI3 / 4 / 5 / Lite / ACE)、AXI-Stream、APB、AHB、ATB、CHI、Q-Channel、P-Channel、JTAG、SWD、I2C、SPI、UART、GPIO、MDIO、差動シリアル (txp など)、D-PHY、DFI、xGMII 系、PIPE、DDR、接頭辞付き valid/ready、SystemVerilog interface。
信号名で判定します。名前が規則から外れるものは、手動でまとめる (3.1) か、`--if-def` で規則を追加します。

```json
{
  "protocols": [{ "id": "MyBus", "sig": ["req", "gnt", "addr", "wdata", "rdata"], "need": ["req", "gnt"], "initiator": ["req"] }],
  "families": [{ "id": "SENSOR", "re": "^(sns\\d*_)" }]
}
```

`sample/legacy_axi_ifdef.json` は、サンプルの DMA の略号を AXI として登録した例です。`--if-def sample/legacy_axi_ifdef.json` を付けて作ると、最初から AXI 1 本で表示します。

### 3.7 UPF と電源状態

![UPF を反映した図](doc/soc_top_upf.svg)

「図に反映」の「UPF」を押すと、UPF に書かれたセルと電源を図に足します。もう一度押すと、元の図に戻ります。

| 表示 | 内容 |
|---|---|
| ブロックの名札と上端の色 | 電源ドメイン。`PD_CORE +4` は、中に別のドメインが 4 つあること |
| `ISO 0 12/21` | アイソレーションセル。固定値が 0 で、21 本のうち 12 本に入る。**元の信号はセルを通る線になり、制御信号は紫の線でつながる** |
| `LS` | レベルシフタ。両側の電圧が分かっていて、変換が要らない信号には置かない |
| `RET_IMG` など | リテンション。対象の FF の個数とビット数、退避と復帰の信号 |
| `SW_CPU` など | パワースイッチ (電源を表示したとき) |

セルを選ぶと、前後の信号、制御信号、対象の信号の一覧、固定値、セルの電源を示します。

**電源の供給**: 「信号と電源」か「電源だけ」を選ぶと、VDD 端子 (supply_port) から、電源ネット (supply_net)、パワースイッチを通って各ブロックへ届くまでを、赤い線で示します。電源の線を選ぶと、スイッチの先まで強調します。GND も表示できます。

![画像処理の電源を切った状態](doc/soc_top_supply.svg)

**電源状態**: 状態を選ぶと、電源が切れるブロック、スイッチ、線を斜線と灰色で示します。並びは動きません。

```mermaid
flowchart LR
  A[RTL のステートマシン] -->|状態ごとの制御信号| B[パワースイッチ]
  B --> C[ドメインの ON / OFF]
  D[UPF の状態表] --> C
  C --> E[ブロックの表示]
  C -->|組合せが合う行| D
```

- **UPF から**: `create_pst` と `add_pst_state`、`add_power_state`。画面上部の「電源状態」か、「電源」タブの表で選びます
- **RTL から**: UPF の制御信号を作っているステートマシンを探し、リセットから到達する状態、次の状態、状態ごとの制御信号を抽出します。上部で「RTL の状態で指定」を選び、ステートマシンごとに状態を指定します。その電源の組合せが UPF の状態表に無いときは「表に無い組合せ」と示します
- 対応する書き方: enum と localparam、1 / 2 / 3 プロセス、`case` の中の `?:`、関数、出力 FF、generate で並べたステートマシンとベクタの制御信号、複数のステートマシンで決まる制御信号
- 複数のステートマシンがあるときは、指定していないものをリセット直後の状態とみなします
- `scan_mode` のような名前のテスト用入力は、動作していない値に固定して抽出します。固定した信号は「電源」タブに出ます

対応する UPF のコマンドは次のとおりです。Tcl の変数、ループ、proc、`source` も実行します。

| 分類 | コマンド |
|---|---|
| ドメイン | create_power_domain、set_domain_supply_net、set_design_top、set_scope、load_upf |
| 電源 | create_supply_port、create_supply_net、connect_supply_net、create_supply_set、associate_supply_set、connect_supply_set、create_power_switch |
| セル | set_isolation、set_isolation_control、set_level_shifter、set_retention、set_retention_control |
| 状態 | add_port_state、create_pst、add_pst_state、add_power_state、add_supply_state |
| 制御信号 | create_logic_port、create_logic_net、connect_logic_net、find_objects |

ライブラリセルの割り当て (`map_*`、`use_interface_cell`) などは、記述の説明だけを出し、図には反映しません。名前が設計に見つからない記述と、対応していないコマンドは、「電源」タブの「確認事項」に行番号付きで出ます。

### 3.8 SDC

![SDC を反映した図](doc/soc_top_sdc.svg)

| 記述 | 図での表示 |
|---|---|
| create_clock、create_generated_clock | 端子に `⟨400 MHz⟩`。クロックごとに色を変え、届く先のポートに同じ色とクロック名を付ける |
| set_input_delay、set_output_delay | 端子に `⟨in/out 0.1〜1 ns @clk_ref⟩` |
| set_false_path、set_clock_groups | 信号がすべて対象の線を破線にし、受け側に `⟨FP⟩`、`⟨非同期⟩`、`⟨排他⟩` |
| set_multicycle_path | 受け側に `⟨MCP 4⟩` |
| set_max_delay、set_min_delay | 受け側に `⟨max 2 ns⟩` |
| set_case_analysis | `⟨=0 固定⟩` |
| set_load、set_driving_cell、set_max_transition など | 「負荷など」を選んだときに端子へ表示 |
| set_clock_uncertainty、set_clock_latency、set_clock_transition など | 図には出さず、クロックの詳細と「制約」タブに表示 |

- 例外は、クロック間の指定も `-from` / `-through` / `-to` の指定も、組合せ論理と階層をまたいで経路をたどり、当てはまる線に付けます。線の中の一部の信号だけが対象のときは、破線にせず、詳細と強調だけにします
- クロックの切り替え (`assign y = sel ? a : b`) は、`set_case_analysis` で選ばれた側のクロックだけを先へ通します
- 「制約」タブには、クロックの一覧、クロック間の関係、例外の一覧があります。選ぶと図を強調します
- `get_ports`、`get_pins`、`get_cells`、`get_clocks`、`all_inputs` などと、コレクションの操作 (`foreach_in_collection`、`remove_from_collection` など) を実行します

### 3.9 RTL / UPF / SDC の記述タブ

「記述」の「RTL」「UPF」「SDC」で、図の右側に本文を出し入れします。「並べる」で 3 つを縦に並べ、境目をドラッグして大きさを変えられます。

- **記述 → 図**: 行を選ぶと、その文 (複数行でも全体) の対象を図で強調し、文の意味を下に示します。↑ ↓ で前後の文へ移ります。RTL では、信号名やインスタンス名を選べます
- **図 → 記述**: ブロック、ポート、線、セルを選ぶと、関係する記述に色が付き、最も近いものへ移ります。タブの数字は件数で、‹ › で順に見られます。右クリックからも本文を開けます
- 対象が閉じたブロックの中にあるときは、外側のブロックを強調し、「開いて表示」を出します
- 検索欄は、そのタブの全ファイルから探します
- `--upf` / `--sdc` を付けずに作った HTML にも、UPF と SDC のファイルを画面へドロップすると読み込めます。ただし RTL の状態は、電源制御と分かる名前のモジュール (`pmu` など) だけが対象になります

### 3.10 枠線の太さと文字の大きさ

![枠線と文字を変えた図](doc/soc_top_look.svg)

NoC と画像処理の枠線と名前を大きく、クロックと電源管理を控えめにし、DMA の AXI の文字を大きくした例です。`sample/soc_top_view.json` に同じ指定が入っています (「表示」タブの「表示設定を読込」で読めます)。

| 対象 | 変えられるもの | 範囲 |
|---|---|---|
| ブロック (モジュール、FF、logic、UPF のセル) | 枠線の太さ | 0.2 から 12 px (モジュールの標準は 1.2) |
| ブロック | 名前の文字、ポート名の文字 | 40 から 400 % |
| 信号 (ポートか線) | ポート名と信号名の文字 | 40 から 400 % |

- **1 個だけ**: 右クリック (スマートフォンは長押し) して、「枠線の太さ」「文字の大きさ」の − ＋ を押すか、数値を入れます
- **いくつかをまとめて**: 「見た目」を開き、Shift (または Ctrl) を押しながら選ぶか、「続けて選ぶ」を押してから順に選びます
- **同じモジュール全部**: 「見た目」で「同じモジュールすべて」に切り替えると、全インスタンスに付きます。後から 1 個だけ変えることもできます
- 信号の文字は、つながる階層のポートでも同じ大きさになります
- 優先順は、信号 → ブロック → 同じモジュール → 標準です
- 太い枠線は内側へ広がります。隣のブロックや線には重なりません
- 指定した内容は「見た目」に一覧で出ます。名前を押すと図で示し、× で 1 件ずつ、「枠線と文字をすべて標準に戻す」でまとめて戻せます

### 3.11 図の出力

「出力」を押し、形式を選んで「保存」を押します。いま表示中の図全体が出ます。画面の拡大率と、選択中の強調は出ません。

| 形式 | 中身 | 選べること |
|---|---|---|
| SVG | 拡大してもぼけない画像 | 背景 (白 / 透明) |
| PNG | 画像 | 大きさ (1 から 4 倍、96 から 384 dpi)、背景 |
| JPEG | 画像 | 大きさ |
| PDF | 線と文字。文字は検索とコピーができる | 用紙 (図の大きさ / A4 / A3) |
| draw.io | 編集できる図形 | `.drawio`、または画像としても貼れる `.drawio.svg` |
| PowerPoint | 編集できる図形。画像にもできる | 中身 (図形 / 画像)、スライド (16:9 / 4:3 / A4 / 図の縦横比) |
| Excel | 同上。原寸でシートに置き、印刷すると 1 ページに収まる | 中身 (図形 / 画像) |
| Word | 同上 | 中身 (図形 / 画像)、用紙 (A4 / A3 / 図の大きさ) |

```mermaid
flowchart LR
  A[表示中の図] --> B[描画データ]
  B --> C[SVG]
  B --> D[PDF]
  B --> E[draw.io]
  B --> F[PowerPoint / Excel / Word]
  C --> G[PNG / JPEG]
  G -->|画像を選んだとき| F
```

- 画面とすべての形式を同じ描画データから作るので、線の道筋、色、枠線の太さ、文字の内容はどの形式でも同じです
- **編集できる図形**: ブロックは、名前とポートを含む 1 つのグループです。線は両端がポートに固定されていて、ブロックを動かすと付いてきます
- draw.io では、インスタンス名とモジュール名を 1 行に並べます。ブロックの幅に入らないときは、その文字だけを小さくします
- 図の形が用紙やスライドに合わないときは、「図を 16:9 に再配置する」のようなボタンが出ます。押すと、文字が大きく入るように図を並べ直します
- PDF、PowerPoint、Excel、Word では、保存する前にポート名の文字の大きさ (pt) を表示します。小さすぎるときは警告を出します
- PNG と JPEG がブラウザの上限を超える大きさになるときは、入る大きさに縮めて保存し、そのことを表示します
- ファイルはブラウザの中で作ります。外部へは何も送りません

`sample/export/` に、サンプルの図を各形式で保存したものを入れています。

## 4. 確認した内容

| 試験 | 結果 |
|---|---|
| `tests/test_states.py`: 抽出した状態を Verilator の実行結果と比較 | サンプルの `pmu_dom` と、書き方を変えた 5 モジュールの 44 状態。乱数の入力で 100,000 cycle ずつ動かし、状態、遷移、制御信号の値がすべて一致 |
| `tests/test_power.js`: UPF、SDC、Tcl の解釈、図への反映、図と記述の対応 | 220 件合格。UPF 1.0 / 2.0 / 2.1 の書き方と階層 UPF、Tcl の結果が `tclsh` 8.6 と一致すること、図のどの要素を選んでも、見つかった記述からその要素へ戻れることを含む |
| `tests/test_power_ui.py`: UPF、SDC、記述タブを Chromium で操作 | 91 件合格。状態を変えても並びが動かないこと、UPF を消すと元の図に戻ることを含む |
| `tests/test_yosys.py`: Yosys (別系統の合成ツール) と接続を比較 | サンプル 14 モジュールのポート間 1,517 bit と FF 300 bit がすべて一致。階層をまたいで同じ信号とみなした 265 組も、すべて同じ配線だった |
| `tests/test_input.py`: フォルダ、filelist、ログ、両方、パス変更、UPF と SDC、RTL なし、`--view`、`--if-def` | 50 件合格 |
| `tests/test_bundle.js`: 手動のまとめ、種類の推定、色、階層と別インスタンスへの追従 | 71 件合格。まとめる前後で、図に描いた信号の一覧が一致することを含む |
| `tests/test_ui.py`: 0.4.0 までの機能を Chromium で要望ごとに操作 | 160 件合格。再配置の前後で、画面上のブロック、ポート、線、文字の一覧が一致することを含む |
| `tests/test_output.js`: 枠線と文字の指定、出力するファイルの中身 | 383 件合格。6 種類の図 (線 621 本) を SVG、PDF、draw.io、PowerPoint、Excel、Word で書き、線の道筋、文字、枠線、線の固定先が図と一致 |
| `tests/test_output.py`: 枠線、文字、出力の画面を Chromium で操作 | 146 件合格。すべての形式と選択肢で保存し、画像の大きさと解像度、PDF の日本語の検索、Office ファイルの構造を確認 |
| `tests/test_apps.py`: 出力したファイルをほかのソフトで開き、図と比較 | 103 件合格。LibreOffice 24.2 (PowerPoint、Excel、Word)、draw.io 24.7、Poppler 24.02 (PDF) で開き、6 種類の図のすべての線が図と同じ場所に出た |
| 公開されているスキーマで検査 | PowerPoint、Excel、Word は ISO/IEC 29500、draw.io は公式スキーマで、エラーなし (検査スクリプトは同梱していない) |
| `tests/test_layout.js`: サンプルと乱数で作った 400 設計を、枠なしと 9 種類の枠で配置。半分は枠線と文字の大きさも乱数で変更 | 1,335 件合格。まっすぐな線の本数が目標以上 (サンプル 1 階層で、理論上まっすぐにできる本数の 85% 以上)、縦横比の誤差 1% 未満、欠落なし、ブロックの重なりなし、線がブロックを横切らない、別の信号の線が重ならない、文字が線やブロックに隠れない |
| `tests/test_level.js`: 高さを決める計算を、総当たりの結果と比較 | 422 件合格 |
| WebKitGTK 2.52.6 (Safari と同じ WebKit 系) で操作 | 再配置、まとめる、色、枠線、文字、クロック線、リセット線、UPF、電源状態、SDC、記述タブ、全形式の出力が動き、スクリプトエラーなし (試験スクリプトは同梱していない) |
| サンプル RTL を Verilator 5.020 で実行 | DMA が 459 word をコピーし、受信ストリーム 1,139 beat が欠けずに届いた。アイソレーション、退避、リセット、電源の順序に違反なし (テストベンチは同梱していない) |
| 公開 RTL: lowRISC Ibex | 39 インスタンス、0.1 秒で抽出。1 から 3 階層を描画、再配置。手書きの UPF と SDC を付けて表示。CPU の制御ステートマシンは 10 状態を 6 秒で抽出 |
| 公開 RTL: PULP axi の AXI 遮断回路 (axi_isolate) | 2 つのステートマシンの 8 状態を抽出し、Verilator の結果と矛盾なし |
| 公開 RTL: PULP axi (axi_synth_bench) | 17,566 インスタンス、固有 1,146 モジュール、約 4 秒で抽出。1 階層 (268 ブロック) と 3 階層 (2,903 ブロック、線 5,930 本) を描画。3 階層の配置は約 10 秒 |
| 公開 SDC: PULP common_cells の合成スクリプト (cdc_2phase_synth.tcl) | クロックと最大遅延を読み、クロックをまたぐ 3 本の線に表示 |
| サンプル、Ibex、PULP axi で、「まとめる」の候補を順にまとめる | 295 組。図から消えた信号は、同じ束へ戻る折り返し (5 章) だけ (試験スクリプトは同梱していない) |

Yosys との比較に、SystemVerilog interface を使う img_ss 系と、Yosys が読めない `inside` を使う pmu は含みません。

## 5. 制限

- **実際の Xcelium では未確認**です。ログの読み取りは公開されている xrun / irun ログの書式に合わせました。`sample/xrun_format_example.log` はその書式で手作りしたもので、実行結果ではありません
- Cadence の保護 (暗号化) RTL とソースのない IP は blackbox になります。ポート方向は接続相手から推定し、「推定」と表示します
- 階層をまたぐ直接参照 (`u_a.u_b.sig`) と bind の接続は描きません。参照数は「設計」タブに出ます
- FF の D 側にある組合せ論理は FF の箱に含め、演算子やゲートには分解しません
- ポート接続に書いた式 (例 `.en(a & b)`) は使っている信号を直接つなぎ、式は詳細に出します
- 線の多い図は読みにくいままです (Ibex 2 階層で交差 1,497)。階層を絞るか blackbox を使ってください
- すべての線がまっすぐになるわけではありません。分岐が多い図と、クロックやリセットを線で表示した図では、折れる線が残ります (サンプル 1 階層で 41 本中 25 本)
- 手動のまとめは、モジュールの定義ごとに付きます。同じモジュールの 1 つのインスタンスだけをまとめることはできません
- まとめた信号の 1 本がブロックの中を通って同じ束の別の信号へ戻る場合、その折り返しは描きません
- 線が 1,000 本を超えると配置に数秒かかり、まっすぐな線の割合も下がります
- ブロックを手で動かす機能はありません。手で直すときは、draw.io か PowerPoint に出力してください
- **実際の PowerPoint、Excel、Word では未確認**です。公開されているスキーマの検査と、LibreOffice で開いた結果で確認しました
- Office でブロックを動かすと、線の折れ方は Office が決め直します。5 回以上折れる線と、Word で両端が同じ高さか縦に並ぶ折れ線は、ポートに固定していない線で描きます
- LibreOffice で開くと、折れた線の一部 (Excel ではすべて) は、ポートに固定していない線になります。LibreOffice が別の道筋で描くためです
- Office の文字は Consolas で書きます。この字体がない環境では、文字の幅が少し変わります
- PDF の日本語は、文字の形を画像で入れています (検索とコピーはできます)
- **UPF のセルは、UPF の規則から求めたものです。** 合成や配置配線の後のネットリストとは一致しないことがあります。低電力検証ツール (Conformal Low Power など) の代わりにはなりません
- `set_isolation` の `-applies_to` を省いたときは、`set_isolation_control` を使う古い書き方なら出力だけ、新しい書き方なら入出力の両方を対象とみなします。`-location fanout` のセルは、分岐の手前に 1 個だけ描きます
- RTL から状態を抽出できるのは、enum か、`case` の項目に名前 (localparam など) を使ったステートマシンです。数値だけの `case` と、ソフトウェアが書くレジスタで決まる電源は「不明」になります
- 状態と遷移は、入力がどの値でも取るものとして求めます。実際には起きない遷移を含むことがあります
- `always_comb` や `case` で書いたクロックの切り替えは、`set_case_analysis` を見ずに、両方のクロックが届くものとして表示します。`set_disable_timing` は記述の説明と強調だけです
- SDC の見積もりはしません。スラックや違反の表示は、Tempus などのレポートを見てください

## 6. エビデンスと該当箇所

| エビデンス | 使った内容 | 該当箇所 |
|---|---|---|
| [slang](https://github.com/MikePopoloski/slang) | SystemVerilog の解析とエラボレーション | `src/rtlsch.py` elaborate(), Extractor |
| [Gansner ほか, A Technique for Drawing Directed Graphs (IEEE TSE 1993)](https://doi.org/10.1109/32.221135) | 階層型の自動配置で、位置を最適化問題として解く考え方 | `src/layout.js`, `src/level.js` (実装は自作) |
| [LEMON network_simplex.h](https://lemon.cs.elte.hu/hg/lemon/file/tip/lemon/network_simplex.h)、[Király, Kovács (arXiv:1207.6381)](https://arxiv.org/pdf/1207.6381) | 最小費用流を解くネットワーク単体法。高さを決める計算に使用 | `src/level.js` solve() (方式を参考に自作。コードは流用していない) |
| [ISO 216 の解説 (Markus Kuhn)](https://www.cl.cam.ac.uk/~mgk25/iso-paper.html) | A 判の縦横比は 1:√2、A4 は 210×297 mm | `src/ui.js` FRAMES の A判 横 / 縦、page() |
| [ncverilog ログの公開例](http://classweb.ece.umd.edu/enee646.F2020/p1/vcode-output.log)、[irun ログの公開例](https://www.itdaan.com/tw/e818e90685dd4dca370c560807b8df4c) | Design hierarchy summary の書式 | `src/rtlsch.py` parse_log() |
| [xrun ログの公開例 (Cadence Community)](https://community.cadence.com/cadence_technology_forums/f/custom-ic-design/65394/virtuoso-ams-nounit-error-with-xcelium---not-caching-libraries/1406868) | 先頭行と引数の字下げの書式 | `src/rtlsch.py` parse_log() |
| [WaveDrom](https://cdn.jsdelivr.net/npm/wavedrom@3.6.1/README.md) | 波形の記述 (WaveJSON) と画像サービスの URL の形 | `doc/legacy_dma.md` |
| [YoWASP WaveDrom](https://github.com/YoWASP/wavedrom) | WaveJSON から SVG を作成 | `doc/legacy_dma_wave.svg` |
| [AXI IHI 0022](https://documentation-service.arm.com/static/68b03beb01ae952d9559f9eb)、[AXI-Stream IHI 0051](https://documentation-service.arm.com/static/64819f1516f0f201aa6b963c)、[APB IHI 0024](https://documentation-service.arm.com/static/63fe2c1356ea36189d4e79f3)、[AHB IHI 0033](https://documentation-service.arm.com/static/6141bf0d674a052ae36ca811) | 信号名を確認するための参照先 (信号一覧は知識から作成し、原典との 1 件ずつの照合はしていない) | `src/core.js` PROTO、`sample/rtl/legacy_dma.sv`、`doc/legacy_dma.md` の対応表 |
| [OpenROAD の UPF 対応の説明](https://openroad.readthedocs.io/en/latest/main/src/upf/README.html) | UPF コマンドとオプションの形 | `src/upf.js` CMD、`sample/upf/` |
| [Path-based UPF Strategies (DVCon)](https://dvcon-proceedings.org/wp-content/uploads/Path-based-UPF-Strategies-Optimally-Manage-Power-on-your-Designs-1.pdf) | `-source`、`-sink`、`-applies_to`、`-diff_supply_only` の意味と優先順位 | `src/upf.js` applies(), cells() |
| [Unleashing the Full Power of UPF Power States (DVCon)](https://dvcon-proceedings.org/wp-content/uploads/unleashing-the-full-power-of-upf-power-states.pdf)、[Incrementally Refinable UPF (DVCon)](https://dvcon-proceedings.org/wp-content/uploads/free-yourself-from-the-tyranny-of-power-state-tables-with-incrementally-refinable-upf.pdf) | `add_power_state` と状態表 (PST) の関係 | `src/upf.js` tables(), apply() |
| [UPF Generic References (DVCon)](https://dvcon-proceedings.org/wp-content/uploads/upf-generic-references-unleashing-the-full-potential.pdf) | supply set の関数 (`PD.primary.power` など) の参照 | `src/upf.js` fn(), rail() |
| [Power Intent Formats: Isolation (Semiconductor Engineering)](https://semiengineering.com/power-intent-formats-isolation) | アイソレーションの固定値、極性、位置 | `src/upf.js` place()、`sample/upf/img_ss.upf` |
| [xrun の `-lps_1801` の使用例 (Cadence Community)](https://community.cadence.com/cadence_technology_forums/f/functional-verification/56942/error-lps_1801-elaboration-e-mtomdu-more-than-one-unit-matches-testbench) | ログから UPF のファイル名を取るオプション | `src/rtlsch.py` parse_log() |
| [VTR の SDC コマンド](https://docs.verilogtorouting.org/en/v9.0.0/vpr/sdc_commands/)、[STA の制約の解説 (VLSIDA)](https://vlsida.github.io/chip-tutorials/sta-constraints.html)、[SDC の例 (Intel)](https://www.intel.com/content/www/us/en/docs/programmable/683243/25-3/example-circuit-and-conventional-sdc-file.html) | クロック、入出力遅延、例外の意味 | `src/sdc.js` CMD、`sample/sdc/soc_top.sdc` |
| [コレクションのコマンド (Intel)](https://www.intel.com/content/www/us/en/docs/programmable/683068/18-1/collection-commands.html) | `foreach_in_collection` などの動作 | `src/sdc.js`、`src/tcl.js` |
| [ECMA-376 (Office Open XML)](https://ecma-international.org/publications-and-standards/standards/ecma-376/) | PowerPoint、Excel、Word のファイルの構造、図形、コネクタ | `src/office.js` |
| [Word の描画キャンバス (MS-ODRAWXML)](https://learn.microsoft.com/en-us/openspecs/office_standards/ms-odrawxml/20e2341a-dde5-4f5f-b2bb-b676eabe0cae)、[記述例](https://learn.microsoft.com/en-us/openspecs/office_standards/ms-odrawxml/42d8d27f-4406-46d0-8238-3e209656f85f)、[対応していないソフト向けの代わりの画像](https://msdn.microsoft.com/en-us/library/d0bd7eb0-80fe-40e6-8f78-49b88ebe0e15) | Word で線をブロックに固定するための入れ物 | `src/office.js` WORD, docx() |
| [スライドの大きさ (Microsoft)](https://support.microsoft.com/en-au/powerpoint/change-the-size-of-your-powerpoint-slides)、[Word の用紙の上限 (Microsoft Q&A)](https://learn.microsoft.com/en-us/answers/a/9678554) | 「図の縦横比」「図の大きさ」を選んだときの上限 | `src/export.js` SLIDE, SHEET |
| [draw.io のファイル形式](https://www.drawio.com/docs/reference/file-format/)、[公式スキーマ](https://github.com/jgraph/drawio-mcp/blob/main/shared/mxfile.xsd) | `.drawio` と `.drawio.svg` の構造、検査 | `src/drawio.js` file(), picture() |
| [PDF Reference の CIDFont の表](https://www.verypdf.com/document/pdf-format-reference/txtidx0436.htm) | 文字の幅の書き方 | `src/pdf.js` font() |
| [canvas の説明 (MDN)](https://developer.mozilla.org/en/HTML/Element/canvas)、[Safari の上限の解説](https://pqina.nl/blog/canvas-area-exceeds-the-maximum-limit/) | 画像の大きさの上限と、超えたときの動作 | `src/export.js` canvasOf(), raster() |
| [CompressionStream (MDN)](https://developer.mozilla.org/docs/Web/API/CompressionStream/CompressionStream) | Office ファイルと PDF の圧縮 | `src/pack.js` deflate() |
| [DejaVu Fonts のライセンス](https://www.fontsquirrel.com/license/dejavu-sans) | PDF に入れる文字の形と、配布の条件 | `src/font.js`, `tools/make_font.py` |

UPF と SDC の対応範囲は上の公開資料と一般的な使い方に合わせたもので、IEEE 1801 と SDC の仕様書とは 1 項目ずつ照合していません。

## 7. 構成

| 場所 | 内容 |
|---|---|
| `dist/` | 実行に必要な 2 ファイル |
| `src/` | rtlsch.py (抽出)、core.js (接続、まとめ、文字の大きさ)、level.js (高さの計算)、layout.js (配置と配線)、tcl.js (Tcl)、find.js (名前の検索)、upf.js、sdc.js、weave.js (図への反映)、link.js (図と記述の対応)、text.js (記述タブ)、panes.js (電源と制約のタブ)、draw.js (描画データと SVG)、drawio.js、pdf.js、font.js (PDF の文字)、office.js (PowerPoint、Excel、Word)、pack.js (ZIP と画像の解像度)、export.js (出力の画面)、look.js (枠線と文字の指定)、ui.js、viewer.html |
| `sample/` | サンプル RTL、UPF、SDC、filelist、ログ書式例、作成済み Schematic、DMA をまとめて色、枠線、文字を変えた表示設定 (`soc_top_view.json`)、各形式で出力した図 (`export/`)、規則の例 (`legacy_axi_ifdef.json`) |
| `doc/` | 本書の図 (SVG と draw.io)、端子表、サンプルの DMA と PMU の説明と波形 |
| `tests/` | 試験。Node.js と `pip install playwright yowasp-yosys` が必要。test_states.py は Verilator 5 も使う。test_apps.py は numpy と Pillow が必要で、LibreOffice、Poppler、draw.io (環境変数 `DRAWIO` に実行ファイルを指定) のうち、あるもので確認する |
| `tools/` | build.py (src から dist を作成)、make_doc.js (doc の図と端子表を作成)、make_waves.py (doc の波形を作成)、make_sample.py (作成済み Schematic と `sample/export/` を作成)、make_font.py (font.js を作成) |

外部のライブラリは同梱していません。PDF の文字のために、DejaVu Sans Mono の ASCII と一部の記号だけを `src/font.js` に入れています。著作権表示とライセンス文も同じファイルにあります。
