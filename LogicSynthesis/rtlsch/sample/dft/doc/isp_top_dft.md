# isp_top: DFT 挿入後のサンプル

`sample/flow` の画像処理回路に、テスト回路 (DFT: Design For Testability) を入れたものです。JTAG、SRAM の BIST、圧縮したスキャンチェーン、実速度のテストのためのクロック制御があり、rtlsch の「DFT」表示 ([`doc/dft.md`](../../../doc/dft.md)) を試せます。

```sh
rtlsch -F sample/dft/sim/dft.f --top isp_top --flow sample/dft/isp_dft_flow.tcl -o isp_top_dft.html
```

作成済みの HTML は `sample/isp_top_dft.html` で、「DFT」を押した状態で開きます。

## ブロック図

![DFT 挿入後の isp_top](isp_top_dft.svg)

クロックは緑、データは青、リセットと 1 bit の信号は黒、太い線は APB、AXI-Stream、JTAG です。「DFT」を押すと、次のようにテスト回路とテスト用の信号に色が付きます。

![テスト回路に色を付けた図](isp_top_dft_marks.svg)

桃色がスキャンと共通の部分、茶色が JTAG、水色が BIST です。どちらの図も rtlsch で作りました。編集用は `isp_top_dft.drawio` と `isp_top_dft_marks.drawio` です。

```mermaid
flowchart LR
  T[テスター] -->|JTAG| A[u_jtag_tap]
  A --> R[u_test_data_reg: テストの設定]
  R -->|開始と結果| B[u_mbist_ctrl]
  B --> C[u_mbist_collar x2] --> S[SRAM x2]
  R -->|実速度か低速か| O[u_occ_ctrl]
  T -->|clk_test| O
  P[PLL] --> O --> X[u_prim_clk_mux] --> F[スキャン FF]
  T -->|s_axis_tlast と共用| D[u_scan_decompressor] --> F
  F --> K[u_scan_compactor] -->|m_axis_tlast と共用| T
  R -->|チェーンを外す| K
```

## 挿入したもの

| ブロック | 働き | 図の名札 |
|---|---|---|
| `u_jtag_tap` | IEEE 1149.1 の TAP コントローラ。命令は 4 bit | JTAG |
| `u_test_data_reg` | JTAG から書くテストの設定と、BIST と PLL の状態の読み出し | JTAG |
| `u_mbist_ctrl` | SRAM 2 個を March C- で同時に調べる | BIST |
| `u_isp_core.u_line_buf.g_line[n].u_mbist_collar` | SRAM の入力を、通常動作と BIST で切り替える | BIST IF |
| `u_scan_decompressor` | 1 本の入力から、2 本のスキャンチェーンに値を作る | COMP |
| `u_scan_compactor` | 2 本のチェーンの出力を 1 本にまとめる。チェーンごとに外せる | COMP |
| `u_clk_rst_ctrl.u_occ_ctrl` | テストのときのクロック。シフトは低速、キャプチャは低速 1 発か PLL の 2 発 | OCC |
| `u_isp_csr` | 論理合成とスキャン挿入のあとのネットリスト。FF 13 個が、2 本のチェーン (7 個と 6 個) になっている | 中の FF に SFF |

元の RTL と同じファイルは `sample/flow/rtl` のものを使います。`rtl/` にあるのは、変わったファイルと増えたファイルだけです。スキャンチェーンがあるのは `u_isp_csr` だけで、ほかのブロックは RTL のままです。`EX_` で始まるセルは、このサンプルのために作った架空のものです (`lib/ex_scan.lib`)。

## 端子表

