#==============================================================================
# LP_DEMO simulation (OSS simulators, Cadence Xcelium)
#   make waves          : Icarus -> ../wave/lp_demo.vcd, lp_demo.fst, lp_demo_bug.vcd
#   make iverilog       : Icarus, VCD
#   make iverilog_fst   : Icarus, FST  (vvp -fst)
#   make iverilog_bug   : Icarus, VCD with injected power-sequence bugs (+BUG)
#   make verilator_fst  : Verilator --binary --timing --trace-fst
#   make xcelium_shm    : Cadence Xcelium, SHM ../wave/lp_demo_xlm.shm (Tcl probe, read by intentview
#                         with simvisdbutil)
#   make xcelium_vcd    : Cadence Xcelium, VCD ../wave/lp_demo_xlm.vcd (Tcl probe)
#==============================================================================
RTL_F     := design_rtl.f
TB        := ../tb/tb_lp_demo.sv
TOP       := tb_lp_demo
WAVE_DIR  := ../wave
BUILD     := build
XRUN      ?= xrun
XRUN_OPTS ?= -sv -access +r -timescale 1ns/1ps
XRUN_ARGS ?=

.PHONY: waves iverilog iverilog_fst iverilog_bug verilator_fst xcelium_shm xcelium_vcd clean

waves: iverilog iverilog_fst iverilog_bug

$(BUILD)/$(TOP).vvp: $(TB) $(RTL_F)
	mkdir -p $(BUILD)
	iverilog -g2012 -s $(TOP) -o $@ -c $(RTL_F) $(TB)

iverilog: $(BUILD)/$(TOP).vvp
	mkdir -p $(WAVE_DIR)
	vvp -n $< +WAVE=$(WAVE_DIR)/lp_demo.vcd

iverilog_fst: $(BUILD)/$(TOP).vvp
	mkdir -p $(WAVE_DIR)
	vvp -n $< -fst +WAVE=$(WAVE_DIR)/lp_demo.fst

iverilog_bug: $(BUILD)/$(TOP).vvp
	mkdir -p $(WAVE_DIR)
	vvp -n $< +BUG +WAVE=$(WAVE_DIR)/lp_demo_bug.vcd

verilator_fst:
	mkdir -p $(BUILD) $(WAVE_DIR)
	verilator --binary --timing --trace-fst -Wno-fatal -Wno-lint \
	  --top-module $(TOP) -Mdir $(BUILD)/obj_vl -f $(RTL_F) $(TB)
	$(BUILD)/obj_vl/V$(TOP) +WAVE=$(WAVE_DIR)/lp_demo_verilator.fst

# Cadence Xcelium: the Tcl file opens the database and probes the whole testbench;
# +NOVCD stops the $dumpvars of the testbench; XRUN_ARGS=+BUG for the bug scenario
xcelium_shm:
	mkdir -p $(BUILD) $(WAVE_DIR)
	$(XRUN) $(XRUN_OPTS) -f $(RTL_F) $(TB) -top $(TOP) -input xcelium_shm.tcl +NOVCD $(XRUN_ARGS) \
	  -l $(BUILD)/xrun_shm.log

xcelium_vcd:
	mkdir -p $(BUILD) $(WAVE_DIR)
	$(XRUN) $(XRUN_OPTS) -f $(RTL_F) $(TB) -top $(TOP) -input xcelium_vcd.tcl +NOVCD $(XRUN_ARGS) \
	  -l $(BUILD)/xrun_vcd.log

clean:
	rm -rf $(BUILD) xcelium.d xrun.history .simvision
