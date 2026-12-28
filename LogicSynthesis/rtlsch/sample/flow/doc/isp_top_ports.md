# isp_top の端子表

rtlsch の抽出結果から作成しました。信号仕様と極性は、信号名から判断したものです。PLL の RTL は無いため、ビット幅は接続から分かったものです。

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

## clk_rst_ctrl

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 |
|---|---|---|---|---|
| clk_ref | 入力 | クロック | 1 | 立上り |
| clk_test | 入力 | クロック | 1 | 立上り |
| rst_ext_n | 入力 | リセット | 1 | Low 有効 |
| test_mode | 入力 | 制御 | 1 | High 有効 |
| scan_en | 入力 | 制御 | 1 | High 有効 |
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

## prim_clk_mux

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 |
|---|---|---|---|---|
| clk0 | 入力 | クロック | 1 | 立上り |
| clk1 | 入力 | クロック | 1 | 立上り |
| sel | 入力 | 制御 | 1 | High 有効 |
| clk_o | 出力 | クロック | 1 | 立上り |

## prim_clk_gate

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 |
|---|---|---|---|---|
| clk | 入力 | クロック | 1 | 立上り |
| en | 入力 | 制御 | 1 | High 有効 |
| scan_en | 入力 | 制御 | 1 | High 有効 |
| clk_o | 出力 | クロック | 1 | 立上り |

## prim_sync2

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 |
|---|---|---|---|---|
| clk | 入力 | クロック | 1 | 立上り |
| rst_n | 入力 | リセット | 1 | Low 有効 |
| d | 入力 | 制御 | 1 | High 有効 |
| q | 出力 | 制御 | 1 | High 有効 |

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

## sva_axis_hold

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 |
|---|---|---|---|---|
| clk | 入力 | クロック | 1 | 立上り |
| rst_n | 入力 | リセット | 1 | Low 有効 |
| disable_cond | 入力 | 制御 | 1 | High 有効 |
| tvalid | 入力 | AXI-Stream | 1 | High 有効 |
| tready | 入力 | AXI-Stream | 1 | High 有効 |
| tdata | 入力 | AXI-Stream | 24 | - |
