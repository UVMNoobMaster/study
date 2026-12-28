# mmmc.tcl : modes, corners and views of the P&R (Innovus, common user interface)
# The older interface has no timing conditions: there, create_delay_corner takes
# the libraries itself (-library_set)
set here [file dirname [info script]]
set sdc  $here/../sdc
set lib  $here/../lib

create_library_set -name libs_ss -timing [list $lib/ex_stdcell.lib $lib/ex_macro.lib]
create_library_set -name libs_ff -timing [list $lib/ex_stdcell.lib $lib/ex_macro.lib]
create_timing_condition -name tc_ss -library_sets libs_ss
create_timing_condition -name tc_ff -library_sets libs_ff
create_rc_corner -name rc_cmax -temperature 125
create_rc_corner -name rc_cmin -temperature -40
create_delay_corner -name ss_125c_cmax -timing_condition tc_ss -rc_corner rc_cmax
create_delay_corner -name ff_m40c_cmin -timing_condition tc_ff -rc_corner rc_cmin

create_constraint_mode -name func \
  -sdc_files [list $sdc/clocks.sdc $sdc/io.sdc $sdc/exceptions.sdc $sdc/func.sdc $sdc/pre_cts.sdc]
create_constraint_mode -name scan_shift \
  -sdc_files [list $sdc/scan.sdc $sdc/scan_shift.sdc $sdc/pre_cts.sdc]
create_constraint_mode -name scan_capture \
  -sdc_files [list $sdc/scan.sdc $sdc/scan_capture.sdc $sdc/pre_cts.sdc]

foreach mode {func scan_shift scan_capture} {
  create_analysis_view -name ${mode}_ss -constraint_mode $mode -delay_corner ss_125c_cmax
  create_analysis_view -name ${mode}_ff -constraint_mode $mode -delay_corner ff_m40c_cmin
}
set_analysis_view -setup {func_ss scan_capture_ss} -hold {func_ff scan_shift_ff scan_capture_ff}
