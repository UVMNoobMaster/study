# rtlsch: RTL Schematic ビューア 0.10.1

RTL と xrun ログのどちらか、または両方から、ブラウザで操作する Schematic (HTML 1 ファイル) を作ります。UVM テストベンチのソースも渡すと、テストベンチと DUT を 1 つの図にします。UPF と SDC も渡すと、電源とタイミング制約を図に重ねて表示します。論理合成、DFT、P&R、STA の段階とモードごとに、読む SDC と UPF を分けて入れ、画面で切り替えることもできます。DFT で入れたテスト回路とテスト用の信号は、SDC や RTL から見つけてハイライトします。
作成した HTML は外部通信をせず、オフラインで開けます。**RTL、UVM、UPF、SDC の本文と構造情報が HTML に入る**ため、RTL と同じ扱いで管理してください (RTL と UVM の本文は `--no-source` で外せます)。

```mermaid
flowchart LR
  A[RTL ファイル / filelist] --> C[rtlsch]
  T[UVM テストベンチ] --> C
  B[xrun ログ] -->|ファイル一覧 define incdir top| C
  U[UPF / SDC] --> C
  W[定義ファイル: 段階とモード、モジュールの扱い] --> C
  C -->|slang でエラボレーション| D[接続データと電源制御の状態]
  C -->|build と connect を解釈| V[コンポーネント TLM virtual interface]
  D --> E[schematic.html]
  V --> E
  E --> F[ブラウザで表示 操作]
  F --> G[SVG / PNG / JPEG / PDF / draw.io / PowerPoint / Excel / Word]
  F --> H[表示の状態: ブラウザの中 / JSON / HTML]
```

![soc_top を 16:9 に収めた図](doc/soc_top.svg)

上図は同梱サンプルを本ツールで描き、DMA の AXI 21 本を手動でまとめて紫にし、16:9 に再配置したものです。編集用は `doc/soc_top.drawio`、端子表は `doc/soc_top_ports.md` です。

### 0.10.1 の変更点

- **`--top` に書くのはモジュール名**であることを、例と表で説明しました (2.2)。ほかのオプションと定義ファイルについても、何の名前を書くかを表にまとめました (2.9)
- `--top` や `--blackbox` にインスタンス名を書くと、書くべきモジュール名を表示します。つづりの違い、値の無いパラメータ、`-G` に書いた無いパラメータも、理由を表示します
- 0.9.0 までに作った HTML には、古い画面が入っています。0.10.0 の「自動再配置」と「信号」タブを使うには、同じコマンドで HTML を作り直してください。保存した状態は引き継がれます

### 0.10.0 の変更点

- **自動再配置の ON / OFF** (3.17): 上のバーに「自動再配置」のボタンを付けました。OFF にすると今の並びを固定し、信号を表示しても隠しても、ブロックと線の位置、画面の位置と倍率が変わりません。初めて表示する線は、空いている所に通します。通り道が無いときだけ、並びを変えずに隙間を広げます
- **「信号」タブ** (3.17): 開いているモジュールの信号の一覧です。チェックで 1 本ずつ、`*valid*` のような絞り込みで一括して、表示と非表示を切り替えます。隠した線は、そのポートの右クリックからも戻せます
- 固定した並びは、「状態」の保存、ファイル、HTML にも入ります。RTL を直して HTML を作り直しても、残っているブロックと線は動きません
- まとめた信号を隠したあと、その中の 1 本だけを表示に戻すと、まとめた線まで出ていたのを直しました
- 線の分岐を示す丸印に、抜けている所と二重の所がありました。すべての分岐に 1 つずつ付くように直し、同梱の図も作り直しました

以前の変更点は [`doc/CHANGES.md`](doc/CHANGES.md) にあります。

## 1. 準備

- Python 3.11 以降と `pyslang`。確認した版は Python 3.13 と pyslang 12.3.0 です
- `dist/` の中の 7 つのファイルは、同じフォルダに置いたままにしてください

```console
$ python3.11 -m pip install --user pyslang
$ export PATH=/tools/rtlsch/dist:$PATH       # 展開した場所に合わせる。~/.bashrc に書くと毎回有効になる
$ rtlsch --version
rtlsch 0.10.1
```

- システムの Python に入れたくないときは、`dist/` の中に専用の環境を作ります。`rtlsch` は、これがあれば最初に使います

  ```console
  $ python3.11 -m venv /tools/rtlsch/dist/.venv
  $ /tools/rtlsch/dist/.venv/bin/pip install pyslang
  ```

- ネットワークの無いサーバでは、接続できる端末で `pip download pyslang --python-version 3.11 --only-binary=:all: --platform manylinux_2_28_x86_64` を実行し、できた whl をコピーして `pip install --no-index --find-links . pyslang`

## 2. 使い方

```text
rtlsch [オプション] 入力 ... [-o 出力.html]
```

入力は、RTL のファイル、フォルダ、filelist、xrun のログです。いくつでも、混ぜて、どの順でも渡せます。`python3` も `.py` も要りません。

この章のコマンドは、展開したフォルダで `export PATH=$PWD/dist:$PATH` を実行しておけば、同梱サンプルを使ってそのまま動きます。`tests/test_manual.py` が、書いてあるコマンドを 1 つずつ実行して確かめています。

### 2.1 起動のしかた

| 方法 | 書き方 |
|---|---|
| PATH を通す (bash、zsh) | `export PATH=/tools/rtlsch/dist:$PATH` のあと `rtlsch ...` |
| PATH を通す (csh、tcsh) | `setenv PATH /tools/rtlsch/dist:$PATH` のあと `rtlsch ...` |
| 場所を書いて呼ぶ | `/tools/rtlsch/dist/rtlsch ...`、`./dist/rtlsch ...` |
| PATH の通ったフォルダにリンクを置く | `ln -s /tools/rtlsch/dist/rtlsch ~/bin/rtlsch` のあと `rtlsch ...` |
| 別名を付ける | bash は `alias rtlsch=/tools/rtlsch/dist/rtlsch`、csh は `alias rtlsch /tools/rtlsch/dist/rtlsch` |
| 使う Python を指定する | bash は `RTLSCH_PYTHON=/usr/bin/python3.12 rtlsch ...`、csh は `env RTLSCH_PYTHON=/usr/bin/python3.12 rtlsch ...` |
| 0.6.1 までと同じ | `python3 dist/rtlsch.py ...` |

- `rtlsch` は、`dist/.venv`、その 1 つ上の `.venv`、`python3`、`python3.14` から `python3.11` の順に、Python 3.11 以降で `pyslang` の入っているものを探して使います
- コピーや転送で実行の許可が消えたときは、`chmod +x dist/rtlsch` で戻します
- `rtlsch` だけ、または `rtlsch -h` で、書き方とオプションの一覧が出ます。`rtlsch --version` で版が出ます

### 2.2 RTL を渡す

**`--top` に書くのはモジュール名です。** `module` の後ろにある名前を書きます。インスタンス名 (`u_noc_ss`) や、階層のパス (`soc_top.u_noc_ss`) ではありません。

```verilog
module soc_top ( ... );      // soc_top がモジュール名
  noc_ss u_noc_ss ( ... );   // noc_ss がモジュール名、u_noc_ss はインスタンス名
endmodule : soc_top
```

| 図にしたいもの | 書き方 |
|---|---|
| SoC 全体 | `--top soc_top` |
| `u_noc_ss` の中だけ | `--top noc_ss` |
| 2 つのブロックを 1 つの HTML に | `--top cpu_ss --top img_ss` |
| テストベンチと DUT の全体 | `--top` を省く。書くなら `--top tb_top --top hw_top` のように、どこからも使われていないモジュールを並べる |

- `--top` を省くと、xrun のログのトップか、どこからも使われていないモジュールがトップになります
- 途中のモジュールをトップにすると、上の階層から渡しているパラメータは使わず、モジュールに書いてある既定値で描きます。例えば `legacy_dma` の `INTERVAL` は、`--top soc_top` では 15、`--top legacy_dma` では 255 です。値を変えるには `-G INTERVAL=15` のように書きます
- 上の階層でのパラメータのまま `u_noc_ss` の中だけを見るには、`--top soc_top` で作り、図の `u_noc_ss` を右クリックして「ここを最上位にして表示」を選びます
- インスタンス名を書くと、書くべきモジュール名を表示して終わります:

```text
$ rtlsch --top u_noc_ss sample/rtl
rtlsch: error: --top u_noc_ss: this is an instance of the module noc_ss. Write --top noc_ss
```

フォルダとファイル:

```sh
# フォルダ以下の .sv .v .svp .vp をすべて読む
rtlsch --top soc_top sample/rtl -o out/soc.html
# トップを省く。どこからも使われていないモジュールがトップになる
rtlsch sample/rtl -o out/soc.html
# 出力も省く。実行したフォルダに schematic.html ができる
rtlsch sample/rtl
# ファイルを並べる。ワイルドカードも使える
rtlsch --top img_ss sample/rtl/img_*.sv sample/rtl/axis_if.sv sample/rtl/lpi_dev.sv sample/rtl/sync_fifo.sv -o out/img.html
# フォルダをいくつも渡す
rtlsch --top img_ss sample/project/design sample/project/verif/project/sim/sva -o out/img.html
# トップを 2 つにする。画面の「階層」で切り替える
rtlsch --top cpu_ss --top img_ss sample/rtl -o out/two.html
# トップのモジュールのパラメータを変える
rtlsch --top img_ss -G NUM_LANE=4 -G DW=64 sample/rtl -o out/img4.html
```

filelist:

```sh
# -F: 中の相対パスは、filelist のあるフォルダから
rtlsch --top soc_top -F sample/rtl.f -o out/soc.html
# -f: 中の相対パスは、コマンドを実行したフォルダから
cd sample
rtlsch --top soc_top -f rtl.f -o ../out/soc.html
cd ..
# filelist をいくつも渡す。ファイルやフォルダも足せる
rtlsch --top img_ss -F sample/project/verif/project/sim/bulid/design_rtl.f sample/project/verif/project/sim/sva -o out/img.html
```

filelist を使わずに、同じ指定をコマンドに書く:

```sh
# include のフォルダとマクロ
rtlsch --top soc_top +incdir+sample/rtl +define+SYNTHESIS+WIDTH=32 sample/rtl -o out/soc.html
rtlsch --top soc_top -incdir sample/rtl -define SYNTHESIS -define WIDTH=32 sample/rtl -o out/soc.html
# トップのファイルだけを渡し、残りはライブラリのフォルダから探す
rtlsch --top soc_top sample/rtl/soc_top.sv -y sample/rtl +libext+.sv -o out/soc.html
# ライブラリのファイル
rtlsch --top img_scale sample/rtl/img_scale.sv -v sample/rtl/axis_if.sv -v sample/rtl/sync_fifo.sv -o out/scale.html
```

xrun のコマンドラインの `xrun` を `rtlsch` に変えて渡す (図に関係しないオプションは読み飛ばす):

```sh
rtlsch -64bit -sv -elaborate -access +rwc -timescale 1ns/1ps -top soc_top -F sample/rtl.f -l xrun.log -o out/soc.html
```

filelist の中で使える書き方:

| 書き方 | 内容 |
|---|---|
| `rtl/a.sv`、`rtl/` | ファイル、フォルダ |
| `-f other.f`、`-F other.f` | 別の filelist (20 段まで) |
| `+incdir+a+b`、`-incdir a` | include のフォルダ |
| `+define+A+B=1`、`-define B=1` | マクロ |
| `-y dir`、`-v file`、`+libext+.v+.sv` | ライブラリのフォルダ、ファイル、拡張子 |
| `$RTL/a.sv`、`${RTL}/a.sv` | 環境変数 |
| `-top MODULE`、`-lps_1801 FILE`、`-uvmhome DIR`、`+UVM_TESTNAME=NAME` | トップのモジュール名、UPF、UVM ライブラリ、テスト |
| `// ...`、`# ...`、`/* ... */` | コメント |
| ほかの xrun のオプション | 読み飛ばす。何を読み飛ばしたかは「設計」タブに出る |

