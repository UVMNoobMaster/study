# isp_top (DFT 挿入後) の端子表

rtlsch の抽出結果から作成しました。信号仕様と極性は、信号名から判断したものです。`isp_csr` はスキャン挿入後のネットリストで、`EX_` で始まるセルのうち RTL に無いものの向きは `sample/dft/lib` から読みました。説明は [`isp_top_dft.md`](isp_top_dft.md) にあります。

## isp_top

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 |
|---|---|---|---|---|
| clk_ref | 入力 | クロック | 1 | 立上り |
| clk_test | 入力 | クロック | 1 | 立上り |
| rst_ext_n | 入力 | リセット | 1 | Low 有効 |
| test_mode | 入力 | 制御 | 1 | High 有効 |
| scan_en | 入力 | 制御 | 1 | High 有効 |
| s_apb_psel | 入力 | APB | 1 | High 有効 |
| s_apb_penable | 入力 | APB | 1 | High 有効 |
| s_apb_pwrite | 入力 | APB | 1 | High 有効 |
| s_apb_paddr | 入力 | APB | 12 | - |
| s_apb_pwdata | 入力 | APB | 32 | - |
| s_apb_prdata | 出力 | APB | 32 | - |
| s_apb_pready | 出力 | APB | 1 | High 有効 |
| s_apb_pslverr | 出力 | APB | 1 | High 有効 |
| s_axis_tvalid | 入力 | AXI-Stream | 1 | High 有効 |
| s_axis_tready | 出力 | AXI-Stream | 1 | High 有効 |
| s_axis_tdata | 入力 | AXI-Stream | 24 | - |
| s_axis_tlast | 入力 | AXI-Stream | 1 | High 有効 |
| m_axis_tvalid | 出力 | AXI-Stream | 1 | High 有効 |
| m_axis_tready | 入力 | AXI-Stream | 1 | High 有効 |
| m_axis_tdata | 出力 | AXI-Stream | 24 | - |
| m_axis_tlast | 出力 | AXI-Stream | 1 | High 有効 |
| pad_mode | 入力 | 制御 | 1 | High 有効 |
| tck | 入力 | クロック | 1 | 立上り |
| tms | 入力 | JTAG | 1 | High 有効 |
| trst_n | 入力 | リセット | 1 | Low 有効 |
| tdi | 入力 | JTAG | 1 | High 有効 |
| tdo | 出力 | JTAG | 1 | High 有効 |
| tdo_en | 出力 | JTAG | 1 | High 有効 |

## clk_rst_ctrl

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 |
|---|---|---|---|---|
| clk_ref | 入力 | クロック | 1 | 立上り |
| clk_test | 入力 | クロック | 1 | 立上り |
| rst_ext_n | 入力 | リセット | 1 | Low 有効 |
| test_mode | 入力 | 制御 | 1 | High 有効 |
| scan_en | 入力 | 制御 | 1 | High 有効 |
| fast_capture | 入力 | 制御 | 1 | High 有効 |
| bist_en | 入力 | 制御 | 1 | High 有効 |
| filter_en | 入力 | 制御 | 1 | High 有効 |
| clk_sys | 出力 | クロック | 1 | 立上り |
| clk_filter | 出力 | クロック | 1 | 立上り |
| rst_sys_n | 出力 | リセット | 1 | Low 有効 |
| pll_lock | 出力 | 制御 | 1 | High 有効 |

## pll_ip

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 |
|---|---|---|---|---|
| clk_ref | 入力 | クロック | 1 | 立上り |
| rst_n | 入力 | リセット | 1 | Low 有効 |
| clk_out | 出力 | クロック | 1 | 立上り |
| lock | 出力 | 制御 | 1 | High 有効 |

## occ_ctrl

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 |
|---|---|---|---|---|
| clk_fast | 入力 | クロック | 1 | 立上り |
| clk_slow | 入力 | クロック | 1 | 立上り |
| rst_n | 入力 | リセット | 1 | Low 有効 |
| scan_en | 入力 | 制御 | 1 | High 有効 |
| fast_capture | 入力 | 制御 | 1 | High 有効 |
| clk_o | 出力 | クロック | 1 | 立上り |

