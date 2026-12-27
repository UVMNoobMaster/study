// testbench.f : VIP, UVC, testbench and assertions. Paths begin in this folder (read with -F).
-F ../../common/sim/vip/clk_rst_vip/build/clk_rst_vip.f
-F ../../common/sim/vip/apb_vip/build/apb_vip.f
-F ../../common/sim/uvc_lib/img_ss_uvc/build/img_ss_uvc.f
+incdir+../sv
+incdir+../seq_lib
+incdir+../tests/img_ss__bypass
+incdir+../tests/img_ss__crop
+incdir+../tests/img_ss__scale
+incdir+../tests/img_ss__lpi
../sv/img_ss_param_pkg.sv
../sv/lpi_if.sv
../sv/img_ss_pkg.sv
../sva/sva_tb_top.sv
../sva/sva_wrap.sv
../tb/hw_top.sv
../tb/tb_top.sv
