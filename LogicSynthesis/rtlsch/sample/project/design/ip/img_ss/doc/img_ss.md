# img_ss: 画像の切り出しと縮小

AXI-Stream で受けた画像から、指定した列だけを切り出し、必要なら横幅を半分にして出す回路です。同じ処理を 2 レーン並べてあります。設定は APB、停止の要求は Q-Channel で受けます。
rtlsch の UVM 表示を試すための DUT で、サンプル SoC (`sample/rtl`) の `img_ss` と同じ RTL です。

## ブロック図

![img_ss のブロック図](img_ss.svg)

rtlsch で RTL から作りました。編集用は `img_ss.drawio` です。クロックは緑、データは青、リセットと 1 bit の制御信号は黒、太い線は AXI-Stream などのインタフェースです。

| ブロック | 内容 |
|---|---|
| `u_lpi_dev` | Q-Channel の受け側。動作中でなければ停止を受け入れ、待っている画像があれば拒否する |
| `u_img_csr` | APB のレジスタ |
| `g_lane[n].u_img_crop` | 列の番号を数え、`COL_START` から `COL_END` までを通す |
| `g_lane[n].u_img_scale` | 隣り合う 2 画素を平均して 1 画素にする。出口に FIFO (8 段) がある |

## 端子表

`NUM_LANE` は 2、`DW` は 32 (パラメータ) です。

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 |
|---|---|---|---|---|
| clk | 入力 | クロック | 1 | 立上り |
| rst_n | 入力 | 非同期リセット | 1 | Low 有効 |
| qreqn | 入力 | Q-Channel。停止の要求 | 1 | Low 有効 |
| qacceptn | 出力 | Q-Channel。停止の受け入れ | 1 | Low 有効 |
| qdeny | 出力 | Q-Channel。停止の拒否 | 1 | High 有効 |
| qactive | 出力 | Q-Channel。動作中、または動作の要求 | 1 | High 有効 |
| s_apb_psel | 入力 | APB。選択 | 1 | High 有効 |
| s_apb_penable | 入力 | APB。アクセスフェーズ | 1 | High 有効 |
| s_apb_pwrite | 入力 | APB。1 が書き込み、0 が読み出し | 1 | High 有効 |
| s_apb_paddr | 入力 | APB。アドレス (バイト単位) | 12 | - |
| s_apb_pwdata | 入力 | APB。書き込むデータ | 32 | - |
| s_apb_prdata | 出力 | APB。読み出したデータ | 32 | - |
| s_apb_pready | 出力 | APB。常に 1 (待ちなし) | 1 | High 有効 |
| s_apb_pslverr | 出力 | APB。常に 0 (エラーなし) | 1 | High 有効 |
| rx_axis_tvalid | 入力 | AXI-Stream。入力画素が有効 | NUM_LANE | High 有効 |
| rx_axis_tready | 出力 | AXI-Stream。入力画素を受け取れる | NUM_LANE | High 有効 |
| rx_axis_tdata | 入力 | AXI-Stream。入力画素 | NUM_LANE × DW | - |
| rx_axis_tlast | 入力 | AXI-Stream。ラインの最後の画素 | NUM_LANE | High 有効 |
| tx_axis_tvalid | 出力 | AXI-Stream。出力画素が有効 | NUM_LANE | High 有効 |
| tx_axis_tready | 入力 | AXI-Stream。出力画素を受け取れる | NUM_LANE | High 有効 |
| tx_axis_tdata | 出力 | AXI-Stream。出力画素 | NUM_LANE × DW | - |
| tx_axis_tlast | 出力 | AXI-Stream。ラインの最後の画素 | NUM_LANE | High 有効 |

## レジスタ

| アドレス | 名前 | ビット | 内容 | リセット後 |
|---|---|---|---|---|
| 0x0 | CTRL | 0 | 切り出しを使う (`crop_en`) | 0 |
| 0x0 | CTRL | 1 | 縮小を使う (`scale_en`) | 0 |
| 0x4 | RANGE | 11:0 | 最初の列 (`col_start`) | 0 |
| 0x4 | RANGE | 23:12 | 最後の列 (`col_end`) | 0 |

## 波形

