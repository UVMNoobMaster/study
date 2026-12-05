module sample;

  import uvm_pkg::*;
  import sample_pkg::*;
  `include "uvm_macros.svh"

  initial begin
    `uvm_info("START", "START UVM TEST", UVM_LOW)
    run_test("sample_test");
  end

endmodule
