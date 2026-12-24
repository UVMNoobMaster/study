// pmu_dom : switches one power domain off and on again
//   The control outputs come from registers, because isolation cells and power
//   switches must not see a glitch.
module pmu_dom #(
  parameter int unsigned IDLE_CYCLES  = 8
 ,parameter int unsigned POWER_CYCLES = 4
) (
  input  logic clk
 ,input  logic rst_n
 ,input  logic wake
 ,output logic qreqn
 ,input  logic qacceptn
 ,input  logic qdeny
 ,output logic pwr_on
 ,output logic isolate
 ,output logic save
 ,output logic restore
 ,output logic rst_req_n
);

  typedef enum logic [3:0] {
    ST_START
   ,ST_RUN
   ,ST_QREQ
   ,ST_DENIED
   ,ST_ISO
   ,ST_SAVE
   ,ST_RESET
   ,ST_OFF
   ,ST_PWRUP
   ,ST_RELEASE
   ,ST_RESTORE
   ,ST_DEISO
  } state_t;

  state_t     state_q;
  state_t     state_d;
  logic [7:0] count_q;
  logic [1:0] wake_sync_q;
  logic [1:0] accept_sync_q;
  logic [1:0] deny_sync_q;
  logic       count_clear;

  // the counter starts again in every state, and while the domain is in use
  assign count_clear = (state_q!=state_d)||((state_q==ST_RUN)&&wake_sync_q[1]);

  always_comb begin
    state_d = state_q;
    case( state_q )
      ST_START: begin
        if( accept_sync_q[1] ) begin
          state_d = ST_RUN;
        end
      end
      ST_RUN: begin
        if( count_q==8'(IDLE_CYCLES) ) begin
          state_d = ST_QREQ;
        end
      end
      ST_QREQ: begin
        if( deny_sync_q[1] ) begin
          state_d = ST_DENIED;
        end else if( !accept_sync_q[1] ) begin
          state_d = ST_ISO;
        end
      end
      ST_DENIED: begin
        if( !deny_sync_q[1] ) begin
          state_d = ST_RUN;
        end
      end
      ST_ISO: begin
        state_d = ST_SAVE;
      end
      ST_SAVE: begin
        state_d = ST_RESET;
      end
      ST_RESET: begin
        state_d = ST_OFF;
      end
      ST_OFF: begin
        if( wake_sync_q[1] ) begin
          state_d = ST_PWRUP;
        end
      end
      ST_PWRUP: begin
        if( count_q==8'(POWER_CYCLES) ) begin
          state_d = ST_RELEASE;
        end
      end
      ST_RELEASE: begin
        state_d = ST_RESTORE;
      end
      ST_RESTORE: begin
        state_d = ST_DEISO;
      end
      default: begin
        state_d = ST_START;
      end
    endcase
  end

  always_ff @( posedge clk or negedge rst_n ) begin
    if( !rst_n ) begin
      state_q <= ST_START;
      count_q <= 8'd0;
      wake_sync_q <= 2'b00;
      accept_sync_q <= 2'b00;
      deny_sync_q <= 2'b00;
    end else begin
      state_q <= state_d;
      wake_sync_q <= {wake_sync_q[0], wake};
      accept_sync_q <= {accept_sync_q[0], qacceptn};
      deny_sync_q <= {deny_sync_q[0], qdeny};
      if( count_clear ) begin
        count_q <= 8'd0;
      end else begin
        count_q <= count_q+8'd1;
      end
    end
  end

  always_ff @( posedge clk or negedge rst_n ) begin
    if( !rst_n ) begin
      qreqn <= 1'b0;
      pwr_on <= 1'b1;
      isolate <= 1'b0;
      save <= 1'b0;
      restore <= 1'b0;
      rst_req_n <= 1'b0;
    end else begin
      qreqn <= state_d inside {ST_START, ST_RUN, ST_DENIED};
      pwr_on <= state_d!=ST_OFF;
      isolate <= state_d inside {ST_ISO, ST_SAVE, ST_RESET, ST_OFF, ST_PWRUP, ST_RELEASE, ST_RESTORE};
      save <= state_d==ST_SAVE;
      restore <= state_d==ST_RESTORE;
      rst_req_n <= !(state_d inside {ST_RESET, ST_OFF, ST_PWRUP});
    end
  end

endmodule : pmu_dom
