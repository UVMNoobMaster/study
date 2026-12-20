#==============================================================================
# LP_DEMO simulation (OSS simulators)
#   make waves          : Icarus -> ../wave/lp_demo.vcd, lp_demo.fst, lp_demo_bug.vcd
#   make iverilog       : Icarus, VCD
#   make iverilog_fst   : Icarus, FST  (vvp -fst)
#   make iverilog_bug   : Icarus, VCD with injected power-sequence bugs (+BUG)
#   make verilator_fst  : Verilator --binary --timing --trace-fst
#==============================================================================
RTL_F    := design_rtl.f
TB       := ../tb/tb_lp_demo.sv
TOP      := tb_lp_demo
WAVE_DIR := ../wave
BUILD    := build

.PHONY: waves iverilog iverilog_fst iverilog_bug verilator_fst clean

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

clean:
	rm -rf $(BUILD)
