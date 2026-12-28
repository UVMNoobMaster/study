# global.sdc : units, and limits of the whole block
set_units -time ns -capacitance pF
set_max_transition 0.25 [current_design]
set_max_fanout     24   [current_design]
set_load 0.02 [all_outputs]
