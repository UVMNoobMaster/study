#!/usr/bin/env python3
"""Stages and modes: the definition file, MMMC files and other scripts of the
tools, --stage on the command line, libraries, the RTL of a stage, attributes,
and mistakes with their lines.
usage: python3 tests/test_flow.py"""
import gzip
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FLOW = os.path.join(ROOT, "sample", "flow")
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
  ok(got==want, name if got==want else name+": "+repr(got)[:600]+" instead of "+repr(want)[:600])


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


def names(d, n):
  """Files of a set; one that another file reads stands in brackets"""
  texts = [os.path.basename(t["n"]) for t in d["flow"]["texts"]]
  return [] if n<0 else ["("+texts[q[0]]+")" if len(q)>1 else texts[q[0]] for q in d["flow"]["sets"][n]]


def table(d):
  """{stage: {mode: files}} of the constraints"""
  return {t["id"]: {m["id"]: names(d, m["sdc"]) for m in t["modes"]} for t in d["flow"]["stages"]}


def power(d):
  return {t["id"]: names(d, t["upf"]) for t in d["flow"]["stages"]}


def says(res):
  """Warnings of a run"""
  return [t[len("rtlsch: warning: "):] for t in res.stderr.split("\n") if t.startswith("rtlsch: warning: ")]


# ---------------------------------------------------------------- the sample
r, d = run([os.path.join(FLOW, "rtl"), "--flow", os.path.join(FLOW, "isp_top_flow.tcl")])
same(says(r), [], "sample: no warning")
F = d["flow"]
same([(t["id"], t["n"], t["kind"], t["tool"]) for t in F["stages"]], [
  ("syn", "論理合成", "syn", "Genus"), ("dft", "DFT 挿入", "dft", "Genus"), ("place", "P&R (CTS 前)", "pre", "Innovus")
 ,("route", "P&R (CTS 後)", "post", "Innovus"), ("sta", "STA", "sta", "Tempus")
], "stages in their order, with title, kind and tool")
got = table(d)
ALL = ["clocks.sdc", "io.sdc", "exceptions.sdc", "func.sdc"]
same(got["syn"], {"func": ALL+["syn.sdc"]}, "synthesis: one mode")
same(got["dft"], {"func": ALL+["syn.sdc"], "scan_shift": ["scan.sdc", "scan_shift.sdc", "syn.sdc"], "scan_capture": ["scan.sdc", "scan_capture.sdc", "syn.sdc"]}, "sdc -mode")
same(got["place"], {"func": ALL+["pre_cts.sdc"], "scan_shift": ["scan.sdc", "scan_shift.sdc", "pre_cts.sdc"], "scan_capture": ["scan.sdc", "scan_capture.sdc", "pre_cts.sdc"]}, "create_constraint_mode")
same(got["route"]["func"], ALL+["post_cts.sdc"], "update_constraint_mode takes the place of the old files")
same(got["sta"]["scan_shift"], ["scan.sdc", "scan_shift.sdc", "signoff.sdc"], "mode { sdc .. }")
same(power(d), {"syn": ["isp_top.upf"], "dft": ["isp_top.upf"], "place": ["isp_top_impl.upf", "(isp_top.upf)"], "route": ["isp_top_impl.upf", "(isp_top.upf)"], "sta": ["isp_top_impl.upf", "(isp_top.upf)"]}, "UPF of the stages, with what load_upf reads")
same([m["n"] for m in F["stages"][1]["modes"]], ["通常動作", "スキャンシフト", "スキャンキャプチャ"], "titles of the modes")
views = {m["id"]: m["views"] for m in F["stages"][2]["modes"]}
same(views["func"], [["func_ss", "ss_125c_cmax", "setup"], ["func_ff", "ff_m40c_cmin", "hold"]], "analysis views with corner and check")
same(views["scan_shift"], [["scan_shift_ss", "ss_125c_cmax", ""], ["scan_shift_ff", "ff_m40c_cmin", "hold"]], "a view that is not used")
same(len(F["texts"]), 13, "every text is stored once")
ok(len(F["sets"])<sum(1+len(t["modes"]) for t in F["stages"]), "equal sets are stored once")
same([(q["k"], q["n"], q.get("to", "")) for q in F["rules"]], [
  ("cell", ["prim_clk_gate"], "EX_ICG_X4"), ("cell", ["prim_clk_mux"], "EX_CKMUX2_X4"), ("cell", ["prim_sync2"], "EX_SYNC2_X1")
 ,("macro", ["sram_1rw_*"], ""), ("macro", ["pll_ip"], ""), ("out", ["perf_monitor"], "")
], "what becomes of the modules")
same(F["rules"][0]["at"], "isp_top_flow.tcl:12", "with the line")
same(F["lib"], {"EX_ICG_X4": "cell", "EX_CKMUX2_X4": "cell", "EX_SYNC2_X1": "cell", "EX_SRAM_1RW_1024X24": "macro", "pll_ip": "macro"}, "cells of the library that the design uses")
base = d["mods"][d["tops"][0][1]]
other = d["mods"][F["stages"][0]["rtl"]["top"]]
same(sorted(i["n"] for i in base["insts"] if i["n"] not in [q["n"] for q in other["insts"]]), ["u_sva_axis_hold"], "the RTL with SYNTHESIS lacks the assertions")
gate = [m for m in d["mods"].values() if m["name"]=="prim_clk_gate"]
same(sorted(len(m["insts"]) for m in gate), [0, 1], "and has a cell in the wrapper")
same(sum(1 for m in d["mods"].values() if m["name"]=="vfilter"), 1, "a module that is the same is there once")
ok("  stage dft: UPF 1, SDC func 5, SDC scan_shift 3, SDC scan_capture 3, RTL with SYNTHESIS" in r.stdout.split("\n"), "the program tells what it has read")

