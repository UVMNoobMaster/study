#!/usr/bin/env python3
"""Circuits and signals of the test (design for testability): the words of the
definition file, the commands of DFT tools, test pins of libraries, and the
comparison with the RTL before the insertion.
usage: python3 tests/test_dft.py"""
import gzip
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DFT = os.path.join(ROOT, "sample", "dft")
TMP = tempfile.mkdtemp()
passed = 0
failed = 0


def run(args, cwd=TMP):
  """Result of the program, and its JSON"""
  out = os.path.join(TMP, "o.json")
  if( os.path.exists(out) ):
    os.remove(out)
  res = subprocess.run([sys.executable, os.path.join(ROOT, "src", "rtlsch.py"), "-o", os.path.join(TMP, "o.html"), "--json", out]+args, cwd=cwd, capture_output=True, text=True)
  data = None
  if( os.path.exists(out) ):
    with open(out, encoding="utf-8") as fh:
      data = json.load(fh)
  return res, data


def ok(cond, name):
  global passed, failed
  if( cond ):
    passed += 1
  else:
    failed += 1
    print("FAIL", name)


def same(got, want, name):
  ok(got==want, name if got==want else name+": "+repr(got)[:900]+" instead of "+repr(want)[:900])


def put(name, text):
  """A file of the test"""
  path = os.path.join(TMP, name)
  os.makedirs(os.path.dirname(path), exist_ok=True)
  if( name.endswith(".gz") ):
    with gzip.open(path, "wb") as fh:
      fh.write(text.encode())
  else:
    with open(path, "w", encoding="utf-8") as fh:
      fh.write(text)
  return path


TOP = put("top.sv", "module top ( input logic clk, input logic a, input logic [3:0] si, output logic b );\n  always_ff @( posedge clk ) begin\n    b <= a;\n  end\nendmodule\n")


def rules(text, more=()):
  """Rules that a definition file makes, and the warnings"""
  res, data = run([TOP, "--flow", put("t.tcl", text)]+list(more))
  if( data is None ):
    return None, res.stderr
  return data.get("dft", {}).get("rules", []), res.stderr


def short(rule):
  return " ".join([rule["w"], ",".join(rule["n"]), rule.get("k", "-")]+( ["?"] if rule.get("q") else [] ))


# ---------------------------------------------------------------- words of the definition file
got, said = rules("dft_signal a si -kind scan_data -note {why} -module top\ndft_block {u_x/* helper} -kind bist_interface\ndft_ignore scan_*\n")
same(got, [
  {"w": "sig", "n": ["a", "si"], "at": "t.tcl:1", "k": "data", "m": ["top"], "note": "why"}
 ,{"w": "box", "n": ["u_x/*", "helper"], "at": "t.tcl:2", "k": "coll"}
 ,{"w": "no", "n": ["scan_*"], "at": "t.tcl:3"}
], "signals, blocks, and what is no test")
same(said, "", "without a warning")
got, said = rules("stage dft {\n  dft_signal a\n  dft_block b -stage {dft sta}\n}\nstage sta { }\n")
same([r.get("st") for r in got], [["dft"], ["dft", "sta"]], "words inside of a stage hold for it")
got, _ = rules("".join("dft_signal a -kind %s\n" % k for k in "mode scan_enable scan_data clock reset jtag bist other".split())+"".join("dft_block a -kind %s\n" % k for k in "compression occ wrapper mux scan_ff lockup jtag bscan bist bist_interface other".split()))
same(" ".join(r["k"] for r in got), "mode se data clk rst jtag bist etc comp occ wrap mux sff lock tap bscan bist coll etc", "all kinds")
got, said = rules("dft_signal\ndft_signal a -kind scan\ndft_block b -kind mode\ndft_ignore\ndft_signal b\n")
same([short(r) for r in got], ["sig b -"], "a mistake ends only its own command")
same([t.split(": ", 2)[-1].split(",")[0] for t in said.strip().split("\n")], ["t.tcl:1: names are missing", "t.tcl:2: unknown kind scan", "t.tcl:3: unknown kind mode", "t.tcl:4: names are missing"], "and is told with its line")

