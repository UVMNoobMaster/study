# probe.tcl : waveform of an Xcelium run
#   waves.shm is for SimVision, waves.vcd for GTKWave
database -open waves -into waves.shm -default
probe -create hw_top -depth all -all -shm -database waves
database -open vcd -into waves.vcd -vcd
probe -create hw_top -depth all -all -vcd -database vcd
run
exit
