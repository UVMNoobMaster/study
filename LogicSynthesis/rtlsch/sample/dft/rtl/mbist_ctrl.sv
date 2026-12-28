// mbist_ctrl : tests both SRAM of the line buffer at the same time, March C-:
//   up(w0) up(r0,w1) up(r1,w0) down(r0,w1) down(r1,w0) up(r0)
module mbist_ctrl (
  input  logic        clk
 ,input  logic        rst_n
 ,input  logic        run
 ,output logic        done
 ,output logic [1:0]  fail
 ,output logic        bist_en
 ,output logic        bist_ce
 ,output logic        bist_we
 ,output logic [9:0]  bist_addr
 ,output logic [23:0] bist_wdata
 ,input  logic [47:0] mem_q
);

  typedef enum logic [1:0] { IDLE, MARCH, LAST, DONE } state_e;

  state_e     state_q;
  logic [2:0] elem_q;
  logic [9:0] addr_q;
  logic       write_q;
  logic       check_q;
  logic       value_q;
  logic       run_s;
  logic       down;
  logic       reads;
  logic       writes;
  logic       at_end;
  logic       step;

  prim_sync2 u_prim_sync2 (
    .clk  (clk)
   ,.rst_n(rst_n)
   ,.d    (run)
   ,.q    (run_s)
  );

  assign down = elem_q==3'd3||elem_q==3'd4;
  assign reads = elem_q!=3'd0;
  assign writes = elem_q!=3'd5;
  assign at_end = down ? addr_q==10'd0 : addr_q==10'd1023;
  // an address is finished after its last access
  assign step = !reads||!writes||write_q;

  assign bist_en = state_q!=IDLE;
  assign bist_ce = state_q==MARCH;
  assign bist_we = !reads||write_q;
  assign bist_addr = addr_q;
  // 1 is written in the elements 1 and 3
  assign bist_wdata = {24{elem_q==3'd1||elem_q==3'd3}};
  assign done = state_q==DONE;

  always_ff @( posedge clk or negedge rst_n ) begin
    if( !rst_n ) begin
      state_q <= IDLE;
      elem_q <= 3'd0;
      addr_q <= 10'd0;
      write_q <= 1'b0;
      check_q <= 1'b0;
      value_q <= 1'b0;
      fail <= 2'b00;
    end else begin
      // the SRAM answers one clock after the address
      check_q <= bist_ce&!bist_we;
      value_q <= elem_q==3'd2||elem_q==3'd4;
      if( check_q ) begin
        fail[0] <= fail[0]||mem_q[23:0]!={24{value_q}};
        fail[1] <= fail[1]||mem_q[47:24]!={24{value_q}};
      end
      case( state_q )
        IDLE: begin
          if( run_s ) begin
            state_q <= MARCH;
            elem_q <= 3'd0;
            addr_q <= 10'd0;
            write_q <= 1'b0;
            fail <= 2'b00;
          end
        end
        MARCH: begin
          write_q <= !step;
          if( step ) begin
            addr_q <= down ? addr_q-10'd1 : addr_q+10'd1;
            if( at_end ) begin
              elem_q <= elem_q+3'd1;
              // the elements 3 and 4 begin at the upper end
              addr_q <= elem_q==3'd2||elem_q==3'd3 ? 10'd1023 : 10'd0;
              state_q <= elem_q==3'd5 ? LAST : MARCH;
            end
          end
        end
        LAST: begin
          state_q <= DONE;
        end
        default: begin
          if( !run_s ) begin
            state_q <= IDLE;
          end
        end
      endcase
    end
  end

endmodule : mbist_ctrl
