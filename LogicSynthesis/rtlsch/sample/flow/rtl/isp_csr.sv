// isp_csr : APB registers
module isp_csr (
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
 ,input  logic        pll_lock
 ,output logic        filter_en
 ,output logic        isolate_isp_core
 ,output logic        pwr_on_isp
 ,output logic [7:0]  coef
);

  logic [2:0] ctrl_q;
  logic [7:0] coef_q;
  logic       lock_s;
  logic       wr_en;

  assign wr_en = psel&penable&pwrite;
  assign pready = 1'b1;
  assign pslverr = 1'b0;
  assign {pwr_on_isp, isolate_isp_core, filter_en} = ctrl_q;
  assign coef = coef_q;
  assign prdata = paddr[2] ? {24'd0, coef_q} : {28'd0, lock_s, ctrl_q};

  prim_sync2 u_prim_sync2 (
    .clk  (clk)
   ,.rst_n(rst_n)
   ,.d    (pll_lock)
   ,.q    (lock_s)
  );

  always_ff @( posedge clk or negedge rst_n ) begin
    if( !rst_n ) begin
      ctrl_q <= 3'b010;
      coef_q <= 8'd64;
    end else if( wr_en ) begin
      if( paddr[2] ) begin
        coef_q <= pwdata[7:0];
      end else begin
        ctrl_q <= pwdata[2:0];
      end
    end
  end

endmodule : isp_csr
