#!/usr/bin/env python3
"""Input handling: directory, file list, xrun log, both, UPF files that read
other files, and failure cases."""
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


def run(args, cwd, **env):
  """Result of the program, and its JSON. env: environment variables"""
  out = os.path.join(TMP, "o.json")
  if( os.path.exists(out) ):
    os.remove(out)
  res = subprocess.run([sys.executable, os.path.join(ROOT, "src", "rtlsch.py"), "-o", os.path.join(TMP, "o.html"), "--json", out]+args, cwd=cwd, capture_output=True, text=True, env={**os.environ, **env})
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
# ---- UPF files that read other ones
# the Tcl that decides about it: names of the files, as a Tcl shell gives them
with open(os.path.join(ROOT, "tests", "tcl_files.txt"), encoding="utf-8") as fh:
  CASES = [q.split("\n----\n") for q in fh.read()[:-1].split("\n====\n")]
SHELL = r"""
proc load_upf {args} {
  set k 0
  while {$k<[llength $args]} {
    set w [lindex $args $k]
    if {$w eq "-hide_globals"} { incr k; continue }
    if {[string match -* $w] && ![string is double $w]} { incr k 2; continue }
    puts $w
    return 1
  }
}
proc unknown {args} { return "" }
set part ""
foreach line [split [read stdin] "\n"] {
  append part $line "\n"
  if {![info complete $part]} { continue }
  if {[catch {uplevel #0 $part}]==2} { break }
  set part ""
}
"""
with open(os.path.join(TMP, "shell.tcl"), "w", encoding="utf-8") as fh:
  fh.write(SHELL)
for script, want in CASES:
  names = []
  reader = rtlsch.Tcl(names.append, lambda n: None)
  reader.file("top.upf", script)
  ok(names==want.split("\n"), "files read by "+script[:60]+"...: "+str(names)[:200])
if( shutil.which("tclsh") ):
  for script, want in CASES:
    r = subprocess.run(["tclsh", os.path.join(TMP, "shell.tcl")], input=script, capture_output=True, text=True)
    ok(r.stdout==want+"\n", "the stored names are those of tclsh: "+script[:60])
else:
  print("  tclsh is not installed, compared with stored names only")

# a project in which every IP has a file of the same name, and a testbench
WORK = os.path.join(TMP, "work", "proj")
BLOCK = "create_power_domain PD\n"


def write(name, text):
  path = os.path.join(WORK, name)
  os.makedirs(os.path.dirname(path), exist_ok=True)
  with open(path, "w", encoding="utf-8") as fh:
    fh.write(text)
  return path


def texts(data):
  """Files of the UPF, with + for those that another one reads."""
  return [q["n"]+( "+" if q.get("by") else "" ) for q in data["upf"]] if data else None


IP = "design/ip/%s/upf/design_rtl.upf"
for ip in ("soc_top", "img_ss", "cpu_ss"):
  write(IP % ip, "upf_version 2.1\nset_design_top "+ip+"\n"+BLOCK)
write(IP % "soc_top", "upf_version 2.1\nset ip [file dirname [info script]]/../..\nforeach {name inst} {img_ss u_img_ss cpu_ss u_cpu_ss} {\n  load_upf $ip/$name/upf/design_rtl.upf -scope $inst\n}\n")
tb = write("verif/proj/sim/upf/testbench.upf", "load_upf $env(PROJ_ROOT)/design/ip/soc_top/upf/design_rtl.upf -scope hw_top/u_dut\n")
SOC = ["soc_top/upf/design_rtl.upf", "img_ss/upf/design_rtl.upf+", "cpu_ss/upf/design_rtl.upf+"]
r, d = run(["rtl", "--upf", os.path.join(WORK, IP % "soc_top")], SAMPLE)
ok(texts(d)==SOC and r.stderr=="", "files of the same name, found through info script: "+str(texts(d))+r.stderr)
r, d = run(["rtl", "--upf", tb], SAMPLE, PROJ_ROOT=WORK)
ok(texts(d)==["verif/proj/sim/upf/testbench.upf"]+["design/ip/"+n+( "" if n.endswith("+") else "+" ) for n in SOC] and r.stderr=="", "a testbench with a path from the environment: "+str(texts(d))+r.stderr)
ok([q.get("env") for q in d["upf"]]==[{"PROJ_ROOT": "."}, None, None, None], "the variable is stored for the file that uses it "+str([q.get("env") for q in d["upf"]]))
with open(os.path.join(TMP, "o.html"), encoding="utf-8") as fh:
  ok(TMP not in fh.read(), "the page does not tell where the files are")
