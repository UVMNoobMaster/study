// clk_rst_vip_if : clock and reset that the VIP drives
interface clk_rst_vip_if;

  logic clk;
  logic rst_n;

  modport driver ( output clk, output rst_n );
  modport monitor ( input clk, input rst_n );

endinterface : clk_rst_vip_if
