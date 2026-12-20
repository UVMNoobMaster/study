class clk_rst_env extends uvm_env;
  `uvm_component_utils(clk_rst_env)

  virtual sample_if vif;

  function new(string name="clk_rst_env", uvm_component parent=null);
    super.new(name, parent);
  endfunction

  function void build_phase(uvm_phase phase);
    super.build_phase(phase);

    if(!uvm_config_db #(virtual sample_if)::get(this, "", "vif", vif)) begin
      `uvm_fatal("clk_rst_env", "Virtual interface not found");
    end
  endfunction

  task run_phase(uvm_phase phase);
    vif.clk   = 0;
    vif.rst_n = 0;
    fork
      forever begin
        #5
          vif.clk = ~vif.clk;
      end
    join_none

    // reset gen
    repeat(2) @(negedge vif.clk);
    vif.rst_n = 1;
    `uvm_info("clk_rst_env", "Reset released", UVM_LOW)
  endtask

endclass
