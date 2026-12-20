//==============================================================================
// SDC_DEMO : multi-clock demo design for the SDC viewer
//   clk_sys (200 MHz) -> CORE, MAC, SYNC2, CLKDIV
//   CLKDIV/clk_out    -> SLOW_CTRL (CLK_DIV2, generated / 2)
//   clk_ext (33 MHz)  -> RX_IF (asynchronous to clk_sys, crossed by SYNC2)
//==============================================================================
module SDC_DEMO (
  input  logic       clk_sys               // system clock 200 MHz (CLK_SYS)
 ,input  logic       clk_ext               // external interface clock 33 MHz (CLK_EXT)
 ,input  logic       rst_n                 // asynchronous reset, active low
 ,input  logic       test_mode             // test mode, 0 in functional mode
 ,input  logic [1:0] cfg_mode              // static configuration
 ,input  logic [7:0] din                   // input data
 ,input  logic       din_vld               // input data valid
 ,input  logic [3:0] ext_din               // external data (clk_ext)
 ,input  logic       ext_vld               // external data valid (clk_ext)
 ,output logic [7:0] dout                  // output data
 ,output logic       dout_vld              // output data valid
 ,output logic [7:0] slow_out              // slow control output (CLK_DIV2)
 ,output logic       ext_ack               // external acknowledge (clk_ext)
 ,output logic       led                   // status LED
 ,output logic       dbg_out               // debug output
);

  logic       clk_div2;
  logic [7:0] coef;
  logic [3:0] rx_data;
  logic       rx_tgl;
  logic       sync_tgl;

  CLKDIV #(
    .DIV ( 2 )
  ) u_clkdiv (
    .clk_in  ( clk_sys  )
   ,.rst_n   ( rst_n    )
   ,.clk_out ( clk_div2 )
  );

  CORE u_core (
    .clk       ( clk_sys   )
   ,.rst_n     ( rst_n     )
   ,.test_mode ( test_mode )
   ,.cfg_mode  ( cfg_mode  )
   ,.din       ( din       )
   ,.din_vld   ( din_vld   )
   ,.rx_data   ( rx_data   )
   ,.sync_tgl  ( sync_tgl  )
   ,.dout      ( dout      )
   ,.dout_vld  ( dout_vld  )
   ,.coef_out  ( coef      )
   ,.led       ( led       )
   ,.dbg_out   ( dbg_out   )
  );

  SLOW_CTRL u_slow_ctrl (
    .clk      ( clk_div2 )
   ,.rst_n    ( rst_n    )
   ,.coef_in  ( coef     )
   ,.slow_out ( slow_out )
  );

  RX_IF u_rx_if (
    .clk     ( clk_ext )
   ,.rst_n   ( rst_n   )
   ,.ext_din ( ext_din )
   ,.ext_vld ( ext_vld )
   ,.rx_data ( rx_data )
   ,.rx_tgl  ( rx_tgl  )
   ,.ext_ack ( ext_ack )
  );

  SYNC2 u_sync2 (
    .clk   ( clk_sys  )
   ,.rst_n ( rst_n    )
   ,.d     ( rx_tgl   )
   ,.q     ( sync_tgl )
  );

endmodule
