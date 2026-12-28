# テスト回路とテスト用の信号 (DFT)

DFT (Design For Testability) で入れたテスト回路と、テストのための信号を、図でハイライトします。SDC、RTL、ライブラリ、つながりを見て自動で見つけ、1 つずつ理由を付けます。

![テスト回路に色を付けた図](../sample/dft/doc/isp_top_dft_marks.svg)

同梱サンプル `sample/dft` を、上の「DFT」を押して表示したものです。桃色がスキャンと共通の部分、茶色が JTAG、水色が BIST です。回路の説明は [`isp_top_dft.md`](../sample/dft/doc/isp_top_dft.md) にあります。

```sh
rtlsch -F sample/dft/sim/dft.f --top isp_top --flow sample/dft/isp_dft_flow.tcl -o out/dft.html
```

作成済みの HTML は `sample/isp_top_dft.html` です (「DFT」を押した状態で開きます)。DFT の設定や定義ファイルが無くても、RTL だけで使えます。SDC を渡すと、見つかるものが増えます。

## 画面の使い方

「図に反映」の「DFT」を押すと色が付き、もう一度押すと元に戻ります。押している間は、次の切り替えが出ます。

| 切り替え | 内容 |
|---|---|
| 色を付ける | テスト用の線と端子、テスト回路の枠に色を付ける。ほかはそのまま |
| ほかを薄く | テスト以外を薄くする |
| テストだけ | テスト以外の線、端子、ブロックを省く。省いたブロックの数は凡例に出る |
| スキャンと共通、JTAG、BIST | 種類ごとに出すか消すか |
| クロックとリセットも線にする | テスト用のクロックとリセットを、名前だけでなく線で描く |
| 候補も示す | テスト用かどうか決められないものも、点線で示す |

![テストだけを表示した図](dft_only.svg)

「テストだけ」で 2 階層まで開いた図です。編集用は `dft_only.drawio` です。

制御パネルの「DFT」タブには、見つけた信号と回路の一覧が、種類ごとに理由付きで出ます。

- 名前を押すと、図のその場所を示します。閉じた階層の中にあるときは、開いて示します
- 下線のある理由 (SDC) を押すと、SDC のその行を開きます
- 「外す」でテスト用から外し、候補の「テスト用」で加えます。線、端子、ブロックの右クリックでも指定できます。色も変えられます
- 「一覧を保存」で、信号、回路、候補の表を Markdown のファイルにします
- 図の出力 (PNG、PDF、PowerPoint、draw.io など) にも、色と名札が入ります

| 名札 | テスト回路の種類 | 定義ファイルの `-kind` |
|---|---|---|
| COMP | スキャン圧縮 (伸張、圧縮) | `compression` |
| OCC | テスト時のクロック制御 | `occ` |
| SFF | スキャン FF | `scan_ff` |
| TEST MUX | テスト用の切り替え | `mux` |
| WRAP | ラッパーセル (IEEE 1500 など) | `wrapper` |
| LOCKUP | ロックアップラッチ | `lockup` |
| JTAG | TAP、TDR、SIB など | `jtag` |
| BSCAN | バウンダリスキャン | `bscan` |
| BIST | BIST の制御 | `bist` |
| BIST IF | メモリと BIST の切り替え | `bist_interface` |
| TEST | そのほか | `other` |

## 何から見つけるか

