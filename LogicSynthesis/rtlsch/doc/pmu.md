# pmu: 電源を切り替えるサンプル

CPU (`u_cpu_ss`) と画像処理 (`u_img_ss`) の電源を、使っていない間だけ切る制御回路です。UPF の表示機能を試すために入れています。
中身は、1 ドメインを受け持つ `pmu_dom` が 2 つです。常時 ON の `VDD_AON` で動き、クロックは `clk_aon` (32.768 kHz) です。

![電源の供給。画像処理の電源を切った状態](soc_top_supply.svg)

上図は `sample/upf/soc_top.upf` から rtlsch で作った電源の図で、編集用は `soc_top_supply.drawio` です。

## 端子表

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 | つながる先 |
|---|---|---|---|---|---|
| clk | 入力 | クロック (`clk_aon`) | 1 | 立上り | `u_clk_rst_gen` |
| rst_n | 入力 | 非同期リセット (`rst_aon_n`) | 1 | Low 有効 | `u_clk_rst_gen` |
| wake_cpu | 入力 | CPU を起こす要求。割り込みの 3 本 | 3 | High 有効 | `u_periph_ss`、`u_pcie_phy_ip` |
| wake_img | 入力 | 画像処理を起こす要求。受信ストリームの TVALID | 2 | High 有効 | チップの端子 |
| cpu_qreqn / img_qreqn | 出力 | Q-Channel。停止の要求 | 1 | Low 有効 | 各ブロック |
| cpu_qacceptn / img_qacceptn | 入力 | Q-Channel。停止の受け入れ | 1 | Low 有効 | 各ブロック |
| cpu_qdeny / img_qdeny | 入力 | Q-Channel。停止の拒否 | 1 | High 有効 | 各ブロック |
| cpu_qactive / img_qactive | 入力 | Q-Channel。動作中 | 1 | High 有効 | 各ブロック |
| pwr_on_cpu / pwr_on_img | 出力 | パワースイッチの制御 | 1 | High で ON | UPF の `SW_CPU` / `SW_IMG` |
| isolate_cpu_ss / isolate_img_ss | 出力 | アイソレーションの制御 | 1 | High で固定 | UPF の `ISO_CPU` / `ISO_IMG`、`ISO_IMG_RDY` |
| save_img_ss | 出力 | FF の値をリテンションへ退避 | 1 | 立上り | UPF の `RET_IMG` |
| restore_img_ss | 出力 | 退避した値を FF へ復帰 | 1 | 立上り | UPF の `RET_IMG` |
| rst_req_cpu_n / rst_req_img_n | 出力 | ブロックのリセット要求 | 1 | Low 有効 | `u_clk_rst_gen` |

`pwr_on_*`、`isolate_*`、`save_*`、`restore_*` は、RTL の中には接続先がありません。スイッチやセルとのつながりは UPF にだけ書かれているため、rtlsch で「UPF」を押すと線が現れます。

## 状態

```mermaid
stateDiagram-v2
  [*] --> ST_START
  ST_START --> ST_RUN: 停止の受け入れが解けた
  ST_RUN --> ST_QREQ: 起こす要求がない時間が続いた
  ST_QREQ --> ST_ISO: 受け入れ
  ST_QREQ --> ST_DENIED: 拒否
  ST_DENIED --> ST_RUN
  ST_ISO --> ST_SAVE
  ST_SAVE --> ST_RESET
  ST_RESET --> ST_OFF
  ST_OFF --> ST_PWRUP: 起こす要求
  ST_PWRUP --> ST_RELEASE: 電源の安定待ち
  ST_RELEASE --> ST_RESTORE
  ST_RESTORE --> ST_DEISO
  ST_DEISO --> ST_START
```

| 状態 | pwr_on | isolate | save | restore | rst_req_n | qreqn |
|---|---|---|---|---|---|---|
| ST_START | 1 | 0 | 0 | 0 | 0 → 1 | 0 → 1 |
| ST_RUN | 1 | 0 | 0 | 0 | 1 | 1 |
| ST_QREQ | 1 | 0 | 0 | 0 | 1 | 0 |
| ST_DENIED | 1 | 0 | 0 | 0 | 1 | 1 |
| ST_ISO | 1 | 1 | 0 | 0 | 1 | 0 |
| ST_SAVE | 1 | 1 | 1 | 0 | 1 | 0 |
| ST_RESET | 1 | 1 | 0 | 0 | 0 | 0 |
| **ST_OFF** | **0** | 1 | 0 | 0 | 0 | 0 |
| ST_PWRUP | 1 | 1 | 0 | 0 | 0 | 0 |
| ST_RELEASE | 1 | 1 | 0 | 0 | 1 | 0 |
| ST_RESTORE | 1 | 1 | 0 | 1 | 1 | 0 |
| ST_DEISO | 1 | 0 | 0 | 0 | 1 | 0 |

ST_START の `0 → 1` のうち、`rst_req_n` が 0 なのはチップのリセット直後だけです。

この表と状態遷移は、rtlsch が RTL から抽出した結果です。rtlsch の「電源」タブで行を選ぶと、その状態の電源が図に出ます。乱数の入力で動かした Verilator の結果と一致することを、`tests/test_states.py` で確認しています。

## 画像処理の電源を切る

![電源を切る波形](pmu_wave.svg)

停止の要求を受け入れてもらう → 出力を固定する (`isolate_img_ss`) → 値を退避する (`save_img_ss`) → リセットする → 電源を切る、の順です。

```wavedrom
{"signal":[
  {"name":"clk (clk_aon)","wave":"p........."}
 ,{"name":"state_q (ST_*)","wave":"=.=..====.","data":["RUN","QREQ","ISO","SAVE","RESET","OFF"]}
 ,{"name":"wake","wave":"0........."}
 ,["Q-Channel", {"name":"img_qreqn","wave":"1.0......."}, {"name":"img_qacceptn","wave":"1..0......"}]
 ,["UPF", {"name":"isolate_img_ss","wave":"0....1...."}, {"name":"save_img_ss","wave":"0.....10.."}, {"name":"restore_img_ss","wave":"0........."}, {"name":"pwr_on_img","wave":"1.......0."}]
 ,{"name":"rst_req_img_n","wave":"1......0.."}
 ],"config":{"hscale":2}}
```

## 画像処理の電源を入れる

![電源を入れる波形](pmu_wave2.svg)

電源を入れて安定を待つ → リセットを解く → 値を戻す (`restore_img_ss`) → 出力の固定を解く → 停止の要求を解く、の順です。

```wavedrom
{"signal":[
  {"name":"clk (clk_aon)","wave":"p................"}
 ,{"name":"state_q (ST_*)","wave":"=...=....====..=.","data":["OFF","PWRUP","RELEASE","RESTORE","DEISO","START","RUN"]}
 ,{"name":"wake","wave":"01..............."}
 ,["Q-Channel", {"name":"img_qreqn","wave":"0...........1...."}, {"name":"img_qacceptn","wave":"0............1..."}]
 ,["UPF", {"name":"isolate_img_ss","wave":"1..........0....."}, {"name":"save_img_ss","wave":"0................"}, {"name":"restore_img_ss","wave":"0.........10....."}, {"name":"pwr_on_img","wave":"0...1............"}]
 ,{"name":"rst_req_img_n","wave":"0........1......."}
 ],"config":{"hscale":2}}
```

どちらも、Verilator で soc_top を動かしたときの波形です。画像は、この WaveJSON から `tools/make_waves.py` で作った SVG です (GitHub でも表示されます)。