どれも、同梱の UVM 環境を Verilator で動かしたときの値です。

### レジスタの設定 (`u_img_csr`)

![レジスタの設定](img_ss_wave.svg)

RANGE に 0x013004 (列 4 から 19)、CTRL に 1 を書き、読み戻します。

```wavedrom
{"signal":[
  {"name":"clk","wave":"p.........."}
 ,["APB", {"name":"psel","wave":"01.......0."}, {"name":"penable","wave":"0.10101010."}, {"name":"pwrite","wave":"01...0....."}, {"name":"paddr","wave":"x=.=.=.=.x.","data":["0x4","0x0","0x4","0x0"]}, {"name":"pwdata","wave":"x=.=.x.....","data":["0x013004","0x1"]}, {"name":"prdata","wave":"x....=.=.x.","data":["0x013004","0x1"]}, {"name":"pready","wave":"1.........."}]
 ,["設定", {"name":"col_start","wave":"=..=.......","data":["0","4"]}, {"name":"col_end","wave":"=..=.......","data":["0","19"]}, {"name":"crop_en","wave":"0....1....."}]
 ],"config":{"hscale":1.5}}
```

### 切り出し (`g_lane[0].u_img_crop`)

![切り出し](img_ss_wave2.svg)

列 0 から 3 の画素は受け取って捨て、列 4 から出力します。

```wavedrom
{"signal":[
  {"name":"clk","wave":"p........."}
 ,["入力", {"name":"tvalid","wave":"01........"}, {"name":"tready","wave":"1........."}, {"name":"tdata","wave":"x=========","data":["0x000","0x101","0x202","0x303","0x404","0x505","0x606","0x707","0x808"]}]
 ,{"name":"col_q","wave":"=.========","data":["0","1","2","3","4","5","6","7","8"]}
 ,["出力", {"name":"tvalid","wave":"0....1...."}, {"name":"tready","wave":"1........."}, {"name":"tdata","wave":"x....=====","data":["0x404","0x505","0x606","0x707","0x808"]}]
 ],"config":{"hscale":1.5}}
```

### 縮小 (`g_lane[0].u_img_scale`)

![縮小](img_ss_wave3.svg)

2 画素が届くたびに平均を FIFO に入れ、次のサイクルに出力します。下位 1 bit は計算の前に捨てます。

```wavedrom
{"signal":[
  {"name":"clk","wave":"p........."}
 ,["入力", {"name":"tvalid","wave":"0101010101"}, {"name":"tready","wave":"1........."}, {"name":"tdata","wave":"x=x=x=x=x=","data":["0x000","0x101","0x202","0x303","0x404"]}]
 ,{"name":"fifo_wr","wave":"0..10..10."}
 ,["出力", {"name":"tvalid","wave":"0...10..10"}, {"name":"tready","wave":"1........."}, {"name":"tdata","wave":"x...=x..=x","data":["0x080","0x282"]}]
 ],"config":{"hscale":1.5}}
```

### 停止と再開 (`u_lpi_dev`)

![停止と再開](img_ss_wave4.svg)

`qreqn` が 0 になると、同期化に 2 サイクルかけてから、新しい転送を止めて (`lane_stop`)、停止を受け入れます (`qacceptn`)。`qreqn` が 1 に戻ると、3 サイクル後に再開します。

```wavedrom
{"signal":[
  {"name":"clk","wave":"p.........."}
 ,["Q-Channel", {"name":"qreqn","wave":"10...1....."}, {"name":"qacceptn","wave":"1...0...1.."}, {"name":"qdeny","wave":"0.........."}, {"name":"qactive","wave":"0........1."}]
 ,{"name":"lane_stop","wave":"0..1....0.."}
 ],"config":{"hscale":1.5}}
```

画像は、上の WaveJSON から `tools/make_waves.py` で作った SVG です (GitHub でも表示されます)。

## 電源

`../upf/design_rtl.upf` に電源ドメインを 1 つと、出力側のアイソレーション (`isolate_img_ss`)、レジスタのリテンションを書いています。シミュレーション用の `verif/project/sim/upf/testbench.upf` が、この UPF を `hw_top/u_img_ss` に読み込みます。