# ---------------------------------------------------------------- words of the definition file
TOP = put("rtl/top.sv", """
module cell_wrap( input logic a, output logic y );
`ifdef SYNTHESIS
  LIB_BUF u_cell( .A(a), .Y(y) );
`else
  assign y = a;
`endif
endmodule
module core( input logic a, output logic y );
  logic n;
  cell_wrap u_wrap( .a(a), .y(n) );
  // synopsys translate_off
  probe u_probe( .a(n) );
  // synopsys translate_on
  assign y = n;
endmodule
module probe( input logic a );
endmodule
(* keep_hierarchy = "yes" *) module guard( input logic a );
endmodule
module top( input logic a, output logic y );
  core u_core( .a(a), .y(y) );
  (* dont_touch = "true" *) guard u_guard( .a(a) );
  (* dont_touch = "false" *) probe u_probe( .a(a) );
endmodule
""")
for key in ("clk", "io", "syn", "scan", "sta", "blk_a", "blk_b"):
  put("sdc/"+key+".sdc", "create_clock -name "+key+" -period 10 [get_ports a]\n")
for key in ("rtl", "impl"):
  put("upf/"+key+".upf", "create_power_domain PD_"+key.upper()+" -include_scope\n")
put("more/part.tcl", "stage late { sdc ../sdc/sta.sdc }\n")
put("words.tcl", """
set where sdc
mode scan {スキャンのモード}
stdcell {cell_wrap other} -cell LIB_BUF -note "a wrapper"
exclude u_core/u_probe -stage {one two}
keep core
upf upf/rtl.upf
define A=1
stage one -title {最初} -note {a note} {
  define SYNTHESIS B
  sdc $where/clk.sdc
  mode func { sdc $where/io.sdc }
  mode scan { sdc $where/scan.sdc }
  blackbox guard
}
stage two { sdc $where/blk_*.sdc }
stage one { sdc -mode scan sdc/syn.sdc }
foreach name {x y} {
  stage stage_$name { sdc sdc/clk.sdc }
}
source more/part.tcl
stage last {
  source sdc/sta.sdc
  source upf/impl.upf
}
""")
r, d = run(["rtl", "--top", "top", "--flow", "words.tcl"])
same(says(r), [], "all words are known")
same(table(d), {"one": {"func": ["clk.sdc", "io.sdc"], "scan": ["clk.sdc", "scan.sdc", "syn.sdc"]}, "two": {"": ["blk_a.sdc", "blk_b.sdc"]}, "stage_x": {"": ["clk.sdc"]}, "stage_y": {"": ["clk.sdc"]}, "late": {"": ["sta.sdc"]}, "last": {"": ["sta.sdc"]}}, "files: of the stage, of a mode, with *, in a loop, of a sourced file")
same(power(d), {"one": ["rtl.upf"], "two": ["rtl.upf"], "stage_x": ["rtl.upf"], "stage_y": ["rtl.upf"], "late": ["rtl.upf"], "last": ["rtl.upf", "impl.upf"]}, "what stands outside of the stages holds for all")
t = d["flow"]["stages"][0]
same((t["n"], t["note"], t["defs"], t["modes"][1]["n"], t["at"]), ("最初", "a note", ["A=1", "SYNTHESIS", "B"], "スキャンのモード", "words.tcl:9"), "title, note, macros, title of a mode, line")
same([(q["k"], q["n"], q.get("st")) for q in d["flow"]["rules"]], [("cell", ["cell_wrap", "other"], None), ("out", ["u_core/u_probe"], ["one", "two"]), ("keep", ["core"], None), ("box", ["guard"], ["one"])], "rules for all and for single stages")