| 手がかり | 見るもの | 渡し方 |
|---|---|---|
| [SDC](#sdc) | 通常動作とテストのモードでの違い | `--flow` の定義ファイルにモードごとの SDC を書く |
| [名前](#名前) | 信号、端子、モジュール、インスタンスの名前 | 要らない |
| [セルのピン](#セルのピン) | スキャン FF の `SI` と `SE`、クロックゲートのテスト用ピン | 定義ファイルの `library` で `.lib` を渡す。無いときはピンの名前から判断 |
| [つながり](#つながり) | テスト用の信号だけから作られる信号、行き先がテスト回路だけの信号など | 要らない |
| [DFT ツールの設定](#dft-ツールの設定) | `define_shift_enable`、`set_dft_signal` など | 定義ファイルの `source` でスクリプトを読む |
| [DFT 挿入前の RTL](#dft-挿入前の-rtl) | 挿入で増えた端子とブロック | `--dft-base` か、定義ファイルの `dft_base` |
| [自分で決める](#自分で決める) | 画面での指定と、定義ファイル | `dft_signal`、`dft_block`、`dft_ignore` |

```mermaid
flowchart TD
  A[信号とブロック] --> B{自分で決めた}
  B -->|テスト用| Y[ハイライト]
  B -->|違う| N[そのまま]
  B -->|決めていない| C{SDC のモードの違い、確かな名前、セルのピン、挿入前の RTL}
  C -->|当てはまる| Y
  C -->|1 つだけで、ほかの意味もある| K[候補]
  C -->|手がかりが無い| D{つながり}
  K --> D
  D -->|テスト用の信号だけから作られるか、行き先がテスト回路だけ| Y
  D -->|どちらでもない| E[候補は候補のまま、ほかはそのまま]
```

1 つ見つかると、そのつながりからまた次が見つかります。バスは 1 ビットずつ見るので、一部のビットだけがテスト用のときは、そのビットの線だけに色が付きます。

### SDC

モードの名前か、固定する端子の値から、SDC を通常動作とテストに分けて比べます。次のどれかに当てはまると、テスト用の信号です。

| 通常動作の SDC | テストの SDC | 判断 |
|---|---|---|
| `set_case_analysis 0` | 1 に固定するか、固定しない | テストモード、スキャンイネーブルなど |
| 固定しない | どれかのモードでだけ固定する | 候補。ほかの手がかりもあればテスト用 |
| クロックが無い | `create_clock` がある | テスト用のクロック |
| 入出力の遅延が無い | `set_input_delay`、`set_output_delay` がある | 候補。ほかの手がかりもあればテスト用 |

サンプルの `pad_mode` は、名前からはテスト用と分かりません。通常動作では 0 に固定し、スキャンのモードでは 1 に固定していることから分かります。

```tcl
# func_dft.sdc : pins of the test in the normal operation, after the DFT insertion
set_case_analysis 0 [get_ports {test_mode scan_en pad_mode}]
```

```tcl
set_case_analysis 1 [get_ports {test_mode pad_mode}]
```

画素の `s_axis_tlast` は、テストのときにスキャンデータの入力になりますが、通常動作でも使うので、色は付きません。通常動作だけ、またはテストだけの SDC しか無いときは、`set_case_analysis` のある端子を候補にします。

### 名前

`_` で区切った単語ごとに見ます。大文字と小文字は区別しません。`_i`、`_o`、`_ni` のような向きの印は除いて考えます。

| 種類 | 確かなもの (これだけでテスト用) | 候補 (ほかの意味もある) |
|---|---|---|
| テストモード | `test_mode` `scan_mode` `test_en` `dft_en` `DFTRSTDISABLE` `DFTRAMHOLD` `RSTBYPASS` `CGBYPASS` `iddq_mode` | `tm` `rst_bypass` |
| スキャンイネーブル | `scan_en` `scan_enable` `scan_shift` `test_se` `DFTSE` | `se` `shift_en` |
| スキャンデータ | `test_si` `test_so` `edt_channels_in` `scan_chain_out` | `scan_in` `scan_out` `scan_data` |
| テスト用クロック | `clk_test` `test_clk` `scan_clk` `edt_clock` | `shift_clk` |
| テスト用リセット | `scan_rst_n` `test_rst_n` `dft_rst_n` | |
| JTAG | `jtag_tck` `trst_n` `tdo_en` `capture_dr` `shift_dr` `update_dr` `ijtag_sel` | `tck` `tms` `tdi` `tdo` `update_ir` |
| BIST | `mbist_en` `bist_done` `MBISTREQ` `nMBISTRESET` `lbist_en` `bisr_reset` | |
| そのほか | `dft_out` `test_point_1` `edt_update` | `scan_line` `wrck` `occ_clk` |

| 種類 | 確かなモジュール名、インスタンス名 | 候補 |
|---|---|---|
| JTAG | `jtag_tap` `tap_ctrl` `DW_tap` `soc_tessent_sib_1` | `tap` `tdr` `sib` |
| BIST | `mbist_ctrl` `soc_tessent_mbist_c1_controller` `mbist_collar` | |
| スキャン圧縮 | `edt_top` `soc_tessent_edt_c1` `scan_compactor` `SCCOMP_DECOMPRESSOR` `misr_32` | `edt` `compactor` |
| クロック制御 | `occ_ctrl` `soc_tessent_occ_c1` `snps_clk_mux` `scan_clk_mux` | `occ` |
| そのほか | `dft_ctrl` `u_dft_mux` `test_wrapper` `lockup_latch` `wbr_cell` `bscan_cell` | `isp_top_dft` `scan_converter` |

- `dft` は、いつも Design For Testability と考えます。`dft` を含む信号名と、`dft` で始まるモジュール名は、最初からテスト用です。`isp_top_dft` のように後ろに付くモジュール名は、テスト回路の入った設計そのもののことが多いので、候補にします
- `tck`、`tms`、`tdi`、`tdo` は、2 つ以上そろうと JTAG と決めます。`scan_in` と `scan_out` は、両方あるか、スキャンイネーブルなどと一緒にあるときに決めます
- `test_pattern`、`test_image` のように、画像やデータを指す名前は、候補にもしません
- 候補は、別の種類の手がかりがもう 1 つあれば、テスト用になります

### セルのピン

ライブラリ (`.lib`) の `test_cell` にある `signal_type` と、`clock_gate_test_pin` を読みます。

```text
    test_cell () {
      ff (IQ, IQN) { clocked_on : "CK"; next_state : "D"; clear : "!RN"; }
      pin (CK) { direction : input; }
      pin (D)  { direction : input; }
      pin (SI) { direction : input;  signal_type : test_scan_in; }
      pin (SE) { direction : input;  signal_type : test_scan_enable; }
      pin (RN) { direction : input; }
      pin (Q)  { direction : output; function : "IQ"; signal_type : test_scan_out; }
    }
```

ライブラリが無いときは、`SI` と `SE` とクロックの 3 つを持つセルをスキャン FF、`SE` (か `TE`) とイネーブルとクロックを持つセルをクロックゲートと考えます。スキャン FF の `SI` につながる線に色が付くので、チェーンを順にたどれます。`Q` は通常動作でも使うため、色は付けません。

![スキャンチェーンだけを表示した図](dft_chain.svg)

`u_isp_csr` を最上位にして「テストだけ」にした図です。編集用は `dft_chain.drawio` です。

### つながり

| 見つけ方 | 例 | 結果 |
|---|---|---|
| テスト用の信号だけから作られる | `assign gate_open = scan_en\|bist_en;` | `gate_open` もテスト用 |
| テスト用のクロックで動く FF の出力 | `always_ff @( posedge clk_test )` | 出力もテスト用 |
| 行き先が、テスト回路とテスト用のピンだけ | `u_occ_ctrl` の出力 `clk_occ` | `clk_occ` もテスト用 |
| テスト用の信号で選ぶ | `assign mem_ce = t_en ? t_ce : ce;` | `t_ce` の側だけテスト用。出力の `mem_ce` は通常動作のまま |
| テスト回路の出力 | `u_mbist_ctrl` の `bist_addr` | テスト用 |
| 端子がすべて、または半分以上テスト用のブロック | `u_occ_ctrl` の中の同期化回路 | テスト回路 (名札 TEST、JTAG、BIST) |

通常動作の信号が通り抜けるブロック (BIST IF、OCC、TEST MUX、スキャン FF など) では、通り抜ける信号に色を付けません。

### DFT ツールの設定

定義ファイルの `source` で読んだスクリプトから、次のコマンドを拾います。ほかのコマンドは読み飛ばします。

| ツール | コマンド |
|---|---|
| Genus | `define_test_mode`、`define_shift_enable`、`define_test_signal -function`、`define_scan_chain -sdi -sdo`、`define_dft` (以前の書き方) |
| DFT Compiler | `set_dft_signal -type -port`、`set_scan_signal` |

```tcl
define_test_mode    -name test_mode -active high test_mode
define_test_mode    -name pad_mode  -active high pad_mode
define_shift_enable -name scan_en   -active high scan_en
```

クロックとリセットの指定は、通常動作のものを指していることが多いので、手がかりにしません。スキャンデータの端子 (`-sdi`、`ScanDataIn` など) は、通常動作と共用していることがあるため、候補にします。

### DFT 挿入前の RTL

挿入の前と後の RTL かネットリストを比べ、増えた端子とブロックをテスト用とします。

```sh
rtlsch -F sample/dft/sim/dft.f --top isp_top --dft-base "sample/flow/rtl -top isp_top" -o out/dft.html
```

- 値は、ファイル、フォルダ、filelist (`.f`) です。いくつも書くときや、`-top`、`+define+` を付けるときは、引用符で囲みます。定義ファイルには `dft_base ../flow/rtl -top isp_top` と書きます
- 同じ場所にあるブロックどうしを比べるので、ツールがモジュールの名前を変えていてもかまいません。元のトップの外側に、新しいトップができていてもかまいません
- 論理合成で RTL の論理がセルに変わったモジュールでは、端子だけを比べます。階層を無くしたブロックのセルは、増えたものに数えません
- 増えた信号は、それだけでは候補です。通常動作の信号が、切り替え回路を通るために別の名前になっただけのこともあるからです。切り替え回路の前後にある信号は、候補からも除きます

## 自分で決める

画面で決めたことは、状態の保存に入ります。「DFT」タブの最後に、定義ファイルに書く形でも出るので、写しておけば、次に作る HTML でも同じ扱いになります。

```tcl
# DFT 挿入前の RTL。挿入で増えたポートとブロックが分かる
dft_base ../flow/rtl -top isp_top

# 種類を決める。JTAG から設定する信号だが、働きはテストモードの選択
dft_signal fast_capture -kind mode -note {実速度キャプチャの選択}

# scan が別の意味で名前に入っている信号。先頭の # を外すと、候補の一覧から消える
# dft_ignore scan_col_q -module line_buf -note {ラスタ走査の列の番号}
```

| 書き方 | 内容 |
|---|---|
| `dft_signal 名前 ...` | テスト用の信号。`-kind` は `mode`、`scan_enable`、`scan_data`、`clock`、`reset`、`jtag`、`bist`、`other`。省くと名前から決める |
| `dft_block 名前 ...` | テスト回路のモジュール名かインスタンス名。`-kind` は名札の表のとおり |
| `dft_ignore 名前 ...` | テスト用ではないもの。信号にもブロックにも使える |
| `dft_base RTL ...` | DFT 挿入前の RTL。トップは `-top モジュール名`。省くと `--top` と同じで、それも無ければ、どこからも使われていないモジュール |

- 名前には `*` が使えます。`/` を含まない名前は、どこにあっても当てはまります。`/scan_en` はトップの信号、`u_a/u_b/net` はその場所の信号です。`-module モジュール名` を付けると、そのモジュールの中だけになります
- バスの一部は `{dbg[3:0]}` のように書きます
- `-note 説明` は理由の欄に出ます。`-stage {dft sta}` を付けるか、段階の中に書くと、その段階だけになります
- 自分で決めたことは、ほかの手がかりより優先します。`dft_ignore` で外すと、それだけを理由に見つかっていたものも外れます
- 書いた名前が設計に無いときは、「DFT」を押したときに個数を知らせ、「DFT」タブに名前と行番号を出します

## サンプルで見つかるもの

| もの | 主な理由 |
|---|---|
| `pad_mode` | SDC (通常動作 0、スキャン 1)、挿入前の RTL に無い、`define_test_mode` |
| `clk_test` | スキャンのモードにだけ `create_clock` がある |
| `tck`、`tms`、`tdi`、`trst_n` | 通常動作では 0 に固定、JTAG の名前がそろっている |
| `scan_en` | SDC、スキャン FF の `SE`、`define_shift_enable`、名前 |
| `fast_capture` | JTAG の設定レジスタの出力。種類は定義ファイルで「テストモード」にした |
| `chain_mask`、`testdata_so` | テスト回路の出力 |
| `u_clk_rst_ctrl/gate_open` | テスト用の信号だけから作られ、クロックゲートのテスト用ピンにだけ届く |
| `u_mbist_collar` ×2 | モジュール名。`bist_en` で切り替える |
| `u_isp_csr` の中の FF 13 個 | `.lib` の `test_cell` にあるスキャン FF |
| `scan_col_q` (候補) | 名前に `scan` がある。実際は画像を走査する列の番号なので、「違う」を押すか `dft_ignore` で外す |

`u_clk_rst_ctrl` のように、テスト用の端子が多くても、通常動作のクロックやリセットを作るブロックは、テスト回路としません。

## 制限

- 名前の規則は、よく使われる書き方に合わせたものです。社内だけの名前は、`dft_signal` と `dft_block` で足してください
- 構造体のフィールドは、フィールドの名前では見ません (つながりと SDC では、ビットごとに見ます)
- SDC の `set_case_analysis` は、値の違いだけを使います。固定値を回路に流して、使われない経路を消すことはしません
- スキャンチェーンの順番の一覧 (scanDEF の読み取りを含む) はありません。図でたどります
- Tessent のスクリプトと、UPF のテスト用の状態は読みません
- DFT ツールの設定と `.lib` は、資料にある書き方とサンプルで確かめました。Genus、DFT Compiler、Tessent の実際の出力では試していません

## 根拠

| 資料 | 内容 | 該当箇所 |
|---|---|---|
| [Liberty User Guide (2007.03)](https://people.eecs.berkeley.edu/~alanmi/publications/other/liberty07_03.pdf)、[liberty-db の仕様 (2020.09)](https://zao111222333.github.io/liberty-db/2020.09/reference_manual.html?field=null&bgn=103.19&end=103.24) | `test_cell` の中の `signal_type` (`test_scan_in`、`test_scan_enable` など) | `src/rtlsch_flow.py` の `Library.tests` |
| [Yosys の clockgate.lib](https://git.libre-chip.org/mirrors/yosys/commit/1e3f8cc630bc3573938753aae0b5346a7de4514f) | クロックゲートの `clock_gate_test_pin` | 同上 |
| [WikiChip: Scan flip-flop](https://en.wikichip.org/wiki/scan_flip-flop)、[Wikipedia: Scan chain](https://en.wikipedia.org/wiki/Scan_chain) | スキャン FF の `SI`、`SE` (`TE`) と、チェーンのつなぎ方 | `src/dft.js` の `PIN`、`testPins()` |
| [DFT Compiler の資料](https://www.scribd.com/document/523531453/10-1-1-114-6782) | 増えた端子の標準の名前 `test_si`、`test_so`、`test_se`、`test_sc` | `src/dft.js` の `SURE` |
| [Genus のスクリプト (University of Southampton)](https://git.soton.ac.uk/soclabs/nanosoc_tech/-/blob/705f57bc09c95c202814df8fdb442677b11ccac7/synthesis/genus.tcl)、[RTL Compiler の DFT の説明](https://pdfcoffee.com/rc-dft-guide-pdf-free.html)、[Genus の DFT コマンドの例](https://gitcode.csdn.net/6a0ae63c662f9a54cb7574cc.html) | `define_test_signal -function`、`define_dft`、`define_shift_enable`、`define_scan_chain` | `src/rtlsch_flow.py` の `USES`、`do_define_...` |
| [set_dft_signal の例](https://blog.csdn.net/zhuangdk/article/details/121147865)、[DFT の手順の例](https://vlsi-praveen.github.io/dft-blog/11_Practical_DFT_Flow.html) | `-view`、`-type`、`-port` | `do_set_dft_signal` |
| [TAP の端子 (Siemens)](https://blogs.sw.siemens.com/eda-support/2025/04/04/effortless-embedded-tap-controller-insertion-tessent-platform/)、[Tessent のモジュール名の例](https://blog.csdn.net/Tranquil_ovo/article/details/140655390) | `tck`、`tms`、`tdi`、`tdo`、`tdo_en`、`trst`。`設計名_tessent_sib` の形の名前 | `SURE`、`FAMILY`、`SURE_BLOCK` |
| [IEEE 1500 の端子 (Arm の資料)](https://documentation-service.arm.com/static/5ed10c45ca06a95ce53f8c4e) | `WRCK`、`WRSTN`、`WSI`、`WSO`、`ShiftWR` など | `FAMILY` |
| [Cortex-M3](https://www.manualslib.com/manual/521376/Arm-Cortex-M3.html?page=389)、[Cortex-A53](https://www.manualslib.com/manual/1016900/Arm-Cortex-A53-Mpcore.html?page=620)、[GIC-700T](https://support.arm.com/documentation/110018/0000/Signal-descriptions-for-GIC-700T/Common-control-signals) | `SE`、`RSTBYPASS`、`CGBYPASS`、`DFTSE`、`DFTRSTDISABLE`、`DFTRAMHOLD`、`MBISTREQ`、`nMBISTRESET` | `SURE` |
| [OpenTitan のトップ](https://opensecura.googlesource.com/3p/lowrisc/opentitan/+/fd39dc4d74ef66cdb086397e5583f241de937bba/util/topgen/templates/toplevel.sv.tpl) | `scan_rst_ni`、`scan_en_i`、`scanmode_i`、`jtag_tck_i` | `plain()`、`SURE` |

サンプルの回路の根拠は [`isp_top_dft.md`](../sample/dft/doc/isp_top_dft.md) に、SDC の書き方の根拠は [`sdc.md`](sdc.md) にあります。
