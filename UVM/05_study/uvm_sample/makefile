JOBS       ?= $(shell nproc)
VERILATOR  ?= verilator
UVM_HOME   ?= $(error UVM_HOME is not set)
UVM_SRC    := $(UVM_HOME)
TOP        := sample
TARGET     := obj_dir/V$(TOP)
SOURCES    := $(UVM_SRC)/uvm_pkg.sv sample_if.sv dut.sv sample_lib.sv sample.sv uvm_topo_dump_pkg.sv

VERILATOR_FLAGS := --binary --timing -sv --top-module $(TOP) --Mdir obj_dir --trace-fst -DUVM_NO_DPI -Wno-fatal +incdir+$(UVM_SRC) -j $(JOBS)

.PHONY: all build run clean
all: run
build:
	$(VERILATOR) $(VERILATOR_FLAGS) $(SOURCES)
run: build
	./$(TARGET) +UVM_TOPO_DUMP=uvm_topology.json
clean:
	rm -rf obj_dir
