//==============================================================================
// PWR_FSM : power sequencing FSM for one switchable power domain
//   power-down : isolate -> save (retention) -> switch off -> wait ack low
//   power-up   : switch on -> wait ack high -> restore (retention) -> release isolation
//==============================================================================
module PWR_FSM #(
  parameter int HAS_RET = 1                // 1: generate retention save/restore pulses
) (
  input  logic clk                         // clock (always-on)
 ,input  logic rst_n                       // asynchronous reset, active low
 ,input  logic sleep_req                   // power-down request (1-cycle pulse)
 ,input  logic wake_req                    // power-up request (1-cycle pulse)
 ,input  logic sw_ack                      // power switch acknowledge (1: switch closed)
 ,output logic sw_en                       // power switch enable (1: ON)
 ,output logic iso_en                      // isolation enable (1: isolate / clamp)
 ,output logic save                        // retention save pulse (active high)
 ,output logic restore                     // retention restore pulse (active high)
 ,output logic pwr_on                      // status: domain fully ON and released
);

  typedef enum logic [3:0] {
    ST_ON      = 4'd0
   ,ST_ISO     = 4'd1
   ,ST_SAVE    = 4'd2
   ,ST_SW_OFF  = 4'd3
   ,ST_OFF     = 4'd4
   ,ST_SW_ON   = 4'd5
   ,ST_RESTORE = 4'd6
   ,ST_ISO_REL = 4'd7
  } state_t;

  state_t state;

  always_ff @( posedge clk or negedge rst_n ) begin
    if( !rst_n ) begin
      state   <= ST_ON;
      sw_en   <= 1'b1;
      iso_en  <= 1'b0;
      save    <= 1'b0;
      restore <= 1'b0;
    end else begin
      save    <= 1'b0;
      restore <= 1'b0;
      case( state )
        ST_ON : begin
          if( sleep_req ) begin
            iso_en <= 1'b1;
            state  <= ST_ISO;
          end
        end
        ST_ISO : begin
          if( HAS_RET!=0 ) begin
            save <= 1'b1;
          end
          state <= ST_SAVE;
        end
        ST_SAVE : begin
          sw_en <= 1'b0;
          state <= ST_SW_OFF;
        end
        ST_SW_OFF : begin
          if( !sw_ack ) begin
            state <= ST_OFF;
          end
        end
        ST_OFF : begin
          if( wake_req ) begin
            sw_en <= 1'b1;
            state <= ST_SW_ON;
          end
        end
        ST_SW_ON : begin
          if( sw_ack ) begin
            if( HAS_RET!=0 ) begin
              restore <= 1'b1;
            end
            state <= ST_RESTORE;
          end
        end
        ST_RESTORE : begin
          state <= ST_ISO_REL;
        end
        ST_ISO_REL : begin
          iso_en <= 1'b0;
          state  <= ST_ON;
        end
        default : begin
          state <= ST_ON;
        end
      endcase
    end
  end

  assign pwr_on = ( state==ST_ON );

endmodule
