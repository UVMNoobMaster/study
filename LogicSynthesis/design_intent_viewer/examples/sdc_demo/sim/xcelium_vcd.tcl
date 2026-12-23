#==============================================================================
# Cadence Xcelium: write every signal of the testbench into a VCD
# (for a machine without the Cadence tools: intentview reads it directly).
#   used by "make xcelium_vcd" (xrun -input xcelium_vcd.tcl)
#==============================================================================
database -open -vcd -into ../wave/sdc_demo_xlm.vcd vcddb -default
probe -create -database vcddb tb_sdc_demo -all -depth all
run
exit