r, d = run(["rtl", "--upf", tb], SAMPLE)
ok(texts(d)==["testbench.upf"] and "environment variable PROJ_ROOT is not set" in r.stderr, "an environment variable without a value is reported "+r.stderr)
r, d = run(["rtl", "--upf", tb], WORK, PROJ_ROOT=os.path.join(TMP, "nothing"))
ok(d is None and r.returncode==2, "no RTL in this folder")
r, d = run(["rtl", "--upf", tb], SAMPLE, PROJ_ROOT="/nothing")
ok(texts(d)==["testbench.upf"] and "not readable: /nothing/design/ip/soc_top/upf/design_rtl.upf (named in testbench.upf)" in r.stderr, "a file that is not there is reported "+r.stderr)

FORMS = [
  ("set a variable", "set d ../../img_ss/upf\nload_upf $d/design_rtl.upf -scope u_img_ss")
 ,("file join", "load_upf [file join [file dirname [info script]] .. .. img_ss upf design_rtl.upf] -scope u_img_ss")
 ,("an array", "array set u {img ../../img_ss/upf/design_rtl.upf}\nload_upf $u(img) -scope u_img_ss")
 ,("a procedure", "proc sub {n {inst u_$n}} { load_upf ../../$n/upf/design_rtl.upf -scope $inst }\nsub img_ss")
 ,("a condition", "if { [file exists ../../img_ss/upf/design_rtl.upf] && ![file exists nowhere.upf] } {\n  load_upf ../../img_ss/upf/design_rtl.upf -scope u_img_ss\n} else { load_upf nowhere.upf }")
 ,("a default for the environment", "set d [expr {[info exists env(NOT_SET_AT_ALL)] ? $env(NOT_SET_AT_ALL) : \"../..\"}]\nload_upf $d/img_ss/upf/design_rtl.upf")
 ,("glob", "foreach f [glob -directory [file dirname [info script]]/../../img_ss/upf *.upf] { load_upf $f -scope u_img_ss }")
 ,("options first", "load_upf -hide_globals -scope {u_img_ss} \\\n  \"../../img_ss/upf/design_rtl.upf\"")
 ,("load_upf_protected", "load_upf_protected ../../img_ss/upf/design_rtl.upf -hide_globals -scope u_img_ss")
 ,("a loop over objects of the design", "foreach i [find_objects . -pattern u_img* -object_type inst] { load_upf ../../img_ss/upf/design_rtl.upf -scope $i }")
]
for name, text in FORMS:
  path = write("design/ip/form/upf/form.upf", text+"\n")
  r, d = run(["rtl", "--upf", path], SAMPLE)
  ok(texts(d)==["form/upf/form.upf", "img_ss/upf/design_rtl.upf+"] and r.stderr=="", "file named by "+name+": "+str(texts(d))+r.stderr)
