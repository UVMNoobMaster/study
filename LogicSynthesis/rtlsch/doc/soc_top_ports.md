# soc_top 端子表

rtlsch の抽出結果から作成。信号仕様は、信号名から分かったものと、手動でまとめたもの (`dma_*` など) です。

## soc_top

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 |
|---|---|---|---|---|
| clk_ref | 入力 | クロック | 1 | 立上り |
| clk_aon | 入力 | クロック | 1 | 立上り |
| rst_ext_n | 入力 | リセット | 1 | Low 有効 |
| test_mode | 入力 | 制御 | 1 | High 有効 |
| eth_rx_axis_tvalid | 入力 | AXI-Stream | 2 | - |
| eth_rx_axis_tready | 出力 | AXI-Stream | 2 | - |
| eth_rx_axis_tdata | 入力 | AXI-Stream | 64 | - |
| eth_rx_axis_tlast | 入力 | AXI-Stream | 2 | - |
| pcie_txp | 出力 | Serial lanes | 4 | 差動 |
| pcie_txn | 出力 | Serial lanes | 4 | 差動 |
| pcie_rxp | 入力 | Serial lanes | 4 | 差動 |
| pcie_rxn | 入力 | Serial lanes | 4 | 差動 |
| uart_txd | 出力 | UART | 1 | High 有効 |
| uart_rxd | 入力 | UART | 1 | High 有効 |
| gpio_o | 出力 | GPIO | 8 | - |
| gpio_oe | 出力 | GPIO | 8 | - |
| gpio_i | 入力 | GPIO | 8 | - |

## u_clk_rst_gen (clk_rst_gen)

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 |
|---|---|---|---|---|
| clk_ref | 入力 | クロック | 1 | 立上り |
| clk_aon | 入力 | クロック | 1 | 立上り |
| rst_ext_n | 入力 | リセット | 1 | Low 有効 |
| test_mode | 入力 | 制御 | 1 | High 有効 |
| rst_req_cpu_n | 入力 | リセット | 1 | Low 有効 |
| rst_req_img_n | 入力 | リセット | 1 | Low 有効 |
| clk_sys | 出力 | クロック | 1 | 立上り |
| clk_per | 出力 | クロック | 1 | 立上り |
| rst_sys_n | 出力 | リセット | 1 | Low 有効 |
| rst_aon_n | 出力 | リセット | 1 | Low 有効 |
| rst_cpu_n | 出力 | リセット | 1 | Low 有効 |
| rst_img_n | 出力 | リセット | 1 | Low 有効 |

## u_pmu (pmu)

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 |
|---|---|---|---|---|
| clk | 入力 | クロック | 1 | 立上り |
| rst_n | 入力 | リセット | 1 | Low 有効 |
| wake_cpu | 入力 | データ | 3 | - |
| wake_img | 入力 | データ | 2 | - |
| cpu_qreqn | 出力 | Q-Channel | 1 | Low 有効 |
| cpu_qacceptn | 入力 | Q-Channel | 1 | Low 有効 |
| cpu_qdeny | 入力 | Q-Channel | 1 | High 有効 |
| cpu_qactive | 入力 | Q-Channel | 1 | High 有効 |
| img_qreqn | 出力 | Q-Channel | 1 | Low 有効 |
| img_qacceptn | 入力 | Q-Channel | 1 | Low 有効 |
| img_qdeny | 入力 | Q-Channel | 1 | High 有効 |
| img_qactive | 入力 | Q-Channel | 1 | High 有効 |
| pwr_on_cpu | 出力 | 制御 | 1 | High 有効 |
| pwr_on_img | 出力 | 制御 | 1 | High 有効 |
| isolate_cpu_ss | 出力 | 制御 | 1 | High 有効 |
| isolate_img_ss | 出力 | 制御 | 1 | High 有効 |
| save_img_ss | 出力 | 制御 | 1 | High 有効 |
| restore_img_ss | 出力 | 制御 | 1 | High 有効 |
| rst_req_cpu_n | 出力 | リセット | 1 | Low 有効 |
| rst_req_img_n | 出力 | リセット | 1 | Low 有効 |

