package sample_pkg;

import uvm_pkg::*;
`include "uvm_macros.svh"
`include "clk_rst_lib.sv"
`include "data_lib.sv"
`include "data_sequence.sv"

//----------------------------------------
// UVM ENV
//----------------------------------------
class sample_env extends uvm_env;
  `uvm_component_utils(sample_env)

  clk_rst_env clk_rst;
  data_env    u_data_env;

  function new(string name="sample_env", uvm_component parent = null);
    super.new(name, parent);
  endfunction

  function void build_phase(uvm_phase phase);
    super.build_phase(phase);
    clk_rst    = clk_rst_env::type_id::create("clk_rst", this);
    u_data_env = data_env::type_id::create("u_data_env", this);
  endfunction

  task run_phase(uvm_phase phase);
    `uvm_info("ENV", "run_phase start", UVM_LOW)
    phase.raise_objection(this);
    `uvm_info("ENV", "run_phase raise objection wait test process", UVM_LOW)
    #100;
    phase.drop_objection(this);
    `uvm_info("ENV", "run_phase drop objection test process end", UVM_LOW)
  endtask

endclass

//----------------------------------------
// UVM TEST
//----------------------------------------
class sample_test extends uvm_test;
  `uvm_component_utils(sample_test)

  sample_env env;

  function new(string name="sample_test", uvm_component parent = null);
    super.new(name, parent);
  endfunction

  function void build_phase(uvm_phase phase);
    super.build_phase(phase);
    `uvm_info("TEST", "build_phase start", UVM_LOW)

    env = sample_env::type_id::create("env", this);
    `uvm_info("TEST", "build_phase instance sample_env", UVM_LOW)
  endfunction // build_phase

  function void end_of_elaboration_phase(uvm_phase phase);
    super.end_of_elaboration_phase(phase);
    `uvm_info("TEST", "end_of_elaboration_phase", UVM_LOW)
    uvm_top.print_topology();
    uvm_topo_dump_pkg::uvm_topo_dumper::dump_from_plusargs();
    `uvm_info("TEST", "end_of_elaboration_phase print_topology end", UVM_LOW)
  endfunction

  task run_phase(uvm_phase phase);

    // データ生成場所Sequenceのdata_sequenceを宣言
    data_sequence seq;

    phase.raise_objection(this);
    `uvm_info("TEST", "run_phase start", UVM_LOW)

    // Sequenceをインスタンス
    seq = data_sequence::type_id::create("seq");

    // Sequenceを起動
    seq.start(env.u_data_env.agent.sequencer);

    // ivld立下りから20サイクル待つ
    repeat (20) @(posedge env.clk_rst.vif.clk);
    `uvm_info("TEST", "run_phase ivld deasserted, wait completed", UVM_LOW)

    phase.drop_objection(this);
  endtask

endclass // sample_test

endpackage
