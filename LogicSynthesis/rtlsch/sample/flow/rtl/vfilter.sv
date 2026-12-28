// vfilter : weighted mean of a pixel and the one above it
module vfilter (
  input  logic        clk
 ,input  logic        rst_n
 ,output logic        stall
 ,input  logic [7:0]  coef
 ,input  logic        in_valid
 ,input  logic        in_last
 ,input  logic [23:0] pix
 ,input  logic [23:0] above
 ,output logic        m_axis_tvalid
 ,input  logic        m_axis_tready
 ,output logic [23:0] m_axis_tdata
 ,output logic        m_axis_tlast
);

  logic [23:0] mean;

  // (pix*(256-coef)+above*coef)/256 for each of the three colours
  for( genvar c=0; c<3; c++ ) begin : g_colour
    logic [16:0] sum;
    assign sum = 17'(pix[8*c+:8])*(17'd256-17'(coef))+17'(above[8*c+:8])*17'(coef);
    assign mean[8*c+:8] = sum[15:8];
  end

  assign stall = m_axis_tvalid&!m_axis_tready;

  always_ff @( posedge clk or negedge rst_n ) begin
    if( !rst_n ) begin
      m_axis_tvalid <= 1'b0;
      m_axis_tdata <= 24'd0;
      m_axis_tlast <= 1'b0;
    end else if( !stall ) begin
      m_axis_tvalid <= in_valid;
      m_axis_tdata <= mean;
      m_axis_tlast <= in_last;
    end
  end

endmodule : vfilter
