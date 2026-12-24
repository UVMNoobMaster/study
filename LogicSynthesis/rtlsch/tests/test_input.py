#!/usr/bin/env python3
"""Input handling: directory, file list, xrun log, both, and failure cases."""
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLE = os.path.join(ROOT, "sample")
LOG = os.path.join(SAMPLE, "xrun_format_example.log")
passed = 0
failed = 0


def run(args, cwd):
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


def same(a, b):
  """Equal module records apart from the file table."""
  return json.dumps(a["mods"], sort_keys=True)==json.dumps(b["mods"], sort_keys=True)


TMP = tempfile.mkdtemp()
_, ref = run(["rtl"], SAMPLE)
ok(ref is not None and ref["tops"][0][0]=="soc_top", "directory, automatic top")
ok(ref["meta"]["instances"]==30, "30 module instances")
_, d = run(["-f", "rtl.f", "--top", "soc_top"], SAMPLE)
ok(d is not None and same(d, ref), "file list equals directory")
r, d = run(["--log", LOG], "/")
ok(d is not None and same(d, ref), "log only equals directory")
ok(d["meta"]["log"]["summary"]["Modules"][0]==29, "summary parsed")
ok([q["n"] for q in d["upf"]]==["soc_top.upf", "img_ss.upf"], "UPF named by -lps_1801 in the log, and the one it reads")
ok("(match)" in r.stdout, "count check passes")
r, d = run(["--log", LOG, "--top", "img_ss"], "/")
ok("(differs)" in r.stdout, "count difference is reported")
r, d = run(["--log", LOG], "/")
ok(d["meta"]["log"]["warn"]==1, "warning counted")
_, d = run(["--log", LOG, os.path.join(SAMPLE, "rtl")], "/")
ok(d is not None and same(d, ref), "log and directory together")
moved = os.path.join(TMP, "elsewhere")
os.makedirs(moved)
shutil.copy(LOG, os.path.join(moved, "xrun.log"))
r, d = run(["--log", os.path.join(moved, "xrun.log")], "/")
ok(d is None and r.returncode==2 and "no connections" in r.stderr, "log without RTL is refused with a reason")
ok("not readable" in r.stderr and "soc_top.upf" in r.stderr, "UPF of a moved log is reported as missing")
_, d = run(["--log", os.path.join(moved, "xrun.log"), os.path.join(SAMPLE, "rtl")], "/")
ok(d is not None and same(d, ref), "moved log with RTL directory")
_, d = run(["--log", os.path.join(moved, "xrun.log"), "--log-cwd", SAMPLE], "/")
ok(d is not None and same(d, ref), "moved log with --log-cwd")
text = open(LOG, encoding="utf-8").read().replace("./rtl/", "/proj/old/rtl/")
with open(os.path.join(moved, "abs.log"), "w", encoding="utf-8") as fh:
  fh.write(text)
_, d = run(["--log", os.path.join(moved, "abs.log"), "--path-map", "/proj/old="+SAMPLE], "/")
ok(d is not None and same(d, ref), "--path-map")
_, d = run(["rtl", "--blackbox", "img_ss"], SAMPLE)
names = [m["name"] for m in d["mods"].values()]
ok("img_crop" not in names and "img_ss" in names, "--blackbox stops the extraction")
unk = [m for m in ref["mods"].values() if m.get("unk")][0]
dirs = {p["n"]: p["d"] for p in unk["ports"]}
want = {"clk": "i", "rst_n": "i", "s_axis_tvalid": "i", "s_axis_tready": "o", "s_axis_tdata": "i", "s_axis_tlast": "i", "link_up": "o", "err": "o", "pcie_txp": "o", "pcie_txn": "o", "pcie_rxp": "i", "pcie_rxn": "i"}
ok(dirs==want, "directions of the source-less IP inferred "+str(dirs))
# a view that was saved in the page is stored in the new page
view = {"fmt": "rtlsch-view-1", "state": {"root": ["soc_top"], "depth": 2}}
with open(os.path.join(TMP, "view.json"), "w", encoding="utf-8") as fh:
  json.dump(view, fh)
_, d = run(["rtl", "--view", os.path.join(TMP, "view.json")], SAMPLE)
ok(d is not None and d["view"]==view["state"] and same(d, ref), "--view")
r, d = run(["rtl", "--view", LOG], SAMPLE)
ok(d is None and r.returncode==2 and "--view" in r.stderr, "--view refuses other files")
# rules for the names of an own interface
rules = os.path.join(SAMPLE, "legacy_axi_ifdef.json")
_, d = run(["rtl", "--if-def", rules], SAMPLE)
ok(d is not None and d["ifdefs"]["protocols"][0]["id"]=="AXI" and same(d, ref), "--if-def")
for text in ('{"protocols": [{"id": "X", "sig": ["a", "b"]}]}', '{"families": [{"id": "X"}]}', "{}", "no JSON"):
  with open(os.path.join(TMP, "rules.json"), "w", encoding="utf-8") as fh:
    fh.write(text)
  r, d = run(["rtl", "--if-def", os.path.join(TMP, "rules.json")], SAMPLE)
  ok(d is None and r.returncode==2 and "--if-def" in r.stderr, "--if-def refuses "+text)
