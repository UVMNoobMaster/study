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