## u_cpu_ss (cpu_ss)

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 |
|---|---|---|---|---|
| clk | 入力 | クロック | 1 | 立上り |
| rst_n | 入力 | リセット | 1 | Low 有効 |
| irq | 入力 | データ | 4 | - |
| qreqn | 入力 | Q-Channel | 1 | Low 有効 |
| qacceptn | 出力 | Q-Channel | 1 | Low 有効 |
| qdeny | 出力 | Q-Channel | 1 | High 有効 |
| qactive | 出力 | Q-Channel | 1 | High 有効 |
| m_axi_awvalid | 出力 | AXI | 1 | High 有効 |
| m_axi_awready | 入力 | AXI | 1 | High 有効 |
| m_axi_awaddr | 出力 | AXI | 32 | - |
| m_axi_awlen | 出力 | AXI | 8 | - |
| m_axi_wvalid | 出力 | AXI | 1 | High 有効 |
| m_axi_wready | 入力 | AXI | 1 | High 有効 |
| m_axi_wdata | 出力 | AXI | 32 | - |
| m_axi_wstrb | 出力 | AXI | 4 | - |
| m_axi_wlast | 出力 | AXI | 1 | High 有効 |
| m_axi_bvalid | 入力 | AXI | 1 | High 有効 |
| m_axi_bready | 出力 | AXI | 1 | High 有効 |
| m_axi_bresp | 入力 | AXI | 2 | - |
| m_axi_arvalid | 出力 | AXI | 1 | High 有効 |
| m_axi_arready | 入力 | AXI | 1 | High 有効 |
| m_axi_araddr | 出力 | AXI | 32 | - |
| m_axi_arlen | 出力 | AXI | 8 | - |
| m_axi_rvalid | 入力 | AXI | 1 | High 有効 |
| m_axi_rready | 出力 | AXI | 1 | High 有効 |
| m_axi_rdata | 入力 | AXI | 32 | - |
| m_axi_rresp | 入力 | AXI | 2 | - |
| m_axi_rlast | 入力 | AXI | 1 | High 有効 |

## u_legacy_dma (legacy_dma)

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 |
|---|---|---|---|---|
| clk | 入力 | クロック | 1 | 立上り |
| rst_n | 入力 | リセット | 1 | Low 有効 |
| wa_vld | 出力 | AXI | 1 | High 有効 |
| wa_rdy | 入力 | AXI | 1 | High 有効 |
| wa_adr | 出力 | AXI | 32 | - |
| wa_len | 出力 | AXI | 8 | - |
| wd_vld | 出力 | AXI | 1 | High 有効 |
| wd_rdy | 入力 | AXI | 1 | High 有効 |
| wd_dat | 出力 | AXI | 32 | - |
| wd_stb | 出力 | AXI | 4 | - |
| wd_lst | 出力 | AXI | 1 | High 有効 |
| wr_vld | 入力 | AXI | 1 | High 有効 |
| wr_rdy | 出力 | AXI | 1 | High 有効 |
| wr_rsp | 入力 | AXI | 2 | - |
| ra_vld | 出力 | AXI | 1 | High 有効 |
| ra_rdy | 入力 | AXI | 1 | High 有効 |
| ra_adr | 出力 | AXI | 32 | - |
| ra_len | 出力 | AXI | 8 | - |
| rd_vld | 入力 | AXI | 1 | High 有効 |
| rd_rdy | 出力 | AXI | 1 | High 有効 |
| rd_dat | 入力 | AXI | 32 | - |
| rd_rsp | 入力 | AXI | 2 | - |
| rd_lst | 入力 | AXI | 1 | High 有効 |

