#==============================================================================
# SDC_DEMO simulation (Icarus Verilog, Cadence Xcelium)
#   make waves          : ../wave/sdc_demo.vcd, sdc_demo.fst, sdc_demo_bug.vcd
#   make iverilog       : Icarus, VCD
#   make iverilog_fst   : Icarus, FST  (vvp -fst)
#   make iverilog_bug   : Icarus, VCD with injected SDC mismatches (+BUG)
#   make lint           : Verilator lint (-Wall; file names are lower case, module names upper case)
#   make xcelium_shm    : Cadence Xcelium, SHM ../wave/sdc_demo_xlm.shm (Tcl probe, read by intentview
#                         with simvisdbutil)
#   make xcelium_vcd    : Cadence Xcelium, VCD ../wave/sdc_demo_xlm.vcd (Tcl probe)
#==============================================================================
RTL_F     := design_rtl.f
TB        := ../tb/tb_sdc_demo.sv
TOP       := tb_sdc_demo
WAVE_DIR  := ../wave
BUILD     := build
XRUN      ?= xrun
XRUN_OPTS ?= -sv -access +r -timescale 1ns/1ps
XRUN_ARGS ?=

.PHONY: waves iverilog iverilog_fst iverilog_bug lint xcelium_shm xcelium_vcd clean

waves: iverilog iverilog_fst iverilog_bug

$(BUILD)/$(TOP).vvp: $(TB) $(RTL_F)
	mkdir -p $(BUILD)
	iverilog -g2012 -s $(TOP) -o $@ -c $(RTL_F) $(TB)

iverilog: $(BUILD)/$(TOP).vvp
	mkdir -p $(WAVE_DIR)
	vvp -n $< +WAVE=$(WAVE_DIR)/sdc_demo.vcd

iverilog_fst: $(BUILD)/$(TOP).vvp
	mkdir -p $(WAVE_DIR)
	vvp -n $< -fst +WAVE=$(WAVE_DIR)/sdc_demo.fst

iverilog_bug: $(BUILD)/$(TOP).vvp
	mkdir -p $(WAVE_DIR)
	vvp -n $< +BUG +WAVE=$(WAVE_DIR)/sdc_demo_bug.vcd

lint:
	verilator --lint-only -Wall -Wno-DECLFILENAME -f $(RTL_F) --top-module SDC_DEMO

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
