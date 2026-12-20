// Verilator で UVM のコマンドライン処理と正規表現の DPI を使うための取りまとめ
//   UVM 付属の uvm_dpi.cc から、HDL バックドア (uvm_hdl.c) とポーリングを除いたもの
#ifdef __cplusplus
extern "C" {
#endif
#include <stdlib.h>
#include "uvm_dpi.h"
#include "uvm_common.c"
#include "uvm_regex.cc"
#include "uvm_svcmd_dpi.c"
#ifdef __cplusplus
}
#endif