## u_noc_ss (noc_ss)

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 |
|---|---|---|---|---|
| clk | 入力 | クロック | 1 | 立上り |
| rst_n | 入力 | リセット | 1 | Low 有効 |
| s_axi_cpu_awvalid | 入力 | AXI | 1 | High 有効 |
| s_axi_cpu_awready | 出力 | AXI | 1 | High 有効 |
| s_axi_cpu_awaddr | 入力 | AXI | 32 | - |
| s_axi_cpu_awlen | 入力 | AXI | 8 | - |
| s_axi_cpu_wvalid | 入力 | AXI | 1 | High 有効 |
| s_axi_cpu_wready | 出力 | AXI | 1 | High 有効 |
| s_axi_cpu_wdata | 入力 | AXI | 32 | - |
| s_axi_cpu_wstrb | 入力 | AXI | 4 | - |
| s_axi_cpu_wlast | 入力 | AXI | 1 | High 有効 |
| s_axi_cpu_bvalid | 出力 | AXI | 1 | High 有効 |
| s_axi_cpu_bready | 入力 | AXI | 1 | High 有効 |
| s_axi_cpu_bresp | 出力 | AXI | 2 | - |
| s_axi_cpu_arvalid | 入力 | AXI | 1 | High 有効 |
| s_axi_cpu_arready | 出力 | AXI | 1 | High 有効 |
| s_axi_cpu_araddr | 入力 | AXI | 32 | - |
| s_axi_cpu_arlen | 入力 | AXI | 8 | - |
| s_axi_cpu_rvalid | 出力 | AXI | 1 | High 有効 |
| s_axi_cpu_rready | 入力 | AXI | 1 | High 有効 |
| s_axi_cpu_rdata | 出力 | AXI | 32 | - |
| s_axi_cpu_rresp | 出力 | AXI | 2 | - |
| s_axi_cpu_rlast | 出力 | AXI | 1 | High 有効 |
| dma_wa_vld | 入力 | AXI | 1 | High 有効 |
| dma_wa_rdy | 出力 | AXI | 1 | High 有効 |
| dma_wa_adr | 入力 | AXI | 32 | - |
| dma_wa_len | 入力 | AXI | 8 | - |
| dma_wd_vld | 入力 | AXI | 1 | High 有効 |
| dma_wd_rdy | 出力 | AXI | 1 | High 有効 |
| dma_wd_dat | 入力 | AXI | 32 | - |
| dma_wd_stb | 入力 | AXI | 4 | - |
| dma_wd_lst | 入力 | AXI | 1 | High 有効 |
| dma_wr_vld | 出力 | AXI | 1 | High 有効 |
| dma_wr_rdy | 入力 | AXI | 1 | High 有効 |
| dma_wr_rsp | 出力 | AXI | 2 | - |
| dma_ra_vld | 入力 | AXI | 1 | High 有効 |
| dma_ra_rdy | 出力 | AXI | 1 | High 有効 |
| dma_ra_adr | 入力 | AXI | 32 | - |
| dma_ra_len | 入力 | AXI | 8 | - |
| dma_rd_vld | 出力 | AXI | 1 | High 有効 |
| dma_rd_rdy | 入力 | AXI | 1 | High 有効 |
| dma_rd_dat | 出力 | AXI | 32 | - |
| dma_rd_rsp | 出力 | AXI | 2 | - |
| dma_rd_lst | 出力 | AXI | 1 | High 有効 |
| m_axi_sram_awvalid | 出力 | AXI | 1 | High 有効 |
| m_axi_sram_awready | 入力 | AXI | 1 | High 有効 |
| m_axi_sram_awaddr | 出力 | AXI | 32 | - |
| m_axi_sram_awlen | 出力 | AXI | 8 | - |
| m_axi_sram_wvalid | 出力 | AXI | 1 | High 有効 |
| m_axi_sram_wready | 入力 | AXI | 1 | High 有効 |
| m_axi_sram_wdata | 出力 | AXI | 32 | - |
| m_axi_sram_wstrb | 出力 | AXI | 4 | - |
| m_axi_sram_wlast | 出力 | AXI | 1 | High 有効 |
| m_axi_sram_bvalid | 入力 | AXI | 1 | High 有効 |
| m_axi_sram_bready | 出力 | AXI | 1 | High 有効 |
| m_axi_sram_bresp | 入力 | AXI | 2 | - |
| m_axi_sram_arvalid | 出力 | AXI | 1 | High 有効 |
| m_axi_sram_arready | 入力 | AXI | 1 | High 有効 |
| m_axi_sram_araddr | 出力 | AXI | 32 | - |
| m_axi_sram_arlen | 出力 | AXI | 8 | - |
| m_axi_sram_rvalid | 入力 | AXI | 1 | High 有効 |
| m_axi_sram_rready | 出力 | AXI | 1 | High 有効 |
| m_axi_sram_rdata | 入力 | AXI | 32 | - |
| m_axi_sram_rresp | 入力 | AXI | 2 | - |
| m_axi_sram_rlast | 入力 | AXI | 1 | High 有効 |
| m_apb_img_psel | 出力 | APB | 1 | High 有効 |
| m_apb_img_penable | 出力 | APB | 1 | High 有効 |
| m_apb_img_pwrite | 出力 | APB | 1 | High 有効 |
| m_apb_img_paddr | 出力 | APB | 12 | - |
| m_apb_img_pwdata | 出力 | APB | 32 | - |
| m_apb_img_prdata | 入力 | APB | 32 | - |
| m_apb_img_pready | 入力 | APB | 1 | High 有効 |
| m_apb_img_pslverr | 入力 | APB | 1 | High 有効 |
| m_apb_per_psel | 出力 | APB | 1 | High 有効 |
| m_apb_per_penable | 出力 | APB | 1 | High 有効 |
| m_apb_per_pwrite | 出力 | APB | 1 | High 有効 |
| m_apb_per_paddr | 出力 | APB | 12 | - |
| m_apb_per_pwdata | 出力 | APB | 32 | - |
| m_apb_per_prdata | 入力 | APB | 32 | - |
| m_apb_per_pready | 入力 | APB | 1 | High 有効 |
| m_apb_per_pslverr | 入力 | APB | 1 | High 有効 |