### 2.3 xrun のログを渡す

```sh
# ログだけ。ログに載っている RTL を読む
rtlsch --log sample/xrun_format_example.log -o out/soc.html
# ログと RTL。ログのトップ、define、incdir を使い、RTL は渡したものから読む
rtlsch --log sample/xrun_format_example.log sample/rtl -o out/soc.html
rtlsch --log sample/xrun_format_example.log -F sample/rtl.f -o out/soc.html
# ログの一部だけを図にする
rtlsch --log sample/xrun_format_example.log --top img_ss -o out/img.html
# ログを別のフォルダへ移したとき。xrun を起動したフォルダを教える
mkdir -p out/logs
cp sample/xrun_format_example.log out/logs/xrun.log
rtlsch --log out/logs/xrun.log --log-cwd sample -o out/soc.html
# 別のサーバで取ったログ。パスの先頭を読み替える (1 行目は、そういうログの例を作っているだけ)
sed -E 's,\./(rtl|upf)/,/proj/soc/\1/,' sample/xrun_format_example.log > out/logs/server.log
rtlsch --log out/logs/server.log --path-map /proj/soc=$PWD/sample -o out/soc.html
```

**ログだけで描けるのは、ログに書かれた RTL が読める場合だけです。** ログにはファイル名、設計単位名、警告、階層の集計があり、ポート間の接続はありません。RTL が読めないときは理由を表示して終了します。

### 2.4 UPF と SDC も渡す

```sh
# 両方
rtlsch --top soc_top sample/rtl --upf sample/upf/soc_top.upf --sdc sample/sdc/soc_top.sdc -o out/soc.html
# 片方だけ
rtlsch --top soc_top sample/rtl --upf sample/upf/soc_top.upf -o out/soc.html
rtlsch --top soc_top sample/rtl --sdc sample/sdc/soc_top.sdc -o out/soc.html
# 分かれているファイルは、読ませる順に並べる
echo 'set_false_path -from [get_ports test_mode]' > out/extra.sdc
rtlsch --top soc_top sample/rtl --sdc sample/sdc/soc_top.sdc --sdc out/extra.sdc -o out/soc.html
# テストベンチ用の UPF (load_upf soc_top.upf -scope hw_top/u_soc_top と書いたもの)
rtlsch --top soc_top sample/rtl --upf sample/upf/testbench.upf -o out/soc.html
# UPF や SDC の中で環境変数を使っているとき
UPF_DIR=$PWD/sample/upf rtlsch --top soc_top sample/rtl --upf sample/upf/soc_top.upf -o out/soc.html
# ログに -lps_1801 があれば、UPF は書かなくても読む
rtlsch --log sample/xrun_format_example.log --sdc sample/sdc/soc_top.sdc -o out/soc.html
```

`load_upf`、`source`、`read_sdc` で読まれるファイルも一緒に入るので、一番上のファイルだけを渡します。

### 2.5 段階とモードごとに SDC と UPF を渡す

論理合成、DFT、P&R、STA で読むものが違うときは、**定義ファイル** (Tcl) に「どの段階の、どのモードで、何を読むか」を書いて `--flow` で渡します。画面では、段階とモードをボタンで切り替えます (3.14)。モジュールを論理合成でどう扱うかも、同じファイルに書きます (3.15)。読ませる SDC の中身の例は [`doc/sdc.md`](doc/sdc.md) にあります。

```sh
# 定義ファイルを渡す
rtlsch sample/flow/rtl --flow sample/flow/isp_top_flow.tcl -o out/isp.html
# 標準セルと SRAM マクロの例。SDC は種類ごとに 4 つに分けてある (3.15)
rtlsch sample/cells/rtl --flow sample/cells/cell_examples_flow.tcl -o out/cells.html
# DFT 挿入後の例。テストのモードごとの SDC と、テスト回路の手がかりが書いてある (3.16)
rtlsch -F sample/dft/sim/dft.f --top isp_top --flow sample/dft/isp_dft_flow.tcl -o out/dft.html
# DFT 挿入前の RTL と比べ、増えたものをテスト回路とする (3.16)。値はファイル、フォルダ、filelist。オプションも書くときは引用符で囲む
rtlsch -F sample/dft/sim/dft.f --top isp_top --dft-base sample/flow/rtl -o out/dft.html
rtlsch -F sample/dft/sim/dft.f --top isp_top --dft-base "sample/flow/rtl -top isp_top" -o out/dft.html
# 定義ファイルのひな形を作る。段階ごとに読むものの説明が入っている
rtlsch --flow-template > out/my_flow.tcl
# Innovus や Tempus の MMMC ファイルだけを渡す。モードごとの SDC に分かれる
rtlsch sample/flow/rtl --upf sample/flow/upf/isp_top_impl.upf --mmmc sample/flow/innovus/mmmc.tcl -o out/isp.html
# 定義ファイルを作らずに、コマンドに書く。--stage のあとに書いた --sdc、--upf、--mmmc が、その段階のものになる
SDC=sample/flow/sdc
UPF=sample/flow/upf
rtlsch sample/flow/rtl --upf $UPF/isp_top.upf \
       --stage syn --sdc $SDC/clocks.sdc --sdc $SDC/func.sdc --sdc $SDC/syn.sdc \
       --stage sta:func --sdc $SDC/clocks.sdc --sdc $SDC/func.sdc --sdc $SDC/signoff.sdc \
       --stage sta:scan_shift --sdc $SDC/scan.sdc --sdc $SDC/scan_shift.sdc --sdc $SDC/signoff.sdc \
       --stage pnr --upf $UPF/isp_top_impl.upf --mmmc sample/flow/innovus/mmmc.tcl -o out/isp.html
# 定義ファイルに、段階やファイルを足す
echo 'set_false_path -from [get_ports test_mode]' > out/more.sdc
rtlsch sample/flow/rtl --flow sample/flow/isp_top_flow.tcl --stage sta:func --sdc out/more.sdc -o out/isp.html
```

定義ファイルの例 (`sample/flow/isp_top_flow.tcl` を短くしたもの):

```tcl
# モジュールの扱い
stdcell prim_clk_gate -cell EX_ICG_X4 -note {クロックゲート}
macro   sram_1rw_*    -note {メモリコンパイラで作る}
exclude perf_monitor  -note {シミュレーションと FPGA 評価用}
library lib/*.lib
define  SYNTHESIS

# 段階とモード
stage syn {論理合成} {
  upf upf/isp_top.upf
  mode func { sdc sdc/clocks.sdc sdc/io.sdc sdc/exceptions.sdc sdc/func.sdc sdc/syn.sdc }
}
stage place {P&R (CTS 前)} {
  upf    upf/isp_top_impl.upf
  source innovus/mmmc.tcl
}
```

| 書き方 | 内容 |
|---|---|
| `stage 名前 ?表示名? { ... }` | 段階。書いた順に画面に並ぶ。同じ名前をもう一度書くと、続きになる |
| `mode 名前 ?表示名? { ... }` | 段階の中のモード。段階の外に `mode 名前 表示名` と書くと、全段階の表示名になる |
| `sdc ファイル ...`、`sdc -mode モード ファイル ...` | 読む SDC。読む順に書く。モードの中、段階の中 (その段階の全モード)、外 (全段階) に書ける |
| `upf ファイル ...` | 読む UPF。段階の中か、外 (全段階) に書く。`load_upf` で読まれるものは書かなくてよい |
| `define マクロ ...` | RTL を読むときのマクロ。段階の中か、外 (全段階) に書く |
| `source ファイル` | ツールのスクリプトや、別の定義ファイルを読む |
| `tool 名前`、`note 説明` | 画面に出す説明 |
| `stdcell`、`macro`、`exclude`、`blackbox`、`keep`、`library` | モジュールの扱い。`library` のほかは、モジュール名を書く (3.15) |
| `dft_signal`、`dft_block`、`dft_ignore`、`dft_base` | テスト用の信号、テスト回路、テスト用ではないもの、DFT 挿入前の RTL (3.16) |

- 相対パスは、書いてあるファイルのフォルダから数えます。`*` と `?`、`$変数`、`foreach`、`proc`、`[file dirname [info script]]` も使えます
- ファイルが無いとき、知らないコマンドがあるときは、行番号を付けて警告し、残りを読みます
- `source` で読むスクリプト、`--mmmc` で渡すファイルの中では、次のコマンドから SDC、UPF、マクロ、ライブラリ、テスト用の端子を拾い、ほかは読み飛ばします: `create_constraint_mode`、`update_constraint_mode`、`create_analysis_view`、`set_analysis_view`、`init_design`、`create_mode`、`current_mode`、`set_mode`、`create_scenario`、`current_scenario`、`read_sdc`、`read_power_intent`、`read_upf`、`load_upf`、`read_hdl`、`analyze`、`create_library_set`、`read_libs`、`set_dont_touch`、`read_mmmc`、`read_view_definition`、`source`、`define_test_signal`、`define_shift_enable`、`define_test_mode`、`define_scan_chain`、`define_dft`、`set_dft_signal`、`set_scan_signal`
- Innovus の foundation flow の `setup.tcl` も `source` で読めます。`vars(モード,pre_cts_sdc)` と `vars(モード,post_cts_sdc)` を、段階が CTS の前か後かで使い分けます
- 変数をほかのスクリプトで決めている MMMC ファイルは、先に `set` で値を書くか、そのスクリプトを `source` してから読みます (例 `stage place { set sdc sdc/top.sdc; source innovus/mmmc.tcl }`)。値の無い変数は警告に出ます

**どの段階で何を読むか** (ひな形の考え方):

| 段階 | SDC | UPF | モード |
|---|---|---|---|
| 論理合成 | クロック、入出力遅延、例外。クロックは理想とし、ツリーの遅延とスキューは `set_clock_latency` と `set_clock_uncertainty` で見込む。合成だけの余裕を足すこともある | 電源ドメイン、アイソレーション、リテンション。電源の端子とネットまで書いたものを、ここから読む流れもある | 通常動作 |
| DFT 挿入 | 論理合成のものに、スキャンシフトとスキャンキャプチャが加わる。テストのクロックと、`set_case_analysis` による固定値 | 論理合成と同じ | 通常動作とテスト |
| P&R (CTS 前) | クロックは理想のまま。見込みの値だけを P&R 用に変える | 電源の端子、ネット、スイッチまで書いたもの | 通常動作が中心。必要ならスキャンも加える |
| P&R (CTS 後) | `set_propagated_clock`。`set_clock_uncertainty` からスキューの分を除く | 同上 | 同上 |
| STA | `set_propagated_clock` と、サインオフの余裕 (uncertainty、derate) | P&R と同じ | すべて |

根拠は 6 章にあります。社内やファウンドリの手順がある場合は、そちらに合わせてください。

### 2.6 UVM テストベンチも含める

UVM のソースを渡すと、テストベンチと DUT を 1 つの図にします。特別なオプションは要りません。

```sh
# filelist で渡す
SIM=sample/project/verif/project/sim
rtlsch -F $SIM/bulid/design_rtl.f -F $SIM/bulid/testbench.f -o out/tb.html
# フォルダで渡す
rtlsch sample/project/design sample/project/verif -o out/tb.html
# UPF も付ける
rtlsch -F $SIM/bulid/design_rtl.f -F $SIM/bulid/testbench.f --upf $SIM/upf/testbench.upf -o out/tb.html
# 最初に表示するテストを決める。ほかのテストも入るので、画面で切り替えられる
rtlsch -F $SIM/bulid/design_rtl.f -F $SIM/bulid/testbench.f +UVM_TESTNAME=img_ss__crop -o out/tb.html
# 指定したテストだけを入れる
rtlsch -F $SIM/bulid/design_rtl.f -F $SIM/bulid/testbench.f --test img_ss__crop -o out/tb.html
rtlsch -F $SIM/bulid/design_rtl.f -F $SIM/bulid/testbench.f --test img_ss__crop --test img_ss__lpi -o out/tb.html
# 実行結果のログにある topology (print_topology の表) と照合する
rtlsch -F $SIM/bulid/design_rtl.f -F $SIM/bulid/testbench.f --log sample/project/verif/project/doc/img_ss__crop_run.log -o out/tb.html
# コンポーネントを出さず、モジュールの階層だけにする
rtlsch -F $SIM/bulid/design_rtl.f -F $SIM/bulid/testbench.f --no-uvm -o out/tb.html
# DUT だけを図にする
rtlsch -F $SIM/bulid/design_rtl.f --top img_ss -o out/dut.html
```