write("design/ip/form/upf/more.tcl", "set d ../../img_ss/upf\nproc sub {n} { load_upf $n -scope u_img_ss }\nsource more.tcl\n")
path = write("design/ip/form/upf/form.upf", "source more.tcl\nsub $d/design_rtl.upf\n# load_upf nowhere.upf\n")
r, d = run(["rtl", "--upf", path], SAMPLE)
ok(texts(d)==["form/upf/form.upf", "form/upf/more.tcl+", "img_ss/upf/design_rtl.upf+"] and r.stderr=="", "variables and procedures of a file that is read, which also reads itself: "+str(texts(d))+r.stderr)
write("design/ip/form/upf/own.upf", "set d nowhere\nset e(x) nowhere\n")
path = write("design/ip/form/upf/form.upf", "set d ../../img_ss/upf\nset e(x) $d\nload_upf_protected own.upf\nload_upf $d/design_rtl.upf\nload_upf $e(x)/design_rtl.upf\n")
r, d = run(["rtl", "--upf", path], SAMPLE)
ok(texts(d)==["form/upf/form.upf", "form/upf/own.upf+", "img_ss/upf/design_rtl.upf+"] and r.stderr=="", "load_upf_protected keeps the variables of the caller: "+str(texts(d))+r.stderr)
r, d = run(["rtl", "--upf", os.path.join(WORK, IP % "img_ss"), "--upf", os.path.join(WORK, IP % "soc_top")], SAMPLE)
ok(texts(d)==["img_ss/upf/design_rtl.upf+", "soc_top/upf/design_rtl.upf", "cpu_ss/upf/design_rtl.upf+"], "a file that is given and also read is no start of its own: "+str(texts(d)))
path = write("design/ip/form/upf/form.upf", "load_upf ../../img_ss/upf/design_rtl.upf\nwhile 1 { incr i }\n")
r, d = run(["rtl", "--upf", path], SAMPLE)
ok(texts(d)==["form/upf/form.upf", "img_ss/upf/design_rtl.upf+"] and "stopped after" in r.stderr, "an endless loop ends")
path = write("design/ip/form/upf/form.upf", "load_upf upf/soc_top.upf -scope hw_top/u_dut\nload_upf /proj/old/upf/img_ss.upf -scope hw_top/u_dut/u_img_ss\n")
with open(LOG, encoding="utf-8") as fh:
  text = fh.read()
with open(os.path.join(moved, "lps.log"), "w", encoding="utf-8") as fh:
  fh.write(text.replace("-lps_1801 ./upf/soc_top.upf", "-lps_1801 "+path))
r, d = run(["--log", os.path.join(moved, "lps.log"), "--log-cwd", SAMPLE, "--path-map", "/proj/old="+SAMPLE], "/")
ok([os.path.basename(t) for t in texts(d) or []]==["form.upf", "soc_top.upf+", "img_ss.upf+"] and r.stderr=="", "names in the UPF of a log: from the folder of the simulation, and with --path-map "+str(texts(d))+r.stderr)
hurt = os.path.join(TMP, "hurt")
path = write("design/ip/form/upf/form.upf", "exec touch "+hurt+"\nset f [open "+hurt+" w]\nputs $f x\nclose $f\nfile mkdir "+hurt+"\nfile delete ../../img_ss/upf/design_rtl.upf\nload_upf ../../img_ss/upf/design_rtl.upf\n")
r, d = run(["rtl", "--upf", path], SAMPLE)
ok(not os.path.exists(hurt) and texts(d)==["form/upf/form.upf", "img_ss/upf/design_rtl.upf+"], "commands that would change files do nothing")
# secrets of the environment stay outside, only what a file names is stored
r, d = run(["rtl", "--upf", tb], SAMPLE, PROJ_ROOT=WORK, OTHER_KEY="secret-value-1234")
with open(os.path.join(TMP, "o.html"), encoding="utf-8") as fh:
  ok("secret-value-1234" not in fh.read(), "other variables of the environment are not stored")
told = [rtlsch.plain_value(v, "/a/b") for v in ("fast", "/a/b", "/a/b/c", "/a", "/", "/x/y/z", "/p:/q", "u_x/u_y")]
ok(told==["fast", ".", "c", "..", "../..", "z", "q", "u_y"], "paths in variables are told only as far as needed "+str(told))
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
# names on the command line: a module is wanted, and something else is given
def source(name, text):
  path = os.path.join(TMP, name)
  with open(path, "w", encoding="utf-8") as fh:
    fh.write(text)
  return path