## u_axi_sram (axi_sram)

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 |
|---|---|---|---|---|
| clk | 入力 | クロック | 1 | 立上り |
| rst_n | 入力 | リセット | 1 | Low 有効 |
| s_axi_awvalid | 入力 | AXI | 1 | High 有効 |
| s_axi_awready | 出力 | AXI | 1 | High 有効 |
| s_axi_awaddr | 入力 | AXI | 32 | - |
| s_axi_awlen | 入力 | AXI | 8 | - |
| s_axi_wvalid | 入力 | AXI | 1 | High 有効 |
| s_axi_wready | 出力 | AXI | 1 | High 有効 |
| s_axi_wdata | 入力 | AXI | 32 | - |
| s_axi_wstrb | 入力 | AXI | 4 | - |
| s_axi_wlast | 入力 | AXI | 1 | High 有効 |
| s_axi_bvalid | 出力 | AXI | 1 | High 有効 |
| s_axi_bready | 入力 | AXI | 1 | High 有効 |
| s_axi_bresp | 出力 | AXI | 2 | - |
| s_axi_arvalid | 入力 | AXI | 1 | High 有効 |
| s_axi_arready | 出力 | AXI | 1 | High 有効 |
| s_axi_araddr | 入力 | AXI | 32 | - |
| s_axi_arlen | 入力 | AXI | 8 | - |
| s_axi_rvalid | 出力 | AXI | 1 | High 有効 |
| s_axi_rready | 入力 | AXI | 1 | High 有効 |
| s_axi_rdata | 出力 | AXI | 32 | - |
| s_axi_rresp | 出力 | AXI | 2 | - |
| s_axi_rlast | 出力 | AXI | 1 | High 有効 |