UVM ライブラリは、`--uvm-home`、`-uvmhome`、環境変数 `UVM_HOME`、同梱のもの (Accellera 2020.3.1) の順に探します。

```sh
SIM=sample/project/verif/project/sim
unzip -q -o -d out dist/uvm-core.zip        # 例のため、同梱のものを展開して使う
rtlsch -F $SIM/bulid/design_rtl.f -F $SIM/bulid/testbench.f --uvm-home out/uvm-core -o out/tb.html
rtlsch -F $SIM/bulid/design_rtl.f -F $SIM/bulid/testbench.f -uvmhome out/uvm-core -o out/tb.html
UVM_HOME=$PWD/out/uvm-core rtlsch -F $SIM/bulid/design_rtl.f -F $SIM/bulid/testbench.f -o out/tb.html
```

xrun のログだけでも作れます (`rtlsch --log run.log`)。ログに載ったテストベンチのソースと、`+UVM_TESTNAME` を使います。

### 2.7 HTML の中身を変える

```sh
# ページの題名
rtlsch --top soc_top sample/rtl --title 'soc_top (レビュー用)' -o out/soc.html
# 中身を読まないモジュール (HTML にも入らない)
rtlsch --top soc_top sample/rtl --blackbox cpu_ss --blackbox noc_ss -o out/soc.html
# RTL の本文を入れない
rtlsch --top soc_top sample/rtl --no-source -o out/soc.html
# 画面で保存した状態から始める (「状態」の「ファイルに保存」で作った JSON)
rtlsch --top soc_top sample/rtl --view sample/soc_top_view.json -o out/soc.html
# 独自インタフェースのまとめ規則を足す (3.6)
rtlsch --top soc_top sample/rtl --if-def sample/legacy_axi_ifdef.json -o out/soc.html
# 接続データを JSON でも出す
rtlsch --top soc_top sample/rtl --json out/soc.json -o out/soc.html
```

### 2.8 組み合わせ、まとめて作る、Makefile

```sh
# ログ、UPF、SDC、保存した状態を合わせる
rtlsch --log sample/xrun_format_example.log --upf sample/upf/soc_top.upf --sdc sample/sdc/soc_top.sdc \
       --view sample/soc_top_view.json --title soc_top --json out/soc.json -o out/soc.html
# ブロックごとに 1 つずつ作る
for top in cpu_ss img_ss noc_ss; do
  rtlsch --top $top sample/rtl -o out/$top.html
done
```

```make
out/soc.html: $(wildcard sample/rtl/*.sv) sample/upf/soc_top.upf
	rtlsch --top soc_top sample/rtl --upf sample/upf/soc_top.upf -o $@
```

| 終了コード | 意味 |
|---|---|
| 0 | HTML を作った。RTL に解析エラーがあっても、図にできれば 0 (件数は標準出力と「設計」タブに出る) |
| 1 | Python か `pyslang` が無い、書き込めない、UVM ライブラリが見つからない |
| 2 | オプションの間違い、読める RTL が無い、トップが見つからない (理由と、書くべき名前を表示する) |

### 2.9 オプション一覧

| オプション | 内容 |
|---|---|
| `-f FILE`、`-F FILE` | filelist (2.2) |
| `+incdir+DIR`、`+define+NAME=VALUE`、`-y DIR`、`-v FILE`、`+libext+.sv` | xrun と同じ (2.2) |
| `--top MODULE` | トップにするモジュールの名前。インスタンス名ではない (2.2)。複数指定できる。省くと、ログのトップか、どこからも使われていないモジュール |
| `-G NAME=VALUE` | トップのモジュールのパラメータに値を与える。複数指定できる |
| `--blackbox MODULE` | 中身を読まず、HTML にも入れないモジュールの名前。そのモジュールの全インスタンスに効く。複数指定できる |
| `--log FILE` | xrun のログ。irun と xmelab のログも読む (2.3) |
| `--log-cwd DIR` | xrun を起動したフォルダ (既定はログのあるフォルダ) |
| `--path-map OLD=NEW` | ログ、filelist、UPF、SDC の中のパスの先頭を置き換える。複数指定できる |
| `--upf FILE` | UPF (IEEE 1801)。複数指定できる (2.4) |
| `--sdc FILE` | トップに対する SDC。複数指定できる (2.4) |
| `--flow FILE` | 段階、モード、モジュールの扱いの定義ファイル。複数指定できる (2.5) |
| `--flow-template` | 定義ファイルのひな形を標準出力に出して終わる |
| `--stage NAME`、`--stage NAME:MODE` | このあとに書いた `--sdc`、`--upf`、`--mmmc` を、その段階とモードのものにする (2.5) |
| `--dft-base RTL` | DFT 挿入前の RTL (ファイル、フォルダ、filelist、または引用符で囲んだ複数の語)。無かったものをテスト回路とする。複数指定できる (3.16) |
| `--mmmc FILE` | `create_constraint_mode` のあるファイルから、モードごとの SDC を読む (2.5) |
| `--test NAME` | 入れる UVM のテストのクラス名。最初に書いたものが初期表示になる。複数指定できる。省くと、`+UVM_TESTNAME`、ログ、`run_test` の順に最初のテストを決め、ほかのテストと合わせて 12 個まで入れる (2.6) |
| `--uvm-home DIR` | UVM ライブラリのフォルダ (2.6) |
| `--no-uvm` | UVM のコンポーネントを出さない |
| `--if-def FILE` | 独自インタフェースのまとめ規則 (3.6) |
| `--view FILE` | 画面で保存した状態を初期表示にする |
| `--no-source` | RTL の本文を HTML に入れない。「RTL」タブは使えなくなる |
| `--title TEXT` | ページの題名 |
| `-o FILE`、`--output FILE` | 作る HTML (既定は `schematic.html`)。フォルダが無ければ作る |
| `--json FILE` | 接続データを JSON でも出す |
| `-h`、`--help`、`--version` | 書き方の一覧、版 |

**何の名前を書くか**

| 書く所 | 書く名前 | 例 |
|---|---|---|
| `--top`。filelist、xrun のコマンド、`--dft-base` の中の `-top` | モジュール名 | `noc_ss` |
| `--blackbox` | モジュール名 | `cpu_ss` |
| `-G` | トップのモジュールの `parameter` の名前 | `DW=64` |
| 定義ファイルの `stdcell`、`macro`、`exclude`、`blackbox`、`keep` | モジュール名。`*` も使える。`/` を含めたときだけ、トップから見たインスタンスの場所 (3.15) | `sram_1rw_*`、`u_isp_core/u_line_buf`、`/u_perf_monitor` |
| 定義ファイルの `dft_block` | モジュール名かインスタンス名。`/` を含めると、トップから見たインスタンスの場所 ([`doc/dft.md`](doc/dft.md)) | `jtag_tap`、`u_jtag_tap` |
| 定義ファイルの `dft_signal` | 信号名。`/` を含めると、トップから見た信号の場所 | `scan_en`、`/scan_en` |
| `--test`、`+UVM_TESTNAME` | UVM テストのクラス名 | `img_ss__crop` |
| `--stage`、定義ファイルの `stage` と `mode` | 自分で決める名前 | `sta:func` |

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
| 次に開いたとき、続きから始める | 自動。名前を付けて残す、ファイルに保存する、最初の表示に戻すのは「状態」(3.12) |
| 段階とモードを切り替える | 上の「段階」のボタンと「モード」。`--flow` を付けて作った HTML で使える (3.14) |
| 段階ごとの違いを見る | 「段階」タブ。読むファイルの表と、ほかの段階との違い (3.14) |
| テスト回路とテスト用の信号を見る | 「図に反映」の「DFT」。一覧と理由、追加と除外は「DFT」タブ (3.16) |
| 論理合成での扱いを見る | 自動。標準セル、マクロ、対象外に色と名札が付く。上の「モジュールの扱い」で消せる (3.15) |
| UVM テストベンチを見る | UVM のソースも渡して作る。テストと線の種類は、上の「UVM」の行で切り替える (3.13) |
| クロックとリセットの線 | 「クロック線」「リセット線」で線と名前だけを切り替える (3.3) |
| FF の表示、非表示 | 「FF」タブのチェック、または `*state*` のような絞り込みで一括指定 |
| 信号の表示、非表示 | 「信号」タブのチェック、または `*valid*` のような絞り込みで一括指定。図の線を右クリック →「この線を隠す」でも隠せる (3.17) |
| 並びを固定して、信号の表示だけを切り替える | 「自動再配置」を押して OFF にする。もう一度押すと ON に戻り、見えているものに合わせて並べ直す (3.17) |
| 再配置 | 「再配置」→ 画面 / 16:9 / 4:3 / 1:1 / A判 横・縦 / 任意の比 / 画面上で描いた範囲。図全体をその枠に収める (3.4) |
| 信号線をまっすぐにする | 自動。まっすぐな線の本数は「再配置」の中に出る。別の案は「別の並びにする」 (3.4) |
| UPF を図に出す | 「図に反映」の「UPF」。表示する内容と電源状態は、その下の行で選ぶ (3.7) |
| SDC を図に出す | 「図に反映」の「SDC」。種類ごとに表示を切り替える (3.8) |
| RTL / UPF / SDC の本文 | 「記述」の「RTL」「UPF」「SDC」。右側にタブで出る。もう一度押すと閉じる (3.9) |
| blackbox | 右クリック → このインスタンス / そのモジュール全部 |
| ビット幅、信号名の非表示 | ポートか線を右クリック。全体の切替は「表示」タブ。個別指定も同タブに並び、× で解除 |

ほかに、検索 (モジュール、FF、ポート)、線を選ぶと階層をまたいで強調、階層ツリーから最上位を変更、分岐の多い信号の名前表示があります。右側の一覧と設定 (制御パネル) は「制御パネル」で出し入れします。「初期表示」で戻るのは階層、枠、表示の指定で、手動のまとめ、色、枠線、文字、テスト用の指定、自動再配置の ON / OFF は残ります。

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
1 本だけ切り替えるときは、クロックかリセットのポートを右クリック →「この信号を線で表示」です。「表示」タブと「信号」タブでは「隠す」も選べます。
ほかの線とブロックを動かさずに切り替えたいときは、先に「自動再配置」を OFF にします (3.17)。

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

- 枠は指定したまま残ります。ブロックを開閉しても、同じ枠に収め直します (自動再配置が ON のとき。OFF のときは 3.17)
- 「元に戻す」で再配置前の図に戻ります。枠と並びは「状態」の保存 (3.12) にも入り、開くと同じ図になります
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

**UPF の中で別の UPF を読む (`load_upf`)**: `load_upf` と `source` をたどり、何段でも読みます。`-scope` があれば、そのインスタンスを基準に読みます。

| 書き方 | 例 |
|---|---|
| 書いたファイルからの相対パス | `load_upf ../../img_ss/upf/design_rtl.upf -scope u_img_ss` |
| 書いたファイルの場所を変数に入れる | `set dir [file dirname [info script]]` のあとに `load_upf $dir/img_ss.upf -scope u_img_ss` |
| 環境変数 | `load_upf $env(UPF_DIR)/img_ss.upf -scope u_img_ss` |
| ループ (配列、proc、if も可) | `foreach {ip inst} {img_ss u_img_ss} { load_upf $ip.upf -scope $inst }` |
| テストベンチ用 | `load_upf soc_top.upf -scope hw_top/u_soc_top` |

