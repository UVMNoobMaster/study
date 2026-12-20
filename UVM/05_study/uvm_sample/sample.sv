module sample;

  import uvm_pkg::*;
  import sample_pkg::*;
  `include "uvm_macros.svh"

  sample_if sif();

  dut u_dut(
    .clk      ( sif.clk      ),
    .rst_n    ( sif.rst_n    ),
    .ivld     ( sif.ivld     ),
    .data_in  ( sif.data_in  ),
    .ovld     ( sif.ovld     ),
    .data_out ( sif.data_out )
  );

  initial begin
    `uvm_info("START", "START UVM TEST", UVM_LOW)

    uvm_config_db #(virtual sample_if)::set( null, "*", "vif", sif );

    run_test("sample_test");
  end

  initial begin
    $dumpfile("wave.fst");
    $dumpvars(0, sample);
  end

endmodule
