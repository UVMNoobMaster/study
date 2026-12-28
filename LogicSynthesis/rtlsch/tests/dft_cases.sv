// dft_cases.sv : small circuits that have to do with the test, or only seem to.
// Read by test_dft.js.
package dft_cases_pkg;

  typedef struct packed {
    logic       scan_en;
    logic       test_mode;
    logic [5:0] rest;
  } ctl_t;

endpackage : dft_cases_pkg

// a switch between the normal operation and the test
module pick (
  input  logic [7:0] a
 ,input  logic [7:0] b
 ,input  logic       sel
 ,output logic [7:0] y
);

  assign y = sel ? b : a;

endmodule : pick

// the same, but the test is chosen with 0
module pick_n (
  input  logic a
 ,input  logic b
 ,input  logic func_n
 ,output logic y
);

  assign y = !func_n ? a : b;

endmodule : pick_n

// a function that looks at the test only to stop
module worker (
  input  logic       clk
 ,input  logic       rst_n
 ,input  logic       hold
 ,input  logic [7:0] d
 ,output logic [7:0] q
);

  always_ff @( posedge clk or negedge rst_n ) begin
    if( !rst_n ) begin
      q <= 8'd0;
    end else if( !hold ) begin
      q <= d;
    end
  end

endmodule : worker

// there for the test alone, although its name does not tell
module helper (
  input  logic       clk
 ,input  logic       go
 ,output logic [3:0] count
);

  always_ff @( posedge clk ) begin
    count <= go ? count+4'd1 : 4'd0;
  end

endmodule : helper

// four pins of a TAP, and one alone
module four_pins (
  input  logic tck
 ,input  logic tms
 ,input  logic tdi
 ,output logic tdo
);

  always_ff @( posedge tck ) begin
    tdo <= tdi&tms;
  end

endmodule : four_pins

module one_pin (
  input  logic clk
 ,input  logic tdi
 ,output logic q
);

  always_ff @( posedge clk ) begin
    q <= tdi;
  end

endmodule : one_pin

// the scan of a picture, and a picture for testing
module raster_scan (
  input  logic        clk
 ,input  logic        rst_n
 ,input  logic        test_pattern_en
 ,output logic [11:0] scan_line
 ,output logic [7:0]  pixel
);

  always_ff @( posedge clk or negedge rst_n ) begin
    if( !rst_n ) begin
      scan_line <= 12'd0;
      pixel <= 8'd0;
    end else begin
      scan_line <= scan_line+12'd1;
      pixel <= test_pattern_en ? scan_line[7:0] : 8'd0;
    end
  end

endmodule : raster_scan

// memory with a wrapper for its BIST: the data pass through it
module ram_bist_wrap (
  input  logic       clk
 ,input  logic       bist_on
 ,input  logic [3:0] bist_a
 ,input  logic [7:0] bist_d
 ,input  logic       we
 ,input  logic [3:0] a
 ,input  logic [7:0] d
 ,output logic [7:0] q
);

  logic [7:0] mem [16];

  always_ff @( posedge clk ) begin
    if( we||bist_on ) begin
      mem[bist_on ? bist_a : a] <= bist_on ? bist_d : d;
    end
    q <= mem[a];
  end

endmodule : ram_bist_wrap

module mbist_engine (
  input  logic       clk
 ,input  logic       start
 ,input  logic [7:0] q
 ,output logic       bist_on
 ,output logic [3:0] bist_a
 ,output logic [7:0] bist_d
 ,output logic       ok
);

  always_ff @( posedge clk ) begin
    bist_on <= start;
    bist_a <= bist_on ? bist_a+4'd1 : 4'd0;
    ok <= q==bist_d;
  end

  assign bist_d = {8{bist_a[0]}};

endmodule : mbist_engine

// a test controller with a functional block of any name inside
module dft_core_ctrl (
  input  logic       clk
 ,input  logic [3:0] dft_set
 ,output logic [3:0] dft_go
);

  helper u_helper (
    .clk  (clk)
   ,.go   (dft_set[0])
   ,.count(dft_go)
  );