# ---------------------------------------------------------------- the RTL of a stage
mods = d["mods"]


def tree(key, depth=9):
  return {i["n"]: tree(i["m"], depth-1) for i in mods[key]["insts"]}


same(tree(d["tops"][0][1]), {"u_core": {"u_wrap": {}, "u_probe": {}}, "u_guard": {}, "u_probe": {}}, "the RTL as it is: with all blocks")
same(tree(t["rtl"]["top"]), {"u_core": {"u_wrap": {"u_cell": {}}}, "u_guard": {}, "u_probe": {}}, "with SYNTHESIS: another branch of `ifdef, and nothing between translate_off and translate_on")
ok(all("rtl" in q for q in d["flow"]["stages"]), "A=1 holds for all stages")
same({m["name"]: m["attr"] for m in mods.values() if "attr" in m}, {"guard": ["keep_hierarchy"]}, "attribute of a module")
same([(i["n"], i.get("attr")) for i in mods[d["tops"][0][1]]["insts"]], [("u_core", None), ("u_guard", ["dont_touch"]), ("u_probe", None)], "attribute of an instance; false counts as none")
_, d = run(["rtl", "--top", "top", "--stage", "syn", "--sdc", "sdc/clk.sdc"])
ok("rtl" not in d["flow"]["stages"][0], "a stage without macros takes the RTL as it is")

# what a stage is, from its name, its title or its tool
sys.path.insert(0, os.path.join(ROOT, "src"))
import rtlsch_flow as flows
for want, items in (
  ("syn", ("syn", "synthesis", "1_syn", ("s1", "論理合成"), ("a", "A", "Genus"))), ("dft", ("dft", ("b", "スキャン挿入")))
 ,("pre", ("place", "floorplan", "pre_cts", ("p", "P&R (CTS 前)", "Innovus"))), ("post", ("cts", "route", "post_cts", "post_route", ("p", "P&R (CTS 後)", "Innovus")))
 ,("pnr", ("pnr", "place_route", "par", "mmmc", ("p", "P&R"), ("x", "", "Innovus"))), ("sta", ("sta", "signoff", ("t", "", "Tempus"))), ("sim", ("sim", ("v", "シミュレーション")))
 ,("", ("status", "partition", "atpg", "eco"))
):
  for item in items:
    stage = flows.Stage(item if isinstance(item, str) else item[0], ("", 0))
    stage.title, stage.tool = (list(item[1:])+["", ""])[:2] if not isinstance(item, str) else ("", "")
    same(stage.kind(), want, "kind of "+str(item))

