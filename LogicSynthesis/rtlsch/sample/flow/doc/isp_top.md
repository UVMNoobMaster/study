# isp_top: 段階とモジュールの扱いを見るためのサンプル

AXI-Stream で受けた画像を、1 つ上のラインと重み付きで平均して出す、小さな画像処理回路です。論理合成で扱いの変わるモジュール (標準セルのラッパー、SRAM、PLL、合成しないもの) と、段階ごとに読む SDC と UPF をそろえてあります。

```sh
rtlsch sample/flow/rtl --flow sample/flow/isp_top_flow.tcl -o isp_top.html
```

作成済みの HTML は `sample/isp_top_stages.html` です。

## ブロック図

![isp_top のブロック図](isp_top.svg)

rtlsch で RTL と定義ファイルから作りました (段階は「P&R (CTS 前)」、2 階層)。編集用は `isp_top.drawio` です。クロックは緑、データは青、リセットと 1 bit の信号は黒、太い線は APB と AXI-Stream です。

| ブロック | 内容 | 論理合成での扱い |
|---|---|---|
| `u_clk_rst_ctrl` | クロックとリセット。テストのときは外からのクロックに切り替える | 合成する |
| `u_clk_rst_ctrl.u_pll_ip` | PLL。25 MHz から 400 MHz を作る | ハードマクロ。RTL は無い |
| `u_clk_rst_ctrl.u_prim_clk_mux` | クロックの切り替え | 標準セル `EX_CKMUX2_X4` のラッパー |
| `u_clk_rst_ctrl.u_prim_clk_gate` | `u_isp_core` へのクロックを止める | 標準セル `EX_ICG_X4` のラッパー |
| `u_clk_rst_ctrl.u_prim_sync2`、`u_isp_csr.u_prim_sync2` | 2 段の同期化 | 標準セル `EX_SYNC2_X1` のラッパー |
| `u_isp_csr` | APB のレジスタ | 合成する |
| `u_isp_core.u_line_buf` | 1 ライン前の画素を覚える。SRAM 2 個を交互に使う | 合成する |
| `u_isp_core.u_line_buf.g_line[n].u_sram_1rw_1024x24` | 1024 ワード × 24 bit の 1 ポート SRAM | ハードマクロ `EX_SRAM_1RW_1024X24` |
| `u_isp_core.u_vfilter` | 上のラインとの重み付き平均。`(画素 × (256 - coef) + 上の画素 × coef) / 256` | 合成する |
| `u_perf_monitor` | 画素と待ちの数を数える | 合成しない (シミュレーションと FPGA だけ) |
| `u_sva_axis_hold` | 出力が途中で取り下げられないことを確かめる SVA | 合成しない (`` `ifndef SYNTHESIS `` の中) |

`EX_` で始まるセルは、このサンプルのために作った架空のものです (`lib/`)。

## 端子表

`isp_top` の端子です。中のブロックの端子表は [`isp_top_ports.md`](isp_top_ports.md) にあります。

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
| s_axis_tlast | 入力 | AXI-Stream。ラインの最後の画素 | 1 | High 有効 |
| m_axis_tvalid | 出力 | AXI-Stream。出力画素が有効 | 1 | High 有効 |
| m_axis_tready | 入力 | AXI-Stream。出力画素を受け取れる | 1 | High 有効 |
| m_axis_tdata | 出力 | AXI-Stream。出力画素 (8 bit × 3 色) | 24 | - |
| m_axis_tlast | 出力 | AXI-Stream。ラインの最後の画素 | 1 | High 有効 |

## レジスタ

| アドレス | 名前 | ビット | 内容 | リセット後 |
|---|---|---|---|---|
| 0x0 | CTRL | 0 | フィルタを動かす (`filter_en`)。0 のときはクロックも止まる | 0 |
| 0x0 | CTRL | 1 | `u_isp_core` の出力を固定する (`isolate_isp_core`) | 1 |
| 0x0 | CTRL | 2 | `u_isp_core` の電源を入れる (`pwr_on_isp`) | 0 |
| 0x0 | CTRL | 3 | PLL が安定した (読み出しだけ) | 0 |
| 0x4 | COEF | 7:0 | 上のラインの重み。256 分のいくつかを書く | 64 |

## 波形

どれも、RTL を Verilator で動かしたときの値です (4 画素 × 3 ライン)。PLL は、入力をそのまま出す簡単なモデルに置き換えました。

### 電源とクロックを入れる (`u_isp_csr`、`u_prim_clk_gate`)

![電源とクロックを入れる](isp_top_wave.svg)

電源、出力の固定の解除、フィルタの開始の順に、CTRL へ 3 回書きます。`filter_en` が 1 になった次のサイクルから、`u_isp_core` にクロックが届きます。

```wavedrom
{"signal":[
  {"name":"clk_sys","wave":"p............"}
 ,["APB", {"name":"psel","wave":"01.01.01.0..."}, {"name":"penable","wave":"0.10.10.10..."}, {"name":"pwdata","wave":"x=.x=.x=.x...","data":["3'b110","3'b100","3'b101"]}]
 ,{"name":"pwr_on_isp","wave":"0..1........."}
 ,{"name":"isolate_isp_core","wave":"1.....0......"}
 ,{"name":"filter_en","wave":"0........1..."}
 ,{"name":"clk_filter","wave":"l.........p.."}
 ],"config":{"hscale":1.5}}
```

### 2 個の SRAM の使い分け (`u_line_buf`)

![2 個の SRAM の使い分け](isp_top_wave2.svg)

`we` は、いま書き込む SRAM を示します。書いていない方の SRAM から 1 つ上の画素を読み、入力の 1 サイクルあとに `out_data` と `above` をそろえて出します。最初のラインには上のラインが無いため、`above` は意味を持ちません。`stall` の間は止まります。

```wavedrom
{"signal":[
  {"name":"clk","wave":"p..........."}
 ,["入力", {"name":"in_valid","wave":"01.........."}, {"name":"in_data","wave":"x======.====","data":["0x00","0x10","0x20","0x30","0x40","0x50","0x60","0x70","0x80","0x90"]}, {"name":"in_last","wave":"0...10...10."}]
 ,{"name":"scan_col_q","wave":"=.=====.====","data":["0","1","2","3","0","1","2","3","0","1"]}
 ,{"name":"we","wave":"=....=....=.","data":["2'b01","2'b10","2'b01"]}
 ,{"name":"stall","wave":"0.....10...."}
 ,["出力", {"name":"out_valid","wave":"0.1........."}, {"name":"out_data","wave":"x.=====.====","data":["0x00","0x10","0x20","0x30","0x40","0x50","0x60","0x70","0x80"]}, {"name":"above","wave":"x.....=.====","data":["0x00","0x10","0x20","0x30","0x40"]}]
 ],"config":{"hscale":1.5}}
```

### 重み付き平均と待ち (`u_vfilter`)

![重み付き平均と待ち](isp_top_wave3.svg)

COEF は 64 です。たとえば画素 0x50 と上の画素 0x10 からは、(0x50 × 192 + 0x10 × 64) / 256 = 0x40 になります。`tready` が 0 の間は、出力を変えずに待ちます。

```wavedrom
{"signal":[
  {"name":"clk","wave":"p..........."}
 ,{"name":"pix","wave":"x.=====.====","data":["0x00","0x10","0x20","0x30","0x40","0x50","0x60","0x70","0x80"]}
 ,{"name":"above","wave":"x.....=.====","data":["0x00","0x10","0x20","0x30","0x40"]}
 ,["出力", {"name":"tvalid","wave":"0..1........"}, {"name":"tready","wave":"1.....01...."}, {"name":"tdata","wave":"x..====.====","data":["0x00","0x0c","0x18","0x24","0x30","0x40","0x50","0x60"]}, {"name":"tlast","wave":"0.....1.0..1"}]
 ],"config":{"hscale":1.5}}
```

画像は、上の WaveJSON から `tools/make_waves.py` で作った SVG です (GitHub でも表示されます)。

## 段階ごとに読むファイル

| ファイル | 内容 | 論理合成 | DFT 挿入 | P&R (CTS 前) | P&R (CTS 後) | STA |
|---|---|---|---|---|---|---|
| `clocks.sdc`、`io.sdc`、`exceptions.sdc`、`func.sdc` | 通常動作のクロック、入出力、例外、テスト用の端子の固定 | ○ | 通常動作 | 通常動作 | 通常動作 | 通常動作 |
| `scan.sdc` と `scan_shift.sdc` | スキャンシフトのクロックと固定値 | | シフト | シフト | シフト | シフト |
| `scan.sdc` と `scan_capture.sdc` | スキャンキャプチャのクロックと固定値、テスターとの入出力 | | キャプチャ | キャプチャ | キャプチャ | キャプチャ |
| `syn.sdc` | 理想クロック。遅延 0.50 ns、uncertainty (setup) 0.35 ns | ○ | ○ | | | |
| `pre_cts.sdc` | 理想クロック。遅延 0.50 ns、uncertainty 0.25 ns | | | ○ | | |
| `post_cts.sdc` | `set_propagated_clock`。仮想クロックの遅延 0.50 ns、uncertainty 0.12 ns | | | | ○ | |
| `signoff.sdc` | `set_propagated_clock`。仮想クロックの遅延 0.47 ns、uncertainty 0.08 ns、derate 4 % | | | | | ○ |
| `upf/isp_top.upf` | 電源ドメイン、アイソレーション、電源状態 | ○ | ○ | ○ (下のファイルから) | ○ (同) | ○ (同) |
| `upf/isp_top_impl.upf` | 電源の端子、ネット、スイッチ、電源状態の表 | | | ○ | ○ | ○ |

P&R の 2 つの段階は、Innovus の MMMC ファイル (`innovus/mmmc.tcl`、`innovus/post_cts.tcl`) から読みます。数値は、違いが分かるように決めた例です。SDC の中身と、そう書く理由は [`doc/sdc.md`](../../../doc/sdc.md) にあります。