endmodule : dft_core_ctrl

module dft_cases (
  input  logic        clk
 ,input  logic        clk_scan
 ,input  logic        rst_n
 ,input  dft_cases_pkg::ctl_t ctl
 ,input  logic        scan_en
 ,input  logic        test_mode
 ,input  logic        test_mode_n
 ,input  logic        pin_share
 ,input  logic [7:0]  d
 ,input  logic [7:0]  spare
 ,input  logic        spare_n
 ,input  logic        plain
 ,input  logic        pin_tck
 ,input  logic        pin_tms
 ,input  logic        pin_tdi
 ,output logic        pin_tdo
 ,input  logic        mbist_start
 ,input  logic [3:0]  set
 ,output logic [7:0]  q
 ,output logic        q_n
 ,output logic [7:0]  held
 ,output logic [7:0]  field
 ,output logic [3:0]  seen
 ,output logic        one
 ,output logic [11:0] line
 ,output logic [7:0]  pixel
 ,output logic [7:0]  ram_q
 ,output logic        watched
 ,output logic [7:0]  through
);

  logic       both;
  logic       never;
  logic       shadow;
  logic       lonely;
  logic       bist_on;
  logic [3:0] bist_a;
  logic [7:0] bist_d;
  logic [3:0] go;
  logic [7:0] mixed;
  logic [7:0] other_side;

  // made of signals of the test alone
  assign both = scan_en&test_mode;
  // one of them is none of the test
  assign never = scan_en&plain;
  // only the test looks at this one
  assign lonely = d[0]^d[1];
  // two bits of eight are of the test
  assign mixed = {d[7:2], scan_en, test_mode};
  assign field = {ctl.rest, ctl.scan_en, plain};
  // a choice inside of the module: the test takes the first side
  assign through = test_mode ? other_side : d;
  assign other_side = {8{both}};

  always_ff @( posedge clk_scan ) begin
    shadow <= lonely;
  end

  pick u_pick (
    .a  (d)
   ,.b  (spare)
   ,.sel(test_mode)
   ,.y  (q)
  );

  pick_n u_pick_n (
    .a     (spare_n)
   ,.b     (plain)
   ,.func_n(test_mode_n)
   ,.y     (q_n)
  );

  worker u_worker (
    .clk  (clk)
   ,.rst_n(rst_n)
   ,.hold (scan_en)
   ,.d    (d)
   ,.q    (held)
  );

  helper u_helper (
    .clk  (clk_scan)
   ,.go   (both)
   ,.count(seen)
  );

  four_pins u_four_pins (
    .tck(pin_tck)
   ,.tms(pin_tms)
   ,.tdi(pin_tdi)
   ,.tdo(pin_tdo)
  );

  one_pin u_one_pin (
    .clk(clk)
   ,.tdi(d[3])
   ,.q  (one)
  );

  raster_scan u_raster_scan (
    .clk            (clk)
   ,.rst_n          (rst_n)
   ,.test_pattern_en(plain)
   ,.scan_line      (line)
   ,.pixel          (pixel)
  );

  mbist_engine u_mbist_engine (
    .clk    (clk)
   ,.start  (mbist_start)
   ,.q      (ram_q)
   ,.bist_on(bist_on)
   ,.bist_a (bist_a)
   ,.bist_d (bist_d)
   ,.ok     (watched)
  );

  ram_bist_wrap u_ram_bist_wrap (
    .clk    (clk)
   ,.bist_on(bist_on)
   ,.bist_a (bist_a)
   ,.bist_d (bist_d)
   ,.we     (pin_share)
   ,.a      (set)
   ,.d      (mixed)
   ,.q      (ram_q)
  );

  dft_core_ctrl u_dft_core_ctrl (
    .clk    (clk)
   ,.dft_set(set)
   ,.dft_go (go)
  );

endmodule : dft_cases