## prim_sync2

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 |
|---|---|---|---|---|
| clk | 入力 | クロック | 1 | 立上り |
| rst_n | 入力 | リセット | 1 | Low 有効 |
| d | 入力 | 制御 | 1 | High 有効 |
| q | 出力 | 制御 | 1 | High 有効 |

## prim_clk_gate

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 |
|---|---|---|---|---|
| clk | 入力 | クロック | 1 | 立上り |
| en | 入力 | 制御 | 1 | High 有効 |
| scan_en | 入力 | 制御 | 1 | High 有効 |
| clk_o | 出力 | クロック | 1 | 立上り |

## prim_clk_mux

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 |
|---|---|---|---|---|
| clk0 | 入力 | クロック | 1 | 立上り |
| clk1 | 入力 | クロック | 1 | 立上り |
| sel | 入力 | 制御 | 1 | High 有効 |
| clk_o | 出力 | クロック | 1 | 立上り |

## isp_csr

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 |
|---|---|---|---|---|
| clk | 入力 | クロック | 1 | 立上り |
| rst_n | 入力 | リセット | 1 | Low 有効 |
| psel | 入力 | APB | 1 | High 有効 |
| penable | 入力 | APB | 1 | High 有効 |
| pwrite | 入力 | APB | 1 | High 有効 |
| paddr | 入力 | APB | 12 | - |
| pwdata | 入力 | APB | 32 | - |
| prdata | 出力 | APB | 32 | - |
| pready | 出力 | APB | 1 | High 有効 |
| pslverr | 出力 | APB | 1 | High 有効 |
| pll_lock | 入力 | 制御 | 1 | High 有効 |
| filter_en | 出力 | 制御 | 1 | High 有効 |
| isolate_isp_core | 出力 | 制御 | 1 | High 有効 |
| pwr_on_isp | 出力 | 制御 | 1 | High 有効 |
| coef | 出力 | データ | 8 | - |
| scan_en | 入力 | 制御 | 1 | High 有効 |
| scan_in | 入力 | データ | 2 | - |
| scan_out | 出力 | データ | 2 | - |

## EX_MUX2_X1

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 |
|---|---|---|---|---|
| A | 入力 | 制御 | 1 | High 有効 |
| B | 入力 | 制御 | 1 | High 有効 |
| S | 入力 | 制御 | 1 | High 有効 |
| Y | 出力 | 制御 | 1 | High 有効 |

## EX_AND2_X1

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 |
|---|---|---|---|---|
| A | 入力 | 制御 | 1 | High 有効 |
| B | 入力 | 制御 | 1 | High 有効 |
| Y | 出力 | 制御 | 1 | High 有効 |

## EX_NAND2_X1

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 |
|---|---|---|---|---|
| A | 入力 | 制御 | 1 | High 有効 |
| B | 入力 | 制御 | 1 | High 有効 |
| Y | 出力 | 制御 | 1 | High 有効 |

## EX_NOR2_X1

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 |
|---|---|---|---|---|
| A | 入力 | 制御 | 1 | High 有効 |
| B | 入力 | 制御 | 1 | High 有効 |
| Y | 出力 | 制御 | 1 | High 有効 |

## EX_SDFFRQ_X1

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 |
|---|---|---|---|---|
| CK | 入力 | クロック | 1 | 立上り |
| RN | 入力 | リセット | 1 | High 有効 |
| SE | 入力 | 制御 | 1 | High 有効 |
| SI | 入力 | 制御 | 1 | High 有効 |
| D | 入力 | 制御 | 1 | High 有効 |
| Q | 出力 | 制御 | 1 | High 有効 |

## EX_SDFFSQ_X1

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 |
|---|---|---|---|---|
| CK | 入力 | クロック | 1 | 立上り |
| SN | 入力 | リセット | 1 | High 有効 |
| SE | 入力 | 制御 | 1 | High 有効 |
| SI | 入力 | 制御 | 1 | High 有効 |
| D | 入力 | 制御 | 1 | High 有効 |
| Q | 出力 | 制御 | 1 | High 有効 |