太字が、DFT 挿入で増えた端子です。中のブロックの端子表は [`isp_top_dft_ports.md`](isp_top_dft_ports.md) にあります。

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 |
|---|---|---|---|---|
| clk_ref | 入力 | クロック。25 MHz | 1 | 立上り |
| clk_test | 入力 | クロック。スキャン用、50 MHz | 1 | 立上り |
| rst_ext_n | 入力 | 非同期リセット | 1 | Low 有効 |
| test_mode | 入力 | テスト。クロックとリセットを外からのものに切り替える | 1 | High 有効 |
| scan_en | 入力 | テスト。スキャンシフト | 1 | High 有効 |
| s_apb_psel | 入力 | APB。選択 | 1 | High 有効 |
| s_apb_penable | 入力 | APB。アクセスフェーズ | 1 | High 有効 |
| s_apb_pwrite | 入力 | APB。1 が書き込み、0 が読み出し | 1 | High 有効 |
| s_apb_paddr | 入力 | APB。アドレス (バイト単位) | 12 | - |
| s_apb_pwdata | 入力 | APB。書き込むデータ | 32 | - |
| s_apb_prdata | 出力 | APB。読み出したデータ | 32 | - |
| s_apb_pready | 出力 | APB。常に 1 (待ちなし) | 1 | High 有効 |
| s_apb_pslverr | 出力 | APB。常に 0 (エラーなし) | 1 | High 有効 |
| s_axis_tvalid | 入力 | AXI-Stream。入力画素が有効 | 1 | High 有効 |
| s_axis_tready | 出力 | AXI-Stream。入力画素を受け取れる | 1 | High 有効 |
| s_axis_tdata | 入力 | AXI-Stream。入力画素 (8 bit × 3 色) | 24 | - |
| s_axis_tlast | 入力 | AXI-Stream。ラインの最後の画素。`pad_mode` が 1 のときは、スキャンデータの入力 (`edt_channels_in`) | 1 | High 有効 |
| m_axis_tvalid | 出力 | AXI-Stream。出力画素が有効 | 1 | High 有効 |
| m_axis_tready | 入力 | AXI-Stream。出力画素を受け取れる | 1 | High 有効 |
| m_axis_tdata | 出力 | AXI-Stream。出力画素 (8 bit × 3 色) | 24 | - |
| m_axis_tlast | 出力 | AXI-Stream。ラインの最後の画素。`pad_mode` が 1 のときは、スキャンデータの出力 (`edt_channels_out`) | 1 | High 有効 |
| **pad_mode** | 入力 | テスト。2 本の端子をスキャンデータに切り替える | 1 | High 有効 |
| **tck** | 入力 | JTAG のクロック。10 MHz | 1 | 立上り |
| **tms** | 入力 | JTAG。状態を進める | 1 | High 有効 |
| **trst_n** | 入力 | JTAG の非同期リセット | 1 | Low 有効 |
| **tdi** | 入力 | JTAG。データの入力 | 1 | High 有効 |
| **tdo** | 出力 | JTAG。データの出力。`tck` の立下りで変わる | 1 | High 有効 |
| **tdo_en** | 出力 | JTAG。`tdo` を外へ出す | 1 | High 有効 |

`test_mode`、`scan_en`、`clk_test` は、元の RTL にもある端子です。

## JTAG の命令と設定

| 命令 (4 bit) | つながるレジスタ | 内容 |
|---|---|---|
| `4'b0001` IDCODE | 32 bit | `32'h1D5F_A0ED` を読む。リセットのあとはこの命令 |
| `4'b1000` TESTDATA | 4 bit | テストの設定を書き、状態を読む (下の表) |
| そのほか | 1 bit | BYPASS |

| ビット | 書く値 | 読める値 |
|---|---|---|
| 0 | `mbist_run`: BIST を動かす | PLL が安定した |
| 1 | `fast_capture`: キャプチャに PLL のクロックを使う | BIST が終わった |
| 3:2 | `chain_mask`: まとめから外すチェーン | BIST で不良を見つけた SRAM |

## 波形

どれも、`sim/tb_isp_top_dft.sv` を Verilator で動かしたときの値です。値は、各サイクルの終わりのものです。

### JTAG から BIST を始める (`u_jtag_tap`、`u_test_data_reg`)

![JTAG から BIST を始める](isp_top_dft_wave.svg)

TESTDATA の命令のあとに、`4'b0001` を下のビットから入れます。同時に、それまでの状態が `tdo` に出ます (最初の 1 は、PLL が安定していること)。Update-DR で設定が切り替わり、`mbist_run` が 1 になります。

```wavedrom
{"signal":[
  {"name":"tck","wave":"p..........."}
 ,["端子", {"name":"tms","wave":"010....1.010"}, {"name":"tdi","wave":"0...10......"}, {"name":"tdo","wave":"0...10..1..."}, {"name":"tdo_en","wave":"0...1...0..."}]
 ,{"name":"state_q","wave":"=====...====","data":["Update-IR","Idle","SelDR","CapDR","ShiftDR","Exit1","UpdDR","Idle","SelDR"]}
 ,{"name":"shift_q","wave":"=...=====...","data":["4'b0000","4'b0001","4'b1000","4'b0100","4'b0010","4'b0001"]}
 ,{"name":"update_dr","wave":"0........10."}
 ,{"name":"mbist_run","wave":"0........1.."}
 ],"config":{"hscale":1.5}}
```

### BIST の読み書き (`u_mbist_ctrl`、`u_mbist_collar`)

![BIST の読み書き](isp_top_dft_wave2.svg)

March C- の最初の要素 (すべてに 0 を書く) が終わり、2 番目の要素 (0 を読んで 1 を書く) に移るところです。読んだ値は 1 サイクルあとに出るので、`check_q` が 1 のサイクルに、期待する値 `value_q` と比べます。

