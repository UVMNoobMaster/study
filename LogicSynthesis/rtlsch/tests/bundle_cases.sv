// bundle_cases : connections that the manual bundling has to cope with

// AXI as a request and a response structure
package bundle_pkg;

  typedef struct packed {
    logic [31:0] aw;
    logic        aw_valid;
    logic        b_ready;
  } axi_req_t;

  typedef struct packed {
    logic aw_ready;
    logic b_valid;
  } axi_resp_t;

endpackage : bundle_pkg

module str_mst (
  input  logic                  clk
 ,output bundle_pkg::axi_req_t  bus_req
 ,input  bundle_pkg::axi_resp_t bus_resp
);

  assign bus_req.aw = {31'd0, clk};
  assign bus_req.aw_valid = !bus_resp.b_valid;
  assign bus_req.b_ready = bus_resp.aw_ready;

endmodule : str_mst

module str_slv (
  input  logic                  clk
 ,input  bundle_pkg::axi_req_t  req
 ,output bundle_pkg::axi_resp_t resp
);

  assign resp.aw_ready = req.aw_valid&clk;
  assign resp.b_valid = req.b_ready^req.aw[0];

endmodule : str_slv

// manager with in-house names and one signal that does not belong to the bus
module leg_ch (
  input  logic        clk
 ,output logic        a_vld
 ,input  logic        a_rdy
 ,output logic [31:0] a_adr
 ,output logic        d_vld
 ,input  logic        d_rdy
 ,output logic [31:0] d_dat
 ,output logic        d_lst
 ,input  logic        r_vld
 ,output logic        r_rdy
 ,input  logic [1:0]  r_rsp
 ,output logic        irq
);

  assign a_vld = 1'b1;
  assign a_adr = 32'd0;
  assign d_vld = 1'b1;
  assign d_dat = 32'd0;
  assign d_lst = 1'b1;
  assign r_rdy = a_rdy|d_rdy|r_rsp[0]|clk;
  assign irq = r_vld|a_rdy;

endmodule : leg_ch

// subordinate with standard names
module std_slv (
  input  logic        clk
 ,input  logic        s_axi_awvalid
 ,output logic        s_axi_awready
 ,input  logic [31:0] s_axi_awaddr
 ,input  logic        s_axi_wvalid
 ,output logic        s_axi_wready
 ,input  logic [31:0] s_axi_wdata
 ,input  logic        s_axi_wlast
 ,output logic        s_axi_bvalid
 ,input  logic        s_axi_bready
 ,output logic [1:0]  s_axi_bresp
 ,input  logic        xx_extra
);

  assign s_axi_awready = s_axi_awvalid&clk;
  assign s_axi_wready = s_axi_wvalid;
  assign s_axi_bvalid = s_axi_bready;
  assign s_axi_bresp = {xx_extra, s_axi_awaddr[0]^s_axi_wdata[0]^s_axi_wlast};

endmodule : std_slv

// input stage of one channel
module hub_in (
  input  logic        clk
 ,input  logic        q_a_vld
 ,output logic        q_a_rdy
 ,input  logic [31:0] q_a_adr
 ,input  logic        q_d_vld
 ,output logic        q_d_rdy
 ,input  logic [31:0] q_d_dat
 ,input  logic        q_d_lst
 ,output logic        q_r_vld
 ,input  logic        q_r_rdy
 ,output logic [1:0]  q_r_rsp
);

  assign q_a_rdy = q_a_vld&clk;
  assign q_d_rdy = q_d_vld;
  assign q_r_vld = q_r_rdy;
  assign q_r_rsp = {q_a_adr[0], q_d_dat[0]^q_d_lst};

endmodule : hub_in

// two channels, and one port that joins a wire of each channel
module hub (
  input  logic        clk
 ,input  logic        ch0_a_vld
 ,output logic        ch0_a_rdy
 ,input  logic [31:0] ch0_a_adr
 ,input  logic        ch0_d_vld
 ,output logic        ch0_d_rdy
 ,input  logic [31:0] ch0_d_dat
 ,input  logic        ch0_d_lst
 ,output logic        ch0_r_vld
 ,input  logic        ch0_r_rdy
 ,output logic [1:0]  ch0_r_rsp
 ,input  logic        ch1_a_vld
 ,output logic        ch1_a_rdy
 ,input  logic [31:0] ch1_a_adr
 ,input  logic        ch1_d_vld
 ,output logic        ch1_d_rdy
 ,input  logic [31:0] ch1_d_dat
 ,input  logic        ch1_d_lst
 ,output logic        ch1_r_vld
 ,input  logic        ch1_r_rdy
 ,output logic [1:0]  ch1_r_rsp
 ,input  logic [1:0]  irq
);

  hub_in u_hub_in_0 (
    .clk    (clk)
   ,.q_a_vld(ch0_a_vld)
   ,.q_a_rdy(ch0_a_rdy)
   ,.q_a_adr(ch0_a_adr)
   ,.q_d_vld(ch0_d_vld)
   ,.q_d_rdy(ch0_d_rdy)
   ,.q_d_dat(ch0_d_dat)
   ,.q_d_lst(ch0_d_lst)
   ,.q_r_vld(ch0_r_vld)
   ,.q_r_rdy(ch0_r_rdy)
   ,.q_r_rsp(ch0_r_rsp)
  );

  hub_in u_hub_in_1 (
    .clk    (clk)
   ,.q_a_vld(ch1_a_vld)
   ,.q_a_rdy(ch1_a_rdy)
   ,.q_a_adr(ch1_a_adr)
   ,.q_d_vld(ch1_d_vld)
   ,.q_d_rdy(ch1_d_rdy)
   ,.q_d_dat(ch1_d_dat)
   ,.q_d_lst(ch1_d_lst)
   ,.q_r_vld(ch1_r_vld)
   ,.q_r_rdy(ch1_r_rdy)
   ,.q_r_rsp(ch1_r_rsp)
  );

endmodule : hub

// daisy chain: the same module on both sides
module node (
  input  logic       clk
 ,input  logic       up_go
 ,input  logic [7:0] up_word
 ,output logic       up_ok
 ,output logic       dn_go
 ,output logic [7:0] dn_word
 ,input  logic       dn_ok
);

  always_ff @( posedge clk ) begin
    dn_go <= up_go;
    dn_word <= up_word;
    up_ok <= dn_ok;
  end

endmodule : node

module bundle_cases (
  input  logic        clk
 ,input  logic        in_go
 ,input  logic [7:0]  in_word
 ,output logic        in_ok
);

  logic        g_a_vld;
  logic        g_a_rdy;
  logic [31:0] g_a_adr;
  logic        g_d_vld;
  logic        g_d_rdy;
  logic [31:0] g_d_dat;
  logic        g_d_lst;
  logic        g_r_vld;
  logic        g_r_rdy;
  logic [1:0]  g_r_rsp;
  logic        extra;
  logic        c0_a_vld;
  logic        c0_a_rdy;
  logic [31:0] c0_a_adr;
  logic        c0_d_vld;
  logic        c0_d_rdy;
  logic [31:0] c0_d_dat;
  logic        c0_d_lst;
  logic        c0_r_vld;
  logic        c0_r_rdy;
  logic [1:0]  c0_r_rsp;
  logic        c1_a_vld;
  logic        c1_a_rdy;
  logic [31:0] c1_a_adr;
  logic        c1_d_vld;
  logic        c1_d_rdy;
  logic [31:0] c1_d_dat;
  logic        c1_d_lst;
  logic        c1_r_vld;
  logic        c1_r_rdy;
  logic [1:0]  c1_r_rsp;
  logic [1:0]  irqs;
  bundle_pkg::axi_req_t  s_out;
  bundle_pkg::axi_resp_t s_back;
  logic        l_go;
  logic [7:0]  l_word;
  logic        l_ok;

  leg_ch u_leg_ch_0 (
    .clk  (clk)
   ,.a_vld(g_a_vld)
   ,.a_rdy(g_a_rdy)
   ,.a_adr(g_a_adr)
   ,.d_vld(g_d_vld)
   ,.d_rdy(g_d_rdy)
   ,.d_dat(g_d_dat)
   ,.d_lst(g_d_lst)
   ,.r_vld(g_r_vld)
   ,.r_rdy(g_r_rdy)
   ,.r_rsp(g_r_rsp)
   ,.irq  (extra)
  );

  std_slv u_std_slv (
    .clk          (clk)
   ,.s_axi_awvalid(g_a_vld)
   ,.s_axi_awready(g_a_rdy)
   ,.s_axi_awaddr (g_a_adr)
   ,.s_axi_wvalid (g_d_vld)
   ,.s_axi_wready (g_d_rdy)
   ,.s_axi_wdata  (g_d_dat)
   ,.s_axi_wlast  (g_d_lst)
   ,.s_axi_bvalid (g_r_vld)
   ,.s_axi_bready (g_r_rdy)
   ,.s_axi_bresp  (g_r_rsp)
   ,.xx_extra     (extra)
  );

  leg_ch u_leg_ch_1 (
    .clk  (clk)
   ,.a_vld(c0_a_vld)
   ,.a_rdy(c0_a_rdy)
   ,.a_adr(c0_a_adr)
   ,.d_vld(c0_d_vld)
   ,.d_rdy(c0_d_rdy)
   ,.d_dat(c0_d_dat)
   ,.d_lst(c0_d_lst)
   ,.r_vld(c0_r_vld)
   ,.r_rdy(c0_r_rdy)
   ,.r_rsp(c0_r_rsp)
   ,.irq  (irqs[0])
  );

  leg_ch u_leg_ch_2 (
    .clk  (clk)
   ,.a_vld(c1_a_vld)
   ,.a_rdy(c1_a_rdy)
   ,.a_adr(c1_a_adr)
   ,.d_vld(c1_d_vld)
   ,.d_rdy(c1_d_rdy)
   ,.d_dat(c1_d_dat)
   ,.d_lst(c1_d_lst)
   ,.r_vld(c1_r_vld)
   ,.r_rdy(c1_r_rdy)
   ,.r_rsp(c1_r_rsp)
   ,.irq  (irqs[1])
  );

  hub u_hub (
    .clk      (clk)
   ,.ch0_a_vld(c0_a_vld)
   ,.ch0_a_rdy(c0_a_rdy)
   ,.ch0_a_adr(c0_a_adr)
   ,.ch0_d_vld(c0_d_vld)
   ,.ch0_d_rdy(c0_d_rdy)
   ,.ch0_d_dat(c0_d_dat)
   ,.ch0_d_lst(c0_d_lst)
   ,.ch0_r_vld(c0_r_vld)
   ,.ch0_r_rdy(c0_r_rdy)
   ,.ch0_r_rsp(c0_r_rsp)
   ,.ch1_a_vld(c1_a_vld)
   ,.ch1_a_rdy(c1_a_rdy)
   ,.ch1_a_adr(c1_a_adr)
   ,.ch1_d_vld(c1_d_vld)
   ,.ch1_d_rdy(c1_d_rdy)
   ,.ch1_d_dat(c1_d_dat)
   ,.ch1_d_lst(c1_d_lst)
   ,.ch1_r_vld(c1_r_vld)
   ,.ch1_r_rdy(c1_r_rdy)
   ,.ch1_r_rsp(c1_r_rsp)
   ,.irq      (irqs)
  );

  node u_node_0 (
    .clk    (clk)
   ,.up_go  (in_go)
   ,.up_word(in_word)
   ,.up_ok  (in_ok)
   ,.dn_go  (l_go)
   ,.dn_word(l_word)
   ,.dn_ok  (l_ok)
  );

  node u_node_1 (
    .clk    (clk)
   ,.up_go  (l_go)
   ,.up_word(l_word)
   ,.up_ok  (l_ok)
   ,.dn_go  ()
   ,.dn_word()
   ,.dn_ok  (1'b1)
  );

  str_mst u_str_mst (
    .clk     (clk)
   ,.bus_req (s_out)
   ,.bus_resp(s_back)
  );

  str_slv u_str_slv (
    .clk (clk)
   ,.req (s_out)
   ,.resp(s_back)
  );

endmodule : bundle_cases
