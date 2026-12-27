// img_csr : APB register block of img_ss
module img_csr (
  input  logic        clk
 ,input  logic        rst_n
 ,input  logic        psel
 ,input  logic        penable
 ,input  logic        pwrite
 ,input  logic [11:0] paddr
 ,input  logic [31:0] pwdata
 ,output logic [31:0] prdata
 ,output logic        pready
 ,output logic        pslverr
 ,output logic        crop_en
 ,output logic        scale_en
 ,output logic [11:0] col_start
 ,output logic [11:0] col_end
);

  logic [1:0]  ctrl_q;
  logic [23:0] range_q;
  logic        wr_en;

  assign wr_en = psel&penable&pwrite;
  assign pready = 1'b1;
  assign pslverr = 1'b0;
  assign crop_en = ctrl_q[0];
  assign scale_en = ctrl_q[1];
  assign {col_end, col_start} = range_q;

  always_comb begin
    case( paddr[3:2] )
      2'd0: begin
        prdata = {30'd0, ctrl_q};
      end
      2'd1: begin
        prdata = {8'd0, range_q};
      end
      default: begin
        prdata = 32'd0;
      end
    endcase
  end

  always_ff @( posedge clk or negedge rst_n ) begin
    if( !rst_n ) begin
      ctrl_q <= 2'd0;
      range_q <= 24'd0;
    end else if( wr_en ) begin
      if( paddr[3:2]==2'd0 ) begin
        ctrl_q <= pwdata[1:0];
      end else if( paddr[3:2]==2'd1 ) begin
        range_q <= pwdata[23:0];
      end
    end
  end

endmodule : img_csr