# ---------------------------------------------------------------- files of the tools
put("mmmc.tcl", """
create_library_set -name slow -timing [list /not/there.lib libs/a.lib]
create_rc_corner -name rc
create_delay_corner -name late -library_set slow -rc_corner rc
create_constraint_mode -name func -sdc_files {sdc/clk.sdc
  sdc/io.sdc}
create_constraint_mode -name test -sdc_files sdc/scan.sdc
create_analysis_view -name v1 -constraint_mode func -delay_corner late
create_analysis_view -name v2 -constraint_mode test -delay_corner late
set_analysis_view -setup {v1} -hold {v1 v2}
some_other_command -with {options}
""")
put("libs/a.lib", "library(a) {\n  cell(LIB_BUF) { area : 1; }\n}\n")
for args in (["--mmmc", "mmmc.tcl"], ["--flow", "mmmc.tcl"]):
  r, d = run(["rtl", "--top", "top"]+args)
  same(table(d), {"mmmc": {"func": ["clk.sdc", "io.sdc"], "test": ["scan.sdc"]}}, args[0]+": an MMMC file alone is a stage of its own")
  same([m["views"] for m in d["flow"]["stages"][0]["modes"]], [[["v1", "late", "setup hold"]], [["v2", "late", "hold"]]], args[0]+": its views")
same(says(r), ["mmmc.tcl:11: unknown command some_other_command"], "in a definition file, an unknown command is told")
r, d = run(["rtl", "--top", "top", "--mmmc", "mmmc.tcl"])
same(says(r), [], "in a file of a tool it is passed over, and so are libraries that lie elsewhere")
put("genus.tcl", """
set_db library slow.lib
read_hdl -define SYNTHESIS -sv {rtl/top.sv}
elaborate top
create_mode -name {func test}
read_power_intent -1801 upf/rtl.upf -module top
read_sdc -mode func sdc/clk.sdc
read_sdc -mode test sdc/scan.sdc
set_dont_touch [get_cells u_guard]
syn_generic
""")
put("scenario.tcl", """
analyze -format sverilog -define {SYNTHESIS FAST} rtl/top.sv
load_upf upf/impl.upf
create_scenario func_ss
read_sdc sdc/clk.sdc
create_scenario scan_ss
read_sdc sdc/scan.sdc
current_scenario func_ss
read_sdc sdc/io.sdc
""")
put("tools.tcl", "stage syn { source genus.tcl }\nstage impl { source scenario.tcl }\n")
r, d = run(["rtl", "--top", "top", "--flow", "tools.tcl"])
same(says(r), [], "scripts of the tools are read without warnings")
same(table(d), {"syn": {"func": ["clk.sdc"], "test": ["scan.sdc"]}, "impl": {"func_ss": ["clk.sdc", "io.sdc"], "scan_ss": ["scan.sdc"]}}, "create_mode and read_sdc -mode, create_scenario and current_scenario")
same(power(d), {"syn": ["rtl.upf"], "impl": ["impl.upf"]}, "read_power_intent and load_upf")
same([t["defs"] for t in d["flow"]["stages"]], [["SYNTHESIS"], ["SYNTHESIS", "FAST"]], "macros of read_hdl and analyze")
same([(q["k"], q["n"], q["st"]) for q in d["flow"]["rules"]], [("keep", ["u_guard"], ["syn"])], "set_dont_touch")