## isp_core

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 |
|---|---|---|---|---|
| clk | 入力 | クロック | 1 | 立上り |
| rst_n | 入力 | リセット | 1 | Low 有効 |
| enable | 入力 | 制御 | 1 | High 有効 |
| coef | 入力 | データ | 8 | - |
| s_axis_tvalid | 入力 | AXI-Stream | 1 | High 有効 |
| s_axis_tready | 出力 | AXI-Stream | 1 | High 有効 |
| s_axis_tdata | 入力 | AXI-Stream | 24 | - |
| s_axis_tlast | 入力 | AXI-Stream | 1 | High 有効 |
| m_axis_tvalid | 出力 | AXI-Stream | 1 | High 有効 |
| m_axis_tready | 入力 | AXI-Stream | 1 | High 有効 |
| m_axis_tdata | 出力 | AXI-Stream | 24 | - |
| m_axis_tlast | 出力 | AXI-Stream | 1 | High 有効 |
| bist_en | 入力 | 制御 | 1 | High 有効 |
| bist_ce | 入力 | 制御 | 1 | High 有効 |
| bist_we | 入力 | 制御 | 1 | High 有効 |
| bist_addr | 入力 | データ | 10 | - |
| bist_wdata | 入力 | データ | 24 | - |
| bist_rdata | 出力 | データ | 48 | - |

## line_buf

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 |
|---|---|---|---|---|
| clk | 入力 | クロック | 1 | 立上り |
| rst_n | 入力 | リセット | 1 | Low 有効 |
| stall | 入力 | 制御 | 1 | High 有効 |
| in_valid | 入力 | 制御 | 1 | High 有効 |
| in_data | 入力 | データ | 24 | - |
| in_last | 入力 | 制御 | 1 | High 有効 |
| out_valid | 出力 | 制御 | 1 | High 有効 |
| out_last | 出力 | 制御 | 1 | High 有効 |
| out_data | 出力 | データ | 24 | - |
| above | 出力 | データ | 24 | - |
| t_en | 入力 | 制御 | 1 | High 有効 |
| t_ce | 入力 | 制御 | 1 | High 有効 |
| t_we | 入力 | 制御 | 1 | High 有効 |
| t_addr | 入力 | データ | 10 | - |
| t_wdata | 入力 | データ | 24 | - |
| t_rdata | 出力 | データ | 48 | - |

## mbist_collar

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 |
|---|---|---|---|---|
| t_en | 入力 | 制御 | 1 | High 有効 |
| t_ce | 入力 | 制御 | 1 | High 有効 |
| t_we | 入力 | 制御 | 1 | High 有効 |
| t_addr | 入力 | データ | 10 | - |
| t_wdata | 入力 | データ | 24 | - |
| ce | 入力 | 制御 | 1 | High 有効 |
| we | 入力 | 制御 | 1 | High 有効 |
| addr | 入力 | データ | 10 | - |
| wdata | 入力 | データ | 24 | - |
| mem_ce | 出力 | 制御 | 1 | High 有効 |
| mem_we | 出力 | 制御 | 1 | High 有効 |
| mem_addr | 出力 | データ | 10 | - |
| mem_wdata | 出力 | データ | 24 | - |

## sram_1rw_1024x24

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 |
|---|---|---|---|---|
| clk | 入力 | クロック | 1 | 立上り |
| ce | 入力 | 制御 | 1 | High 有効 |
| we | 入力 | 制御 | 1 | High 有効 |
| addr | 入力 | データ | 10 | - |
| wdata | 入力 | データ | 24 | - |
| rdata | 出力 | データ | 24 | - |

## vfilter

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 |
|---|---|---|---|---|
| clk | 入力 | クロック | 1 | 立上り |
| rst_n | 入力 | リセット | 1 | Low 有効 |
| stall | 出力 | 制御 | 1 | High 有効 |
| coef | 入力 | データ | 8 | - |
| in_valid | 入力 | 制御 | 1 | High 有効 |
| in_last | 入力 | 制御 | 1 | High 有効 |
| pix | 入力 | データ | 24 | - |
| above | 入力 | データ | 24 | - |
| m_axis_tvalid | 出力 | AXI-Stream | 1 | High 有効 |
| m_axis_tready | 入力 | AXI-Stream | 1 | High 有効 |
| m_axis_tdata | 出力 | AXI-Stream | 24 | - |
| m_axis_tlast | 出力 | AXI-Stream | 1 | High 有効 |

