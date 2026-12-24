// uart_tx : UART transmitter
module uart_tx (
  input  logic       clk
 ,input  logic       rst_n
 ,input  logic       tx_start
 ,input  logic [7:0] tx_data
 ,output logic       tx_busy
 ,output logic       uart_txd
);

  logic [9:0] shift_q;
  logic [3:0] count_q;

  assign tx_busy = count_q!=4'd0;
  assign uart_txd = shift_q[0];

  always_ff @( posedge clk or negedge rst_n ) begin
    if( !rst_n ) begin
      shift_q <= '1;
      count_q <= 4'd0;
    end else if( tx_start&!tx_busy ) begin
      shift_q <= {1'b1, tx_data, 1'b0};
      count_q <= 4'd10;
    end else if( tx_busy ) begin
      shift_q <= {1'b1, shift_q[9:1]};
      count_q <= count_q-4'd1;
    end
  end

endmodule : uart_tx
