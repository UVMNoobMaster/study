### SDC_DEMO (top)

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 | クロック (SDC) | SDC の制約 |
|---|---|---|---|---|---|---|
| clk_sys | 入力 | system clock 200 MHz (CLK_SYS) | 1 | rise | クロック CLK_SYS | create_clock CLK_SYS: primary, period 5 ns |
| clk_ext | 入力 | external interface clock 33 MHz (CLK_EXT) | 1 | rise | クロック CLK_EXT | create_clock CLK_EXT: primary, period 30 ns |
| rst_n | 入力 | asynchronous reset, active low | 1 | low | データ (CLK_SYS) | set_input_delay 1.5/0.5 @CLK_SYS on rst_n; FP (exceptions.sdc:8): decides 22 path check(s), overridden on 6 |
| test_mode | 入力 | test mode, 0 in functional mode | 1 | high | 定数 0 | set_case_analysis 0 test_mode (constant in timing); set_input_delay 1.5/0.5 @CLK_SYS on test_mode |
| cfg_mode | 入力 | static configuration | 2 | high | データ (CLK_SYS) | set_input_delay 1.5/0.5 @CLK_SYS on cfg_mode; FP (exceptions.sdc:9): decides 4 path check(s), overridden on 0 |
| din | 入力 | input data | 8 | high | データ (CLK_SYS) | set_input_delay 1.5/0.5 @CLK_SYS on din |
| din_vld | 入力 | input data valid | 1 | high | データ (CLK_SYS) | set_input_delay 1.5/0.5 @CLK_SYS on din_vld |
| ext_din | 入力 | external data (clk_ext) | 4 | high | データ (CLK_EXT) | set_input_delay 6/1 @CLK_EXT on ext_din |
| ext_vld | 入力 | external data valid (clk_ext) | 1 | high | データ (CLK_EXT) | set_input_delay 6/1 @CLK_EXT on ext_vld |
| dout | 出力 | output data | 8 | high | データ (CLK_SYS) | set_output_delay 1/-0.2 @CLK_SYS on dout |
| dout_vld | 出力 | output data valid | 1 | high | データ (CLK_SYS) | set_output_delay 1/-0.2 @CLK_SYS on dout_vld |
| slow_out | 出力 | slow control output (CLK_DIV2) | 8 | high | データ (CLK_DIV2) | set_output_delay 3 @VCLK_SLOW on slow_out |
| ext_ack | 出力 | external acknowledge (clk_ext) | 1 | high | データ (CLK_EXT) | set_output_delay 2 @CLK_EXT on ext_ack |
| led | 出力 | status LED | 1 | high | データ (CLK_SYS) | FP (exceptions.sdc:10): decides 0 path check(s), overridden on 2 |
| dbg_out | 出力 | debug output | 1 | high | データ (CLK_SYS) | output dbg_out has timed paths but no set_output_delay |

### CLKDIV (u_clkdiv)

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 | クロック (SDC) | SDC の制約 |
|---|---|---|---|---|---|---|
| clk_in | 入力 | master clock (CLK_SYS) | 1 | rise | クロック CLK_SYS | - |
| rst_n | 入力 | asynchronous reset, active low | 1 | low | データ (CLK_SYS) | - |
| clk_out | 出力 | divided clock | 1 | rise | クロック CLK_DIV2 | create_generated_clock CLK_DIV2: generated from CLK_SYS / 2, period 10 ns |

