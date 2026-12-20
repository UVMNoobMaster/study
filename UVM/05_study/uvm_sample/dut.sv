module dut(
           input logic        clk     ,
           input logic        rst_n   ,
           input logic        ivld    ,
           input logic [1:0]  data_in ,
           output logic       ovld    ,
           output logic [1:0] data_out
);

  always_ff @(posedge clk or negedge rst_n) begin
    if(!rst_n) begin
      ovld     <= 1'b0;
      data_out <= 2'b00;
    end else begin
      ovld <= ivld;
      if(ivld) begin
        data_out <= data_in;
      end
    end
  end
endmodule
