# isp_dft_flow.tcl : DFT 挿入後の isp_top。テストの各モードの SDC と、テスト回路の手がかり
#
#   rtlsch -F sample/dft/sim/dft.f --top isp_top --flow sample/dft/isp_dft_flow.tcl -o isp_top_dft.html
#
# 書き方は Tcl で、相対パスはこのファイルのフォルダから数えます。

set func ../flow/sdc
set sdc  sdc

# ---------------------------------------------------------------- テスト回路の手がかり
# テスト用の信号とテスト回路の多くは、SDC、名前、セルのピン、つながりから自動で見つかります。
# DFT 挿入前の RTL。挿入で増えたポートとブロックが分かる
dft_base ../flow/rtl -top isp_top

# 種類を決める。JTAG から設定する信号だが、働きはテストモードの選択
dft_signal fast_capture -kind mode -note {実速度キャプチャの選択}

# scan が別の意味で名前に入っている信号。先頭の # を外すと、候補の一覧から消える
# dft_ignore scan_col_q -module line_buf -note {ラスタ走査の列の番号}

# ---------------------------------------------------------------- モジュールの扱い
# スキャン FF とクロックゲートのテスト用のピンは、ライブラリの test_cell と clock_gate_test_pin で分かる
library lib/ex_scan.lib ../flow/lib/ex_macro.lib
stdcell prim_clk_gate -cell EX_ICG_X4    -note {クロックゲート}
stdcell prim_clk_mux  -cell EX_CKMUX2_X4 -note {クロックの切り替え}
stdcell prim_sync2    -cell EX_SYNC2_X1  -note {2 段の同期化}
macro   sram_1rw_*    -note {メモリコンパイラで作る}
macro   pll_ip        -note {アナログ回路。RTL は無い}
exclude perf_monitor  -note {シミュレーションと FPGA 評価用}
define SYNTHESIS

# ---------------------------------------------------------------- モード
mode func         {通常動作}
mode scan_shift   {スキャンシフト}
mode scan_capture {低速キャプチャ}
mode scan_fast    {実速度キャプチャ}
mode mbist        {SRAM の BIST}

# DFT 挿入: クロックツリーはまだ無いので、クロックは理想とし、余裕を見込む
stage dft {DFT 挿入} {
  tool Genus
  upf  ../flow/upf/isp_top.upf
  # DFT ツールの設定。テスト用のピンを指定するコマンドを読む
  source genus/dft_setup.tcl
  sdc -mode func         $func/clocks.sdc $func/io.sdc $func/exceptions.sdc $sdc/func_dft.sdc $func/syn.sdc
  sdc -mode scan_shift   $sdc/jtag.sdc $sdc/scan_clock.sdc $sdc/scan_shift.sdc $func/syn.sdc
  sdc -mode scan_capture $sdc/jtag.sdc $sdc/scan_clock.sdc $sdc/scan_capture.sdc $func/syn.sdc
  sdc -mode scan_fast    $sdc/jtag.sdc $func/clocks.sdc $func/exceptions.sdc $sdc/scan_fast.sdc $func/syn.sdc
  sdc -mode mbist        $sdc/jtag.sdc $func/clocks.sdc $func/exceptions.sdc $sdc/mbist.sdc $func/syn.sdc
}

# STA: 実際の配線とクロックツリーで確認する
stage sta {STA} {
  tool Tempus
  upf  ../flow/upf/isp_top_impl.upf
  sdc -mode func         $func/clocks.sdc $func/io.sdc $func/exceptions.sdc $sdc/func_dft.sdc $func/signoff.sdc
  sdc -mode scan_shift   $sdc/jtag.sdc $sdc/scan_clock.sdc $sdc/scan_shift.sdc $func/signoff.sdc
  sdc -mode scan_capture $sdc/jtag.sdc $sdc/scan_clock.sdc $sdc/scan_capture.sdc $func/signoff.sdc
  sdc -mode scan_fast    $sdc/jtag.sdc $func/clocks.sdc $func/exceptions.sdc $sdc/scan_fast.sdc $func/signoff.sdc
  sdc -mode mbist        $sdc/jtag.sdc $func/clocks.sdc $func/exceptions.sdc $sdc/mbist.sdc $func/signoff.sdc
}
