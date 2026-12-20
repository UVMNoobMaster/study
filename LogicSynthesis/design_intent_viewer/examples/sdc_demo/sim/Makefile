#==============================================================================
# SDC_DEMO simulation (Icarus Verilog)
#   make waves          : ../wave/sdc_demo.vcd, sdc_demo.fst, sdc_demo_bug.vcd
#   make iverilog       : Icarus, VCD
#   make iverilog_fst   : Icarus, FST  (vvp -fst)
#   make iverilog_bug   : Icarus, VCD with injected SDC mismatches (+BUG)
#   make lint           : Verilator lint (-Wall; file names are lower case, module names upper case)
#==============================================================================
RTL_F    := design_rtl.f
TB       := ../tb/tb_sdc_demo.sv
TOP      := tb_sdc_demo
WAVE_DIR := ../wave
BUILD    := build

.PHONY: waves iverilog iverilog_fst iverilog_bug lint clean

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

clean:
	rm -rf $(BUILD)