## perf_monitor

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 |
|---|---|---|---|---|
| clk | 入力 | クロック | 1 | 立上り |
| rst_n | 入力 | リセット | 1 | Low 有効 |
| tvalid | 入力 | AXI-Stream | 1 | High 有効 |
| tready | 入力 | AXI-Stream | 1 | High 有効 |

## jtag_tap

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 |
|---|---|---|---|---|
| tck | 入力 | クロック | 1 | 立上り |
| tms | 入力 | JTAG | 1 | High 有効 |
| trst_n | 入力 | リセット | 1 | Low 有効 |
| tdi | 入力 | JTAG | 1 | High 有効 |
| tdo | 出力 | JTAG | 1 | High 有効 |
| tdo_en | 出力 | JTAG | 1 | High 有効 |
| capture_dr | 出力 | 制御 | 1 | High 有効 |
| shift_dr | 出力 | 制御 | 1 | High 有効 |
| update_dr | 出力 | 制御 | 1 | High 有効 |
| sel_testdata | 出力 | 制御 | 1 | High 有効 |
| testdata_so | 入力 | 制御 | 1 | High 有効 |

## test_data_reg

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 |
|---|---|---|---|---|
| tck | 入力 | クロック | 1 | 立上り |
| trst_n | 入力 | リセット | 1 | Low 有効 |
| tdi | 入力 | 制御 | 1 | High 有効 |
| sel | 入力 | 制御 | 1 | High 有効 |
| capture_dr | 入力 | 制御 | 1 | High 有効 |
| shift_dr | 入力 | 制御 | 1 | High 有効 |
| update_dr | 入力 | 制御 | 1 | High 有効 |
| so | 出力 | 制御 | 1 | High 有効 |
| mbist_done | 入力 | 制御 | 1 | High 有効 |
| mbist_fail | 入力 | データ | 2 | - |
| pll_lock | 入力 | 制御 | 1 | High 有効 |
| mbist_run | 出力 | 制御 | 1 | High 有効 |
| fast_capture | 出力 | 制御 | 1 | High 有効 |
| chain_mask | 出力 | データ | 2 | - |

## mbist_ctrl

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 |
|---|---|---|---|---|
| clk | 入力 | クロック | 1 | 立上り |
| rst_n | 入力 | リセット | 1 | Low 有効 |
| run | 入力 | 制御 | 1 | High 有効 |
| done | 出力 | 制御 | 1 | High 有効 |
| fail | 出力 | データ | 2 | - |
| bist_en | 出力 | 制御 | 1 | High 有効 |
| bist_ce | 出力 | 制御 | 1 | High 有効 |
| bist_we | 出力 | 制御 | 1 | High 有効 |
| bist_addr | 出力 | データ | 10 | - |
| bist_wdata | 出力 | データ | 24 | - |
| mem_q | 入力 | データ | 48 | - |

## scan_decompressor

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 |
|---|---|---|---|---|
| clk | 入力 | クロック | 1 | 立上り |
| scan_en | 入力 | 制御 | 1 | High 有効 |
| channel_in | 入力 | 制御 | 1 | High 有効 |
| chain_in | 出力 | データ | 2 | - |

## scan_compactor

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 |
|---|---|---|---|---|
| chain_out | 入力 | データ | 2 | - |
| chain_mask | 入力 | データ | 2 | - |
| channel_out | 出力 | 制御 | 1 | High 有効 |

## sva_axis_hold

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 |
|---|---|---|---|---|
| clk | 入力 | クロック | 1 | 立上り |
| rst_n | 入力 | リセット | 1 | Low 有効 |
| disable_cond | 入力 | 制御 | 1 | High 有効 |
| tvalid | 入力 | AXI-Stream | 1 | High 有効 |
| tready | 入力 | AXI-Stream | 1 | High 有効 |
| tdata | 入力 | AXI-Stream | 24 | - |
