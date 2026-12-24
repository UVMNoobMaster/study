// Small design for the tests of UPF and SDC: two switchable blocks, a block
// inside one of them, and a controller with a state machine.
module leaf (
  input  logic       clk
 ,input  logic       rst_n
 ,input  logic [7:0] d
 ,output logic [7:0] q
);

  logic [7:0] keep_q;
  logic [7:0] tmp_q;

  assign q = keep_q^tmp_q;

  always_ff @( posedge clk or negedge rst_n ) begin
    if( !rst_n ) begin
      keep_q <= 8'h00;
      tmp_q <= 8'h00;
    end else begin
      keep_q <= d;
      tmp_q <= keep_q;
    end
  end

endmodule : leaf

module blk (
  input  logic       clk
 ,input  logic       rst_n
 ,input  logic [7:0] in_data
 ,input  logic       in_valid
 ,output logic [7:0] out_data
 ,output logic       out_valid
);

  logic valid_q;

  assign out_valid = valid_q;

  always_ff @( posedge clk or negedge rst_n ) begin
    if( !rst_n ) begin
      valid_q <= 1'b0;
    end else begin
      valid_q <= in_valid;
    end
  end

  leaf u_leaf (
    .clk  (clk)
   ,.rst_n(rst_n)
   ,.d    (in_data)
   ,.q    (out_data)
  );

endmodule : blk

module ctl (
  input  logic clk
 ,input  logic rst_n
 ,input  logic sleep
 ,output logic pwr_a
 ,output logic pwr_b_n
 ,output logic iso_a_n
 ,output logic iso_b
 ,output logic save
 ,output logic restore
);

  typedef enum logic [2:0] {S_ON, S_ISO, S_SAVE, S_OFF, S_UP, S_BACK} state_t;
  state_t state_q;
  logic   off;

  // block a: outputs of the state machine, block b: made from its state
  assign off = state_q==S_OFF;
  assign pwr_a = !off;
  assign pwr_b_n = off;
  assign iso_a_n = state_q==S_ON;
  assign iso_b = !iso_a_n;
  assign save = state_q==S_SAVE;
  assign restore = state_q==S_BACK;

  always_ff @( posedge clk or negedge rst_n ) begin
    if( !rst_n ) begin
      state_q <= S_ON;
    end else begin
      unique case( state_q )
        S_ON: begin
          state_q <= sleep ? S_ISO : S_ON;
        end
        S_ISO: begin
          state_q <= S_SAVE;
        end
        S_SAVE: begin
          state_q <= S_OFF;
        end
        S_OFF: begin
          state_q <= sleep ? S_OFF : S_UP;
        end
        S_UP: begin
          state_q <= S_BACK;
        end
        default: begin
          state_q <= S_ON;
        end
      endcase
    end
  end

endmodule : ctl

module power_top (
  input  logic       clk
 ,input  logic       clk_slow
 ,input  logic       rst_n
 ,input  logic       sleep
 ,input  logic       scan_en
 ,input  logic [7:0] din
 ,input  logic       din_valid
 ,output logic [7:0] dout
 ,output logic       dout_valid
 ,output logic [3:0] led
);

  logic [7:0] mid;
  logic       mid_valid;
  logic       pwr_a;
  logic       pwr_b_n;
  logic       iso_a_n;
  logic       iso_b;
  logic       save;
  logic       restore;
  logic       clk_div;
  logic       clk_leaf;
  logic [3:0] led_q;

  // a divided clock and a multiplexer for the test clock
  always_ff @( posedge clk or negedge rst_n ) begin
    if( !rst_n ) begin
      clk_div <= 1'b0;
    end else begin
      clk_div <= !clk_div;
    end
  end
  assign clk_leaf = scan_en ? clk : clk_div;

  // crossing into the slow clock
  always_ff @( posedge clk_slow or negedge rst_n ) begin
    if( !rst_n ) begin
      led_q <= 4'h0;
    end else begin
      led_q <= dout[3:0];
    end
  end
  assign led = led_q;

  ctl u_ctl (
    .clk    (clk)
   ,.rst_n  (rst_n)
   ,.sleep  (sleep)
   ,.pwr_a  (pwr_a)
   ,.pwr_b_n(pwr_b_n)
   ,.iso_a_n(iso_a_n)
   ,.iso_b  (iso_b)
   ,.save   (save)
   ,.restore(restore)
  );

  blk u_a (
    .clk      (clk)
   ,.rst_n    (rst_n)
   ,.in_data  (din)
   ,.in_valid (din_valid)
   ,.out_data (mid)
   ,.out_valid(mid_valid)
  );

  blk u_b (
    .clk      (clk_leaf)
   ,.rst_n    (rst_n)
   ,.in_data  (mid)
   ,.in_valid (mid_valid)
   ,.out_data (dout)
   ,.out_valid(dout_valid)
  );

endmodule : power_top
