#!/bin/sh
# UVM topology viewer の追加機能を確認したときの手順 (Verilator 5.054 + Accellera UVM 2020.3.1)
#   UVM_HOME : uvm-core の src ディレクトリ
#   PKG      : uvm_topo_dump_pkg.sv の場所
# 使い方: UVM_HOME=/path/to/uvm-core/src PKG=/path/to/uvm_topo_dump_pkg.sv sh build_and_run.sh
set -e
WARN="-Wno-fatal -Wno-lint -Wno-style -Wno-SYMRSVDWORD -Wno-IGNOREDRETURN -Wno-CONSTRAINTIGN -Wno-ZERODLY"

# 1. UVM_NO_DPI のビルド (Verilator でよく使う構成)。UVM標準のプラス引数は読み取られない
verilator --binary --timing -j 2 $WARN +define+UVM_NO_DPI +incdir+$UVM_HOME \
  $UVM_HOME/uvm_pkg.sv $PKG feat_tb.sv --top-module feat_tb_top \
  -CFLAGS "-std=gnu++20 -O0" --Mdir obj_nodpi -o feat_nodpi

# 階層とレジスタモデルのJSON、エラーや config_db などを含むログ (ビューアのサンプルと同じもの)
./obj_nodpi/feat_nodpi +UVM_TOPO_DUMP=sample.json +UVM_TOPO_REGS +UVM_TOPO_FACTORY \
  +UVM_OBJECTION_TRACE +UVM_CONFIG_DB_TRACE > sample.log 2>&1
# 階層を一部変えた実行 (差分の確認用)
./obj_nodpi/feat_nodpi +FEAT_VARIANT +UVM_TOPO_FACTORY +UVM_TOPO_DUMP=sample_variant.json \
  +UVM_TOPO_REGS > sample_variant.log 2>&1
# objection を保持したまま終了しない実行 (タイムアウトで終わる)
./obj_nodpi/feat_nodpi +FEAT_HANG +UVM_OBJECTION_TRACE > sample_hang.log 2>&1

# 2. コマンドライン処理と正規表現のDPIを有効にしたビルド。UVM標準のプラス引数が効く
#    HDLバックドア (uvm_hdl.c) だけを外すため、UVM_NO_DPI ではなく UVM_HDL_NO_DPI を定義する
verilator --binary --timing --vpi -j 2 $WARN +define+UVM_HDL_NO_DPI +incdir+$UVM_HOME \
  $UVM_HOME/uvm_pkg.sv $PKG feat_tb.sv uvm_dpi_verilator.cc --top-module feat_tb_top \
  -CFLAGS "-std=gnu++20 -O0 -fpermissive -w -I$UVM_HOME/dpi -I$PWD/stub" --Mdir obj_dpi -o feat_dpi

# ビューアが生成するプラス引数の確認
./obj_dpi/feat_dpi '+uvm_set_verbosity=uvm_test_top.tb_env.in_agent,_ALL_,UVM_HIGH,time,0' \
  '+uvm_set_verbosity=uvm_test_top.tb_env.in_agent.*,_ALL_,UVM_HIGH,time,0' > dpi_verbosity.log 2>&1
./obj_dpi/feat_dpi '+uvm_set_action=uvm_test_top.tb_env.scoreboard,SCB/MISMATCH,UVM_ERROR,UVM_DISPLAY|UVM_EXIT' > dpi_action.log 2>&1
./obj_dpi/feat_dpi '+uvm_set_severity=uvm_test_top.tb_env.scoreboard,SCB/EMPTY,UVM_ERROR,UVM_WARNING' > dpi_severity.log 2>&1
./obj_dpi/feat_dpi '+uvm_set_inst_override=feat_monitor,feat_monitor,uvm_test_top.tb_env.out_agent.monitor' +UVM_TOPO_FACTORY > dpi_override.log 2>&1
./obj_dpi/feat_dpi +UVM_CONFIG_DB_TRACE +UVM_OBJECTION_TRACE > dpi_trace.log 2>&1
