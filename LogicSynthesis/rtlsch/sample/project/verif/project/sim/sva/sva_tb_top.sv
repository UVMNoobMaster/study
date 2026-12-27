// sva_apb : rules of the APB
module sva_apb (
  input logic        clk
 ,input logic        rst_n
 ,input logic        disable_cond
 ,input logic        psel
 ,input logic        penable
 ,input logic        pwrite
 ,input logic [11:0] paddr
 ,input logic [31:0] pwdata
 ,input logic        pready
);

  logic wait_or_setup;

  assign wait_or_setup = psel&(!penable|!pready);

  // the access phase follows the setup phase
  property p_enable_after_setup;
    @( posedge clk ) disable iff( !rst_n || disable_cond )
      psel&!penable |=> psel&penable;
  endproperty : p_enable_after_setup

  // address and data do not change before the transfer ends
  property p_stable;
    @( posedge clk ) disable iff( !rst_n || disable_cond )
      wait_or_setup |=> $stable( paddr )&&$stable( pwrite )&&$stable( pwdata );
  endproperty : p_stable

  a_enable_after_setup: assert property( p_enable_after_setup ) else begin
    $error( "APB: no access phase after the setup phase" );
  end

  a_stable: assert property( p_stable ) else begin
    $error( "APB: address or data changed during a transfer" );
  end

endmodule : sva_apb

// sva_axis : rules of one AXI-Stream
module sva_axis # (
  parameter int unsigned DW = 32
) (
  input logic          clk
 ,input logic          rst_n
 ,input logic          disable_cond
 ,input logic          tvalid
 ,input logic          tready
 ,input logic [DW-1:0] tdata
 ,input logic          tlast
);

  // a pixel that was offered stays until it is taken
  property p_hold;
    @( posedge clk ) disable iff( !rst_n || disable_cond )
      tvalid&!tready |=> tvalid&&$stable( tdata )&&$stable( tlast );
  endproperty : p_hold

  a_hold: assert property( p_hold ) else begin
    $error( "AXI-Stream: a pixel was withdrawn" );
  end

endmodule : sva_axis

// sva_lpi : rules of the Q-Channel
module sva_lpi (
  input logic clk
 ,input logic rst_n
 ,input logic disable_cond
 ,input logic qreqn
 ,input logic qacceptn
 ,input logic qdeny
);

  // a request is either accepted or denied
  property p_one_answer;
    @( posedge clk ) disable iff( !rst_n || disable_cond )
      !( !qacceptn&qdeny );
  endproperty : p_one_answer

  // qacceptn falls only while there is a request
  property p_accept_needs_request;
    @( posedge clk ) disable iff( !rst_n || disable_cond )
      $fell( qacceptn ) |-> !qreqn;
  endproperty : p_accept_needs_request

  a_one_answer: assert property( p_one_answer ) else begin
    $error( "Q-Channel: accepted and denied at the same time" );
  end

  a_accept_needs_request: assert property( p_accept_needs_request ) else begin
    $error( "Q-Channel: stopped without a request" );
  end

endmodule : sva_lpi

// sva_tb_top : one instance for each group of rules
module sva_tb_top # (
  parameter int unsigned DW       = 32
 ,parameter int unsigned NUM_LANE = 2
) (
  input logic                        clk
 ,input logic                        rst_n
 ,input logic                        qreqn
 ,input logic                        qacceptn
 ,input logic                        qdeny
 ,input logic                        s_apb_psel
 ,input logic                        s_apb_penable
 ,input logic                        s_apb_pwrite
 ,input logic [11:0]                 s_apb_paddr
 ,input logic [31:0]                 s_apb_pwdata
 ,input logic                        s_apb_pready
 ,input logic [NUM_LANE-1:0]         rx_axis_tvalid
 ,input logic [NUM_LANE-1:0]         rx_axis_tready
 ,input logic [NUM_LANE-1:0][DW-1:0] rx_axis_tdata
 ,input logic [NUM_LANE-1:0]         rx_axis_tlast
 ,input logic [NUM_LANE-1:0]         tx_axis_tvalid
 ,input logic [NUM_LANE-1:0]         tx_axis_tready
 ,input logic [NUM_LANE-1:0][DW-1:0] tx_axis_tdata
 ,input logic [NUM_LANE-1:0]         tx_axis_tlast
);

  logic disable_cond;

  // set to 1 from a test to switch all rules off
  initial begin
    disable_cond = 1'b0;
  end

  sva_apb u_sva_apb (
    .clk         (clk)
   ,.rst_n       (rst_n)
   ,.disable_cond(disable_cond)
   ,.psel        (s_apb_psel)
   ,.penable     (s_apb_penable)
   ,.pwrite      (s_apb_pwrite)
   ,.paddr       (s_apb_paddr)
   ,.pwdata      (s_apb_pwdata)
   ,.pready      (s_apb_pready)
  );

  sva_lpi u_sva_lpi (
    .clk         (clk)
   ,.rst_n       (rst_n)
   ,.disable_cond(disable_cond)
   ,.qreqn       (qreqn)
   ,.qacceptn    (qacceptn)
   ,.qdeny       (qdeny)
  );

  for( genvar i=0; i<NUM_LANE; i++ ) begin : g_lane
    sva_axis # (
      .DW(DW)
    ) u_sva_axis_rx (
      .clk         (clk)
     ,.rst_n       (rst_n)
     ,.disable_cond(disable_cond)
     ,.tvalid      (rx_axis_tvalid[i])
     ,.tready      (rx_axis_tready[i])
     ,.tdata       (rx_axis_tdata[i])
     ,.tlast       (rx_axis_tlast[i])
    );

    sva_axis # (
      .DW(DW)
    ) u_sva_axis_tx (
      .clk         (clk)
     ,.rst_n       (rst_n)
     ,.disable_cond(disable_cond)
     ,.tvalid      (tx_axis_tvalid[i])
     ,.tready      (tx_axis_tready[i])
     ,.tdata       (tx_axis_tdata[i])
     ,.tlast       (tx_axis_tlast[i])
    );
  end

endmodule : sva_tb_top