# a file of modes that another script reads, options in their short form, views chosen later
put("innovus/modes.tcl", """
create_library_set -name slow -timing $libs
create_constraint_mode -name func -sdc_file $sdc
create_constraint_mode -name test -sdc $test_sdc
create_analysis_view -name v1 -constraint func -delay late
create_analysis_view -name v2 -constraint test -delay late
""")
put("innovus/run.tcl", """
set sdc ../sdc/clk.sdc
set test_sdc ../sdc/scan.sdc
read_mmmc modes.tcl
init_design -setup {v1} -hold {v1 v2}
""")
put("innovus/old.tcl", """
set sdc ../sdc/io.sdc
set test_sdc ../sdc/scan.sdc
set init_mmmc_file modes.tcl
init_design
""")
put("runs.tcl", "stage place { source innovus/run.tcl }\nstage route { source innovus/old.tcl }\nstage sta { set sdc sdc/clk.sdc; set test_sdc sdc/scan.sdc; read_view_definition innovus/modes.tcl }\nstage none { init_design }\n")
r, d = run(["rtl", "--top", "top", "--flow", "runs.tcl"])
same(says(r), [], "read_mmmc, init_mmmc_file, read_view_definition: no warning, not even for the libraries")
same(table(d), {"place": {"func": ["clk.sdc"], "test": ["scan.sdc"]}, "route": {"func": ["io.sdc"], "test": ["scan.sdc"]}, "sta": {"func": ["clk.sdc"], "test": ["scan.sdc"]}, "none": {"": []}}, "their modes, each stage with its own")
same([m["views"] for m in d["flow"]["stages"][0]["modes"]], [[["v1", "late", "setup hold"]], [["v2", "late", "hold"]]], "views that init_design chooses")
r, d = run(["rtl", "--top", "top", "--mmmc", "innovus/modes.tcl"])
same(says(r), ["modes.tcl:3: can't read sdc", "modes.tcl:4: can't read test_sdc"], "a file that needs variables of another script tells what it lacks")
# setup of the Innovus foundation flow
put("found/setup.tcl", """
global vars
set vars(constraint_modes) {func scan}
set vars(func,pre_cts_sdc) {../sdc/clk.sdc ../sdc/syn.sdc}
set vars(func,post_cts_sdc) {../sdc/clk.sdc ../sdc/sta.sdc}
set vars(scan,pre_cts_sdc) ../sdc/scan.sdc
set vars(analysis_views) "v_func v_scan"
set vars(v_func,constraint_mode) func
set vars(v_func,delay_corner) slow
set vars(v_scan,constraint_mode) scan
set vars(v_scan,delay_corner) fast
set vars(active_setup_views) v_func
set vars(active_hold_views) {v_func v_scan}
""")
put("found.tcl", "stage place { source found/setup.tcl }\nstage route { source found/setup.tcl }\nstage last { sdc sdc/io.sdc; source more/none.tcl }\n")
put("more/none.tcl", "set a 1\n")
r, d = run(["rtl", "--top", "top", "--flow", "found.tcl"])
same((says(r), table(d)), ([], {"place": {"func": ["clk.sdc", "syn.sdc"], "scan": ["scan.sdc"]}, "route": {"func": ["clk.sdc", "sta.sdc"], "scan": ["scan.sdc"]}, "last": {"": ["io.sdc"]}}), "array vars: constraints before and after the clock tree")
same([m["views"] for m in d["flow"]["stages"][0]["modes"]], [[["v_func", "slow", "setup hold"]], [["v_scan", "fast", "hold"]]], "its views")

# ---------------------------------------------------------------- the command line
r, d = run(["rtl", "--top", "top", "--upf", "upf/rtl.upf", "--stage", "syn", "--sdc", "sdc/clk.sdc", "--sdc", "sdc/syn.sdc", "--stage", "dft:func", "--sdc", "sdc/clk.sdc", "--stage", "dft:scan", "--sdc", "sdc/scan.sdc", "--stage", "pnr", "--upf", "upf/impl.upf", "--mmmc", "mmmc.tcl"])
same(table(d), {"syn": {"": ["clk.sdc", "syn.sdc"]}, "dft": {"func": ["clk.sdc"], "scan": ["scan.sdc"]}, "pnr": {"func": ["clk.sdc", "io.sdc"], "test": ["scan.sdc"]}}, "--stage NAME[:MODE] with --sdc and --mmmc")
same(power(d), {"syn": ["rtl.upf"], "dft": ["rtl.upf"], "pnr": ["impl.upf"]}, "--upf in front of the stages holds for those without one")
same([t["n"] for t in d["flow"]["stages"]], ["論理合成", "DFT", "P&R"], "usual names have a title")
same([q["n"] for q in d["upf"]], ["rtl.upf"], "and it is there without a stage, too")
r, d = run(["rtl", "--top", "top", "--sdc", "sdc/clk.sdc", "--upf", "upf/rtl.upf"])
ok("flow" not in d and [q["n"] for q in d["sdc"]]==["clk.sdc"], "without a stage everything is as before")
r, d = run(["rtl", "--top", "top", "--flow", "words.tcl", "--stage", "two", "--sdc", "sdc/io.sdc", "--stage", "new", "--sdc", "sdc/io.sdc"])
same((table(d)["two"], table(d)["new"]), ({"": ["blk_a.sdc", "blk_b.sdc", "io.sdc"]}, {"": ["io.sdc"]}), "--stage adds to the stages of the definition file")
r, d = run(["rtl", "--top", "top", "--flow", "nowhere.tcl"])
ok(d is None and r.returncode==2 and "not readable: nowhere.tcl" in r.stderr, "a definition file that is not there")