# ---------------------------------------------------------------- commands of the DFT tools
got, said = rules("source genus.tcl\n", []) if put("genus.tcl", """
set_db dft_scan_style muxed_scan
define_test_mode -name tm -active high test_mode
define_shift_enable -name se -active high scan_en
define_test_clock -name ck -period 10000 clk
define_test_signal -function test_mode -active high {u_a/tm}
define_test_signal -function shift_enable -active low -name x se_n
define_test_signal -function scan_clock clk
define_test_signal -function async_set_reset -active low rst_n
define_test_signal -function compression_enable -active high cmp_en
define_scan_chain -name c0 -sdi {si[0]} -sdo so0 -shift_enable scan_en
""") else None
same([short(r) for r in got], ["sig /test_mode mode", "sig /scan_en se", "sig /u_a/tm mode", "sig /se_n se", "sig /cmp_en mode", "sig /si[0] data ?", "sig /so0 data ?"], "Genus: no clock and no reset, and the scan data only as a question")
same([got[0]["at"], got[0]["by"], got[2]["by"]], ["genus.tcl:3", "define_test_mode", "define_test_signal -function test_mode"], "the command and its place")
same(said, "", "the other commands are passed over")
put("rc.tcl", "define_dft shift_enable -name se -active high SE\ndefine_dft test_mode -name tm -active high TM\ndefine_dft test_clock -name ck clk\ndefine_dft scan_chain -name c -sdi SI -sdo SO\n")
got, _ = rules("source rc.tcl\n")
same([short(r) for r in got], ["sig /SE se", "sig /TM mode", "sig /SI data ?", "sig /SO data ?"], "the older form of these commands")
put("dc.tcl", """
set_dft_signal -view existing_dft -type ScanClock -port clk -timing {45 55}
set_dft_signal -view existing_dft -type Reset -port rst_n -active_state 0
set_dft_signal -view spec -type ScanEnable -port [get_ports scan_en] -active_state 1
set_dft_signal -view spec -type TestMode -port [list tm0 tm1]
set_dft_signal -view existing_dft -type Constant -active_state 1 -port fixed
set_dft_signal -view spec -type ScanDataIn -port {si[0] si[1]}
set_scan_signal test_scan_enable -port SE2
set_scan_configuration -chain_count 4
""")
got, said = rules("stage dft { source dc.tcl }\n")
same([short(r) for r in got], ["sig /scan_en se", "sig /tm0,/tm1 mode", "sig /fixed mode", "sig /si[0],/si[1] data ?", "sig /SE2 se"], "DFT Compiler")
same(said, "", "without a warning")