- ファイルは、書いたファイルのフォルダ、`rtlsch` を実行したフォルダ、xrun を起動したフォルダ (`--log` のとき)、`--upf` で渡したファイルのフォルダの順に探します。各 IP の `design_rtl.upf` のような同じ名前のファイルも区別します
- 環境変数は、`rtlsch` を実行するときに設定しておいてください。UPF と SDC が使う環境変数の値は HTML に入ります (パスは、ファイルを区別するのに必要な部分だけ)
- 見つからないファイルと、値の無い環境変数は、実行時の警告と「電源」タブの「確認事項」に出ます
- **SDC の書き方**は [`doc/sdc.md`](doc/sdc.md) にあります。サンプルの SDC 25 個を例に、クロック、入出力の遅延、例外、段階とモードによる違いを説明しています
- **テストベンチ用の UPF**: 図のトップが DUT のとき、`-scope hw_top/u_dut` の `u_dut` を DUT と対応付けます。どの階層と対応付けたかは「電源」タブの先頭に出ます。テストベンチにしか無いドメインやセルは、図にも一覧にも出しません
- 画面にファイルをドロップするときは、読み込まれるファイルも一緒に選んでください

対応する UPF のコマンドは次のとおりです。Tcl の変数、条件、ループ、proc も実行します。

| 分類 | コマンド |
|---|---|
| ドメイン | create_power_domain、set_domain_supply_net、set_design_top、set_scope、load_upf、load_upf_protected |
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
- 標準セルや SRAM マクロのピンのように、`define` を付けて読んだ RTL (2.5) にしか無いものを SDC が指しているときは、それを包むブロックの端子に示します。`-hierarchical` と `*` でまとめて指した名前も同じです
- 「制約」タブの「確認事項」には、設計に見つからない名前、対応していないコマンドのほか、hold の指定が無い `set_multicycle_path` と、始点にならない端子 (ブロックやマクロの出力) を `-from` に書いた例外を、行番号付きで出します
- 「制約」タブには、クロックの一覧、クロック間の関係、例外の一覧があります。選ぶと図を強調します
- `get_ports`、`get_pins`、`get_cells`、`get_clocks`、`all_inputs` などと、コレクションの操作 (`foreach_in_collection`、`remove_from_collection` など) を実行します

### 3.9 RTL / UPF / SDC の記述タブ

「記述」の「RTL」「UPF」「SDC」で、図の右側に本文を出し入れします。「並べる」で 3 つを縦に並べ、境目をドラッグして大きさを変えられます。

ファイルが 2 個から 12 個のときは、ファイル名の前に `1/5` のように、何番目に読むかと全部の個数が付きます。ファイル名を押すと、ほかのファイルに切り替わります。

- **記述 → 図**: 行を選ぶと、その文 (複数行でも全体) の対象を図で強調し、文の意味を下に示します。↑ ↓ で前後の文へ移ります。RTL では、信号名やインスタンス名を選べます
- **図 → 記述**: ブロック、ポート、線、セルを選ぶと、関係する記述に色が付き、最も近いものへ移ります。タブの数字は件数で、‹ › で順に見られます。右クリックからも本文を開けます
- 対象が閉じたブロックの中にあるときは、外側のブロックを強調し、「開いて表示」を出します
- 検索欄は、そのタブの全ファイルから探します
- `--upf` / `--sdc` を付けずに作った HTML にも、UPF と SDC のファイルを画面へドロップすると読み込めます。ただし RTL の状態は、電源制御と分かる名前のモジュール (`pmu` など) だけが対象になります

### 3.10 枠線の太さと文字の大きさ

![枠線と文字を変えた図](doc/soc_top_look.svg)

NoC と画像処理の枠線と名前を大きく、クロックと電源管理を控えめにし、DMA の AXI の文字を大きくした例です。`sample/soc_top_view.json` に同じ指定が入っています (「状態」の「ファイルを開く」で読めます)。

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
| PowerPoint | 編集できる図形と直線。画像にもできる | 中身 (図形 / 画像)、スライド (16:9 / 4:3 / A4 / 図の縦横比) |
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
- **PowerPoint、Excel、Word**: ブロックは、名前とポートを含む 1 つのグループです。信号線は、折れるところで分けた直線 (「線」) で、カギ線コネクタは使いません。線と図形はつながっていないので、ブロックを動かしても線は動かず、線だけを動かしたり消したりできます。線の名前は `irq_per 1/3` のように、信号名と順番です (「オブジェクトの選択と表示」で探せます)
- Word だけは、図全体も 1 つのグループです。右クリック →「グループ化」→「グループ解除」で、ばらばらに編集できます
- **draw.io**: 線の両端がポートに固定されていて、ブロックを動かすと付いてきます。インスタンス名とモジュール名は 1 行に並べ、ブロックの幅に入らないときは、その文字だけを小さくします
- 図の形が用紙やスライドに合わないときは、「図を 16:9 に再配置する」のようなボタンが出ます。押すと、文字が大きく入るように図を並べ直します
- PDF、PowerPoint、Excel、Word では、保存する前にポート名の文字の大きさ (pt) を表示します。小さすぎるときは警告を出します
- PNG と JPEG がブラウザの上限を超える大きさになるときは、入る大きさに縮めて保存し、そのことを表示します
- ファイルはブラウザの中で作ります。外部へは何も送りません

`sample/export/` に、サンプルの図を各形式で保存したものを入れています。

### 3.12 状態の保存と再読み込み

開いた階層、表示と非表示、まとめ、色、枠線、並び (固定したものを含む)、制御パネル、選んでいるもの、位置と倍率を保存します。画面にドロップした UPF と SDC も (合わせて 150 万文字まで) 一緒に残ります。

| やりたいこと | 操作 |
|---|---|
| 次に開いたとき、続きから始める | 自動。操作するたびに保存する。止めるときは「状態」のチェックを外す |
| 何通りかを切り替える | 「状態」→ 名前を入れて「保存」。一覧の名前を押すと開き、× を 2 回押すと消える |
| ほかの人やほかの PC で同じ表示にする | 「状態」→「この状態の HTML を保存」。開くといつもその状態から始まる HTML ができる |
| ファイルで残す | 「状態」→「ファイルに保存」(JSON)。「ファイルを開く」か、画面へのドロップで戻る |
| 作る HTML の最初の表示にする | 保存した JSON を `--view` で渡す (2.7) |
| 最初の表示に戻す | 「状態」→「最初の表示に戻す」。「元に戻す」で取り消せる |

- 自動の保存は、HTML の場所とトップの名前ごとです。同じ場所に作り直した HTML にも引き継ぎます。設計が変わっていて、無くなったブロックや信号があるときは、残っているものだけを引き継ぎ、そのことを表示します
- 名前を付けた状態は、トップの名前が同じ HTML で共通に使えます
- 保存先はそのブラウザの中です (localStorage)。ファイルとして開いた HTML での扱いはブラウザが決めます。Chromium と WebKitGTK で確認しました。別のブラウザ、別の PC、プライベートウィンドウには引き継がれません。ブラウザの閲覧データを消すと、一緒に消えます。残しておきたいものは、ファイルか HTML に保存してください
- ブラウザの設定で保存できないときは「状態」にそう表示します。ファイルと HTML への保存は使えます

### 3.13 UVM テストベンチ

![テストベンチと DUT を 1 つにした図](doc/testbench.svg)

同梱の UVM 環境 (`sample/project`、シナリオ `img_ss__crop`) を本ツールで描いたものです。作成済みの HTML は `sample/testbench_schematic.html`、作り方は 2.6 です。

| 図の要素 | 内容 |
|---|---|
| 左の `uvm_test_top` | test、env、agent、driver、monitor、sequencer など。右上の名札が種類。箱の色は、緑が自作、橙が VIP、灰色が UVM ライブラリ |
| 右の `hw_top` (名前は設計による) | DUT と、virtual interface でつながる interface (紫の箱) |
| 橙の太い線 | virtual interface。どのコンポーネントが、どの interface を使うか |
| 紫の線 | TLM 接続 (port、export、imp、FIFO) |
| 灰色の破線 | シーケンサの参照 (virtual sequencer が持つもの、driver とのつながりなど) |
| 破線の箱と線 | シミュレーションをしないと、生成されるかどうかが決まらないもの。粗い破線は、ソースの無い VIP への接続を推定したもの |

**操作**: 上の「UVM」の行で、テスト (シナリオ) と、表示する線を切り替えます。階層の開閉、まとめ、色、再配置、出力、UPF と SDC は、設計だけの図と同じように使えます。

**「UVM」タブ** (制御パネル):

| 項目 | 内容 |
|---|---|
| 確認事項 | 取り出せない、または使われない `uvm_config_db` の設定 (型の違いも分かる)、空のままの virtual interface、つながっていないポート、効いていない override、build と connect の間に出る `uvm_error` と `uvm_fatal` |
| シーケンス | テストから起動されるシーケンスの親子関係と、どのシーケンサへ何を送るか |
| uvm_config_db | 設定した名前、値、型、範囲と、それを使うコンポーネント |
| factory の override | どこに効いているか |
| ログの topology との照合 | `--log` に `print_topology` の表があるとき、図との違い |

**コンポーネントを選ぶ**と、クラスと継承、生成した場所、virtual interface のどの信号を駆動し、どれを読むか、TLM ポートの相手、受け取る設定、実行するシーケンス、記述しているフェーズ、変数の値を示します。線やポートを選ぶと、つないでいる文 (`connect` など) を「RTL」タブで強調します。

```mermaid
flowchart LR
  A[UVM と RTL のソース] --> B[slang で構文と階層を解析]
  B --> C[tb_top の initial を解釈]
  C --> D[build_phase から connect_phase まで解釈]
  D --> E[コンポーネント 接続 設定]
  D --> F[run_phase のシーケンスと信号の使い方]
  E --> G[図と UVM タブ]
  F --> G
  L[ログの topology] -->|照合| G
```

