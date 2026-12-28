# dft_setup.tcl : what the DFT insertion is told about isp_top (Genus, part of
# its script). rtlsch reads the commands that name pins of the test
set_db dft_scan_style muxed_scan

define_test_mode    -name test_mode -active high test_mode
define_test_mode    -name pad_mode  -active high pad_mode
define_shift_enable -name scan_en   -active high scan_en
define_test_clock   -name clk_test  -period 20000 clk_test

# the chains lie between the decompressor and the compactor
define_scan_chain -name chain_0 -sdi {u_scan_decompressor/chain_in[0]} -sdo {u_scan_compactor/chain_out[0]}
define_scan_chain -name chain_1 -sdi {u_scan_decompressor/chain_in[1]} -sdo {u_scan_compactor/chain_out[1]}
