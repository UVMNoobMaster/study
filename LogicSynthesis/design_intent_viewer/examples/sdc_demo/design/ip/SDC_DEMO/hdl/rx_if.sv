//==============================================================================
// RX_IF : external receiver on CLK_EXT (asynchronous to CLK_SYS)
//   captures ext_din on ext_vld and flips rx_tgl for the SYNC2 handshake
//==============================================================================
module RX_IF (
  input  logic       clk                   // clock (CLK_EXT)
 ,input  logic       rst_n                 // asynchronous reset, active low
 ,input  logic [3:0] ext_din               // external data
 ,input  logic       ext_vld               // external data valid
 ,output logic [3:0] rx_data               // captured data (to CORE, CDC)
 ,output logic       rx_tgl                // toggles on every capture (to SYNC2)
 ,output logic       ext_ack               // acknowledge to the external device
);

  always_ff @( posedge clk or negedge rst_n ) begin
    if( !rst_n ) begin
      rx_data <= 4'h1;
      rx_tgl  <= 1'b0;
      ext_ack <= 1'b0;
    end else begin
      ext_ack <= ext_vld;
      if( ext_vld ) begin
        rx_data <= ext_din;
        rx_tgl  <= ~rx_tgl;
      end
    end
  end

endmodule
