# exception.sdc : paths that are not checked
# EX_SYNC2_X1: a signal of an unknown clock arrives at D. The wrapper gives the
# cell a fixed name, so one line finds all of them
set_false_path -to [get_pins -hierarchical *u_ex_sync2_x1/D]
# reset, and inputs that stand still while the block works
set_false_path -from [get_ports {rst_n test_mode scan_en}]
