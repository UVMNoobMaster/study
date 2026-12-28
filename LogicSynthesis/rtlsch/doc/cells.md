# 標準セルと SRAM マクロの例

論理合成で標準セルや SRAM マクロになる部分を、RTL にどう書き、rtlsch にどう伝えるかの例です。
RTL、セルの振る舞いモデル、ライブラリ、SDC、テストベンチは `sample/cells` にそろえてあり、そのまま動きます。`EX_` で始まるセルは、このサンプルのために作った架空のものです。

```sh
rtlsch sample/cells/rtl --flow sample/cells/cell_examples_flow.tcl -o out/cells.html
```

作成済みの HTML は `sample/cell_examples.html` です。

![標準セルと SRAM マクロの例](cells.svg)

rtlsch で RTL と定義ファイルから作りました (2 階層)。編集用は `cells.drawio`、端子表は [`cells_ports.md`](cells_ports.md) です。水色が標準セル (CELL)、桃色が SRAM マクロ (MACRO)、薄い黄が消さないセル (KEEP) です。

## 早見表

| 例 | RTL の書き方 | 定義ファイルに書くこと | 図での表示 |
|---|---|---|---|
| [1. クロックゲート](#1-クロックゲート-マクロで切り替える) | `` `ifdef `` でセルとモデルを切り替える | `stdcell clk_gate -cell EX_ICG_X4` | CELL |
| [2. クロックの切り替え](#2-クロックの切り替え-パラメータで切り替える) | パラメータでセルとモデルを切り替える | なし (ライブラリから判断) | CELL |
| [3. クロックバッファ](#3-クロックバッファ-いつもセルを置く) | いつもセルを置く | なし (同上) | CELL |
| [4. 同期化](#4-同期化-ビット数だけ並べる) | 同じセルをビット数だけ並べる | なし (同上) | CELL、`EX_SYNC2_X1 ×4` |
| [5. 予備のゲート](#5-予備のゲート-ラッパーを使わない) | ラッパーを使わず、直接置く | `keep EX_NAND2_X1` | KEEP |
| [6. SRAM](#6-sram-マクロ-1-個) | マクロ 1 個のラッパー | `macro sram_*` | MACRO |
| [7. 大きなメモリ](#7-大きなメモリ-マクロ-4-個) | SRAM 4 個と、まわりの論理 | なし | 合成するブロックの中に MACRO が 4 個 |
| [8. 小さなメモリ](#8-小さなメモリ-ff-のまま) | 配列のまま | なし | 名札なし。FF として合成する |
| [9. 指定を忘れた配列](#9-指定を忘れた配列) | 配列のまま (16,384 bit) | わざと書いていない | 「確認事項」に出る |

書かなくても分かるのは、`library` でライブラリを渡しているからです ([ライブラリ](#ライブラリ))。rtlsch は次の順に判断します。

```mermaid
flowchart TD
  A[RTL のモジュール] --> B{定義ファイルに名前がある}
  B -->|ある| C[書いてあるとおり]
  B -->|無い| D{ライブラリにある名前}
  D -->|ある| E[CELL か MACRO]
  D -->|無い| F{論理合成のときの中身}
  F -->|セルだけ| G[セルのラッパー: CELL か MACRO]
  F -->|ブロックごと無くなる| H[対象外]
  F -->|論理や FF がある| I[合成する]
  I -->|2048 bit 以上の配列| J[確認事項に出す]
```

## 標準セル

### 1. クロックゲート: マクロで切り替える

基本の形です。論理合成では `SYNTHESIS` を定義して標準セルを、RTL のシミュレーションでは下のモデルを使います。

```systemverilog
// clk_gate : clock gate. The synthesis takes the cell of the library, a
// simulation of the RTL the model below.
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

定義ファイル:

```tcl
stdcell clk_gate -cell EX_ICG_X4 -note {クロックゲート}
```

`-cell` (置き換わるセルの名前) と `-note` (説明) は、図でブロックを選んだときの詳細に出ます。どちらも省略できます。

![クロックゲートの波形](cells_wave.svg)

`en` がクロックの High の途中で変わっても、`clk_o` に細いパルスは出ません。次の立ち上がりから出て、止めるときも High の幅を保ちます。

```wavedrom
{"signal":[
  {"name":"clk","wave":"l.h.l.h.l.h.l.h.l.h.l.h.l.","period":0.5}
 ,{"name":"en","wave":"0......1...........0......","period":0.5}
 ,{"name":"clk_o","wave":"l.........h.l.h.l.h.l.....","period":0.5}
 ],"config":{"hscale":1}}
```

### 2. クロックの切り替え: パラメータで切り替える

パラメータの既定値をマクロで決めておくと、設計全体をまとめて切り替えられ、インスタンスごとに変えることもできます。

```systemverilog
// clk_mux : clock multiplexer. A parameter chooses between cell and model, and
// a macro sets its default for the whole design.
`ifndef USE_CELL_DEFAULT
`define USE_CELL_DEFAULT 0
`endif

module clk_mux #(
  parameter bit USE_CELL = `USE_CELL_DEFAULT
) (
  input  logic clk0
 ,input  logic clk1
 ,input  logic sel
 ,output logic clk_o
);

  if( USE_CELL ) begin : g_cell
    EX_CKMUX2_X4 u_ex_ckmux2_x4 (
      .I0(clk0)
     ,.I1(clk1)
     ,.S (sel)
     ,.Z (clk_o)
    );
  end else begin : g_model
    assign clk_o = sel ? clk1 : clk0;
  end

endmodule : clk_mux
```

定義ファイルに `define USE_CELL_DEFAULT=1` があると、論理合成のときの中身が `EX_CKMUX2_X4` だけになります。ライブラリにあるセルなので、`stdcell` を書かなくても CELL になります。

### 3. クロックバッファ: いつもセルを置く

```systemverilog
// clk_buf : clock buffer. It is always the cell of the library, so that a
// simulation needs the model of the cell, too (../model).
module clk_buf (
  input  logic clk
 ,output logic clk_o
);

  EX_CKBUF_X8 u_ex_ckbuf_x8 (
    .A(clk)
   ,.Y(clk_o)
  );

endmodule : clk_buf
```

RTL のシミュレーションでも、セルのモデル (`sample/cells/model/ex_stdcell.sv`) が必要です。`define` に関係なく、中身がライブラリのセルだけなので CELL になります。

### 4. 同期化: ビット数だけ並べる

```systemverilog
// sync_bits : synchronizer of two flip-flops, one cell for each bit
module sync_bits #(
  parameter int W = 4
) (
  input  logic         clk
 ,input  logic         rst_n
 ,input  logic [W-1:0] d
 ,output logic [W-1:0] q
);

  for( genvar i=0; i<W; i++ ) begin : g_bit
`ifdef SYNTHESIS
    EX_SYNC2_X1 u_ex_sync2_x1 (
      .CK (clk)
     ,.RDN(rst_n)
     ,.D  (d[i])
     ,.Q  (q[i])
    );
`else
    logic [1:0] sync_q;

    assign q[i] = sync_q[1];

    always_ff @( posedge clk or negedge rst_n ) begin
      if( !rst_n ) begin
        sync_q <= 2'b00;
      end else begin
        sync_q <= {sync_q[0], d[i]};
      end
    end
`endif
  end

endmodule : sync_bits
```

同じセルだけが並ぶときは、個数に関係なくラッパーとみなします。図の詳細には `EX_SYNC2_X1 ×4` と出ます。セルの種類が混ざるときは、4 個までをラッパーとみなします。ゲートのネットリストを読んだときに、全体が CELL にならないようにするためです。

![同期化の波形](cells_wave2.svg)

```wavedrom
{"signal":[
  {"name":"clk","wave":"p...."}
 ,{"name":"d[3:0]","wave":"==...","data":["4'h0","4'h5"]}
 ,{"name":"q[3:0]","wave":"=..=.","data":["4'h0","4'h5"]}
 ],"config":{"hscale":1.5}}
```

### 5. 予備のゲート: ラッパーを使わない

RTL にセルの名前を直接書いた例です。ECO のために置いておく、どこにもつながっていないゲートです。

```systemverilog
  EX_NAND2_X1 u_ex_nand2_x1_0 (
    .A(1'b0)
   ,.B(1'b0)
   ,.Y()
  );
```

定義ファイル:

```tcl
keep EX_NAND2_X1 -note {ECO のときに使う予備のゲート}
```

`keep` を書かなければ、ライブラリから判断して CELL になります。

## SRAM マクロ

### 6. SRAM: マクロ 1 個

メモリコンパイラで作ったマクロを、ラッパーに入れて使います。制御信号の極性の違い (`CEN` と `WEN` は Low 有効) は、ラッパーで吸収します。

```systemverilog
// sram_1rw_1024x32 : single port SRAM, 1024 words of 32 bits. The synthesis
// takes the macro of the memory compiler, a simulation of the RTL the array.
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

定義ファイル:

```tcl
macro sram_* -cell EX_SRAM_1RW_1024X32 -note {メモリコンパイラで作る}
```

`*` を使うと、`sram_1rw_1024x32`、`sram_1rw_512x64` のような名前をまとめて指定できます。MACRO は中身を開かずに表示し、中の配列を FF に数えません。

![SRAM の波形](cells_wave3.svg)

`ce` と `we` が 1 のサイクルに書き、`ce` が 1 で `we` が 0 のサイクルに読みます。読んだデータは次のサイクルに出て、次に読むまで変わりません。

```wavedrom
{"signal":[
  {"name":"clk","wave":"p......"}
 ,{"name":"ce","wave":"01...0."}
 ,{"name":"we","wave":"01.0..."}
 ,{"name":"addr","wave":"x====x.","data":["0x003","0x004","0x003","0x004"]}
 ,{"name":"wdata","wave":"x==x...","data":["0xD0","0xD1"]}
 ,{"name":"rdata","wave":"x...==.","data":["0xD0","0xD1"]}
 ],"config":{"hscale":1.5}}
```

### 7. 大きなメモリ: マクロ 4 個

深さと幅を広げるために、SRAM を 4 個使います。アドレスのデコードと出力の選択は合成する論理なので、`mem_2048x64` そのものは MACRO にせず、中の SRAM だけを MACRO にします。

```systemverilog
// mem_2048x64 : one memory of four macros: two banks, two halves of a word.
// The logic around the macros is synthesized.
module mem_2048x64 (
  input  logic        clk
 ,input  logic        rst_n
 ,input  logic        ce
 ,input  logic        we
 ,input  logic [10:0] addr
 ,input  logic [63:0] wdata
 ,output logic [63:0] rdata
);

  logic        bank_q;
  logic [1:0]  bank_ce;
  logic [63:0] bank_rdata [0:1];

  assign bank_ce = {ce&addr[10], ce&!addr[10]};
  assign rdata = bank_rdata[bank_q];

  for( genvar b=0; b<2; b++ ) begin : g_bank
    for( genvar h=0; h<2; h++ ) begin : g_half
      sram_1rw_1024x32 u_sram_1rw_1024x32 (
        .clk  (clk)
       ,.ce   (bank_ce[b])
       ,.we   (we)
       ,.addr (addr[9:0])
       ,.wdata(wdata[32*h+:32])
       ,.rdata(bank_rdata[b][32*h+:32])
      );
    end
  end

  // the bank of the last read is on the output
  always_ff @( posedge clk or negedge rst_n ) begin
    if( !rst_n ) begin
      bank_q <= 1'b0;
    end else if( ce&!we ) begin
      bank_q <= addr[10];
    end
  end

endmodule : mem_2048x64
```

![4 個のマクロを使うメモリの波形](cells_wave4.svg)

アドレス 0x003 はバンク 0、0x403 はバンク 1 です。`bank_ce` で片方だけを動かし、最後に読んだバンク (`bank_q`) を出力につなぎます。

```wavedrom
{"signal":[
  {"name":"clk","wave":"p......"}
 ,{"name":"ce","wave":"01...0."}
 ,{"name":"we","wave":"01.0..."}
 ,{"name":"addr","wave":"x====x.","data":["0x003","0x403","0x003","0x403"]}
 ,{"name":"bank_ce","wave":"======.","data":["2'b00","2'b01","2'b10","2'b01","2'b10","2'b00"]}
 ,{"name":"bank_q","wave":"0....1."}
 ,{"name":"rdata","wave":"x...==.","data":["0xC2","0xD3"]}
 ],"config":{"hscale":1.5}}
```

### 8. 小さなメモリ: FF のまま

512 bit (16 ワード × 32 bit) の配列です。マクロにするほど大きくないので、FF のまま合成します。定義ファイルには何も書きません。

```systemverilog
// reg_file_16x32 : small memory that stays flip-flops (512 bits)
module reg_file_16x32 (
  input  logic        clk
 ,input  logic        we
 ,input  logic [3:0]  waddr
 ,input  logic [31:0] wdata
 ,input  logic [3:0]  raddr
 ,output logic [31:0] rdata
);

  logic [31:0] mem_q [0:15];

  assign rdata = mem_q[raddr];

  always_ff @( posedge clk ) begin
    if( we ) begin
      mem_q[waddr] <= wdata;
    end
  end

endmodule : reg_file_16x32
```

### 9. 指定を忘れた配列

`rtl/trace_buf_512x32.sv` は 16,384 bit の配列ですが、定義ファイルにわざと書いていません。「段階」タブの「確認事項」に、次のように出ます。

```text
大きな配列が FF になります: trace_buf_512x32 の mem_q (16,384 bit)
SRAM にするなら、macro に加えてください
```

2,048 bit 以上の配列が対象です。SRAM に置き換えるなら、6 のようなラッパーを作り、`macro` に加えます。

## ライブラリ

定義ファイルの `library` に渡すと、どのモジュールがセルやマクロかを名前から判断します。ソースの無いセルでも、`.lib` と `.lef` からピンの向きが分かります。

| 種類 | 例 | 読み取ること |
|---|---|---|
| Liberty (`.lib`、`.lib.gz`) | `sample/cells/lib/ex_stdcell.lib`、`ex_sram.lib` | セルの名前とピンの向き。`is_macro_cell` か `memory` があればマクロ |
| LEF (`.lef`) | `sample/flow` と `sample/cells` には無い | 同上。`CLASS CORE` 以外 (`BLOCK` など) がマクロ |
| Verilog (`.v`) | 同上 | モジュールの名前。すべて標準セルとみなす |

ライブラリを渡せないときは、セルの名前の付け方で指定します。

```tcl
# 名前が EX_ で始まるものはすべて標準セル、そのうち SRAM はマクロ (後に書いた方が優先)
stdcell EX_*
macro   EX_SRAM_*
```

## 定義ファイルの全体

```tcl
# cell_examples_flow.tcl : 標準セルと SRAM マクロの指定の例
#
#   rtlsch sample/cells/rtl --flow sample/cells/cell_examples_flow.tcl -o cells.html
#
# 相対パスはこのファイルのフォルダから数えます。

# ---------------------------------------------------------------- 名前で指定する
# 標準セルのラッパー。-cell は置き換わるセルの名前、-note は説明で、どちらも省略できる
stdcell clk_gate -cell EX_ICG_X4 -note {クロックゲート}

# SRAM のラッパー。名前には * が使える
macro sram_* -cell EX_SRAM_1RW_1024X32 -note {メモリコンパイラで作る}

# 最適化で消されたくないセル
keep EX_NAND2_X1 -note {ECO のときに使う予備のゲート}

# ---------------------------------------------------------------- ライブラリから判断する
# clk_buf、clk_mux、sync_bits は、ここにあるセルのラッパーだと分かるので、書かなくてよい
library lib/*.lib

# 論理合成のときのマクロ。`ifdef の中のセルを読むために要る
define SYNTHESIS USE_CELL_DEFAULT=1

# ---------------------------------------------------------------- 段階と SDC
# 全段階で読む SDC。種類ごとに 4 つに分けてある
sdc sdc/global.sdc sdc/clock.sdc sdc/delay.sdc sdc/exception.sdc

# クロックツリーの前と後で変わる値だけを、段階ごとに足す
stage syn {論理合成} {
  tool Genus
  sdc  sdc/syn.sdc
}
stage sta {STA} {
  tool Tempus
  sdc  sdc/sta.sdc
}
```

最後の部分が、読む SDC の指定です。クロックゲート、クロックの切り替え、同期化、SRAM について SDC に何を書くか (書かなくてよいか) は、[`sdc.md`](sdc.md#標準セルと-sram) で説明しています。

## 自分の設計に使うとき

| 変えるところ | 書き方 |
|---|---|
| ラッパーの名前 | `stdcell {prim_clk_gate prim_clk_mux prim_sync*}` のように、並べるか `*` を使う |
| ライブラリの場所 | `library /path/to/stdcell_ss.lib.gz /path/to/sram/*.lib`。コーナーは 1 つでよい |
| 論理合成で定義するマクロ | `define SYNTHESIS USE_ASIC_CELL` のように並べる |
| 1 つのインスタンスだけ | `macro u_a/u_b`。トップの直下は `/u_a` |
| ある段階だけ | `stage syn { ... }` の中に書くか、`-stage syn` を付ける |

図で確かめる手順:

1. 「段階」タブの「モジュールの扱い」で、標準セルとマクロの一覧と個数を見る。押すと図で示す
2. 「確認事項」で、指定を忘れた配列と、ソースの無いモジュールを確かめる
3. 上の「`SYNTHESIS ...` の RTL」をチェックし、ラッパーの ＋ を押すと、中のセルが見える

## 動かして確かめる

テストベンチ (`sample/cells/sim/tb_cell_examples.sv`) は、すべての例を動かして期待値と比べ、GTKWave で開ける `cell_examples.vcd` を書きます。

```sh
cd sample/cells
# RTL のまま
verilator --binary --timing --trace -CFLAGS -std=gnu++20 --timescale 1ns/1ps --top-module tb_cell_examples \
          rtl/*.sv model/*.sv sim/*.sv
./obj_dir/Vtb_cell_examples
# 論理合成と同じマクロを定義し、セルとマクロのモデルを使う
verilator --binary --timing --trace -CFLAGS -std=gnu++20 --timescale 1ns/1ps --top-module tb_cell_examples \
          --Mdir obj_syn +define+SYNTHESIS +define+USE_CELL_DEFAULT=1 rtl/*.sv model/*.sv sim/*.sv
./obj_syn/Vtb_cell_examples
```

どちらも `cell_examples: 553 checks, 0 errors` と出ます (Verilator 5.020 と 5.054 で確認)。Xcelium では次の書き方になりますが、実行して確かめてはいません。

```console
$ xrun -64bit -sv -timescale 1ns/1ps -access +rwc -top tb_cell_examples rtl/*.sv model/*.sv sim/*.sv
```

## エビデンスと該当箇所

| エビデンス | 使った内容 | 該当箇所 |
|---|---|---|
| [tech_cells_generic (PULP Platform)](https://github.com/pulp-platform/tech_cells_generic) | クロックのセルは RTL に手で置くこと、テクノロジごとに差し替える層を薄くすること、シミュレーション用のモデルを別に持つこと | 1 から 6 のラッパー、`sample/cells/model/` |
| [Primitive library (OpenTitan)](https://opensecura.googlesource.com/3p/lowrisc/opentitan/+show/1e8879224f0cbc50d6d637f8e6bd4ec2aeeeba5c/hw/ip/prim/README.md) | パラメータと、その既定値を決めるマクロで実装を切り替えること、差し替えても端子は変えないこと | 2 の `clk_mux` |
| [Verilog の合成規格の提案書 (Accellera)](https://www.accellera.org/images/eda/vlog-synth/att-0314/01-D1_7_Section6_Proposal_20011206_markup.pdf) | 合成ツールが定義するマクロ `SYNTHESIS` | 1、4、6 の `` `ifdef `` |
| [Liberty の is_macro_cell (DVCon)](https://dvcon-proceedings.org/wp-content/uploads/addressing-the-challenges-of-generically-specifying-power-intent-with-multi-rail-macros_paper.pdf)、[Liberty の memory (liberty-db)](https://docs.rs/liberty-db/latest/src/liberty_db/cell/items.rs.html) | ライブラリのセルがマクロかどうかの見分け方 | `sample/cells/lib/ex_sram.lib`、`src/rtlsch_flow.py` Library |

画像は、上の WaveJSON から `tools/make_waves.py` で作った SVG です (GitHub でも表示されます)。