```wavedrom
{"signal":[
  {"name":"clk_sys","wave":"p.........."}
 ,{"name":"elem_q","wave":"=..=.......","data":["0","1"]}
 ,["BIST", {"name":"bist_ce","wave":"1.........."}, {"name":"bist_we","wave":"1..01010101"}, {"name":"bist_addr","wave":"====.=.=.=.","data":["1021","1022","1023","0","1","2","3"]}, {"name":"bist_wdata","wave":"=..=.......","data":["0x000000","0xffffff"]}]
 ,{"name":"mem_q[23:0]","wave":"=...=......","data":["0x0d18ab","0x000000"]}
 ,{"name":"check_q","wave":"0...1010101"}
 ,{"name":"value_q","wave":"0.........."}
 ,{"name":"fail","wave":"=..........","data":["2'b00"]}
 ],"config":{"hscale":1.5}}
```

### スキャンシフト (`u_scan_decompressor`、`u_isp_csr`、`u_scan_compactor`)

![スキャンシフト](isp_top_dft_wave3.svg)

最初のサイクルは、`scan_en` が 0 のキャプチャです。そのあと `scan_en` が 1 の間、`ring_q` がチェーンに入れる値を作り、FF の値が 1 つずつ隣へ移ります。`edt_channels_out` は、2 本のチェーンの出力の排他的論理和です。

```wavedrom
{"signal":[
  {"name":"clk_test","wave":"p............"}
 ,{"name":"scan_en","wave":"01..........."}
 ,{"name":"edt_channels_in","wave":"0101.010..1.0"}
 ,{"name":"ring_q","wave":"=============","data":["0x57","0x00","0x01","0x02","0x05","0x0b","0x16","0x2d","0x5a","0xb4","0x75","0xeb","0xca"]}
 ,["チェーン 0", {"name":"chain_in[0]","wave":"======..=====","data":["1","0","1","0","1","0","1","0","1","0","1"]}, {"name":"sync_q_0","wave":"1.01010..1010"}, {"name":"sync_q_1","wave":"01.01010..101"}, {"name":"filter_en","wave":"0.1.01010..10"}]
 ,{"name":"chain_out","wave":"=.==..=======","data":["2'b01","2'b11","2'b00","2'b11","2'b01","2'b00","2'b11","2'b00","2'b11","2'b10"]}
 ,{"name":"edt_channels_out","wave":"1.0....10...1"}
 ],"config":{"hscale":1.5}}
```

### 実速度のキャプチャ (`u_occ_ctrl`)

![実速度のキャプチャ](isp_top_dft_wave4.svg)

`scan_en` を 0 にして `clk_test` を 1 回入れると、PLL の側で同期化してから、`clk_o` に PLL のクロックが 2 発だけ出ます。1 発目で値が変わり、2 発目で受けるので、400 MHz の間隔で間に合うかが分かります。

```wavedrom
{"signal":[
  {"name":"clk_pll","wave":"p..........."}
 ,{"name":"clk_test","wave":"01...0......"}
 ,{"name":"scan_en","wave":"0..........."}
 ,{"name":"start_q","wave":"01.........."}
 ,{"name":"start_s","wave":"0..1........"}
 ,{"name":"step_q","wave":"=...===.....","data":["3'b000","3'b001","3'b011","3'b111"]}
 ,{"name":"fast_en","wave":"0...1.0....."}
 ,{"name":"clk_o","wave":"l....p.l...."}
 ],"config":{"hscale":1.5}}
```

画像は、上の WaveJSON から `tools/make_waves.py` で作った SVG です (GitHub でも表示されます)。

## モードと SDC

定義ファイル `isp_dft_flow.tcl` は、「DFT 挿入」と「STA」の 2 段階で、それぞれ 5 つのモードの SDC を読みます。SDC の本文と、そう書く理由は [`doc/sdc.md`](../../../doc/sdc.md) の「テストのモードを足す」にあります。

| モード | `test_mode` | `scan_en` | `pad_mode` | JTAG | クロック | 読むファイル (共通の `syn.sdc`、`signoff.sdc` は省略) |
|---|---|---|---|---|---|---|
| 通常動作 | 0 | 0 | 0 | リセットのまま | PLL 400 MHz | `sample/flow/sdc` の `clocks`、`io`、`exceptions` と `func_dft.sdc` |
| スキャンシフト | 1 | 1 | 1 | 10 MHz | `clk_test` 50 MHz | `jtag.sdc`、`scan_clock.sdc`、`scan_shift.sdc` |
| 低速キャプチャ | 1 | 0 | 1 | 10 MHz | `clk_test` 50 MHz | `jtag.sdc`、`scan_clock.sdc`、`scan_capture.sdc` |
| 実速度キャプチャ | 1 | 0 | 1 | 10 MHz | PLL 400 MHz | `jtag.sdc`、`clocks`、`exceptions`、`scan_fast.sdc` |
| SRAM の BIST | 0 | 0 | 0 | 10 MHz | PLL 400 MHz | `jtag.sdc`、`clocks`、`exceptions`、`mbist.sdc` |