# a missing output folder is made, and a place that cannot be written is named
deep = os.path.join(TMP, "new", "folder", "a.html")
r = subprocess.run([sys.executable, os.path.join(ROOT, "src", "rtlsch.py"), "--top", "soc_top", "rtl", "-o", deep], cwd=SAMPLE, capture_output=True, text=True)
ok(r.returncode==0 and os.path.getsize(deep)>100000, "missing output folder is made")
r = subprocess.run([sys.executable, os.path.join(ROOT, "src", "rtlsch.py"), "--top", "soc_top", "rtl", "-o", TMP], cwd=SAMPLE, capture_output=True, text=True)
ok(r.returncode!=0 and "cannot write" in r.stderr and "Traceback" not in r.stderr, "output that cannot be written")

# ---- power intent, constraints and the text of the RTL
upf = os.path.join(SAMPLE, "upf", "soc_top.upf")
sdc = os.path.join(SAMPLE, "sdc", "soc_top.sdc")


def raw(path):
  with open(path, encoding="utf-8") as fh:
    return fh.read()


_, d = run(["rtl", "--upf", upf, "--sdc", sdc], SAMPLE)
ok([(q["n"], q.get("by")) for q in d["upf"]]==[("soc_top.upf", None), ("img_ss.upf", 1)], "--upf, with the file that is loaded")
ok(d["upf"][0]["t"]==raw(upf) and d["sdc"][0]["t"]==raw(sdc), "their text is unchanged")
ok("upf" not in ref and "sdc" not in ref, "nothing is added without the options")
ok(len(d["src"])==len(d["files"]) and all(t==raw(os.path.join(SAMPLE, "rtl", f)) for f, t in zip(d["files"], d["src"])), "the RTL text belongs to its files")
ok(sorted(d["files"])==sorted(os.listdir(os.path.join(SAMPLE, "rtl"))), "all files, also that of the interface")
ok(d["ifs"]["axis_if"][:2]==[d["files"].index("axis_if.sv"), 2], "place where the interface is defined")
_, d = run(["rtl", "--no-source"], SAMPLE)
ok("src" not in d and same(d, ref), "--no-source")
r, d = run(["rtl", "--upf", "nowhere.upf"], SAMPLE)
ok(d is None and r.returncode==2 and "not readable: nowhere.upf" in r.stderr, "--upf that does not exist")
# every line number leads to the name it belongs to
_, d = run(["rtl"], SAMPLE)
wrong = []
for mod in d["mods"].values():
  if( mod.get("unk") ):
    continue
  text = d["src"][mod["loc"][0]].split("\n")
  wrong += [mod["name"]] if mod["name"] not in text[mod["loc"][1]-1] else []
  wrong += [mod["name"]+"."+q["n"] for q in mod["ports"] if q["n"] not in text[q["l"]-1]]
  wrong += [mod["name"]+"."+n for n, q in mod["sig"].items() if n.split(".")[-1].split("[")[0] not in text[q[2]-1]]
  wrong += [mod["name"]+"."+q["n"] for q in mod["insts"] if q["n"].split(".")[-1].split("[")[0] not in "\n".join(text[q["loc"][1]-1:(q["loc"]+[q["loc"][1]])[2]])]
  wrong += [mod["name"]+"."+q["n"] for q in mod["regs"] if q["n"] not in "\n".join(text[q["loc"][1]-1:(q["loc"]+[q["loc"][1]])[2]])]
ok(wrong==[], "lines of modules, ports, signals, instances and registers "+str(wrong[:5]))
# state machines behind the control signals
_, d = run(["rtl", "--upf", upf], SAMPLE)
found = {m["name"]: m["fsm"] for m in d["mods"].values() if "fsm" in m}
ok(list(found)==["pmu_dom"] and len(found["pmu_dom"])==1, "only the power controller is followed "+str(list(found)))
fsm = found["pmu_dom"][0]
states = [s[0] for s in fsm["st"]]
ok(states==["ST_START", "ST_RUN", "ST_QREQ", "ST_DENIED", "ST_ISO", "ST_SAVE", "ST_RESET", "ST_OFF", "ST_PWRUP", "ST_RELEASE", "ST_RESTORE", "ST_DEISO"] and fsm["rst"]==0, "its 12 states "+str(states))


