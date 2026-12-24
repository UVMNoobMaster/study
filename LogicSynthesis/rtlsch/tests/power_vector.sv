// Small design for the tests of UPF: one state machine per power domain in a
// generate loop, and control signals that are bits of vectors.
module dom_ctl #(
  parameter int unsigned N = 3
) (
  input  logic         clk
 ,input  logic         rst_n
 ,input  logic [N-1:0] sleep
 ,output logic [N-1:0] pwr
 ,output logic [N:1]   iso
 ,output logic [1:0]   mode
);

  typedef enum logic [1:0] {P_ON, P_ISO, P_OFF, P_UP} state_t;

  for( genvar g=0; g<N; g++ ) begin : gen_dom
    state_t state_q;

    assign pwr[g] = state_q!=P_OFF;
    assign iso[g+1] = state_q!=P_ON;

    always_ff @( posedge clk or negedge rst_n ) begin
      if( !rst_n ) begin
        state_q <= P_ON;
      end else begin
        unique case( state_q )
          P_ON: begin
            state_q <= sleep[g] ? P_ISO : P_ON;
          end
          P_ISO: begin
            state_q <= P_OFF;
          end
          P_OFF: begin
            state_q <= sleep[g] ? P_OFF : P_UP;
          end
          default: begin
            state_q <= P_ON;
          end
        endcase
      end
    end
  end

  // a state machine that no power control depends on
  localparam logic [1:0] M_IDLE = 2'd0;
  localparam logic [1:0] M_RUN  = 2'd1;
  logic [1:0] mode_q;

  assign mode = mode_q;

  always_ff @( posedge clk or negedge rst_n ) begin
    if( !rst_n ) begin
      mode_q <= M_IDLE;
    end else begin
      case( mode_q )
        M_IDLE: begin
          mode_q <= sleep[0] ? M_RUN : M_IDLE;
        end
        M_RUN: begin
          mode_q <= sleep[1] ? M_RUN : M_IDLE;
        end
        default: begin
          mode_q <= M_IDLE;
        end
      endcase
    end
  end

endmodule : dom_ctl

module pmu_vec (
  input  logic       clk
 ,input  logic       rst_n
 ,input  logic [2:0] sleep
 ,input  logic       scan_mode
 ,output logic [2:0] sw_en
 ,output logic [2:0] iso_en_n
);

  logic [2:0] iso;
  logic [1:0] mode;

  // the bits of the switches change their places on the way
  dom_ctl #(
    .N(3)
  ) u_dom_ctl (
    .clk  (clk)
   ,.rst_n(rst_n)
   ,.sleep(sleep)
   ,.pwr  ({sw_en[0], sw_en[2:1]})
   ,.iso  (iso)
   ,.mode (mode)
  );

  for( genvar g=0; g<3; g++ ) begin : gen_iso
    assign iso_en_n[g] = !(iso[g]||scan_mode);
  end

endmodule : pmu_vec

module unit (
  input  logic       clk
 ,input  logic       iso_n
 ,input  logic [7:0] d
 ,output logic [7:0] q
);

  always_ff @( posedge clk ) begin
    q <= d;
  end

endmodule : unit

module vector_top (
  input  logic       clk
 ,input  logic       rst_n
 ,input  logic [2:0] sleep
 ,input  logic       scan_mode
 ,input  logic [7:0] din
 ,output logic [7:0] dout
);

  logic [3:1] sw_en;
  logic [2:0] iso_n;
  logic [7:0] data [0:3];

  assign data[0] = din;
  assign dout = data[3];

  pmu_vec u_pmu (
    .clk      (clk)
   ,.rst_n    (rst_n)
   ,.sleep    (sleep)
   ,.scan_mode(scan_mode)
   ,.sw_en    (sw_en)
   ,.iso_en_n (iso_n)
  );

  for( genvar g=0; g<3; g++ ) begin : gen_unit
    unit u_unit (
      .clk  (clk)
     ,.iso_n(iso_n[g])
     ,.d    (data[g])
     ,.q    (data[g+1])
    );
  end

endmodule : vector_top