`pad_mode` は、名前からはテスト用と分かりません。通常動作では 0、スキャンのモードでは 1 に固定してあることから、テスト用の信号だと分かります。

## 動かして確かめる

```console
$ cd sample/dft/sim
$ verilator --binary --timing --assert --timescale 1ns/1ps -CFLAGS -std=gnu++20 \
    --top tb_isp_top_dft -F dft.f ../model/ex_scan.v pll_ip.sv tb_isp_top_dft.sv
$ ./obj_dir/Vtb_isp_top_dft
picture: 630 checks, 0 errors
with JTAG and MBIST: 642 checks, 0 errors
all: 739 checks, 0 errors
```

Verilator 5.054 で確認しました。`--trace +define+DUMP` を付けると、GTKWave で開ける `isp_top_dft.vcd` ができます。Xcelium では、次のように実行できるはずです (こちらでは動かしていません)。

```sh
xrun -64bit -sv -timescale 1ns/1ps -F dft.f ../model/ex_scan.v pll_ip.sv tb_isp_top_dft.sv -top tb_isp_top_dft
```

確かめる内容: テスト回路を入れても画像の結果が変わらないこと、IDCODE と BYPASS、正常な SRAM の合格と、1 bit を固定した SRAM の検出 (片方ずつと両方)、伸張回路、2 本のチェーン、圧縮回路の値、低速 1 発と実速度 2 発のクロック。

`netlist/isp_csr.v` が、`scan_en` = 0 のときに元の `isp_csr.sv` と同じ動きをすることは、Yosys の `sat` (帰納法) でも確かめました。

## ファイル

| ファイル | 内容 |
|---|---|
| `isp_dft_flow.tcl` | 定義ファイル。モードごとの SDC、テスト回路の手がかり、モジュールの扱い |
| `genus/dft_setup.tcl` | DFT ツール (Genus) に渡す設定の一部。rtlsch は、テスト用の端子を指定するコマンドを読む |
| `rtl/` | 変わったファイルと増えたファイル |
| `netlist/isp_csr.v` | スキャン挿入後のネットリスト。`sample/flow/rtl/isp_csr.sv` を Yosys で `lib/ex_scan.lib` のセルに変え、FF をスキャン FF にしてつないだもの |
| `lib/ex_scan.lib`、`model/ex_scan.v` | セルのピンと機能、シミュレーション用のモデル |
| `sdc/` | この設計で増えた SDC。通常動作のものは `sample/flow/sdc` を使う |
| `sim/` | filelist、PLL のモデル、テストベンチ |
| `isp_dft_view.json` | 作成済みの HTML を、「DFT」を押した状態で開くための表示設定 (`--view` で渡す) |

## 根拠

| 資料 | 内容 | このサンプルの該当箇所 |
|---|---|---|
| [US 6032279 (IEEE 1149.1 の TAP の説明)](https://image-ppubs.uspto.gov/dirsearch-public/print/downloadPdf/6032279) | TAP コントローラは 16 状態 | `rtl/jtag_tap.sv` の `state_e` |
| [Microchip: March のアルゴリズム](https://onlinedocs.microchip.com/oxy/GUID-1BC922B5-0BDE-4D42-AC92-68359BB22BEC-en-US-1/GUID-81A68B22-3BC9-479D-A63A-DAD6B44A852F.html) | March C- の 6 つの要素と、読み書きの順 | `rtl/mbist_ctrl.sv` の `elem_q` |
| [Jin-Fu Li, RAM BIST の講義資料](https://www.ee.ncu.edu.tw/jfli/public_html/memtest/lecture/ch04.pdf) | BIST の制御と RAM の間に、切り替えの回路 (collar) を置く構成 | `rtl/mbist_collar.sv`、`rtl/line_buf.sv` |
| [DATE 2005: 実速度テストのクロック生成](https://www.arxiv.org/pdf/0710.4763) | テスターの遅いクロックでシフトし、キャプチャのパルスは内部の PLL で作る | `rtl/occ_ctrl.sv`、`sdc/scan_fast.sdc` |
| [US 9482719 (OCC の説明)](https://patents.google.com/patent/US9482719) | OCC は、キャプチャのときに必要な数のクロックだけを通す | `rtl/occ_ctrl.sv` の `step_q`、`fast_en` |