# ---------------------------------------------------------------- libraries
put("libs/b.lib.gz", "library(b) {\n  cell(\"LIB_BUF\") {\n    is_macro_cell : true;\n  }\n}\n")
put("libs/c.lib", "library(c) {\n  /* cell(OLD) */\n  cell ( LIB_BUF ) {\n    memory() { type : ram; }\n  }\n  cell (AND2) { area : 1; }\n}\n")
put("libs/d.lef", "VERSION 5.8 ;\nMACRO LIB_BUF\n  CLASS CORE ;\nEND LIB_BUF\nMACRO guard\n  CLASS BLOCK ;\nEND guard\nEND LIBRARY\n")
put("libs/e.v", "module LIB_BUF( A, Y );\nendmodule\n")
for name, want in (("a.lib", {"LIB_BUF": "cell"}), ("b.lib.gz", {"LIB_BUF": "macro"}), ("c.lib", {"LIB_BUF": "macro"}), ("d.lef", {"LIB_BUF": "cell", "guard": "macro"}), ("e.v", {"LIB_BUF": "cell"})):
  put("lib.tcl", "library libs/"+name+"\ndefine SYNTHESIS\nstage syn { }\n")
  _, d = run(["rtl", "--top", "top", "--flow", "lib.tcl"])
  same(d["flow"].get("lib"), want, "library "+name)

# directions of the pins of cells without source
put("rtl2/pins.sv", """
module pins( input logic clk, input logic [3:0] a, output logic [3:0] q, output logic free );
  RAM4 u_ram( .CK(clk), .A(a), .Q(q), .TEST(), .SPARE(free) );
endmodule
""")
put("libs/ram.lib", """library(l) {
  cell(OTHER) { pin(A) { direction : output; } }
  cell(RAM4) {
    memory() { type : ram; }
    pg_pin(VDD) { pg_type : primary_power; direction : inout; }
    pin(CK) { direction : input; clock : true; }
    bus(A) { bus_type : b4; direction : "input"; pin(A[0]) { capacitance : 1; } }
    bus(Q) { bus_type : b4; pin("Q[3:0]") { direction : output; } }
    pin(TEST) { direction : output; }
  }
  cell(LAST) { pin(CK) { direction : output; } }
}
""")
put("libs/ram.lef", "MACRO RAM4\n  CLASS BLOCK ;\n  PIN CK\n    DIRECTION INPUT ;\n  END CK\n  PIN A[0]\n    DIRECTION INPUT ;\n  END A[0]\n  PIN Q[0]\n    DIRECTION OUTPUT TRISTATE ;\n  END Q[0]\n  PIN TEST\n    DIRECTION INOUT ;\n  END TEST\nEND RAM4\nEND LIBRARY\n")
for name, test in (("ram.lib", "o"), ("ram.lef", "io")):
  put("pins.tcl", "library libs/"+name+"\nstage syn { }\n")
  r, d = run(["rtl2", "--flow", "pins.tcl"])
  m = next(m for m in d["mods"].values() if m["name"]=="RAM4")
  same({p["n"]: (p["d"], p.get("g", 0)) for p in m["ports"]}, {"CK": ("i", 0), "A": ("i", 0), "Q": ("o", 0), "TEST": (test, 0), "SPARE": ("o", 1)}, name+": pins of the library, the last one is inferred")
  same((m["clk"], d["flow"]["lib"]), (["CK"], {"RAM4": "macro"}), name+": its clock, and that it is a macro")
  ok("  no source, but in the library: RAM4" in r.stdout.split("\n"), name+": the program tells that it knows the cell")