### CORE (u_core)

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 | クロック (SDC) | SDC の制約 |
|---|---|---|---|---|---|---|
| clk | 入力 | clock (CLK_SYS) | 1 | rise | クロック CLK_SYS | - |
| rst_n | 入力 | asynchronous reset, active low | 1 | low | データ (CLK_SYS) | - |
| test_mode | 入力 | test mode (set_case_analysis 0) | 1 | high | 定数 0 | - |
| cfg_mode | 入力 | static configuration (false path) | 2 | high | データ (CLK_SYS) | - |
| din | 入力 | input data | 8 | high | データ (CLK_SYS) | - |
| din_vld | 入力 | input data valid | 1 | high | データ (CLK_SYS) | - |
| rx_data | 入力 | data from RX_IF (CLK_EXT domain) | 4 | high | データ (CLK_EXT) | clock crossing CLK_EXT -> CLK_SYS: u_rx_if/rx_data_reg -> u_core/rx_q_reg (asynchronous clocks (set_clock_groups ASYNC_EXT)) |
| sync_tgl | 入力 | toggle from SYNC2 (synchronized) | 1 | high | データ (CLK_SYS) | - |
| dout | 出力 | output data | 8 | high | データ (CLK_SYS) | - |
| dout_vld | 出力 | output data valid | 1 | high | データ (CLK_SYS) | - |
| coef_out | 出力 | coefficient to SLOW_CTRL (CLK_DIV2) | 8 | high | データ (CLK_SYS) | - |
| led | 出力 | status LED (false path) | 1 | high | データ (CLK_SYS) | - |
| dbg_out | 出力 | debug output | 1 | high | データ (CLK_SYS) | - |

### MAC (u_core/u_mac)

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 | クロック (SDC) | SDC の制約 |
|---|---|---|---|---|---|---|
| clk | 入力 | clock (CLK_SYS) | 1 | rise | クロック CLK_SYS | - |
| rst_n | 入力 | asynchronous reset, active low | 1 | low | データ (CLK_SYS) | - |
| en | 入力 | accumulate enable (every 2nd cycle) | 1 | high | データ (CLK_SYS) | - |
| a | 入力 | operand a | 8 | high | データ (CLK_SYS) | - |
| b | 入力 | operand b | 4 | high | データ (CLK_SYS) | - |
| acc | 出力 | accumulator (2-cycle path) | 8 | high | データ (CLK_SYS) | - |

### SLOW_CTRL (u_slow_ctrl)

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 | クロック (SDC) | SDC の制約 |
|---|---|---|---|---|---|---|
| clk | 入力 | clock (CLK_DIV2) | 1 | rise | クロック CLK_DIV2 | - |
| rst_n | 入力 | asynchronous reset, active low | 1 | low | データ (CLK_SYS) | - |
| coef_in | 入力 | coefficient from CORE (CLK_SYS) | 8 | high | データ (CLK_SYS) | - |
| slow_out | 出力 | filtered coefficient | 8 | high | データ (CLK_DIV2) | - |

### RX_IF (u_rx_if)

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 | クロック (SDC) | SDC の制約 |
|---|---|---|---|---|---|---|
| clk | 入力 | clock (CLK_EXT) | 1 | rise | クロック CLK_EXT | - |
| rst_n | 入力 | asynchronous reset, active low | 1 | low | データ (CLK_SYS) | clock crossing CLK_SYS -> CLK_EXT: rst_n -> u_rx_if/ext_ack_reg (asynchronous clocks (set_clock_groups ASYNC_EXT)) |
| ext_din | 入力 | external data | 4 | high | データ (CLK_EXT) | - |
| ext_vld | 入力 | external data valid | 1 | high | データ (CLK_EXT) | - |
| rx_data | 出力 | captured data (to CORE, CDC) | 4 | high | データ (CLK_EXT) | - |
| rx_tgl | 出力 | toggles on every capture (to SYNC2) | 1 | high | データ (CLK_EXT) | - |
| ext_ack | 出力 | acknowledge to the external device | 1 | high | データ (CLK_EXT) | - |

### SYNC2 (u_sync2)

| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 | クロック (SDC) | SDC の制約 |
|---|---|---|---|---|---|---|
| clk | 入力 | destination clock (CLK_SYS) | 1 | rise | クロック CLK_SYS | - |
| rst_n | 入力 | asynchronous reset, active low | 1 | low | データ (CLK_SYS) | - |
| d | 入力 | asynchronous input | 1 | high | データ (CLK_EXT) | clock crossing CLK_EXT -> CLK_SYS: u_rx_if/rx_tgl_reg -> u_sync2/ff_reg (asynchronous clocks (set_clock_groups ASYNC_EXT)) |
| q | 出力 | synchronized output | 1 | high | データ (CLK_SYS) | - |

