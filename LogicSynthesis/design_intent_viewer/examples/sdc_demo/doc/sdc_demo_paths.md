| 始点 | 終点 | launch → capture | setup | hold | 決めた記述 |
|---|---|---|---|---|---|
| u_clkdiv/cnt_reg | u_clkdiv/cnt_reg | CLK_SYS → CLK_SYS | タイミング検証 5 ns | タイミング検証 0 ns | - |
| rst_n | u_clkdiv/cnt_reg | CLK_SYS → CLK_SYS | フォルスパス  | フォルスパス  | FP (exceptions.sdc:8) |
| u_clkdiv/clk_q_reg | u_clkdiv/clk_q_reg | CLK_SYS → CLK_SYS | タイミング検証 5 ns | タイミング検証 0 ns | - |
| u_clkdiv/cnt_reg | u_clkdiv/clk_q_reg | CLK_SYS → CLK_SYS | タイミング検証 5 ns | タイミング検証 0 ns | - |
| rst_n | u_clkdiv/clk_q_reg | CLK_SYS → CLK_SYS | フォルスパス  | フォルスパス  | FP (exceptions.sdc:8) |
| din_vld | u_core/mac_en_reg | CLK_SYS → CLK_SYS | タイミング検証 5 ns | タイミング検証 0 ns | - |
| u_core/mac_en_reg | u_core/mac_en_reg | CLK_SYS → CLK_SYS | タイミング検証 5 ns | タイミング検証 0 ns | - |
| rst_n | u_core/mac_en_reg | CLK_SYS → CLK_SYS | フォルスパス  | フォルスパス  | FP (exceptions.sdc:8) |
| u_sync2/ff_reg | u_core/tgl_q_reg | CLK_SYS → CLK_SYS | タイミング検証 5 ns | タイミング検証 0 ns | - |
| rst_n | u_core/tgl_q_reg | CLK_SYS → CLK_SYS | フォルスパス  | フォルスパス  | FP (exceptions.sdc:8) |
| u_core/tgl_q_reg | u_core/rx_q_reg | CLK_SYS → CLK_SYS | タイミング検証 5 ns | タイミング検証 0 ns | - |
| u_rx_if/rx_data_reg | u_core/rx_q_reg | CLK_EXT → CLK_SYS | クロックグループで切断  | クロックグループで切断  | set_clock_groups ASYNC_EXT (clocks.sdc:29) |
| u_sync2/ff_reg | u_core/rx_q_reg | CLK_SYS → CLK_SYS | タイミング検証 5 ns | タイミング検証 0 ns | - |
| rst_n | u_core/rx_q_reg | CLK_SYS → CLK_SYS | フォルスパス  | フォルスパス  | FP (exceptions.sdc:8) |
| u_core/mac_en_reg | u_core/dout_q_reg | CLK_SYS → CLK_SYS | タイミング検証 5 ns | タイミング検証 0 ns | - |
| u_core/u_mac/acc_reg | u_core/dout_q_reg | CLK_SYS → CLK_SYS | タイミング検証 5 ns | タイミング検証 0 ns | - |
| rst_n | u_core/dout_q_reg | CLK_SYS → CLK_SYS | フォルスパス  | フォルスパス  | FP (exceptions.sdc:8) |
| u_core/mac_en_reg | u_core/vld_q_reg | CLK_SYS → CLK_SYS | タイミング検証 5 ns | タイミング検証 0 ns | - |
| rst_n | u_core/vld_q_reg | CLK_SYS → CLK_SYS | フォルスパス  | フォルスパス  | FP (exceptions.sdc:8) |
| din | u_core/u_mac/acc_reg | CLK_SYS → CLK_SYS | マルチサイクル 10 ns | マルチサイクル 0 ns | MCP 2 (exceptions.sdc:13) |
| u_core/mac_en_reg | u_core/u_mac/acc_reg | CLK_SYS → CLK_SYS | マルチサイクル 10 ns | マルチサイクル 0 ns | MCP 2 (exceptions.sdc:13) |
| u_core/rx_q_reg | u_core/u_mac/acc_reg | CLK_SYS → CLK_SYS | マルチサイクル 10 ns | マルチサイクル 0 ns | MCP 2 (exceptions.sdc:13) |
| u_core/u_mac/acc_reg | u_core/u_mac/acc_reg | CLK_SYS → CLK_SYS | マルチサイクル 10 ns | マルチサイクル 0 ns | MCP 2 (exceptions.sdc:13) |
| rst_n | u_core/u_mac/acc_reg | CLK_SYS → CLK_SYS | フォルスパス  | フォルスパス  | FP (exceptions.sdc:8) |
| cfg_mode | u_slow_ctrl/coef_q_reg | CLK_SYS → CLK_DIV2 | フォルスパス  | フォルスパス  | FP (exceptions.sdc:9) |
| u_core/u_mac/acc_reg | u_slow_ctrl/coef_q_reg | CLK_SYS → CLK_DIV2 | マルチサイクル 10 ns | タイミング検証 5 ns | MCP 2 (exceptions.sdc:17) |
| rst_n | u_slow_ctrl/coef_q_reg | CLK_SYS → CLK_DIV2 | フォルスパス  | フォルスパス  | FP (exceptions.sdc:8) |
| u_slow_ctrl/coef_q_reg | u_slow_ctrl/slow_out_reg | CLK_DIV2 → CLK_DIV2 | タイミング検証 10 ns | タイミング検証 0 ns | - |
| u_slow_ctrl/slow_out_reg | u_slow_ctrl/slow_out_reg | CLK_DIV2 → CLK_DIV2 | タイミング検証 10 ns | タイミング検証 0 ns | - |
| rst_n | u_slow_ctrl/slow_out_reg | CLK_SYS → CLK_DIV2 | フォルスパス  | フォルスパス  | FP (exceptions.sdc:8) |
| ext_din | u_rx_if/rx_data_reg | CLK_EXT → CLK_EXT | タイミング検証 30 ns | タイミング検証 0 ns | - |
| ext_vld | u_rx_if/rx_data_reg | CLK_EXT → CLK_EXT | タイミング検証 30 ns | タイミング検証 0 ns | - |
| rst_n | u_rx_if/rx_data_reg | CLK_SYS → CLK_EXT | クロックグループで切断  | クロックグループで切断  | set_clock_groups ASYNC_EXT (clocks.sdc:29) |
| ext_vld | u_rx_if/rx_tgl_reg | CLK_EXT → CLK_EXT | タイミング検証 30 ns | タイミング検証 0 ns | - |
| u_rx_if/rx_tgl_reg | u_rx_if/rx_tgl_reg | CLK_EXT → CLK_EXT | タイミング検証 30 ns | タイミング検証 0 ns | - |
| rst_n | u_rx_if/rx_tgl_reg | CLK_SYS → CLK_EXT | クロックグループで切断  | クロックグループで切断  | set_clock_groups ASYNC_EXT (clocks.sdc:29) |
| ext_vld | u_rx_if/ext_ack_reg | CLK_EXT → CLK_EXT | タイミング検証 30 ns | タイミング検証 0 ns | - |
| rst_n | u_rx_if/ext_ack_reg | CLK_SYS → CLK_EXT | クロックグループで切断  | クロックグループで切断  | set_clock_groups ASYNC_EXT (clocks.sdc:29) |
| u_rx_if/rx_tgl_reg | u_sync2/ff_reg | CLK_EXT → CLK_SYS | クロックグループで切断  | クロックグループで切断  | set_clock_groups ASYNC_EXT (clocks.sdc:29) |
| u_sync2/ff_reg | u_sync2/ff_reg | CLK_SYS → CLK_SYS | タイミング検証 5 ns | タイミング検証 0 ns | - |
| rst_n | u_sync2/ff_reg | CLK_SYS → CLK_SYS | フォルスパス  | フォルスパス  | FP (exceptions.sdc:8) |
| u_core/dout_q_reg | dout | CLK_SYS → CLK_SYS | タイミング検証 5 ns | タイミング検証 0 ns | - |
| u_core/vld_q_reg | dout_vld | CLK_SYS → CLK_SYS | タイミング検証 5 ns | タイミング検証 0 ns | - |
| u_slow_ctrl/slow_out_reg | slow_out | CLK_DIV2 → VCLK_SLOW | タイミング検証 10 ns | タイミング検証 0 ns | - |
| u_rx_if/ext_ack_reg | ext_ack | CLK_EXT → CLK_EXT | タイミング検証 30 ns | タイミング検証 0 ns | - |
| cfg_mode | led | CLK_SYS → - | フォルスパス  | フォルスパス  | FP (exceptions.sdc:9) |
| u_core/tgl_q_reg | dbg_out | CLK_SYS → - | 未制約  | 未制約  | - |