- UVM ライブラリが無くても動きます。同梱のもの (Accellera 2020.3.1) を使い、`UVM_HOME` や `--uvm-home` があればそれを使います。UVM 1.1 の古い書き方 (`run()`、`` `uvm_sequencer_utils ``、文字列で渡す `default_sequence` など) も読めます
- 乱数 (制約で 1 つに決まるものを除く) とファイルの中身は「不明」とし、それで決まる部分を破線にします。`$value$plusargs` は、コマンド、filelist、ログに書いた plusarg で決まります
- **ソースの無い VIP** (暗号化されたもの) も、クラス名と置き場所が分かれば箱にします。中のコンポーネントは見えません。virtual interface は、`uvm_config_db` の設定の範囲から相手を推定し、粗い破線で示します
- `bind` で DUT に付けたモジュール (アサーションなど) は、上の「UVM」の行の「bind したモジュール」で出し入れします。UVM の無い設計では、「表示」タブにあります

### 3.14 段階とモード

![P&R の段階の UPF を反映した図](doc/isp_top_place.svg)

同梱サンプル (`sample/flow`) の「P&R (CTS 前)」です。作成済みの HTML は `sample/isp_top_stages.html`、回路の説明は [`sample/flow/doc/isp_top.md`](sample/flow/doc/isp_top.md)、段階とモードごとの SDC 11 個の説明は [`doc/sdc.md`](doc/sdc.md) にあります。

```mermaid
flowchart LR
  A[定義ファイル] --> B[段階とモードごとの SDC と UPF]
  M[MMMC ファイル] --> A
  B --> C{画面で選ぶ}
  C -->|段階| D[UPF と RTL のマクロ]
  C -->|モード| E[SDC]
  D --> F[図、記述、電源と制約のタブ]
  E --> F
  B --> G[段階タブ: 読むファイルの表と違い]
```

- 上の「段階」のボタンと「モード」で切り替えます。図に反映した UPF と SDC、「記述」の本文、「電源」と「制約」のタブが、すべてその段階のものに変わります。「RTL」を選ぶと、段階を付けない元の RTL になります
- 「`SYNTHESIS` の RTL」をチェックすると、`define` に書いたマクロを付けて読んだ RTL に切り替わります。ラッパーの中の標準セルが見え、合成で消えるブロックが無くなります

**「段階」タブ** (制御パネル):

| 項目 | 内容 |
|---|---|
| ビュー | MMMC の解析ビューとコーナー、setup と hold のどちらに使うか |
| 確認事項 | 見つからないファイル、設計に無い名前、FF になる大きな配列、その段階で足りないと思われる記述 (下の表) |
| 段階ごとに読むファイル | どのファイルを、どの段階の、いくつのモードで読むか。名前を押すと本文を開く |
| モジュールの扱い | 種類ごとの一覧と、合成する FF のビット数 (3.15) |
| ほかの段階との違い | 増えた記述、値の変わった記述、無くなった記述。比べる相手は選べる。記述を押すと本文へ移る |

段階の種類は、名前、表示名、ツール名から判断し、次のことを確かめます。

| 確かめること | 対象 |
|---|---|
| ほかの段階で読んでいる SDC、UPF を、この段階でも読んでいるか | シミュレーション以外 |
| `create_clock` があるか | SDC のある段階 |
| モードが 2 つ以上あるとき、`set_case_analysis` があるか | 同上 |
| CTS の前なのに `set_propagated_clock` が無いか | 論理合成、DFT、P&R (CTS 前) |
| `set_propagated_clock` があるか | STA |
| UPF に、電源の端子かネットがあるか | P&R、STA |

![スキャンシフトのモード](doc/isp_top_scan.svg)

STA の「スキャンシフト」です。`test_mode` と `scan_en` が 1 に固定され、`clk_test` (50 MHz) が全体に届いています。

- 画面に SDC をドロップすると、いま表示している段階とモードのものと入れ替わります。UPF は、その段階の全モードで入れ替わります
- 段階、モード、比べる相手は、状態の保存 (3.12) に入ります

### 3.15 論理合成での扱い

![標準セル、マクロ、対象外を示した図](sample/flow/doc/isp_top.svg)

| 名札 | 図での表示 | 定義ファイルの書き方 | 意味 |
|---|---|---|---|
| CELL | 水色 | `stdcell 名前 ... -cell セル名` | 中身が標準セルになるラッパー (クロックゲート、同期化など) |
| MACRO | 桃色 | `macro 名前 ...` | 合成しないで、できあがったものを置く (SRAM、PLL、PHY など) |
| 対象外 | 灰色、点線の枠、灰色の名前 | `exclude 名前 ...` | 合成に入れない (SVA、性能の測定、デバッグ用など)。電源の線も引かない |
| BBOX | 青灰色 | `blackbox 名前 ...` | 別に合成し、ここでは箱として扱う |
| KEEP | 薄い黄 | `keep 名前 ...` | 最適化で変えない |

- 名前はモジュール名です。`*` が使え、`u_a/u_b` のように `/` を含む名前は、トップから見たインスタンスの場所になります (トップの直下は `/u_a`)。`-note 説明` は詳細に出ます。`-stage {syn dft}` を付けるか、段階の中に書くと、その段階だけになります
- **CELL、MACRO、対象外、BBOX は、「表示階層」を増やしても開きません。** 合成から見て中身の無い箱だからです。＋ を押すと開きます
- 書かなくても分かるもの:

| 手がかり | 判断 |
|---|---|
| `library` で渡した `.lib`、`.lib.gz`、`.lef`、`.v` にあるセル | CELL。`is_macro_cell`、`memory`、LEF の `CLASS BLOCK` があれば MACRO |
| 中身がライブラリのセルだけのモジュール。4 個までか、同じセルだけのとき。`define` があれば、それを付けて読んだ RTL で見る | CELL か MACRO (ラッパー) |
| `define` を付けて読んだ RTL から無くなるブロック (`` `ifndef SYNTHESIS `` の中、`// synopsys translate_off` から `translate_on` まで) | 対象外 |
| 属性 `black_box`、`syn_black_box`、`blackbox`、`box_type` | BBOX |
| 属性 `keep`、`keep_hierarchy`、`dont_touch`、スクリプトの `set_dont_touch` | KEEP |

判断が重なったときは、定義ファイル、ライブラリ、上のブロック、`define` を付けた RTL、属性の順に優先します。

**書き方の例**: 標準セルと SRAM マクロのラッパーは、次のように書きます。クロックの切り替え、バッファ、同期化、マクロを何個も使うメモリ、ライブラリの渡し方を含む全部の例と、波形、動かし方は [`doc/cells.md`](doc/cells.md) にあります。

```systemverilog
module clk_gate (
  input  logic clk
 ,input  logic en
 ,input  logic scan_en
 ,output logic clk_o
);

`ifdef SYNTHESIS
  EX_ICG_X4 u_ex_icg_x4 (
    .CK (clk)
   ,.E  (en)
   ,.SE (scan_en)
   ,.GCK(clk_o)
  );
`else
  logic en_q;

  always_latch begin
    if( !clk ) begin
      en_q = en|scan_en;
    end
  end

  assign clk_o = clk&en_q;
`endif

endmodule : clk_gate
```

```systemverilog
module sram_1rw_1024x32 (
  input  logic        clk
 ,input  logic        ce
 ,input  logic        we
 ,input  logic [9:0]  addr
 ,input  logic [31:0] wdata
 ,output logic [31:0] rdata
);

`ifdef SYNTHESIS
  EX_SRAM_1RW_1024X32 u_ex_sram_1rw_1024x32 (
    .CLK(clk)
   ,.CEN(!ce)
   ,.WEN(!we)
   ,.A  (addr)
   ,.D  (wdata)
   ,.Q  (rdata)
  );
`else
  logic [31:0] mem [0:1023];

  always_ff @( posedge clk ) begin
    if( ce ) begin
      if( we ) begin
        mem[addr] <= wdata;
      end else begin
        rdata <= mem[addr];
      end
    end
  end
`endif

endmodule : sram_1rw_1024x32
```

```tcl
# 定義ファイル。名前で指定するか、ライブラリを渡して判断させる
stdcell clk_gate -cell EX_ICG_X4           -note {クロックゲート}
macro   sram_*   -cell EX_SRAM_1RW_1024X32 -note {メモリコンパイラで作る}
library lib/*.lib
define  SYNTHESIS
```

![標準セルと SRAM マクロの例](doc/cells.svg)

クロックゲート、クロックの切り替え、同期化、SRAM について SDC に何を書くか (書かなくてよいか) は、[`doc/sdc.md`](doc/sdc.md) の「標準セルと SRAM」にあります。

- 「段階」タブの「モジュールの扱い」に、種類ごとの一覧が出ます。押すと図でまとめて示します。ブロックを選ぶと、詳細に、扱いと、そう判断した理由 (定義ファイルの行など) が出ます
- SRAM の指定を忘れて FF になる大きな配列 (2,048 bit 以上) と、どの扱いにも入っていないソースの無いモジュールは、「確認事項」に出ます
- 段階を使わないときは、定義ファイルに扱いだけを書いて `--flow` で渡せば、同じ表示になります

### 3.16 テスト回路とテスト用の信号

![テスト回路に色を付けた図](sample/dft/doc/isp_top_dft_marks.svg)

DFT (Design For Testability) で入れたテスト回路と、テストのための信号をハイライトします。同梱サンプル (`sample/dft`) の作成済みの HTML は `sample/isp_top_dft.html` です。見つけ方、名前の一覧、制限、根拠は [`doc/dft.md`](doc/dft.md) にまとめました。

- 「図に反映」の「DFT」で、色と名札が付きます。「ほかを薄く」「テストだけ」、スキャン、JTAG、BIST ごとの切り替えを、その下の行で選びます
- 「DFT」タブに、信号と回路の一覧が理由付きで出ます。押すと図でその場所を示し、SDC が理由のものは、その行を開けます
- 名前だけでは決められないもの (画像の走査の `scan` など) は、候補に分けます。「テスト用」と「違う」で決めます。線、端子、ブロックの右クリックでも決められます

| 手がかり | 例 | 渡し方 |
|---|---|---|
| SDC のモードの違い | 通常動作では 0、スキャンでは 1 に固定する端子。テストにだけあるクロック | 定義ファイルのモードごとの SDC (2.5) |
| 名前 | `scan_en`、`test_mode`、`tck` と `tms`、`mbist_*`、`dft_*`、`DFTRSTDISABLE`、`jtag_tap`、`occ_ctrl` | 要らない |
| セルのピン | スキャン FF の `SI` と `SE`、クロックゲートのテスト用ピン | 定義ファイルの `library`。無いときはピンの名前から |
| つながり | テスト用の信号だけから作られる信号、行き先がテスト回路だけの信号 | 要らない |
| DFT ツールの設定 | `define_shift_enable`、`define_test_mode`、`set_dft_signal` | 定義ファイルの `source` |
| DFT 挿入前の RTL との違い | 増えた端子とブロック | `--dft-base`、`dft_base` |

```tcl
# 定義ファイル。自動で決まらないものを書く
dft_base   ../flow/rtl -top isp_top                                  ;# DFT 挿入前の RTL
dft_signal fast_capture -kind mode -note {実速度キャプチャの選択}
dft_block  pad_share    -kind mux
dft_ignore scan_col_q   -module line_buf -note {ラスタ走査の列の番号}
```

### 3.17 並びの固定と、信号の表示の切り替え

ふだんは、表示を変えるたびに、見えているものに合わせて図を並べ直します。並びを変えずに信号だけを出し入れしたいときは、上のバーの「自動再配置」を押して OFF にします。

```mermaid
flowchart LR
  A[信号を表示する / 隠す] --> B{自動再配置}
  B -->|ON| C[見えているものに合わせて並べ直す]
  B -->|OFF| D[ブロックと線はそのまま]
  D --> E{初めて表示する線か}
  E -->|いいえ| F[前と同じ道筋に戻す]
  E -->|はい| G[空いている所に通す]
  G -->|通り道が無い| H[並びを変えずに、その場所の隙間を広げる]
```

| 固定する前の図 | 固定したまま、クロックとリセットを線で表示した図 |
|---|---|
| ![固定する前の図](doc/soc_top.svg) | ![固定したまま線を足した図](doc/soc_top_held.svg) |

右の図では、線 21 本を足しました。`u_noc_ss` の右側だけ通り道が足りないため、隙間を 16 px 広げています。ブロックの並びと、元からある線の形は同じです。

サンプルでの手順 (`sample/soc_top_schematic.html`):

1. 「自動再配置 ON」を押して OFF にする。右上に「並びを固定中」と出る
2. 「クロック線」「リセット線」を押す。ブロックは動かず、線だけが増える。もう一度押すと、元の図に戻る
3. 「制御パネル」の「信号」タブで `dma_w*` と入れ、「一致した信号を隠す」を押す。「一致した信号を表示」で、同じ道筋に戻る

| 操作 | 自動再配置 ON (最初の状態) | 自動再配置 OFF |
|---|---|---|
| 信号を隠す | 残ったものに合わせて並べ直す | 線だけが消え、その場所は空けておく |
| 隠した信号を表示する | 並べ直す | 前と同じ道筋に戻る |
| クロック線、リセット線を初めて表示する | 並べ直す | 空いている所に通す。通り道が無ければ、隙間を広げる |
| ブロックを閉じる | 並べ直す | 開いていたときの大きさのまま、中だけが消える |
| 画面の位置と倍率 | 図に合わせて変わることがある | 変わらない |

**隙間を広げるとき**

- 新しい線の通り道や、FF などを置く場所が無いときは、そこに隙間を足し、右側または下側にあるものをまとめてずらします。ブロックの順番と、線の曲がり方は変わりません。ずらしたことは画面に表示し、「元に戻す」で戻せます
- 広げた隙間は残します。同じ線をそのあと何度出し入れしても、図は動きません
- 信号の切り替えで隙間が要ることは、まれです (4 章の `tests/test_hold.js` で 529 回のうち 1 回)

**OFF でも並べ直すとき**