## u_img_ss (img_ss)

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 |
|---|---|---|---|---|
| clk | 入力 | クロック | 1 | 立上り |
| rst_n | 入力 | リセット | 1 | Low 有効 |
| qreqn | 入力 | Q-Channel | 1 | Low 有効 |
| qacceptn | 出力 | Q-Channel | 1 | Low 有効 |
| qdeny | 出力 | Q-Channel | 1 | High 有効 |
| qactive | 出力 | Q-Channel | 1 | High 有効 |
| s_apb_psel | 入力 | APB | 1 | High 有効 |
| s_apb_penable | 入力 | APB | 1 | High 有効 |
| s_apb_pwrite | 入力 | APB | 1 | High 有効 |
| s_apb_paddr | 入力 | APB | 12 | - |
| s_apb_pwdata | 入力 | APB | 32 | - |
| s_apb_prdata | 出力 | APB | 32 | - |
| s_apb_pready | 出力 | APB | 1 | High 有効 |
| s_apb_pslverr | 出力 | APB | 1 | High 有効 |
| rx_axis_tvalid | 入力 | AXI-Stream | 2 | - |
| rx_axis_tready | 出力 | AXI-Stream | 2 | - |
| rx_axis_tdata | 入力 | AXI-Stream | 64 | - |
| rx_axis_tlast | 入力 | AXI-Stream | 2 | - |
| tx_axis_tvalid | 出力 | AXI-Stream | 2 | - |
| tx_axis_tready | 入力 | AXI-Stream | 2 | - |
| tx_axis_tdata | 出力 | AXI-Stream | 64 | - |
| tx_axis_tlast | 出力 | AXI-Stream | 2 | - |

## u_periph_ss (periph_ss)

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 |
|---|---|---|---|---|
| clk | 入力 | クロック | 1 | 立上り |
| rst_n | 入力 | リセット | 1 | Low 有効 |
| s_apb_psel | 入力 | APB | 1 | High 有効 |
| s_apb_penable | 入力 | APB | 1 | High 有効 |
| s_apb_pwrite | 入力 | APB | 1 | High 有効 |
| s_apb_paddr | 入力 | APB | 12 | - |
| s_apb_pwdata | 入力 | APB | 32 | - |
| s_apb_prdata | 出力 | APB | 32 | - |
| s_apb_pready | 出力 | APB | 1 | High 有効 |
| s_apb_pslverr | 出力 | APB | 1 | High 有効 |
| uart_txd | 出力 | UART | 1 | High 有効 |
| uart_rxd | 入力 | UART | 1 | High 有効 |
| gpio_o | 出力 | GPIO | 8 | - |
| gpio_oe | 出力 | GPIO | 8 | - |
| gpio_i | 入力 | GPIO | 8 | - |
| irq | 出力 | 制御 | 1 | High 有効 |

## u_pcie_phy_ip (pcie_phy_ip)

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 |
|---|---|---|---|---|
| clk | 入力 | クロック | 1 | 立上り |
| rst_n | 入力 | リセット | 1 | Low 有効 |
| s_axis_tvalid | 入力 | AXI-Stream | 2 | - |
| s_axis_tready | 出力 | AXI-Stream | 2 | - |
| s_axis_tdata | 入力 | AXI-Stream | 64 | - |
| s_axis_tlast | 入力 | AXI-Stream | 2 | - |
| link_up | 出力 | 制御 | 1 | High 有効 |
| err | 出力 | 制御 | 1 | High 有効 |
| pcie_txp | 出力 | Serial lanes | 4 | 差動 |
| pcie_txn | 出力 | Serial lanes | 4 | 差動 |
| pcie_rxp | 入力 | Serial lanes | 4 | 差動 |
| pcie_rxn | 入力 | Serial lanes | 4 | 差動 |