# ---------------------------------------------------------------- pins of a library
LIB = """library (x) {
  cell (SDF) {
    pin (D)  { direction : input; }
    pin (SI) { direction : input; }
    pin (SEN) { direction : input; }
    pin (Q)  { direction : output; function : "IQ"; }
    pin (SO) { direction : output; }
    test_cell () {
      ff (IQ, IQN) { clocked_on : "CK"; next_state : "D"; }
      pin (D)  { direction : input; }
      pin (SI) { direction : input; signal_type : "test_scan_in"; }
      pin (SEN) { direction : input; signal_type : test_scan_enable_inverted; }
      pin (Q)  { direction : output; function : "IQ"; signal_type : test_scan_out; }
      pin (SO) { direction : output; signal_type : "test_scan_out"; test_output_only : true; }
    }
  }
  cell ("ICG") {
    pin (CP) { direction : input; clock_gate_clock_pin : true; }
    pin (E) { direction : input; }
    pin (T) { direction : input; clock_gate_test_pin : true; }
    pin (Z) { direction : output; }
  }
  cell (DFF) { pin (D) { direction : input; } pin (Q) { direction : output; } }
}
"""
CELLS = put("cells.sv", """module cells ( input logic ck, input logic d, input logic si, input logic se, output logic q );
  logic so, g, w;
  SDF u_s ( .D(d), .SI(si), .SEN(se), .Q(w), .SO(so) );
  DFF u_d ( .D(w), .Q(q) );
  ICG u_g ( .CP(ck), .E(d), .T(se), .Z(g) );
endmodule
""")
for name in ("x.lib", "y.lib.gz"):
  put(name, LIB)
  _, data = run([CELLS, "--flow", put("lib.tcl", "library "+name+"\n")])
  pins = {m["name"]: {p["n"]: p["tp"] for p in m["ports"] if "tp" in p} for m in data["mods"].values()}
  same(pins, {"cells": {}, "SDF": {"SI": "si", "SEN": "se", "SO": "so"}, "DFF": {}, "ICG": {"T": "se"}}, name+": pins of the scan, but not the output of the flip-flop")

# ---------------------------------------------------------------- the RTL before the insertion
OLD = put("old/chip.v", """module leaf ( input clk, input d, output reg q );
  always @( posedge clk ) q <= d;
endmodule
module mid ( input clk, input d, output q );
  wire m;
  leaf u_a ( .clk(clk), .d(d), .q(m) );
  leaf u_b ( .clk(clk), .d(m), .q(q) );
endmodule
module chip ( input clk, input d, output q );
  mid u_mid ( .clk(clk), .d(d), .q(q) );
endmodule
""")
NEW = """module leaf_%d ( input clk, input d, input si, input se, output reg q );
  always @( posedge clk ) q <= se ? si : d;
endmodule
"""
MID = """module mid_x ( input clk, input d, input si, input se, output q, output so );
  wire m;
  wire held;
  leaf_0 u_a ( .clk(clk), .d(d), .si(si), .se(se), .q(m) );
  hold u_hold ( .clk(clk), .d(m), .q(held) );
  leaf_1 u_b ( .clk(clk), .d(m), .si(held), .se(se), .q(q) );
  assign so = q;
endmodule
module hold ( input clk, input d, output reg q );
  always @( clk or d ) if( !clk ) q = d;
endmodule
"""
CHIP = """module %s ( input clk, input d, input si, input se, output q, output so );
  mid_x u_mid ( .clk(clk), .d(d), .si(si), .se(se), .q(q), .so(so) );
endmodule
"""


def added(args, cwd=TMP):
  """{module: what is new in it} and what the program has said"""
  res, data = run(args, cwd)
  if( data is None ):
    return None, res.stderr
  base = data.get("dft", {}).get("base")
  return ( None if base is None else {data["mods"][k]["name"]: v for k, v in base["mods"].items()} ), res.stdout+res.stderr


