# isp_top_flow.tcl : どの段階で、どの SDC と UPF を読むか。モジュールを論理合成でどう扱うか
#
#   rtlsch sample/flow/rtl --flow sample/flow/isp_top_flow.tcl -o isp_top.html
#
# 書き方は Tcl で、相対パスはこのファイルのフォルダから数えます。

set sdc sdc
set upf upf

# ---------------------------------------------------------------- モジュールの扱い
# 標準セルのラッパー。論理合成では、中身が標準セル 1 個になる
stdcell prim_clk_gate -cell EX_ICG_X4    -note {クロックゲート}
stdcell prim_clk_mux  -cell EX_CKMUX2_X4 -note {クロックの切り替え}
stdcell prim_sync2    -cell EX_SYNC2_X1  -note {2 段の同期化}

# 合成しないで、できあがったものを置く
macro sram_1rw_* -note {メモリコンパイラで作る}
macro pll_ip     -note {アナログ回路。RTL は無い}

# 合成の対象から外す。SVA は `ifndef SYNTHESIS で囲んであるので、書かなくても分かる
exclude perf_monitor -note {シミュレーションと FPGA 評価用}

# 標準セルとマクロの名前を知るためのライブラリ
library lib/*.lib

# RTL を読むときのマクロ。どの段階も、合成と同じ RTL から作ったネットリストを使う
define SYNTHESIS

# ---------------------------------------------------------------- 段階
mode func         {通常動作}
mode scan_shift   {スキャンシフト}
mode scan_capture {スキャンキャプチャ}

# 論理合成: クロックは理想。スキューの見込みと余裕を uncertainty に入れる
stage syn {論理合成} {
  tool Genus
  upf  $upf/isp_top.upf
  mode func {
    sdc $sdc/clocks.sdc $sdc/io.sdc $sdc/exceptions.sdc $sdc/func.sdc
    sdc $sdc/syn.sdc
  }
}

# DFT 挿入: スキャンのモードが増える
stage dft {DFT 挿入} {
  tool Genus
  upf  $upf/isp_top.upf
  sdc -mode func         $sdc/clocks.sdc $sdc/io.sdc $sdc/exceptions.sdc $sdc/func.sdc $sdc/syn.sdc
  sdc -mode scan_shift   $sdc/scan.sdc $sdc/scan_shift.sdc $sdc/syn.sdc
  sdc -mode scan_capture $sdc/scan.sdc $sdc/scan_capture.sdc $sdc/syn.sdc
}

# P&R: Innovus の MMMC ファイルをそのまま読む。UPF には電源の端子、ネット、スイッチが加わる
stage place {P&R (CTS 前)} {
  tool   Innovus
  upf    $upf/isp_top_impl.upf
  source innovus/mmmc.tcl
}
stage route {P&R (CTS 後)} {
  tool   Innovus
  upf    $upf/isp_top_impl.upf
  source innovus/post_cts.tcl
}

# STA: 実際の配線とクロックツリーで確認する
stage sta {STA} {
  tool Tempus
  upf  $upf/isp_top_impl.upf
  mode func {
    sdc $sdc/clocks.sdc $sdc/io.sdc $sdc/exceptions.sdc $sdc/func.sdc $sdc/signoff.sdc
  }
  mode scan_shift {
    sdc $sdc/scan.sdc $sdc/scan_shift.sdc $sdc/signoff.sdc
  }
  mode scan_capture {
    sdc $sdc/scan.sdc $sdc/scan_capture.sdc $sdc/signoff.sdc
  }
}
