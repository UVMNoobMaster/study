# legacy_dma: 名前だけでは AXI と分からないサンプル

SRAM の前半 128 word を後半へ 1 word ずつコピーする DMA です。AXI manager ですが、信号名が社内独自の略号のため、rtlsch の自動判定ではまとまりません。手動でまとめる機能を試すために入れています。

`noc_ss` の `dma_*` と `axi_arb2` の `s1_*` も同じ略号です。`axi_arb2` は CPU と DMA の要求を 1 つずつ SRAM へ通します (CPU 優先)。

## 信号名の対応

| チャネル | 略号 | 後半の略号 → AXI の信号 |
|---|---|---|
| AW (書き込みアドレス) | `wa_` | `vld` → AWVALID、`rdy` → AWREADY、`adr` → AWADDR、`len` → AWLEN |
| W (書き込みデータ) | `wd_` | `vld` → WVALID、`rdy` → WREADY、`dat` → WDATA、`stb` → WSTRB、`lst` → WLAST |
| B (書き込み応答) | `wr_` | `vld` → BVALID、`rdy` → BREADY、`rsp` → BRESP |
| AR (読み出しアドレス) | `ra_` | `vld` → ARVALID、`rdy` → ARREADY、`adr` → ARADDR、`len` → ARLEN |
| R (読み出しデータ) | `rd_` | `vld` → RVALID、`rdy` → RREADY、`dat` → RDATA、`rsp` → RRESP、`lst` → RLAST |

## 1 word のコピー

![1 word のコピーの波形](legacy_dma_wave.svg)

Verilator で soc_top を動かしたときの、15 word 目です。`wa_vld` が 1 cycle 待つのは、`axi_arb2` が CPU の書き込みを処理しているためです。CPU と重ならない word は、待たずに進みます。

```wavedrom
{"signal":[
  {"name":"clk","wave":"p......."}
 ,{}
 ,["AR", {"name":"ra_vld","wave":"010....."}, {"name":"ra_rdy","wave":"1.01...."}, {"name":"ra_adr","wave":"=......=","data":["0x038","0x03c"]}]
 ,["R", {"name":"rd_vld","wave":"0.10...."}, {"name":"rd_rdy","wave":"0.10...."}, {"name":"rd_dat","wave":"x.=x....","data":["D"]}]
 ,["AW", {"name":"wa_vld","wave":"0..1.0.."}, {"name":"wa_rdy","wave":"10..10.."}, {"name":"wa_adr","wave":"=......=","data":["0x238","0x23c"]}]
 ,["W", {"name":"wd_vld","wave":"0....10."}, {"name":"wd_rdy","wave":"0....1.0"}, {"name":"wd_dat","wave":"x....=x.","data":["D"]}]
 ,["B", {"name":"wr_vld","wave":"0.....10"}, {"name":"wr_rdy","wave":"0.....10"}]
 ],"head":{"tick":0}}
```

上の画像は、この WaveJSON から `tools/make_waves.py` で作った SVG です (GitHub でも表示されます)。WaveDrom の画像サービスを使う場合は、公開してよい波形に限り `https://svg.wavedrom.com/{WaveJSON}` を画像の URL に指定します。