r, d = run(["rtl2"])
m = next(m for m in d["mods"].values() if m["name"]=="RAM4")
same({p["n"]: (p["d"], p.get("g", 0)) for p in m["ports"]}, {"CK": ("i", 1), "A": ("i", 1), "Q": ("o", 1), "TEST": ("u", 0), "SPARE": ("o", 1)}, "without a library all of them are inferred")

# ---------------------------------------------------------------- mistakes
put("wrong.tcl", """# mistakes
set dir sdc

bogus x
stage syn {
  tool Genus

  sdc $undefined/x.sdc
  # a comment
  if {1} {
    bogus2 y
  }
  mode func {
    sdc sdc/clk.sdc

    sdc nothing.sdc
  }
}
stdcell
stage later { sdc sdc/clk.sdc }
stage open {
  sdc sdc/io.sdc
""")
r, d = run(["rtl", "--top", "top", "--flow", "wrong.tcl"])
got = says(r)
same([int(t.split(":")[1]) for t in got], [4, 8, 10, 16, 19, 21], "every mistake with its line, inside of an if with that of the if: "+" | ".join(got))
same(table(d), {"syn": {"func": ["clk.sdc"]}, "later": {"": ["clk.sdc"]}}, "the rest is read")
same(d["flow"]["miss"], [["syn", "func", "nothing.sdc"]], "the page knows what is missing")
put("loop.tcl", "stage a { sdc sdc/clk.sdc }\nwhile {1} { set x 1 }\n")
r, d = run(["rtl", "--top", "top", "--flow", "loop.tcl"])
ok(any("stopped after" in t for t in says(r)) and table(d)=={"a": {"": ["clk.sdc"]}}, "a loop without an end is stopped")
put("self.tcl", "source self.tcl\nstage a { sdc sdc/clk.sdc }\n")
r, d = run(["rtl", "--top", "top", "--flow", "self.tcl"])
same((says(r), table(d)), ([], {"a": {"": ["clk.sdc"]}}), "a file that reads itself")
put("empty.tcl", "# nothing\n")
r, d = run(["rtl", "--top", "top", "--flow", "empty.tcl"])
same(d["flow"]["stages"], [], "a file without stages")

# ---------------------------------------------------------------- a definition to begin with
res = subprocess.run([sys.executable, os.path.join(ROOT, "src", "rtlsch.py"), "--flow-template"], capture_output=True, text=True)
ok(res.returncode==0 and res.stdout.startswith("# "), "--flow-template")
put("new/my_flow.tcl", res.stdout)
for name in ("clocks", "io", "exceptions", "syn", "scan_shift", "scan_capture", "signoff"):
  put("new/sdc/"+name+".sdc", "create_clock -name c -period 10 [get_ports a]\n")
for name in ("top", "top_impl"):
  put("new/upf/"+name+".upf", "create_power_domain PD -include_scope\n")
for name in ("mmmc", "mmmc_post_cts"):
  put("new/innovus/"+name+".tcl", "create_constraint_mode -name func -sdc_files [file dirname [info script]]/../sdc/clocks.sdc\n")
r, d = run(["rtl", "--top", "top", "--flow", "new/my_flow.tcl"])
same(says(r), [], "it is read without a warning when the files are there")
same([(t["id"], t["kind"], len(t["modes"])) for t in d["flow"]["stages"]], [("syn", "syn", 1), ("dft", "dft", 3), ("place", "pre", 1), ("route", "post", 1), ("sta", "sta", 3)], "with all stages")

# ---------------------------------------------------------------- a UVM testbench
SIM = os.path.join(ROOT, "sample", "project", "verif", "project", "sim")
put("bench.tcl", "stage syn { define SYNTHESIS }\nstage sim { upf "+SIM+"/upf/testbench.upf }\n")
r, d = run(["-F", os.path.join(SIM, "bulid", "design_rtl.f"), "-F", os.path.join(SIM, "bulid", "testbench.f"), "--test", "img_ss__crop", "--flow", "bench.tcl"])
same(says(r), ["define of a stage: not used in a design with a UVM testbench"], "a stage of a testbench has no RTL of its own")
same(power(d), {"syn": [], "sim": ["testbench.upf", "(design_rtl.upf)"]}, "its files are read")

print("test_flow: %d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
