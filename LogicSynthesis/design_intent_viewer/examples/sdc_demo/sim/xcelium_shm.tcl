#==============================================================================
# Cadence Xcelium: write every signal of the testbench into an SHM database
# for intentview (read with simvisdbutil, converted to VCD once and cached).
#   used by "make xcelium_shm" (xrun -input xcelium_shm.tcl)
#==============================================================================
database -open -shm -into ../wave/sdc_demo_xlm.shm waves -default
probe -create -database waves tb_sdc_demo -all -depth all
run
exit