- 閉じているブロックを初めて開いたときと、中にアイソレーションセルを描くために UPF を反映したときは、新しく並べ、その並びを固定します。まとめた信号を展開したときなど、足すものが多くて場所を作れないときも同じです。理由を表示し、「元に戻す」で前の並びに戻れます
- 「再配置」「別の並びにする」「枠を外す」と、「表示」タブの「間隔」「ポートの左右」は、指定どおりに並べ直し、その並びを固定します

**線と文字の描き方**

- 後から通した線は、並べ直した図より、折れと交差が多くなります。固定をやめて整えるには、「自動再配置」を ON に戻します
- 信号名を書く場所が無い線では、名前を省きます。線を選ぶと「詳細」タブに出ます。通り道が狭い所では、新しい縦の線が文字と交わることがあります
- 文字を大きくしたとき、固定した図に入りきらない名前は `…` で省略します

**「信号」タブ**

- 開いているモジュールの信号が、モジュールごとに並びます。チェックを外すと線が消えます。クロックとリセットは、線の代わりに信号名だけになります
- 絞り込みは、信号名、モジュール名、まとめた信号の中の信号名で探します (例: `awaddr` で AXI の線が見つかる)
- 指定は、同じモジュールの全インスタンスに効きます
- いちばん上のチェックは、上のバーの「自動再配置」と同じものです

固定した並びは階層ごとに覚えます。最上位を変えて戻っても、同じ図になります。「状態」の保存 (3.12) にも入り、RTL を直して作り直した HTML でも、残っているブロックと線は同じ場所に出ます。

## 4. 確認した内容

