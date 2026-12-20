//==============================================================================
// CORE : main data path on CLK_SYS
//   din -> MAC (2-cycle path) -> dout, coefficient to SLOW_CTRL (CLK_DIV2),
//   receives rx_data from RX_IF (CLK_EXT) qualified by the synchronized toggle
//==============================================================================
module CORE (
  input  logic       clk                   // clock (CLK_SYS)
 ,input  logic       rst_n                 // asynchronous reset, active low
 ,input  logic       test_mode             // test mode (set_case_analysis 0)
 ,input  logic [1:0] cfg_mode              // static configuration (false path)
 ,input  logic [7:0] din                   // input data
 ,input  logic       din_vld               // input data valid
 ,input  logic [3:0] rx_data               // data from RX_IF (CLK_EXT domain)
 ,input  logic       sync_tgl              // toggle from SYNC2 (synchronized)
 ,output logic [7:0] dout                  // output data
 ,output logic       dout_vld              // output data valid
 ,output logic [7:0] coef_out              // coefficient to SLOW_CTRL (CLK_DIV2)
 ,output logic       led                   // status LED (false path)
 ,output logic       dbg_out               // debug output
);

  logic [7:0] mac_acc;
  logic       mac_en;
  logic       tgl_q;
  logic [3:0] rx_q;
  logic [7:0] dout_q;
  logic       vld_q;

  MAC u_mac (
    .clk   ( clk     )
   ,.rst_n ( rst_n   )
   ,.en    ( mac_en  )
   ,.a     ( din     )
   ,.b     ( rx_q    )
   ,.acc   ( mac_acc )
  );

  always_ff @( posedge clk or negedge rst_n ) begin
    if( !rst_n ) begin
      mac_en <= 1'b0;
      tgl_q  <= 1'b0;
      rx_q   <= 4'h1;
      dout_q <= 8'h00;
      vld_q  <= 1'b0;
    end else begin
      mac_en <= ~mac_en & din_vld;
      tgl_q  <= sync_tgl;
      if( sync_tgl!=tgl_q ) begin
        rx_q <= rx_data;
      end
      if( mac_en ) begin
        dout_q <= ( test_mode ) ? din : mac_acc;
      end
      vld_q <= mac_en;
    end
  end

  assign dout     = dout_q;
  assign dout_vld = vld_q;
  assign coef_out = mac_acc ^ { 6'h00, cfg_mode };
  assign led      = ( cfg_mode!=2'b00 );
  assign dbg_out  = tgl_q;

endmodule
