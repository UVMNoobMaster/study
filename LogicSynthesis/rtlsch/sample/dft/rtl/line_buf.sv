// line_buf : the line above the present one. Two SRAM take turns: one is
// written with the present line while the other one is read. The DFT insertion
// has put a collar in front of each of them.
module line_buf (
  input  logic        clk
 ,input  logic        rst_n
 ,input  logic        stall
 ,input  logic        in_valid
 ,input  logic [23:0] in_data
 ,input  logic        in_last
 ,output logic        out_valid
 ,output logic        out_last
 ,output logic [23:0] out_data
 ,output logic [23:0] above
 ,input  logic        t_en
 ,input  logic        t_ce
 ,input  logic        t_we
 ,input  logic [9:0]  t_addr
 ,input  logic [23:0] t_wdata
 ,output logic [47:0] t_rdata
);

  logic [9:0]  scan_col_q;   // column of the raster scan
  logic        phase_q;
  logic        read_q;
  logic        take;
  logic [1:0]  we;
  logic [23:0] rdata [0:1];

  assign take = in_valid&!stall;
  assign we = phase_q ? 2'b10 : 2'b01;
  assign above = rdata[read_q];
  assign t_rdata = {rdata[1], rdata[0]};

  for( genvar i=0; i<2; i++ ) begin : g_line
    logic        mem_ce;
    logic        mem_we;
    logic [9:0]  mem_addr;
    logic [23:0] mem_wdata;

    mbist_collar u_mbist_collar (
      .t_en     (t_en)
     ,.t_ce     (t_ce)
     ,.t_we     (t_we)
     ,.t_addr   (t_addr)
     ,.t_wdata  (t_wdata)
     ,.ce       (take)
     ,.we       (we[i])
     ,.addr     (scan_col_q)
     ,.wdata    (in_data)
     ,.mem_ce   (mem_ce)
     ,.mem_we   (mem_we)
     ,.mem_addr (mem_addr)
     ,.mem_wdata(mem_wdata)
    );

    sram_1rw_1024x24 u_sram_1rw_1024x24 (
      .clk  (clk)
     ,.ce   (mem_ce)
     ,.we   (mem_we)
     ,.addr (mem_addr)
     ,.wdata(mem_wdata)
     ,.rdata(rdata[i])
    );
  end

  always_ff @( posedge clk or negedge rst_n ) begin
    if( !rst_n ) begin
      scan_col_q <= 10'd0;
      phase_q <= 1'b0;
      read_q <= 1'b0;
      out_valid <= 1'b0;
      out_last <= 1'b0;
      out_data <= 24'd0;
    end else if( !stall ) begin
      out_valid <= in_valid;
      out_last <= in_last;
      out_data <= in_data;
      if( take ) begin
        scan_col_q <= in_last ? 10'd0 : scan_col_q+10'd1;
        phase_q <= phase_q^in_last;
        read_q <= !phase_q;
      end
    end
  end

endmodule : line_buf