after = put("new.v", NEW % 0+NEW % 1+MID+CHIP % "chip")
WANT = {
  "chip": {"p": ["se", "si", "so"]}
 ,"mid_x": {"p": ["se", "si", "so"], "i": ["u_hold"], "s": ["held"]}
 ,"leaf_0": {"p": ["se", "si"]}
 ,"leaf_1": {"p": ["se", "si"]}
}
got, said = added([after, "--dft-base", "old"])
same(got, WANT, "a folder: ports, blocks and signals that are new, although the modules have other names")
ok("compared with old: 10 ports, 1 instances, 1 signals added" in said, "the comparison is told")
put("old/files.f", "chip.v\n")
same(added([after, "--dft-base", "old/files.f"])[0], WANT, "a file list, by its ending")
same(added([after, "--dft-base", "-f old/files.f"], os.path.join(TMP, "old"))[0], None, "a list that is not there from here")
same(added([after, "--dft-base", "old/*.v -top chip"])[0], WANT, "several words in quotes")
same(added([after, "--flow", put("base.tcl", "dft_base old -top chip\n")])[0], WANT, "in the definition file")
same(added([after, "--flow", put("deep/base.tcl", "stage dft { dft_base {../old/chip.v} }\n")])[0], WANT, "from the folder of the definition file")
got, said = added([after, "--dft-base", "nowhere"])
ok(got is None and "RTL before the DFT insertion, not readable: nowhere" in said, "a folder that is not there")
got, said = added([after, "--flow", put("none.tcl", "dft_base\n")])
ok(got is None and "none.tcl:1: the RTL before the insertion is missing" in said, "nothing given")
same(added([after, "--dft-base", after])[0], {}, "nothing is new")
# a new top around the old one
wrap = put("wrap.v", NEW % 0+NEW % 1+MID+CHIP % "chip"+"""module chip_dft ( input clk, input d, input tck, output q );
  wire si, se, so;
  tap u_tap ( .tck(tck), .si(si), .se(se), .so(so) );
  chip u_chip ( .clk(clk), .d(d), .si(si), .se(se), .q(q), .so(so) );
endmodule
module tap ( input tck, input so, output reg si, output reg se );
  always @( posedge tck ) begin
    si <= so;
    se <= !se;
  end
endmodule
""")
same(added([wrap, "--dft-base", "old"])[0], {**WANT, "chip_dft": {"i": ["u_tap"]}}, "a new top around the old one")
# the synthesis has made cells of the logic, and has dissolved a block
flat = put("flat.v", """module chip ( input clk, input d, input si, input se, output q, output so );
  wire n1;
  wire n2;
  SDF \\u_mid/u_a/q_reg ( .CK(clk), .D(d), .SI(si), .SE(se), .Q(n1) );
  SDF \\u_mid/u_b/q_reg ( .CK(clk), .D(n1), .SI(n2), .SE(se), .Q(q) );
  LOCKUP lockup_0 ( .G(clk), .D(n1), .Q(n2) );
  assign so = q;
endmodule
""")
same(added([flat, "--dft-base", "old"])[0], {"chip": {"p": ["se", "si", "so"], "i": ["lockup_0"]}}, "cells of a dissolved block are not new")
mapped = put("mapped.v", """module leaf ( input clk, input d, input si, input se, output q );
  SDF q_reg ( .CK(clk), .D(n1), .SI(si), .SE(se), .Q(q) );
  INV g1 ( .A(n0), .Y(n1) );
  INV g2 ( .A(d), .Y(n0) );
endmodule
""")
same(added([mapped, "--dft-base", "old/chip.v -top leaf"])[0], {"leaf": {"p": ["se", "si"]}}, "cells that were logic before are not new")

# ---------------------------------------------------------------- the sample
res, data = run(["-F", os.path.join(DFT, "sim", "dft.f"), "--top", "isp_top", "--flow", os.path.join(DFT, "isp_dft_flow.tcl")])
same([res.returncode, res.stderr], [0, ""], "the sample is read without a warning")
same([data["meta"]["diag"]["err"], len(data["flow"]["stages"]), [m["id"] for m in data["flow"]["stages"][0]["modes"]]], [0, 2, ["func", "scan_shift", "scan_capture", "scan_fast", "mbist"]], "its stages and modes")
ok("24 ports, 8 instances, 31 signals added" in res.stdout, "and what the insertion has added")
mods = data["dft"]["base"]["mods"]
stage = data["flow"]["stages"][0]["rtl"]["top"]
ok(stage!=data["tops"][0][1] and mods[stage]==mods[data["tops"][0][1]], "for the RTL of the stages, too")
names = {data["mods"][k]["name"] for k in mods}
same(sorted(names), ["clk_rst_ctrl", "isp_core", "isp_csr", "isp_top", "line_buf"], "the cell in a wrapper is nothing that the insertion has added")

print("test_dft.py: %d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
