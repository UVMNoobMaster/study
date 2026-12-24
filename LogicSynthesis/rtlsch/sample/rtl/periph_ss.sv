// periph_ss : low speed peripheral subsystem
module periph_ss (
  input  logic        clk
 ,input  logic        rst_n
 ,input  logic        s_apb_psel
 ,input  logic        s_apb_penable
 ,input  logic        s_apb_pwrite
 ,input  logic [11:0] s_apb_paddr
 ,input  logic [31:0] s_apb_pwdata
 ,output logic [31:0] s_apb_prdata
 ,output logic        s_apb_pready
 ,output logic        s_apb_pslverr
 ,output logic        uart_txd
 ,input  logic        uart_rxd
 ,output logic [7:0]  gpio_o
 ,output logic [7:0]  gpio_oe
 ,input  logic [7:0]  gpio_i
 ,output logic        irq
);

  logic [7:0] gpio_q;
  logic [7:0] gpio_oe_q;
  logic       rxd_q;
  logic       tx_start;
  logic       tx_busy;

  assign tx_start = s_apb_psel&s_apb_penable&s_apb_pwrite&(s_apb_paddr==12'h000);
  assign s_apb_prdata = {15'd0, tx_busy, gpio_oe_q, gpio_i};
  assign s_apb_pready = !tx_busy;
  assign s_apb_pslverr = 1'b0;
  assign gpio_o = gpio_q;
  assign gpio_oe = gpio_oe_q;
  assign irq = !rxd_q;

  always_ff @( posedge clk or negedge rst_n ) begin
    if( !rst_n ) begin
      gpio_q <= 8'd0;
      gpio_oe_q <= 8'd0;
      rxd_q <= 1'b1;
    end else begin
      rxd_q <= uart_rxd;
      if( s_apb_psel&s_apb_penable&s_apb_pwrite&(s_apb_paddr==12'h004) ) begin
        gpio_q <= s_apb_pwdata[7:0];
        gpio_oe_q <= s_apb_pwdata[15:8];
      end
    end
  end

  uart_tx u_uart_tx (
    .clk     (clk)
   ,.rst_n   (rst_n)
   ,.tx_start(tx_start)
   ,.tx_data (s_apb_pwdata[7:0])
   ,.tx_busy (tx_busy)
   ,.uart_txd(uart_txd)
  );

endmodule : periph_ss
