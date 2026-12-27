# simulation.mk : rules that every makefile below verif/<project>/sim/bulid includes
#   IP       name of the top module of the DUT
#   SIM_DIR  folder verif/<project>/sim
#   ROOT_DIR folder of the project
TOOL      ?= verilator
SCENARIO  ?= $(IP)__bypass
WAVES     ?= 1
VERBOSITY ?= UVM_LOW
JOBS      ?= 2

UVM_TESTNAME := $(SCENARIO)
BUILD_DIR    := $(SIM_DIR)/bulid
WORK_DIR     := $(BUILD_DIR)/work_$(TOOL)
RUN_DIR      := $(SIM_DIR)/tests/$(SCENARIO)/run_$(TOOL)
INI          := $(SIM_DIR)/param/$(SCENARIO).ini
EXP_DIR      := $(SIM_DIR)/exp/$(SCENARIO)
RAW_DIR      := $(SIM_DIR)/input
REFC         := $(SIM_DIR)/refc/bin/refc.exe
SOURCES      := $(shell find $(ROOT_DIR)/design $(ROOT_DIR)/verif -name '*.sv' -o -name '*.svh' -o -name '*.f')

# value of one line of the ini file
ini_value = $(shell sed -n 's/^ *$(1) *= *\([^ \#]*\).*/\1/p' $(INI))

PLUSARGS := +UVM_TESTNAME=$(UVM_TESTNAME) +UVM_VERBOSITY=$(VERBOSITY) +PARAM=$(INI) +RAW_DIR=$(RAW_DIR) +EXP_DIR=$(EXP_DIR)

# --- Verilator -------------------------------------------------------------
# UVM_HOME is the folder of the Accellera library that holds src/uvm_pkg.sv
VERILATOR       ?= verilator
VERILATOR_FLAGS ?= --binary --timing --assert -j $(JOBS) --timescale 1ns/1ps -Wno-fatal -Wno-lint -Wno-style -Wno-SYMRSVDWORD -Wno-IGNOREDRETURN -Wno-CONSTRAINTIGN -Wno-ZERODLY -Wno-MULTITOP
VERILATOR_CXX   ?= -std=gnu++20 -O0
UVM_SRC          = $(firstword $(wildcard $(UVM_HOME)/src $(UVM_HOME)))
ifneq ($(WAVES),0)
  VERILATOR_FLAGS += --trace-vcd --trace-structs
  WAVE_ARG := +WAVES=waves.vcd
endif

# --- Xcelium ---------------------------------------------------------------
XRUN       ?= xrun
XRUN_FLAGS ?= -64bit -uvm -access +rwc -timescale 1ns/1ps -input $(BUILD_DIR)/tcl/probe.tcl

.PHONY: run compile expected list clean

run: run_$(TOOL)

list:
	@ls $(SIM_DIR)/param | sed -n 's/\.ini$$//p'

$(REFC): $(SIM_DIR)/refc/src/refc.c
	@mkdir -p $(dir $@)
	$(CC) -O2 -Wall -Wextra -o $@ $<

# one file for each frame: exp_000.bin, exp_001.bin, ...
expected: $(REFC) $(INI)
	@mkdir -p $(EXP_DIR)
	@for n in $$( seq 0 $$(( $(call ini_value,frames)-1 )) ); do \
	  $(REFC) $(INI) $(RAW_DIR)/$(call ini_value,raw) $(EXP_DIR)/$$( printf 'exp_%03d.bin' $$n ) || exit 1; \
	done

compile: compile_$(TOOL)

compile_verilator: $(WORK_DIR)/simv

$(WORK_DIR)/simv: $(SOURCES)
	@test -f "$(UVM_SRC)/uvm_pkg.sv" || { echo "UVM_HOME must be the folder of the Accellera UVM library"; exit 1; }
	@mkdir -p $(WORK_DIR)
	$(VERILATOR) $(VERILATOR_FLAGS) +define+UVM_NO_DPI +incdir+$(UVM_SRC) $(UVM_SRC)/uvm_pkg.sv \
	  -F $(BUILD_DIR)/design_rtl.f -F $(BUILD_DIR)/testbench.f \
	  --prefix Vtb -CFLAGS "$(VERILATOR_CXX)" --Mdir $(WORK_DIR)/obj -o $(WORK_DIR)/simv

run_verilator: compile_verilator expected
	@mkdir -p $(RUN_DIR)
	cd $(RUN_DIR) && $(WORK_DIR)/simv $(PLUSARGS) $(WAVE_ARG) 2>&1 | tee run.log
	@grep -q 'TEST PASSED' $(RUN_DIR)/run.log

compile_xcelium: $(SOURCES)
	@mkdir -p $(WORK_DIR)
	cd $(WORK_DIR) && $(XRUN) $(XRUN_FLAGS) -elaborate -F $(BUILD_DIR)/design_rtl.f -F $(BUILD_DIR)/testbench.f -top tb_top -top hw_top -l elaborate.log

run_xcelium: expected
	@mkdir -p $(RUN_DIR)
	cd $(RUN_DIR) && $(XRUN) $(XRUN_FLAGS) -F $(BUILD_DIR)/design_rtl.f -F $(BUILD_DIR)/testbench.f -top tb_top -top hw_top $(PLUSARGS) -l run.log
	@grep -q 'TEST PASSED' $(RUN_DIR)/run.log

clean:
	rm -rf $(BUILD_DIR)/work_* $(SIM_DIR)/tests/*/run_* $(SIM_DIR)/tests/*/regression.log $(SIM_DIR)/exp $(REFC)