| 試験 | 結果 |
|---|---|
| `tests/test_states.py`: 抽出した状態を Verilator の実行結果と比較 | サンプルの `pmu_dom` と、書き方を変えた 5 モジュールの 44 状態。乱数の入力で 100,000 cycle ずつ動かし、状態、遷移、制御信号の値がすべて一致 |
| `tests/test_power.js`: UPF、SDC、Tcl の解釈、図への反映、図と記述の対応 | 295 件合格。UPF 1.0 / 2.0 / 2.1 の書き方、`load_upf` で読む階層 UPF、テストベンチ用の UPF 9 通り、Tcl の結果が `tclsh` 8.6 と一致すること、図のどの要素を選んでも、見つかった記述からその要素へ戻れることを含む |
| `tests/test_scope.js`: `set_scope` と `load_upf` を乱数で組み合わせた UPF | 4,000 通りで、電源ネットとドメインの置き場所が、別に作ったモデルの答えとすべて一致。テストベンチ用の UPF 2,000 通りも、設計に無いブロックを含む UPF と区別でき、DUT の UPF と同じ結果になった |
| `tests/test_power_ui.py`: UPF、SDC、記述タブを Chromium で操作 | 98 件合格。状態を変えても並びが動かないこと、UPF を消すと元の図に戻ること、テストベンチ用の UPF でも DUT の UPF と同じ図になることを含む |
| `tests/test_yosys.py`: Yosys (別系統の合成ツール) と接続を比較 | サンプル 14 モジュールのポート間 1,517 bit と FF 300 bit がすべて一致。階層をまたいで同じ信号とみなした 265 組も、すべて同じ配線だった |
| `tests/test_input.py`: フォルダ、filelist、ログ、両方、パス変更、UPF と SDC、UPF が読む UPF、RTL なし、`--view`、`--if-def`、`--top` などに書いた名前の間違い | 164 件合格。`load_upf` で読むファイル名を決める Tcl の結果が `tclsh` 8.6 と一致すること (193 件の名前)、同じ名前のファイルの区別、環境変数、見つからないファイルの警告を含む |
| `tests/test_bundle.js`: 手動のまとめ、種類の推定、色、階層と別インスタンスへの追従 | 71 件合格。まとめる前後で、図に描いた信号の一覧が一致することを含む |
| `tests/test_ui.py`: 0.4.0 までの機能を Chromium で要望ごとに操作 | 160 件合格。再配置の前後で、画面上のブロック、ポート、線、文字の一覧が一致することを含む |
| `tests/test_flow.py`: 定義ファイル、MMMC ファイル、`--stage`、ライブラリ、RTL の切り替え、属性、書き間違い | 109 件合格。サンプルの 5 段階、合わせて 13 のモードで、読むファイルが定義どおりであること、書き間違いを行番号付きで知らせて残りを読むことを含む |
| `tests/test_dft.js`、`tests/test_dft.py`、`tests/test_dft_ui.py`: テスト回路とテスト用の信号 | 100 件、32 件、56 件合格。最後のものは Chromium で操作。サンプルと小さな回路で、見つかる信号と回路の一覧が期待どおりで、通常動作の信号を含まないこと、画面で決めたことを定義ファイルに書いても同じ結果になること、DFT ツールのコマンド、`.lib` のピン、挿入前の RTL との比較、`doc/dft.md` の名前の表が実際の判断と同じことを含む |
| `tests/test_stage.js`、`tests/test_stage_ui.py`: 段階の切り替え、違いの抽出、論理合成での扱い、確認事項 | 98 件と 54 件合格。後者は Chromium で操作。段階ごとの本文の入れ替わり、元に戻す、状態の保存、HTML の保存、UVM テストベンチとの組み合わせ、スマートフォンの幅を含む |
| 標準セルと SRAM マクロの例 (`sample/cells`) を、Verilator 5.020 と 5.054 で実行。RTL のままと、`SYNTHESIS` を定義してセルのモデルを使ったものの 2 通り | どれも 553 項目が期待値と一致。例やモデルを 1 か所ずつ壊した 6 通りは、すべて不一致として見つかった |
| サンプルの `isp_top` を Verilator 5.054 で、RTL のままと、`SYNTHESIS` を定義してセルのモデルを付けたものの 2 通りで実行 | どちらも 333 画素すべてが期待値と一致 (テストベンチとセルのモデルは同梱していない) |
| DFT 挿入後のサンプル (`sample/dft`) を Verilator 5.054 で実行 | 739 項目が期待値と一致。元の回路と同じ画像の結果、IDCODE、正常な SRAM の合格と不良の検出、スキャンの伸張、シフト、圧縮、クロックの数。スキャン挿入後のネットリストは、`scan_en` = 0 のときに元の RTL と同じ動きをすることを、Yosys の `sat` でも確認 |
| `tests/test_output.js`: 枠線と文字の指定、出力するファイルの中身 | 1,201 件合格。20 種類の図 (線 2,163 本) を SVG、PDF、draw.io、PowerPoint、Excel、Word で書き、線の道筋、文字 (テスト回路の名札を含む)、枠線が図と一致。PowerPoint、Excel、Word にはコネクタと固定先が無く、線がすべて独立した直線であることを含む |
| `tests/test_output.py`: 枠線、文字、出力の画面を Chromium で操作 | 146 件合格。すべての形式と選択肢で保存し、画像の大きさと解像度、PDF の日本語の検索、Office ファイルの構造を確認 |
| `tests/test_apps.py`: 出力したファイルをほかのソフトで開き、図と比較 | 154 件合格。LibreOffice 24.2 (PowerPoint、Excel、Word)、draw.io 24.7、Poppler 24.02 (PDF) で開き、9 種類の図のすべての線が図と同じ場所に出た |
| 公開されているスキーマで検査 | PowerPoint、Excel、Word は ISO/IEC 29500、draw.io は公式スキーマで、エラーなし (検査スクリプトは同梱していない) |
| `tests/test_hold.js`、`tests/test_hold_ui.py`: 並びの固定と「信号」タブ | 1,504 件と 99 件合格。後者は Chromium で操作。サンプル 4 種類の表示を乱数で 800 回変え、図に残るブロック、ポート、線が動かないこと (隙間を広げたときは、順番と線の形が変わらないこと)、足した線が描画の規則を守ること、同じ表示に戻すと同じ図になることを確認。そのうち信号の切り替え 529 回では、並べ直しが 1 回も起きなかった。ブラウザを閉じて開き直したとき、ファイルと HTML に保存したとき、RTL からブロックを 1 つ消して作り直したとき、スマートフォンの幅を含む。60 ブロック、線 418 本の図に、クロックとリセットの線 120 本を足す時間は約 2.9 秒 (2 コアの環境) |
| `tests/test_uvm.py`: ソースから求めたテストベンチの構成を、シミュレーションの出力と比較 | 73 件合格。サンプルの 4 シナリオと、書き方を変えたテストベンチの 3 テストで、コンポーネントの名前と型、TLM の接続が、Verilator 5.054 で動かした `print_topology` などの出力とすべて一致。ソースの無い VIP、UVM 1.1 の書き方、設定の間違いの検出、テストとライブラリの選び方を含む |
| `tests/test_bench.js`、`tests/test_uvm_ui.py`: UVM の図と「UVM」タブ | 40 件と 35 件合格。後者は Chromium で操作 |
| `tests/test_keep.js`、`tests/test_keep.py`: 状態の保存と再読み込み | 49 件と 71 件合格。ブラウザを閉じて開き直したとき、設計を変えて作り直したとき、保存場所がいっぱいのとき、保存を禁止したブラウザを含む |
| `tests/test_manual.py`: 2 章、`doc/cells.md`、`doc/sdc.md`、`doc/dft.md` に書いたコマンドと起動のしかた | 308 件合格。2 章の 57 個のコマンドを 1 つずつ実行し、設計の入った HTML (またはひな形) ができることを確認。bash と tcsh からの起動、使う Python の選び方、終了コード、マニュアルに載せた RTL と SDC がサンプルのファイルと同じことを含む |
| サンプルの SDC 25 個の書き方を、OpenSTA の文書にある書式と照合 | 使っているコマンドとオプションは、すべて文書にあるもの。ファイルは `tclsh` 8.6 で実行し、Tcl としての誤りが無いことも確認 (照合に使ったスクリプトは同梱していない。STA ツールでは読ませていない) |
| サンプルの UVM 環境 (`sample/project`) を、何も作っていないフォルダから Verilator 5.054 で実行 | 4 シナリオとも合格。期待値モデルの出力と全画素が一致 |
| 公開されている UVM テストベンチ (一部だけを取り出し、足りないファイルのある状態): OpenHW [core-v-verif](https://github.com/openhwgroup/core-v-verif) の CV32E40P、lowRISC [OpenTitan](https://github.com/lowRISC/opentitan) の UART | 途中で止まらずに読めた。CV32E40P は 4 テスト、最大 80 コンポーネント、10 interface で 2.5 秒。UART は 2 テスト、最大 19 コンポーネント。シミュレーションの結果とは比べていない |
| `tests/test_layout.js`: サンプルと乱数で作った 400 設計を、枠なしと 9 種類の枠で配置。半分は枠線と文字の大きさも乱数で変更 | 1,335 件合格。まっすぐな線の本数が目標以上 (サンプル 1 階層で、理論上まっすぐにできる本数の 85% 以上)、縦横比の誤差 1% 未満、欠落なし、ブロックの重なりなし、線がブロックを横切らない、別の信号の線が重ならない、分岐に丸印が 1 つずつ付く、文字が線やブロックに隠れない |
| `tests/test_level.js`: 高さを決める計算を、総当たりの結果と比較 | 422 件合格 |
| WebKitGTK 2.52.6 (Safari と同じ WebKit 系) で操作 | 再配置、まとめる、色、枠線、文字、クロック線、リセット線、UPF、電源状態、SDC、記述タブ、状態の保存、UVM の切り替え、段階とモードの切り替え、テスト回路のハイライト、並びの固定、信号の一覧、全形式の出力が動き、スクリプトエラーなし (試験スクリプトは同梱していない) |
| サンプル RTL を Verilator 5.020 で実行 | DMA が 459 word をコピーし、受信ストリーム 1,139 beat が欠けずに届いた。アイソレーション、退避、リセット、電源の順序に違反なし (テストベンチは同梱していない) |
| 公開 RTL: lowRISC Ibex | 39 インスタンス、0.1 秒で抽出。1 から 3 階層を描画、再配置。手書きの UPF と SDC を付けて表示。CPU の制御ステートマシンは 10 状態を 6 秒で抽出 |
| 公開 RTL: PULP axi の AXI 遮断回路 (axi_isolate) | 2 つのステートマシンの 8 状態を抽出し、Verilator の結果と矛盾なし |
| 公開 RTL: PULP axi (axi_synth_bench) | 17,566 インスタンス、固有 1,146 モジュール、約 4 秒で抽出。1 階層 (268 ブロック) と 3 階層 (2,903 ブロック、線 5,930 本) を描画。3 階層の配置は約 10 秒 |
| 公開スクリプト: TILOS [MacroPlacement](https://github.com/TILOS-AI-Institute/MacroPlacement) の ariane133 (Genus と Innovus のスクリプト、MMMC ファイル、RTL) | スクリプトを `source` する定義ファイルから、SDC、モード、解析ビューを読めた。SRAM のライブラリを渡すと、133 個の SRAM をマクロとして図に示した。ライブラリから読んだピンの向き 7 本は、接続から推定した向きと一致 (20,106 インスタンス、約 12 秒) |
| 公開スクリプト: [mflowgen](https://github.com/mflowgen/mflowgen) の Genus の読み込みと、Innovus foundation flow の `setup.tcl` | マクロの定義、モード、解析ビュー、CTS の前と後の SDC を読めた (RTL は同梱サンプルを使用) |
| 公開 RTL で、テスト用の信号とテスト回路を探す: PULP [riscv-dbg](https://github.com/pulp-platform/riscv-dbg) の dmi_jtag、CHIPS Alliance [Caliptra](https://github.com/chipsalliance/caliptra-rtl) の caliptra_top | JTAG の回路と信号を見つけた。Caliptra は 16,657 インスタンスを 1 秒以内に調べ、スキャンモード、JTAG、クロックゲートのテスト用ピンをテスト用とし、`alert_test` などの 48 か所を候補に分けた (正解の一覧は無いため、結果は目で確認) |
| 公開 SDC: PULP common_cells の合成スクリプト (cdc_2phase_synth.tcl) | クロックと最大遅延を読み、クロックをまたぐ 3 本の線に表示 |
| サンプル、Ibex、PULP axi で、「まとめる」の候補を順にまとめる | 295 組。図から消えた信号は、同じ束へ戻る折り返し (5 章) だけ (試験スクリプトは同梱していない) |

Yosys との比較に、SystemVerilog interface を使う img_ss 系と、Yosys が読めない `inside` を使う pmu は含みません。

## 5. 制限

- **実際の Xcelium では未確認**です。ログの読み取りは公開されている xrun / irun ログの書式に合わせました。`sample/xrun_format_example.log` はその書式で手作りしたもので、実行結果ではありません
- Cadence の保護 (暗号化) RTL とソースのない IP は blackbox になります。ポート方向は接続相手から推定し、「推定」と表示します (`library` で渡した `.lib` か `.lef` にあるセルは、そこに書かれた向きを使います)
- 階層をまたぐ直接参照 (`u_a.u_b.sig`) は描きません。参照数は「設計」タブに出ます
- FF の D 側にある組合せ論理は FF の箱に含め、演算子やゲートには分解しません
- ポート接続に書いた式 (例 `.en(a & b)`) は使っている信号を直接つなぎ、式は詳細に出します
- 線の多い図は読みにくいままです (Ibex 2 階層で交差 1,497)。階層を絞るか blackbox を使ってください
- すべての線がまっすぐになるわけではありません。分岐が多い図と、クロックやリセットを線で表示した図では、折れる線が残ります (サンプル 1 階層で 41 本中 25 本)
- 手動のまとめは、モジュールの定義ごとに付きます。同じモジュールの 1 つのインスタンスだけをまとめることはできません
- まとめた信号の 1 本がブロックの中を通って同じ束の別の信号へ戻る場合、その折り返しは描きません
- 線が 1,000 本を超えると配置に数秒かかり、まっすぐな線の割合も下がります
- 自動再配置を OFF にしていても、場所が無いときは隙間を広げ、階層を初めて開いたときなどは並べ直します (3.17)
- ブロックを手で動かす機能はありません。手で直すときは、draw.io か PowerPoint に出力してください
- **UVM の図は、シミュレーションをせずに、build から connect までを解釈した結果です。** 実際のプロジェクトのテストベンチと、Cadence などの市販 VIP では未確認です。実行結果のログに `print_topology` があれば、`--log` で照合してください
- **製品の開発で使っている Genus、Innovus、Tempus のスクリプトでは未確認**です。公開されているスクリプト 2 種類 (4 章) で確認しました。ツールの内部の値を調べて (`get_db` など) ファイル名を作っているスクリプトは、読めないことがあります
- スクリプトに直接書いた制約 (`set_interactive_constraint_modes` のあとの `set_propagated_clock` など) は読みません。SDC のファイルに分けて、定義ファイルに書いてください
- 段階ごとのネットリストは読みません。どの段階でも RTL の図に、その段階の SDC と UPF を重ねます。RTL を渡したときは、合成のあとに名前が変わるもの (`_reg` 以外) を指した SDC は、図の対象が見つからないことがあります (ネットリストを RTL として渡せば、セルの名前で見つかります)。標準セルと SRAM マクロのピンは、`define` を付けて読んだ RTL から探します
- 「論理合成での扱い」は、定義ファイルなどから分かることを示すもので、合成の結果ではありません
- テスト回路とテスト用の信号は、SDC、名前、ピン、つながりから判断したものです。DFT ツールのレポートの代わりにはなりません。見つけられないものと、読まないものは [`doc/dft.md`](doc/dft.md) の「制限」にあります
- `define` で切り替わる RTL は、UVM テストベンチを含む HTML では使えません
- `create_constraint_mode` の `-ilm_sdc_files` は読みません。UPF の代わりの CPF も読みません
- UVM の `run_phase` は、起動するシーケンスと、interface の信号の使い方だけを読みます。いつ、何を、どの値で送るかは分かりません
- DPI (C の関数) の戻り値で決まるものは「不明」になります。`program` や、UVM を使わないクラスのテストベンチは、モジュールの階層だけを描きます
- **実際の PowerPoint、Excel、Word では未確認**です。公開されているスキーマの検査と、LibreOffice で開いた結果で確認しました
- PowerPoint、Excel、Word では、ブロックを動かしても線は付いてきません。つながったまま動かしたいときは draw.io に出力してください
- Office の文字は Consolas で書きます。この字体がない環境では、文字の幅が少し変わります
- PDF の日本語は、文字の形を画像で入れています (検索とコピーはできます)
- **UPF のセルは、UPF の規則から求めたものです。** 合成や配置配線の後のネットリストとは一致しないことがあります。低電力検証ツール (Conformal Low Power など) の代わりにはなりません
- `set_isolation` の `-applies_to` を省いたときは、`set_isolation_control` を使う古い書き方なら出力だけ、新しい書き方なら入出力の両方を対象とみなします。`-location fanout` のセルは、分岐の手前に 1 個だけ描きます
- RTL から状態を抽出できるのは、enum か、`case` の項目に名前 (localparam など) を使ったステートマシンです。数値だけの `case` と、ソフトウェアが書くレジスタで決まる電源は「不明」になります
- 状態と遷移は、入力がどの値でも取るものとして求めます。実際には起きない遷移を含むことがあります
- `always_comb` や `case` で書いたクロックの切り替えは、`set_case_analysis` を見ずに、両方のクロックが届くものとして表示します。`set_disable_timing` は記述の説明と強調だけです
- `load_upf` のファイル名を外部コマンド (`exec` など) の結果から作っているときは、そのファイルを読めません。設計を調べるコマンド (`find_objects` など) の結果から作っているときは、読まれるファイルも `--upf` で渡してください
- SDC の見積もりはしません。スラックや違反の表示は、Tempus などのレポートを見てください

## 6. エビデンスと該当箇所

| エビデンス | 使った内容 | 該当箇所 |
|---|---|---|
| [slang](https://github.com/MikePopoloski/slang) | SystemVerilog の解析とエラボレーション | `src/rtlsch.py` elaborate(), Extractor |
| [slang のオプションの説明](https://sv-lang.com/command-line-ref.html) | `--top` はモジュール (か program) の名前で、複数指定できること。省いたときのトップの決まり方。`-G` の意味 | `src/rtlsch.py` elaborate(), Names、2.2 と 2.9 の表 |
| [Accellera UVM ライブラリ (uvm-core、Apache License 2.0)](https://github.com/accellera-official/uvm-core) | フェーズの順、factory、TLM の接続、最小接続数の検査などの動作。UVM の解釈に使い、本体も同梱 | `src/rtlsch_uvm.py` Library、`dist/uvm-core.zip`、`sample/project/` |
| [uvm_config_db のソース](https://foss-fpga-tools.googlesource.com/third_party/Surelog/+/6974ffc5ed0bd5daee67697a11331c4ec2ca9f1e/UVM/1800.2-2017-1.0/src/base/uvm_config_db.svh)、[優先順位の説明 (Verification Academy)](https://verificationacademy.com/forums/uvm/configdb-set-precedence-initial-blocks-time-0) | `set()` の 1 つ目の引数が component であること、build の間は上の階層の設定が優先されること | `src/rtlsch_uvm.py` uvm_config_db、`sample/project/verif/project/doc/README.md` 決めごとと違うところ |
| [localStorage (MDN)](https://developer.mozilla.org/en-US/docs/Web/API/Window/localStorage?tp=1)、[file: で開いたときの扱い](https://developer.mozilla.org/Web/API/Window/localStorage) | ブラウザの中への保存、保存できない条件、プライベートウィンドウでの扱い | `src/keep.js`、3.12 |
| [Gansner ほか, A Technique for Drawing Directed Graphs (IEEE TSE 1993)](https://doi.org/10.1109/32.221135) | 階層型の自動配置で、位置を最適化問題として解く考え方 | `src/layout.js`, `src/level.js` (実装は自作) |
| [LEMON network_simplex.h](https://lemon.cs.elte.hu/hg/lemon/file/tip/lemon/network_simplex.h)、[Király, Kovács (arXiv:1207.6381)](https://arxiv.org/pdf/1207.6381) | 最小費用流を解くネットワーク単体法。高さを決める計算に使用 | `src/level.js` solve() (方式を参考に自作。コードは流用していない) |
| [Wybrow, Marriott, Stuckey, Orthogonal Connector Routing (GD 2009)](https://doi.org/10.1007/978-3-642-11805-0_22) | ブロックをよける縦横の線を、長さと曲がりの数の少ない道筋で引く考え方。固定した図に線を足すときに使用 | `src/hold.js` Field (実装は自作。コードは流用していない) |
| [Hart, Nilsson, Raphael, A Formal Basis for the Heuristic Determination of Minimum Cost Paths (IEEE 1968)](https://ieeexplore.ieee.org/document/4082128) | 残りの距離の見積もりを使う最短経路の探索 (A*) | `src/hold.js` Field の find() (自作) |
| [McMurchie, Ebeling, PathFinder: A Negotiation-Based Performance-Driven Router for FPGAs (FPGA 1995)](https://doi.org/10.1145/201310.201328) | 初めは線の重なりを許し、重なった所の費用を回ごとに上げて、全部の線が重ならない道筋に近づけていく考え方。1 本ずつでは通り道が見つからないときに使用 | `src/hold.js` Figure の agree() と Field の worn() (自作) |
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
| [Low Power with UPF (IEEE P1801 作業部会の講習資料、2013)](https://www.vhdl.org/images/resources/videos/Low_Power_with_UPF_2013.pdf) | テストベンチの UPF から、環境変数で組み立てたパスと `-scope` で DUT の UPF を読む書き方 | `src/upf.js` load_upf, fitting()、`src/rtlsch.py` Tcl, gather()、`sample/upf/testbench.upf` |
| [Low Power SoC Verification: IP Reuse and Hierarchical Composition using UPF (DVCon)](https://dvcon-proceedings.org/wp-content/uploads/low-power-soc-verification-ip-reuse-and-hierarchical-composition-using-upf-presentation.pdf) | IP の UPF を `load_upf -scope` で読み、そのあと上の階層で電源をつなぐ書き方 | `src/upf.js` load_upf、`sample/upf/soc_top.upf` |
| [xrun の `-lps_1801` の使用例 (Cadence Community)](https://community.cadence.com/cadence_technology_forums/f/functional-verification/56942/error-lps_1801-elaboration-e-mtomdu-more-than-one-unit-matches-testbench) | ログから UPF のファイル名を取るオプション、`set_design_top` の `-testbench` | `src/rtlsch.py` parse_log()、`src/upf.js` set_design_top |
| [UPF Successive Refinement (DVCon)](https://dvcon-proceedings.org/wp-content/uploads/successive-refinement-a-methodology-for-incremental-specification-of-power-intent-presentation.pdf) | アイソレーションとリテンションまでの UPF と、電源の端子、ネット、スイッチを足した実装用の UPF に分ける進め方。実装用は論理合成と P&R で使う | 2.5 の表、`src/rtlsch_flow.py` TEMPLATE、`src/stage.js` needs()、`sample/flow/upf/` |
| [Update Clock Latency (blogs.cuit.columbia.edu)](https://blogs.cuit.columbia.edu/p/update_clock_latency/) | CTS の前は理想クロックで、uncertainty はスキューとジッタ。CTS のあとは伝搬クロックで、主にジッタ | 2.5 の表、`src/stage.js` needs()、`sample/flow/sdc/` |
| [テストと通常動作のモードの制約 (Physical Design Interview Guide)](https://physical-design-interview-guide.github.io/posts/test-func-mode-constraints/) | モードごとに SDC を分けて `create_constraint_mode` で定義すること。P&R は通常動作が中心で、STA は全モードを確認すること | 2.5 の表、`src/rtlsch_flow.py`、`sample/flow/isp_top_flow.tcl` |
| [SDC の種類 (Intel Quartus)](https://www.intel.com/content/www/us/en/docs/programmable/683236/25-3/types-of-sdc-files-used-in-the-software.html)、[LibreLane の変数 (FABulous)](https://fabulous.readthedocs.io/en/latest/generated_doc/gds_variable.html) | 論理合成だけで読む SDC、P&R だけで使う SDC (`PNR_SDC_FILE`) を分けている例 | 2.5 の表 |
| [Innovus foundation flow の設定例 (mflowgen)](https://github.com/mflowgen/mflowgen/blob/main/steps/cadence-innovus-flowsetup/setup.tcl) | CTS の前と後で別の SDC を指定する欄 (`pre_cts_sdc`、`post_cts_sdc`) があること | 2.5 の表、`src/rtlsch_flow.py` foundation() |
| [Hammer の Cadence 用プラグイン](https://github.com/ucb-bar/hammer/blob/master/hammer/common/cadence/__init__.py) | `read_mmmc`、`create_constraint_mode`、`set_analysis_view`、`read_power_intent -1801` の使い方 | `src/rtlsch_flow.py` TOOLS |
| [MMMC の記述例 (Cadence Community)](https://community.cadence.com/cadence_technology_forums/f/digital-implementation/11116/mmmc-in-encounter/13173)、[Genus の create_mode と read_sdc (Cadence Community)](https://community.cadence.com/cadence_technology_forums/f/digital-implementation/40757/multimode-timing-with-create_mode-and-read_sdc-docs-conflicting) | `create_constraint_mode`、`create_analysis_view`、`create_mode`、`read_sdc -mode` の書き方 | `src/rtlsch_flow.py` do_create_constraint_mode() など、`sample/flow/innovus/` |
| [Verilog の合成規格の提案書 (Accellera)](https://www.accellera.org/images/eda/vlog-synth/att-0314/01-D1_7_Section6_Proposal_20011206_markup.pdf) | 合成ツールが定義するマクロ `SYNTHESIS`、`translate_off` と `translate_on`、属性 `black_box` | `src/rtlsch.py` other_rtl(), PRAGMAS, MARKS |
| [tech_cells_generic (PULP Platform)](https://github.com/pulp-platform/tech_cells_generic)、[Primitive library (OpenTitan)](https://opensecura.googlesource.com/3p/lowrisc/opentitan/+show/1e8879224f0cbc50d6d637f8e6bd4ec2aeeeba5c/hw/ip/prim/README.md) | クロックのセルや SRAM をラッパーに入れ、テクノロジごとに中身を差し替える書き方 | `doc/cells.md`、`sample/cells/`、3.15 |
| [Yosys の Verilog 属性](https://yosyshq.readthedocs.io/projects/yosys/en/latest/using_yosys/verilog.html) | `blackbox`、`keep`、`keep_hierarchy` の意味 | `src/rtlsch.py` MARKS、`src/stage.js` find() |
| [Liberty の is_macro_cell (DVCon)](https://dvcon-proceedings.org/wp-content/uploads/addressing-the-challenges-of-generically-specifying-power-intent-with-multi-rail-macros_paper.pdf)、[Liberty の memory (liberty-db)](https://docs.rs/liberty-db/latest/src/liberty_db/cell/items.rs.html)、[LEF の CLASS (LEF/DEF 5.8)](https://coriolis.lip6.fr/doc/lefdef/lefdefref/LEFSyntax.html) | ライブラリのセルが、標準セルかマクロかの見分け方 | `src/rtlsch_flow.py` Library |
| [VTR の SDC コマンド](https://docs.verilogtorouting.org/en/v9.0.0/vpr/sdc_commands/)、[STA の制約の解説 (VLSIDA)](https://vlsida.github.io/chip-tutorials/sta-constraints.html)、[SDC の例 (Intel)](https://www.intel.com/content/www/us/en/docs/programmable/683243/25-3/example-circuit-and-conventional-sdc-file.html) | クロック、入出力遅延、例外の意味 | `src/sdc.js` CMD、`sample/sdc/soc_top.sdc` |
| SDC の例の根拠 (仮想クロック、multicycle の hold、クロックゲートまでの遅れ、同期化、at-speed など) | 書き方とその理由 | [`doc/sdc.md`](doc/sdc.md) の最後の表に、エビデンスと該当箇所をまとめた |
| [OpenSTA](https://github.com/parallaxsw/OpenSTA) の [文書](https://github.com/parallaxsw/OpenSTA/blob/master/doc/Commands.md) と [Sdc.cc](https://github.com/parallaxsw/OpenSTA/blob/master/sdc/Sdc.cc)、[set_multicycle_path (AMD UG835)](https://docs.amd.com/r/2024.1-English/ug835-vivado-tcl-commands/set_multicycle_path) | 例外の始点になる端子、setup の multicycle で hold も動くこと | `src/sdc.js` outputs(), pairs() |
| テスト回路の名前、ライブラリの `signal_type`、DFT ツールのコマンドの資料 (18 件) | 見つけ方の規則 | [`doc/dft.md`](doc/dft.md) の「根拠」に、1 件ずつの該当箇所 (`src/dft.js`、`src/rtlsch_flow.py`) |
| JTAG、March C-、実速度テストのクロックの資料 (5 件) | DFT 挿入後のサンプルの回路と SDC | [`sample/dft/doc/isp_top_dft.md`](sample/dft/doc/isp_top_dft.md) の「根拠」 |
| [コレクションのコマンド (Intel)](https://www.intel.com/content/www/us/en/docs/programmable/683068/18-1/collection-commands.html) | `foreach_in_collection` などの動作 | `src/sdc.js`、`src/tcl.js` |
| [ECMA-376 (Office Open XML)](https://ecma-international.org/publications-and-standards/standards/ecma-376/) | PowerPoint、Excel、Word のファイルの構造、図形、線 | `src/office.js` |
| [Word の描画キャンバス (MS-ODRAWXML)](https://learn.microsoft.com/en-us/openspecs/office_standards/ms-odrawxml/20e2341a-dde5-4f5f-b2bb-b676eabe0cae)、[記述例](https://learn.microsoft.com/en-us/openspecs/office_standards/ms-odrawxml/42d8d27f-4406-46d0-8238-3e209656f85f)、[対応していないソフト向けの代わりの画像](https://msdn.microsoft.com/en-us/library/d0bd7eb0-80fe-40e6-8f78-49b88ebe0e15) | Word で図形と線を並べて置くための入れ物 | `src/office.js` WORD, docx() |
| [Excel の absoluteAnchor (Microsoft)](https://msdn.microsoft.com/en-us/library/cc841383%28v=office.14%29) | セルの幅によらず、図形と線を 1 つずつ決まった場所に置く書き方 | `src/office.js` xlsx() |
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
| `dist/` | 実行に必要なファイル。`rtlsch` (起動用)、rtlsch.py、rtlsch_tcl.py、rtlsch_flow.py、rtlsch_uvm.py、rtlsch_viewer.html、uvm-core.zip (UVM ライブラリ) |
| `src/` | rtlsch (起動用のシェルスクリプト)、rtlsch.py (抽出)、rtlsch_tcl.py (Tcl)、rtlsch_flow.py (段階の定義)、rtlsch_uvm.py (UVM の解釈)、core.js (接続、まとめ、文字の大きさ)、level.js (高さの計算)、layout.js (配置と配線)、hold.js (固定した図への線の追加)、tcl.js (Tcl)、find.js (名前の検索)、upf.js、sdc.js、weave.js (図への反映)、link.js (図と記述の対応)、text.js (記述タブ)、panes.js (電源と制約のタブ)、draw.js (描画データと SVG)、drawio.js、pdf.js、font.js (PDF の文字)、office.js (PowerPoint、Excel、Word)、pack.js (ZIP と画像の解像度)、export.js (出力の画面)、look.js (枠線と文字の指定)、keep.js (状態の保存)、bench.js (UVM)、stage.js (段階と、論理合成での扱い)、dft.js (テスト回路とテスト用の信号)、signals.js (信号の一覧)、ui.js、viewer.html |
| `sample/` | サンプル RTL、UPF (テストベンチ用の `testbench.upf` を含む)、SDC、filelist、ログ書式例、作成済みの HTML 5 つ (`soc_top_schematic.html`、`testbench_schematic.html`、`isp_top_stages.html`、`isp_top_dft.html`、`cell_examples.html`)、UVM 環境 (`project/`)、段階のサンプル (`flow/`。RTL、SDC、UPF、MMMC ファイル、定義ファイル、説明)、DFT 挿入後のサンプル (`dft/`。RTL、ネットリスト、ライブラリ、モードごとの SDC、定義ファイル、テストベンチ、説明)、標準セルと SRAM マクロの例 (`cells/`。RTL、モデル、ライブラリ、定義ファイル、SDC、テストベンチ)、DMA をまとめて色、枠線、文字を変えた表示設定 (`soc_top_view.json`)、各形式で出力した図 (`export/`)、規則の例 (`legacy_axi_ifdef.json`) |
| `doc/` | 標準セルと SRAM マクロの例 (`cells.md`)、SDC の例と書き方 (`sdc.md`)、テスト回路とテスト用の信号 (`dft.md`)、本書の図 (SVG と draw.io)、端子表、サンプルの DMA と PMU の説明と波形 |
| `tests/` | 試験。Node.js と `pip install playwright yowasp-yosys` が必要。test_states.py は Verilator 5 も使う。test_manual.py は、2 章のコマンドをすべて実行する。test_apps.py は numpy と Pillow が必要で、LibreOffice、Poppler、draw.io (環境変数 `DRAWIO` に実行ファイルを指定) のうち、あるもので確認する |
| `tools/` | build.py (src から dist を作成)、make_doc.js (doc の図と端子表を作成)、make_waves.py (doc の波形を作成)、make_sample.py (作成済み Schematic と `sample/export/` を作成)、make_font.py (font.js を作成)、make_uvm_pack.py (uvm-core.zip を作成) |

同梱している外部のものは 2 つです。`dist/uvm-core.zip` は Accellera の UVM 2020.3.1 のソースで、Apache License 2.0 (LICENSE.txt と NOTICE.txt を同梱) です。PDF の文字のために、DejaVu Sans Mono の ASCII と一部の記号だけを `src/font.js` に入れています。著作権表示とライセンス文も同じファイルにあります。