def value(name, state):
  return fsm["v"][states.index(state)][fsm["sig"].index(name)]


off = {s for s in states if value("pwr_on", s)=="0"}
iso = {s for s in states if value("isolate", s)=="1"}
ok(off=={"ST_OFF"} and off<iso and value("save", "ST_SAVE")=="1" and value("restore", "ST_RESTORE")=="1", "power is only off while the outputs are isolated")
case = os.path.join(ROOT, "tests", "power_cases.sv")
_, d = run([case, "--upf", os.path.join(ROOT, "tests", "power_controls.upf")], "/")
fsm = [m["fsm"][0] for m in d["mods"].values() if "fsm" in m][0]
states = [s[0] for s in fsm["st"]]
ok([[s, [states[i] for i in fsm["nx"][k]]] for k, s in enumerate(states)]==[["S_ON", ["S_ISO"]], ["S_ISO", ["S_SAVE"]], ["S_SAVE", ["S_OFF"]], ["S_OFF", ["S_UP"]], ["S_UP", ["S_BACK"]], ["S_BACK", ["S_ON"]]], "states behind a conditional assignment "+str(states))
# names of control signals, as they are written with and without Tcl
sys.path.insert(0, os.path.join(ROOT, "src"))
import rtlsch  # noqa: E402

NAMES = [
  ("create_power_switch S -control_port {en u_pmu/pwr_on[3]} -on_state {on in {en}}", {("u_pmu", "pwr_on")})
 ,("create_power_switch S -control_port [list en u_pmu/pwr\\[$i\\]] -on_state {on in {en}}", {("u_pmu", "pwr")})
 ,("set enable {u_a/en_x[2] en_y}\ncreate_power_switch S -control_port \"en [lindex $enable $i]\"", {("u_a", "en_x"), ("", "en_y")})
 ,("set p u_top/u_pmu\nset_isolation I -isolation_signal $p/iso_n -isolation_sense low", {("u_pmu", "iso_n")})
 ,("foreach d {cpu img} { set_isolation I_$d -isolation_signal u_pmu/iso_$d }", {("u_pmu", "iso_*")})
 ,("set_retention R -save_signal {gen[1].u_ctl/save posedge} -restore_signal {gen[1].u_ctl/restore high}", {("u_ctl", "save"), ("u_ctl", "restore")})
 ,("add_power_state S -state {ON -logic_expr {u_pmu/pwr_a && !u_pmu/off}}", {("u_pmu", "pwr_a"), ("u_pmu", "off")})
 ,("proc iso {s} { set_isolation I -isolation_signal $s }", {("", "*")})
]
for text, want in NAMES:
  got = rtlsch.control_names([("a.upf", text, True)])
  ok(got==want, "control signals in "+text+": "+str(got))
# a name that only Tcl knows still leads to the state machine
with open(os.path.join(TMP, "loop.upf"), "w", encoding="utf-8") as fh:
  fh.write("proc iso {s} { set_isolation I -isolation_signal $s }\niso u_pmu/u_dom_ctl/iso[1]\n")
_, d = run([os.path.join(ROOT, "tests", "power_vector.sv"), "--upf", os.path.join(TMP, "loop.upf")], "/")
ok(sum(len(m.get("fsm", [])) for m in d["mods"].values())==4, "states without a name of a control signal")
# a library folder is searched for modules, not read as a whole
os.makedirs(os.path.join(TMP, "lib"), exist_ok=True)
with open(os.path.join(TMP, "lib", "broken.sv"), "w", encoding="utf-8") as fh:
  fh.write("module broken ( this is no Verilog\n")
with open(os.path.join(TMP, "lib", "cell_a.sv"), "w", encoding="utf-8") as fh:
  fh.write("module cell_a ( input logic a, output logic y );\n  assign y = !a;\nendmodule\n")
with open(os.path.join(TMP, "use.sv"), "w", encoding="utf-8") as fh:
  fh.write("module use_lib ( input logic a, output logic y );\n  cell_a u_cell_a ( .a(a), .y(y) );\nendmodule\n`pragma protect begin_protected\n`pragma protect data_block\nQUJDREVGRw==\n`pragma protect end_protected\n")
_, d = run(["-y", os.path.join(TMP, "lib"), "+libext+.sv", os.path.join(TMP, "use.sv")], "/")
ok(d is not None and d["meta"]["diag"]["err"]==0 and sorted(m["name"] for m in d["mods"].values())==["cell_a", "use_lib"] and d["meta"]["unknown"]==[], "-y searches a library folder")
ok("QUJD" not in d["src"][0] and d["src"][0].count("\n")==7, "encrypted parts are left out of the text, the line numbers stay")
print("test_input: %d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