NAMES = source("names.sv", """interface bus_if ( input logic clk ); endinterface
package some_pkg; endpackage
class some_test; int u_leaf; endclass
module leaf #( parameter W = 1 ) ( input logic a ); endmodule
module other ( input logic a ); endmodule
module mid ( input logic a );
  leaf u_leaf ( .a(a) ), u_leaf_2 ( .a(a) );
  for( genvar i = 0; i<2; i++ ) begin : g_lane
    leaf #( .W(2) ) u_lane [1:0] ( .a({a,a}) );
  end
endmodule
module side ( input logic a ); other u_leaf ( .a(a) ); endmodule
module whole ( input logic a );
  mid u_mid ( .a(a) );
  side u_side ( .a(a) );
  bus_if u_bus ( .clk(a) );
  if( 0 ) begin : g_off
    gone u_gone ( .a(a) );
  end
endmodule
bind mid other u_bound ( .a(a) );
""")
NEEDS = source("needs.sv", """module need_two #( parameter int A, B, parameter int C = 1, localparam int D = A+B ) ( input logic [D-1:0] d ); endmodule
""")
TYPES = source("types.sv", "module need_t #( parameter type T ) ( input T d ); endmodule\n")
RING = source("ring.sv", """module ring_a ( input logic a ); ring_b u_ring_b ( .a(a) ); endmodule
module ring_b ( input logic a ); ring_a u_ring_a ( .a(a) ); endmodule
""")
for args, text in (
    (["rtl", "--top", "u_noc_ss"], "--top u_noc_ss: this is an instance of the module noc_ss. Write --top noc_ss")
   ,(["rtl", "--top", "soc_top.u_noc_ss"], "--top soc_top.u_noc_ss: this is an instance of the module noc_ss. Write --top noc_ss")
   ,(["rtl", "--top", "soc_top/u_img_ss/g_lane[1].u_img_crop"], "this is an instance of the module img_crop. Write --top img_crop")
   ,(["rtl", "--top", "soc_top.noc_ss"], "write the name of the module alone, --top noc_ss")
   ,(["rtl", "-top", "u_noc_ss"], "-top u_noc_ss: this is an instance of the module noc_ss. Write -top noc_ss")
   ,(["--log", LOG, "--top", "u_img_ss"], "--top u_img_ss: this is an instance of the module img_ss. Write --top img_ss")
   ,(["rtl", "--top", "SOC_TOP"], "no module has this name. Did you mean soc_top?")
   ,(["rtl/noc_ss.sv", "--top", "u_noc_ss"], "no module has this name. Did you mean noc_ss?")
   ,(["rtl", "--top", "nothing"], "no module has this name. Modules that nobody instantiates: soc_top")
   ,([NAMES, "--top", "bus_if"], "this is an interface, not a module")
   ,([NAMES, "--top", "some_pkg"], "this is a package, not a module")
   ,([NAMES, "--top", "some_test"], "this is a class, not a module")
   ,([NAMES, "--top", "u_bus"], "this is an instance of the interface bus_if, not of a module")
   ,([NAMES, "--top", "u_leaf"], "instances of several modules have this name. Write --top with one of them: leaf, other")
   ,([NAMES, "--top", "whole.u_mid.u_leaf"], "this is an instance of the module leaf. Write --top leaf")
   ,([NAMES, "--top", "whole/u_side/u_leaf"], "this is an instance of the module other. Write --top other")
   ,([NAMES, "--top", "whole.u_mid.g_lane[0].u_lane[1]"], "this is an instance of the module leaf. Write --top leaf")
   ,([NAMES, "--top", "u_leaf_2"], "this is an instance of the module leaf. Write --top leaf")
   ,([NAMES, "--top", "whole.u_mid.u_bound"], "this is an instance of the module other. Write --top other")
   ,([NAMES, "--top", "u_gone"], "this is an instance of the module gone, and the files do not hold its source")
   ,([NAMES, "--top", "gone"], "the files do not hold the source of this module")
   ,([NEEDS, "--top", "need_two"], "--top need_two: its parameter A has no value. Add -G A=VALUE -G B=VALUE")
   ,([NEEDS], "no top module found: need_two: its parameter A has no value. Add -G A=VALUE -G B=VALUE")
   ,([TYPES, "--top", "need_t"], "this module cannot be the top, it needs a type for a parameter")
   ,([RING], "every module is instantiated by another one: ring_a, ring_b")
   ,([RING, "--top", "ring_a"], "modules that instantiate one another without an end: ring_a > ring_b > ring_a")
   ,(["rtl/axis_if.sv"], "no top module found: the files hold no module")):
  r, d = run(args, SAMPLE)
  ok(d is None and r.returncode==2 and r.stderr.count("\n")==1 and r.stderr.startswith("rtlsch: error: ") and r.stderr.rstrip().endswith(text), "told about "+" ".join(args)+": "+r.stderr[-300:])
