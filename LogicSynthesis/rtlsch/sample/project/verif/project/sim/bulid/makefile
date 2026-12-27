# makefile : builds and runs one scenario
#   make run  SCENARIO=img_ss__bypass              Verilator
#   make run  SCENARIO=img_ss__bypass TOOL=xcelium Xcelium
#   make list                                      names of the scenarios
IP       := img_ss
SIM_DIR  := $(abspath $(dir $(lastword $(MAKEFILE_LIST)))/..)
ROOT_DIR := $(abspath $(SIM_DIR)/../../..)

include $(ROOT_DIR)/flow/makeflow/simulation.mk
