// test_data_reg : settings of the test, written through the JTAG. While they
// are shifted in, the state of the MBIST and of the PLL is shifted out.
module test_data_reg (
  input  logic       tck
 ,input  logic       trst_n
 ,input  logic       tdi
 ,input  logic       sel
 ,input  logic       capture_dr
 ,input  logic       shift_dr
 ,input  logic       update_dr
 ,output logic       so
 ,input  logic       mbist_done
 ,input  logic [1:0] mbist_fail
 ,input  logic       pll_lock
 ,output logic       mbist_run
 ,output logic       fast_capture
 ,output logic [1:0] chain_mask
);

  logic [3:0] shift_q;
  logic [3:0] hold_q;

  assign so = shift_q[0];
  assign {chain_mask, fast_capture, mbist_run} = hold_q;

  always_ff @( posedge tck or negedge trst_n ) begin
    if( !trst_n ) begin
      shift_q <= 4'd0;
    end else if( sel&capture_dr ) begin
      shift_q <= {mbist_fail, mbist_done, pll_lock};
    end else if( sel&shift_dr ) begin
      shift_q <= {tdi, shift_q[3:1]};
    end
  end

  always_ff @( negedge tck or negedge trst_n ) begin
    if( !trst_n ) begin
      hold_q <= 4'd0;
    end else if( sel&update_dr ) begin
      hold_q <= shift_q;
    end
  end

endmodule : test_data_reg
