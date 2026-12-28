# post_cts.tcl : the clock tree exists, all modes get other constraints (Innovus)
source [file dirname [info script]]/mmmc.tcl

update_constraint_mode -name func \
  -sdc_files [list $sdc/clocks.sdc $sdc/io.sdc $sdc/exceptions.sdc $sdc/func.sdc $sdc/post_cts.sdc]
update_constraint_mode -name scan_shift \
  -sdc_files [list $sdc/scan.sdc $sdc/scan_shift.sdc $sdc/post_cts.sdc]
update_constraint_mode -name scan_capture \
  -sdc_files [list $sdc/scan.sdc $sdc/scan_capture.sdc $sdc/post_cts.sdc]
