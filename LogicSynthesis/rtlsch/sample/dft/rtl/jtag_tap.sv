// jtag_tap : TAP controller of IEEE 1149.1 with an instruction of 4 bits.
// IDCODE after the reset, TESTDATA for the register of test settings.
module jtag_tap (
  input  logic tck
 ,input  logic tms
 ,input  logic trst_n
 ,input  logic tdi
 ,output logic tdo
 ,output logic tdo_en
 ,output logic capture_dr
 ,output logic shift_dr
 ,output logic update_dr
 ,output logic sel_testdata
 ,input  logic testdata_so
);

  localparam logic [31:0] IDCODE = 32'h1D5F_A0ED;
  localparam logic [3:0]  I_IDCODE = 4'b0001;
  localparam logic [3:0]  I_TESTDATA = 4'b1000;

  typedef enum logic [3:0] {
    RESET, IDLE
   ,SEL_DR, CAP_DR, SHIFT_DR, EXIT1_DR, PAUSE_DR, EXIT2_DR, UPD_DR
   ,SEL_IR, CAP_IR, SHIFT_IR, EXIT1_IR, PAUSE_IR, EXIT2_IR, UPD_IR
  } state_e;

  state_e      state_q;
  state_e      state_d;
  logic [3:0]  ir_shift_q;
  logic [3:0]  ir_q;
  logic [31:0] id_q;
  logic        bypass_q;
  logic        dr_out;

  assign capture_dr = state_q==CAP_DR;
  assign shift_dr = state_q==SHIFT_DR;
  assign update_dr = state_q==UPD_DR;
  assign sel_testdata = ir_q==I_TESTDATA;

  always_comb begin
    state_d = state_q;
    case( state_q )
      RESET: begin
        state_d = tms ? RESET : IDLE;
      end
      IDLE, UPD_DR, UPD_IR: begin
        state_d = tms ? SEL_DR : IDLE;
      end
      SEL_DR: begin
        state_d = tms ? SEL_IR : CAP_DR;
      end
      CAP_DR, SHIFT_DR: begin
        state_d = tms ? EXIT1_DR : SHIFT_DR;
      end
      EXIT1_DR: begin
        state_d = tms ? UPD_DR : PAUSE_DR;
      end
      PAUSE_DR: begin
        state_d = tms ? EXIT2_DR : PAUSE_DR;
      end
      EXIT2_DR: begin
        state_d = tms ? UPD_DR : SHIFT_DR;
      end
      SEL_IR: begin
        state_d = tms ? RESET : CAP_IR;
      end
      CAP_IR, SHIFT_IR: begin
        state_d = tms ? EXIT1_IR : SHIFT_IR;
      end
      EXIT1_IR: begin
        state_d = tms ? UPD_IR : PAUSE_IR;
      end
      PAUSE_IR: begin
        state_d = tms ? EXIT2_IR : PAUSE_IR;
      end
      EXIT2_IR: begin
        state_d = tms ? UPD_IR : SHIFT_IR;
      end
      default: begin
        state_d = RESET;
      end
    endcase
  end

  always_ff @( posedge tck or negedge trst_n ) begin
    if( !trst_n ) begin
      state_q <= RESET;
      ir_shift_q <= 4'd0;
      id_q <= 32'd0;
      bypass_q <= 1'b0;
    end else begin
      state_q <= state_d;
      if( state_q==CAP_IR ) begin
        ir_shift_q <= 4'b0001;
      end else if( state_q==SHIFT_IR ) begin
        ir_shift_q <= {tdi, ir_shift_q[3:1]};
      end
      if( capture_dr ) begin
        id_q <= IDCODE;
        bypass_q <= 1'b0;
      end else if( shift_dr ) begin
        id_q <= {tdi, id_q[31:1]};
        bypass_q <= tdi;
      end
    end
  end

  // the instruction and tdo change with the falling edge
  always_ff @( negedge tck or negedge trst_n ) begin
    if( !trst_n ) begin
      ir_q <= I_IDCODE;
      tdo <= 1'b0;
      tdo_en <= 1'b0;
    end else begin
      if( state_q==RESET ) begin
        ir_q <= I_IDCODE;
      end else if( state_q==UPD_IR ) begin
        ir_q <= ir_shift_q;
      end
      tdo <= state_q==SHIFT_IR ? ir_shift_q[0] : dr_out;
      tdo_en <= state_q==SHIFT_IR||shift_dr;
    end
  end

  always_comb begin
    case( ir_q )
      I_IDCODE: begin
        dr_out = id_q[0];
      end
      I_TESTDATA: begin
        dr_out = testdata_so;
      end
      default: begin
        dr_out = bypass_q;
      end
    endcase
  end

endmodule : jtag_tap