r, d = run([NEEDS, "--top", "need_two", "-G", "A=1", "-G", "B=2"], SAMPLE)
ok(d is not None and r.stderr=="", "the values are given")
r, d = run(["rtl", "--top", "u_cpu_ss", "--top", "nothing"], SAMPLE)
ok(d is None and r.stderr.count("rtlsch: error: --top ")==2, "each of two wrong tops is told: "+r.stderr)
r, d = run(["rtl", "--top", "cpu_ss", "--top", "u_noc_ss"], SAMPLE)
ok(d is not None and [n for n, _ in d["tops"]]==["cpu_ss"] and r.stderr=="rtlsch: warning: --top u_noc_ss: this is an instance of the module noc_ss. Write --top noc_ss\n" and ":0:" not in r.stdout, "one of two tops is wrong: the page is made of the other one: "+r.stderr+r.stdout)
for args, text in (
    (["rtl", "--blackbox", "u_cpu_ss"], "--blackbox u_cpu_ss: this is an instance of the module cpu_ss. Write --blackbox cpu_ss")
   ,(["rtl", "--blackbox", "cpu_s"], "--blackbox cpu_s: no module has this name. Did you mean cpu_ss?")
   ,(["rtl", "--blackbox", "nothing"], "--blackbox nothing: no module has this name")
   ,(["rtl", "--blackbox", "cpu_ss", "--blackbox", "pcie_phy_ip"], "")
   ,([NAMES, "--blackbox", "u_gone"], "--blackbox u_gone: this is an instance of the module gone. Write --blackbox gone")
   ,([NAMES, "--blackbox", "gone"], "")
   ,(["flow/rtl", "--blackbox", "u_isp_core"], "--blackbox u_isp_core: this is an instance of the module isp_core. Write --blackbox isp_core")
   ,(["flow/rtl", "--flow", "flow/isp_top_flow.tcl", "--blackbox", "only_in_the_other_rtl"], "")
   ,(["rtl", "--top", "img_ss", "-G", "DW=64"], "")
   ,(["rtl", "--top", "img_ss", "-G", "LANES=4"], "-G LANES=4: img_ss has no parameter LANES that can be set")
   ,([NEEDS, "-G", "A=1", "-G", "B=2", "-G", "D=9"], "-G D=9: need_two has no parameter D that can be set")
   ,(["-F", "dft/sim/dft.f", "--top", "isp_top", "--dft-base", "flow/rtl -top u_isp_core"], "RTL before the DFT insertion, -top u_isp_core: this is an instance of the module isp_core. Write -top isp_core")):
  r, d = run(args, SAMPLE)
  ok(d is not None and r.returncode==0 and r.stderr==("rtlsch: warning: "+text+"\n" if text else ""), "a warning, or none: "+" ".join(args)+": "+r.stderr[-300:])
r, d = run(["-h"], SAMPLE)
ok("--top MODULE" in r.stdout and "not the name of an instance" in " ".join(r.stdout.split()), "the help says which name is meant")
print("test_input: %d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
