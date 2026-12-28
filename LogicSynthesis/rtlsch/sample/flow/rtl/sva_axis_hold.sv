// sva_axis_hold : a pixel that is offered stays until it is taken
module sva_axis_hold (
  input logic        clk
 ,input logic        rst_n
 ,input logic        disable_cond
 ,input logic        tvalid
 ,input logic        tready
 ,input logic [23:0] tdata
);

  property p_hold;
    @( posedge clk ) disable iff( !rst_n || disable_cond )
      tvalid&!tready |=> tvalid&&$stable( tdata );
  endproperty : p_hold

  a_hold: assert property( p_hold ) else begin
    $error( "AXI-Stream: a pixel was withdrawn" );
  end

endmodule : sva_axis_hold
