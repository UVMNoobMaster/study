# img_ss の UVM 検証環境

rtlsch の UVM 表示を試すためのサンプルです。飾りではなく、Verilator で実際に動きます。DUT は `design/ip/img_ss` で、説明は [img_ss.md](../../../design/ip/img_ss/doc/img_ss.md) にあります。

## 構成

![テストベンチの構成](testbench.svg)

rtlsch で RTL と UVM のソースから作りました (シナリオ `img_ss__crop`)。編集用は `testbench.drawio` です。緑が自作のコンポーネント、橙が VIP、紫が interface です。橙の線は virtual interface、紫の線は TLM、灰色の破線はシーケンサの参照です。

| コンポーネント | 役割 |
|---|---|
| `virtual_sequencer` | 各シーケンサの参照を持ち、シナリオ (virtual sequence) を実行する |
| `clk_rst_env` | VIP `clk_rst_vip`。クロックとリセットを作る |
| `apb_env` | VIP `apb_vip`。レジスタを設定し、読み戻す |
| `rx_env` | 入力画像 (`agent_0`、`agent_1`) と、期待値との比較 (`scoreboard_0`、`scoreboard_1`) |
| `tx_agent_0`、`tx_agent_1` | UVC `img_ss_uvc`。出力画像を受け取り、`scoreboard` へ渡す |
| `q_env` | Q-Channel で停止と再開を要求する |

`hw_top` は DUT と interface をつなぐだけの階層です。`tb_top` が `uvm_config_db` で `hw_top` の interface を各 agent に渡し、`run_test()` を呼びます。アサーションは `sva_wrap` を DUT に bind しています。

## 準備

| ツール | 確認した版 | 用途 |
|---|---|---|
| Verilator | 5.054 | シミュレーション。`pip install verilator` でも入る |
| UVM ライブラリ (Accellera) | 2020.3.1 | [accellera-official/uvm-core](https://github.com/accellera-official/uvm-core) |
| GCC、GNU make、Python 3 | - | 期待値モデルとスクリプト |

```sh
# プロジェクトのフォルダ (flow、design、verif のあるところ) で実行する
export UVM_HOME=/path/to/uvm-core          # 中に src/uvm_pkg.sv があるフォルダ
export PATH=$PWD/flow/makeflow/scripts:$PATH
```

Xcelium 用の設定 (`--tool xcelium`、`tcl/probe.tcl`) も入れてありますが、**Xcelium では動かしていません**。

## 実行

```sh
runsim -t img_ss__crop                          # シナリオを 1 つ
cd verif/project/sim/tests/img_ss__crop
runsim                                          # フォルダの名前からシナリオを決める
cd -
runregression -t img_ss__tracking.lst           # vm_testlist のリストを全部
```

| 書き方 | 内容 |
|---|---|
| `runsim -t NAME --no-waves` | 波形を出さない |
| `runsim -t NAME --tool xcelium` | Xcelium で実行する。`TOOL=xcelium` を環境変数に入れても同じ |
| `make -C verif/project/sim/bulid run SCENARIO=NAME` | スクリプトを使わずに実行する |
| `make -C verif/project/sim/bulid list` | シナリオの一覧 |
| `make -C verif/project/sim/bulid clean` | 作られたファイルを消す |

最初の 1 回だけ、コンパイルに 2 分ほどかかります (2 コアの環境)。結果は `sim/tests/<シナリオ名>/run_verilator/` の `run.log` と `waves.vcd` です。波形は `gtkwave waves.vcd` で開けます。

## シナリオ

| 名前 | 内容 |
|---|---|
| `img_ss__bypass` | そのまま通す |
| `img_ss__crop` | 列 4 から 19 を切り出す。受け側がときどき待たせる |
| `img_ss__scale` | 横幅を半分にする。factory の override で、レーン 1 の driver を遅いものに差し替える |
| `img_ss__lpi` | 画像のあとに Q-Channel で停止して再開する。シーケンスライブラリ (`img_ss_vseq_lib`) を使う |

画像の大きさ、フレーム数、切り出しの範囲は `sim/param/<シナリオ名>.ini` で決めます。1 シナリオを足すときは、`sim/tests/<シナリオ名>/<シナリオ名>.sv` と ini を作り、`sim/bulid/testbench.f`、`sim/sv/img_ss_pkg.sv`、`sim/vm_testlist/img_ss__tracking.lst` に名前を足します。

## 期待値

```mermaid
flowchart LR
  A[param の ini] --> C[refc.exe]
  B[input の raw 画像] --> C
  C --> D[exp/シナリオ名/exp_000.bin]
  D --> E[scoreboard]
  F[RTL の出力] --> E
  E --> G[run.log]
```

`refc.exe` は RTL と同じ計算をする C のモデル (`sim/refc/src/refc.c`) で、シミュレーションの前にシェルから呼び出します。`scoreboard` は 1 ラインの比較を始めるときに標準出力へ知らせ、一致しない画素があれば、サイクル、ライン、画素の位置と、RTL と期待値の両方の値を出します (`/` の後ろは tlast)。次は、期待値のファイルを 1 画素だけ書き換えて動かしたときの出力です。

```text
[COMPARE] start frame=0 line=0 cycle=35
[COMPARE] cycle=39 frame=0 line=0 pixel=1 RTL=0x00000505/0 expected=0x00000506/0
```

## rtlsch で見る

```sh
# テストベンチと DUT を 1 つの図にする
rtlsch -F verif/project/sim/bulid/design_rtl.f -F verif/project/sim/bulid/testbench.f -o testbench.html
# 実行した結果の topology とも照合する
rtlsch -F verif/project/sim/bulid/design_rtl.f -F verif/project/sim/bulid/testbench.f \
       --log verif/project/sim/tests/img_ss__crop/run_verilator/run.log -o testbench.html
```

## 決めごとと違うところ

virtual sequence を動かす `uvm_config_db # ( uvm_sequence_base )::set( this, "tb_env.virtual_sequencer.run_phase", "default_sequence", test_vseq );` は、`img_ss_test_vseq` の `body` ではなく、各シナリオの `build_phase` に書いています。`set()` の 1 つ目の引数は component でなければならず、シーケンスの中の `this` は渡せないためです。それに、`body` が動くのは `default_sequence` が選ばれた後です。使うかどうかを bit 型の変数で決める形は、そのまま `build_phase` に置きました。
`uvm_config_db` の引数は 4 つ (相手、場所、名前、値) なので、名前の `"default_sequence"` を足しています。
