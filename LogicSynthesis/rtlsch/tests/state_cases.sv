// State machines in different styles, for the comparison of extracted states
// with a simulation.

// two machines decide together about one supply
module shared_ctl (
  input  logic       clk
 ,input  logic       rst_n
 ,input  logic [1:0] sleep
 ,input  logic       scan_mode
 ,output logic       pwr_shared
 ,output logic       both_off
 ,output logic [1:0] iso
);

  typedef enum logic [1:0] {ST_ON, ST_ISO, ST_OFF} state_t;
  state_t a_q;
  state_t b_q;

  assign pwr_shared = (a_q!=ST_OFF)||(b_q!=ST_OFF)||scan_mode;
  assign both_off = a_q==ST_OFF&&b_q==ST_OFF;
  assign iso = {b_q!=ST_ON, a_q!=ST_ON};

  function automatic state_t step( state_t now, logic want );
    case( now )
      ST_ON: begin
        return want ? ST_ISO : ST_ON;
      end
      ST_ISO: begin
        return ST_OFF;
      end
      default: begin
        return want ? ST_OFF : ST_ON;
      end
    endcase
  endfunction

  always_ff @( posedge clk or negedge rst_n ) begin
    if( !rst_n ) begin
      a_q <= ST_ON;
      b_q <= ST_ON;
    end else begin
      a_q <= step( a_q, sleep[0] );
      b_q <= step( b_q, sleep[1] );
    end
  end

endmodule : shared_ctl

// Verilog style: numbers with names, registered outputs, a counter, and a
// synchronous reset
module legacy_ctl (
  clk
 ,rst_n
 ,sleep_req
 ,wake_irq
 ,pwr_on
 ,iso_n
 ,save
 ,ack
);

  input        clk;
  input        rst_n;
  input        sleep_req;
  input  [3:0] wake_irq;
  output       pwr_on;
  output       iso_n;
  output       save;
  output       ack;

  parameter IDLE  = 3'd0;
  parameter SAVE  = 3'd1;
  parameter CLAMP = 3'd2;
  parameter DOWN  = 3'd3;
  parameter RISE  = 3'd4;

  reg [2:0] cs;
  reg [2:0] ns;
  reg [2:0] cnt;
  reg       pwr_on;
  reg       iso_n;
  reg       save;
  reg       ack;

  always @( cs or sleep_req or wake_irq or cnt ) begin
    case( cs )
      IDLE: begin
        if( sleep_req && !(|wake_irq) ) begin
          ns = SAVE;
        end else begin
          ns = IDLE;
        end
      end
      SAVE: begin
        ns = CLAMP;
      end
      CLAMP: begin
        ns = |wake_irq ? IDLE : DOWN;
      end
      DOWN: begin
        ns = |wake_irq ? RISE : DOWN;
      end
      RISE: begin
        ns = cnt==3'd5 ? IDLE : RISE;
      end
      default: begin
        ns = IDLE;
      end
    endcase
  end

  always @( posedge clk ) begin
    if( !rst_n ) begin
      cs <= IDLE;
      cnt <= 3'd0;
      pwr_on <= 1'b1;
      iso_n <= 1'b1;
      save <= 1'b0;
      ack <= 1'b0;
    end else begin
      cs <= ns;
      cnt <= cs==RISE ? cnt+3'd1 : 3'd0;
      pwr_on <= ns!=DOWN;
      iso_n <= !(ns==CLAMP||ns==DOWN||ns==RISE);
      save <= ns==SAVE;
      ack <= sleep_req & (ns!=IDLE);
    end
  end

endmodule : legacy_ctl

// many conditions at once: more ways through one step than can be followed
// one by one
module busy_ctl (
  input  logic        clk
 ,input  logic        rst_n
 ,input  logic [11:0] ev
 ,input  logic        go
 ,output logic        pwr_on
 ,output logic        any_ev
 ,output logic [11:0] flag
);

  typedef enum logic [1:0] {W_RUN, W_WAIT, W_OFF} state_t;
  state_t state_q;
  state_t state_d;
  logic   quiet;

  always_comb begin
    state_d = state_q;
    quiet = 1'b1;
    any_ev = 1'b0;
    flag = '0;
    for( int i=0; i<12; i++ ) begin
      flag[i] = ev[i]&&state_q!=W_OFF;
    end
    if( ev[0] ) begin
      quiet = 1'b0;
      any_ev = 1'b1;
    end
    if( ev[1] ) begin
      quiet = 1'b0;
      any_ev = 1'b1;
    end
    if( ev[2] ) begin
      quiet = 1'b0;
      any_ev = 1'b1;
    end
    if( ev[3] ) begin
      quiet = 1'b0;
      any_ev = 1'b1;
    end
    if( ev[4] ) begin
      quiet = 1'b0;
      any_ev = 1'b1;
    end
    if( ev[5] ) begin
      quiet = 1'b0;
      any_ev = 1'b1;
    end
    if( ev[6] ) begin
      quiet = 1'b0;
      any_ev = 1'b1;
    end
    if( ev[7] ) begin
      any_ev = 1'b1;
    end
    unique case( state_q )
      W_RUN: begin
        if( quiet&&go ) begin
          state_d = W_WAIT;
        end
      end
      W_WAIT: begin
        state_d = quiet ? W_OFF : W_RUN;
      end
      default: begin
        if( !quiet ) begin
          state_d = W_RUN;
        end
      end
    endcase
  end

  assign pwr_on = state_q!=W_OFF;

  always_ff @( posedge clk or negedge rst_n ) begin
    if( !rst_n ) begin
      state_q <= W_RUN;
    end else begin
      state_q <= state_d;
    end
  end

endmodule : busy_ctl
