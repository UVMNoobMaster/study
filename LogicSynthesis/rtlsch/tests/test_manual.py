#!/usr/bin/env python3
"""Every command of the manual (README.md, chapters 1 and 2) is run in a copy of
the package, and the command itself is started in every way that is described.

The blocks marked as sh are run as they are, with dist/ in the PATH. What a
command wrote with -o has to be a page with a design."""
import glob
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "src"))
import rtlsch_flow as flows
passed = 0
failed = 0


def ok(cond, name):
  global passed, failed
  if( cond ):
    passed += 1
  else:
    failed += 1
    print("FAIL", name)


def text_of(path):
  with open(path, encoding="utf-8") as fh:
    return fh.read()


def design_of(path):
  """The design inside a page, or None"""
  if( not os.path.isfile(path) ):
    return None
  found = re.search(r'<script type="application/json" id="design">(.*?)</script>', text_of(path), re.S)
  return json.loads(found.group(1)) if found else None


def commands(block):
  """The lines of a block as whole commands: [comment above, command]"""
  out = []
  note = ""
  for line in block.replace("\\\n", " ").splitlines():
    line = line.strip()
    if( line.startswith("#") ):
      note = line
    elif( line ):
      out.append([note, line])
  return out


TMP = tempfile.mkdtemp()
COPY = os.path.join(TMP, "rtlsch")
shutil.copytree(ROOT, COPY, symlinks=True, ignore=shutil.ignore_patterns("__pycache__", "work_*", "run_*", "out"))
manual = text_of(os.path.join(ROOT, "README.md"))
part = manual[manual.index("\n## 1. "):manual.index("\n## 3. ")]
env = {k: v for k, v in os.environ.items() if k not in ("UVM_HOME", "UVMHOME", "RTLSCH_PYTHON")}
env["PATH"] = os.path.join(COPY, "dist")+os.pathsep+env["PATH"]


def shell(text, cwd=COPY, **more):
  return subprocess.run(["bash", "-e", "-u", "-c", text], cwd=cwd, capture_output=True, text=True, env={**env, **more})


# ---------------------------------------------------------------- blocks of the manual
blocks = re.findall(r"^```sh\n(.*?)^```", part, re.S | re.M)
count = 0
ok(len(blocks)>=9, "blocks with commands: "+str(len(blocks)))
for block in blocks:
  # the lines of a block belong together: variables and folders
  before = ""
  loop = ""
  for note, line in commands(block):
    if( loop or line.startswith("for ") ):
      loop += line+"\n"
      if( line!="done" ):
        continue
      line = loop
      loop = ""
    if( "rtlsch" not in line ):
      before += line+"\n"
      continue
    count += 1
    pages = re.findall(r"-o (\S+\.html)", line) or ["schematic.html"]
    if( "$top" in pages[0] ):
      pages = ["out/"+name+".html" for name in re.search(r"in (.*?);", line).group(1).split()]
    for page in pages:
      path = os.path.join(COPY, page.replace("../", ""))
      if( os.path.isfile(path) ):
        os.remove(path)
    res = shell(before+line)
    ok(res.returncode==0, line.strip()+": "+(res.stderr or res.stdout)[-300:])
    ok("warning" not in res.stderr and "error:" not in res.stderr, line.strip()+": "+res.stderr[:300])
    if( "--flow-template" in line ):
      ok("\nstage syn " in text_of(os.path.join(COPY, line.split(">")[1].strip())), line.strip()+": a definition file")
      continue
    ok(res.stdout.count("rtlsch: top=")==len(pages), line.strip()+": says what it did")
    for page in pages:
      data = design_of(os.path.join(COPY, page.replace("../", "")))
      ok(data is not None and data["fmt"]=="rtlsch-1" and data["mods"], line.strip()+": a page with a design")
    for name in re.findall(r"--json (\S+)", line):
      ok(json.loads(text_of(os.path.join(COPY, name)))["fmt"]=="rtlsch-1", name)
ok(count>=40, "commands of the manual: "+str(count))
print("commands of the manual that were run:", count)

# what the comments promise
_ = shell("rtlsch --top img_ss -G NUM_LANE=4 -G DW=64 sample/rtl -o out/a.html")
top = design_of(os.path.join(COPY, "out", "a.html"))
par = dict(q[:2] for q in top["mods"][top["tops"][0][1]]["par"])
ok([str(par.get("NUM_LANE")), str(par.get("DW"))]==["4", "64"], "-G changes the parameters: "+str(par))
_ = shell("rtlsch --top cpu_ss --top img_ss sample/rtl -o out/a.html")
ok([t[0] for t in design_of(os.path.join(COPY, "out", "a.html"))["tops"]]==["cpu_ss", "img_ss"], "two tops")
_ = shell("rtlsch --top soc_top sample/rtl/soc_top.sv -y sample/rtl +libext+.sv -o out/a.html")
_ = shell("rtlsch --top soc_top sample/rtl -o out/b.html")
one, two = (design_of(os.path.join(COPY, "out", n)) for n in ("a.html", "b.html"))
ok(one["meta"]["instances"]==two["meta"]["instances"]==30, "library folder: the whole design")
# what is written after --top: the example with its answer, and the statements beside it
shown = re.findall(r"^```text\n\$ (rtlsch .*?)\n(.*?)^```", part, re.S | re.M)
ok(len(shown)==1, "examples with their answer: "+str(len(shown)))
for line, answer in shown:
  res = shell(line)
  ok(res.returncode==2 and res.stderr==answer, "the answer in the manual to "+line+": "+res.stderr)
value = {}
for name in ("soc_top", "legacy_dma", "legacy_dma -G INTERVAL=15"):
  _ = shell("rtlsch --top "+name+" sample/rtl -o out/a.html")
  value[name] = next(dict(q[:2] for q in m["par"])["INTERVAL"] for m in design_of(os.path.join(COPY, "out", "a.html"))["mods"].values() if m["name"]=="legacy_dma")
ok(list(value.values())==["15", "255", "15"] and "では 15、" in part and "では 255 です" in part, "a parameter comes from above, from the module, or from -G: "+str(value))
BENCH = "-F sample/project/verif/project/sim/bulid/design_rtl.f -F sample/project/verif/project/sim/bulid/testbench.f"
both = []
for name in ("", "--top tb_top --top hw_top "):
  _ = shell("rtlsch "+name+BENCH+" -o out/a.html")
  both.append(design_of(os.path.join(COPY, "out", "a.html")))
ok(both[0]["mods"]==both[1]["mods"] and both[0]["uvm"]==both[1]["uvm"], "a testbench with and without the names of its tops")
names = {}
for key, line in (("soc", "sample/rtl"), ("flow", "sample/flow/rtl"), ("dft", "-F sample/dft/sim/dft.f --top isp_top"), ("tb", BENCH)):
  _ = shell("rtlsch "+line+" -o out/a.html")
  data = design_of(os.path.join(COPY, "out", "a.html"))
  names[key] = {m["name"] for m in data["mods"].values()}|{i["n"] for m in data["mods"].values() for i in m["insts"]}|{q["n"] for m in data["mods"].values() for q in m["ports"]}|{t["n"] for t in data.get("uvm", {}).get("tests", [])}
words = part[part.index("**何の名前を書くか**"):]
for key, text in (("soc", "noc_ss"), ("soc", "cpu_ss"), ("flow", "u_isp_core/u_line_buf"), ("flow", "/u_perf_monitor"), ("dft", "jtag_tap"), ("dft", "u_jtag_tap"), ("dft", "scan_en"), ("tb", "img_ss__crop")):
  ok("`"+text+"`" in words and all(n in names[key] for n in text.strip("/").split("/")), "a name in the table is one of the samples: "+text)
ok(all(re.search(r"^\| .*`"+re.escape(w)+r"`.* \| .* \| ", words, re.M) for w in ("--top", "-top", "--blackbox", "-G", "--test", "--stage")+tuple(flows.RULES)+("dft_block", "dft_signal")), "every option and command with a name is in the table")
runs = [t for t in re.sub(r"\\\n *", "", "\n".join(blocks)).split("\n") if t.startswith("rtlsch sample/flow/rtl")]
got = []
for run in runs:
  _ = shell("mkdir -p out\necho > out/more.sdc\nSDC=sample/flow/sdc\nUPF=sample/flow/upf\n"+re.sub(r"-o \S+", "-o out/a.html", run))
  got.append({t["id"]: [m["id"] for m in t["modes"]] for t in design_of(os.path.join(COPY, "out", "a.html"))["flow"]["stages"]})
three = ["func", "scan_shift", "scan_capture"]
whole = {"syn": ["func"], "dft": three, "place": three, "route": three, "sta": three}
ok(got==[whole, {"mmmc": three}, {"syn": [""], "sta": ["func", "scan_shift"], "pnr": three}, whole], "stages and modes: "+str(got))
words = part[part.index("### 2.5 "):part.index("### 2.6 ")]
listed = re.findall(r"`([\w$]+)`", next(t for t in words.split("\n") if "create_constraint_mode`、" in t).split(": ", 1)[1])
ok(sorted(listed)==sorted(flows.TOOLS), "commands of the tools in the manual: "+str(set(listed)^set(flows.TOOLS)))
ok(all(re.search(r"^\| .*`"+w+r"\b", words, re.M) for w in flows.OWN), "words of the definition file in the manual")
# the examples in the manual are the files of the sample
cells = text_of(os.path.join(ROOT, "doc", "cells.md"))
rtl = [text_of(os.path.join(ROOT, "sample", "cells", "rtl", n)) for n in sorted(os.listdir(os.path.join(ROOT, "sample", "cells", "rtl")))]
found = re.findall(r"^```systemverilog\n(.*?)^```", manual+cells, re.S | re.M)
ok(len(found)==10 and all(any(t in one for one in rtl) for t in found), "RTL in the manual: "+str([t.split("\n")[0] for t in found if not any(t in one for one in rtl)]))
rules = [re.sub(r" +", " ", t).strip() for t in text_of(os.path.join(ROOT, "sample", "cells", "cell_examples_flow.tcl")).split("\n")]
found = [re.sub(r" +", " ", t).strip() for t in re.findall(r"^(?:stdcell clk_gate|macro +sram_\*|keep|library lib) .*$", manual+cells, re.M)]
ok(len(found)>=8 and all(t in rules for t in found), "definitions in the manual: "+str([t for t in found if t not in rules]))
run = [t for t in re.search(r"^```sh\n(.*?)^```", cells, re.S | re.M).group(1).split("\n") if t.startswith("rtlsch ")]
res = shell(run[0])
ok(res.returncode==0 and "warning" not in res.stderr and design_of(os.path.join(COPY, "out", "cells.html"))["tops"][0][0]=="cell_examples", "the command of doc/cells.md: "+res.stderr)

# the constraints in the manual are the files of the samples, and none is left out
told = text_of(os.path.join(ROOT, "doc", "sdc.md"))
found = re.findall(r"^```tcl\n(.*?)^```", told, re.S | re.M)
sdc = {n: text_of(n) for d in ("sdc", "flow/sdc", "cells/sdc", "dft/sdc") for n in sorted(glob.glob(os.path.join(ROOT, "sample", d, "*.sdc")))}
rest = [text_of(os.path.join(ROOT, "sample", n)) for n in ("flow/isp_top_flow.tcl", "flow/innovus/mmmc.tcl", "cells/cell_examples_flow.tcl", "dft/isp_dft_flow.tcl")]
ok(all(t in sdc.values() or any(t in one for one in rest) for t in found), "SDC in the manual: "+str([t.split("\n")[0] for t in found if not (t in sdc.values() or any(t in one for one in rest))]))
ok([os.path.basename(n) for n, t in sdc.items() if t not in found]==["soc_top.sdc"], "SDC that the manual does not show: "+str([n for n, t in sdc.items() if t not in found]))
ok("SDC %d 個" % len(sdc) in told and "SDC %d 個" % len(sdc) in manual, "number of the SDC files: "+str(len(sdc)))
run = [t for t in re.search(r"^```sh\n(.*?)^```", told, re.S | re.M).group(1).split("\n") if t.startswith("rtlsch ")]
for line, count in zip(run, (1, 11, 12, 6)):
  res = shell(line)
  data = design_of(os.path.join(COPY, line.split(" -o ")[1])) if res.returncode==0 else {}
  names = [t["n"] for t in data.get("flow", {}).get("texts", [])+(data.get("sdc") or [])]
  ok(len([n for n in names if n.endswith(".sdc")])==count and "warning" not in res.stderr, "the commands of doc/sdc.md: "+line+" "+str(names)+" "+res.stderr)

# the chapter about the test: its commands, and the parts of files that it shows
told = text_of(os.path.join(ROOT, "doc", "dft.md"))
parts = [text_of(p) for p in glob.glob(os.path.join(ROOT, "sample", "dft", "**", "*"), recursive=True) if os.path.isfile(p) and p.endswith((".tcl", ".sdc", ".lib"))]
found = re.findall(r"^```(?:tcl|text)\n(.*?)^```", told, re.S | re.M)
ok(len(found)>=5 and all(any(t in one for one in parts) for t in found), "files in doc/dft.md: "+str([t.split("\n")[0] for t in found if not any(t in one for one in parts)]))
run = [t for b in re.findall(r"^```sh\n(.*?)^```", told+text_of(os.path.join(ROOT, "sample", "dft", "doc", "isp_top_dft.md")), re.S | re.M) for t in b.split("\n") if t.startswith("rtlsch ")]
ok(len(run)==3, "commands about the test: "+str(len(run)))
for line in run:
  res = shell(line)
  data = design_of(os.path.join(COPY, line.split(" -o ")[1])) if res.returncode==0 else {}
  ok("warning" not in res.stderr and len(data.get("dft", {}).get("base", {}).get("mods", {}))>=5, "the command "+line+" "+res.stderr)
kinds = lambda text: set(re.findall(r"`([a-z_]+)`", text))
rows = [r.split("|") for r in told[told.index("| 名札 |"):].split("\n\n")[0].split("\n")[2:]]
ok(set().union(*[kinds(r[3]) for r in rows])==set(flows.BLOCKS), "kinds of blocks in doc/dft.md")
line = next(t for t in told.split("\n") if t.startswith("| `dft_signal"))
ok(kinds(line.split("`-kind` は")[1])==set(flows.SIGNALS), "kinds of signals in doc/dft.md: "+line)
asked = set(re.findall(r"`(\w+)(?: [^`]*)?`", "\n".join(t for t in told.split("\n") if t.startswith(("| Genus |", "| DFT Compiler |")))))
ok(asked=={n for n in flows.TOOLS if re.match(r"define_|set_dft|set_scan", n)}, "commands of DFT tools in doc/dft.md: "+str(asked))
SIM = "sample/project/verif/project/sim"
LISTS = "-F "+SIM+"/bulid/design_rtl.f -F "+SIM+"/bulid/testbench.f"
for more, names in (("+UVM_TESTNAME=img_ss__crop", 5), ("--test img_ss__crop", 1), ("--test img_ss__crop --test img_ss__lpi", 2)):
  _ = shell("rtlsch "+LISTS+" "+more+" -o out/a.html")
  got = [t["n"] for t in design_of(os.path.join(COPY, "out", "a.html"))["uvm"]["tests"]]
  ok(got[0]=="img_ss__crop" and len(got)==names, more+": "+str(got))
_ = shell("rtlsch "+LISTS+" --log sample/project/verif/project/doc/img_ss__crop_run.log -o out/a.html")
first = design_of(os.path.join(COPY, "out", "a.html"))["uvm"]["tests"][0]
ok(first["n"]=="img_ss__crop" and first["sim"]=={"rows": 85, "more": [], "less": []}, "the log of the sample agrees with the figure: "+str(first.get("sim")))

# ---------------------------------------------------------------- the rule for make
rule = re.findall(r"^```make\n(.*?)^```", part, re.S | re.M)
ok(len(rule)==1, "one rule for make")
with open(os.path.join(COPY, "Makefile"), "w", encoding="utf-8") as fh:
  fh.write(rule[0])
shutil.rmtree(os.path.join(COPY, "out"))
first = shell("make out/soc.html")
again = shell("make out/soc.html")
ok(first.returncode==0 and "rtlsch: top=soc_top" in first.stdout and "up to date" in again.stdout, "make: "+first.stderr+again.stdout)

# ---------------------------------------------------------------- list of the options
told = subprocess.run([sys.executable, os.path.join(COPY, "dist", "rtlsch.py"), "-h"], capture_output=True, text=True).stdout
table = part[part.index("### 2.9 "):]
options = set(re.findall(r"(?<![\w-])(--[a-z][a-z-]+)", told[told.index("options:"):told.index("INPUT, in")]))
ok(options==set(re.findall(r"`(--[a-z][a-z-]+)", table)), "options in the manual and in the help: "+str(options^set(re.findall(r"`(--[a-z][a-z-]+)", table))))
ok("rtlsch.py" not in told, "the help speaks of rtlsch")
version = re.search(r'^VERSION = "(.*)"', text_of(os.path.join(ROOT, "src", "rtlsch.py")), re.M).group(1)
ok("rtlsch "+version in part and manual.splitlines()[0].endswith(version), "version of the manual")

# ---------------------------------------------------------------- ways to start it
WORK = os.path.join(TMP, "my work")
os.makedirs(WORK)
ARGS = "--top soc_top '%s/sample/rtl' -o 'my page.html'" % COPY
NONE = {k: v for k, v in env.items() if k!="PATH"}


def start(text, name, shell_name="bash", **more):
  """Run it in an empty folder with a space in its name"""
  page = os.path.join(WORK, "my page.html")
  if( os.path.isfile(page) ):
    os.remove(page)
  cmd = [shell_name]+(["-f"] if shell_name=="tcsh" else ["-e"])+["-c", text]
  res = subprocess.run(cmd, cwd=WORK, capture_output=True, text=True, env={**NONE, "PATH": os.environ["PATH"], **more})
  ok(res.returncode==0 and design_of(page) is not None, name+": "+res.stderr[-300:])


start("export PATH=%s/dist:$PATH\nrtlsch %s" % (COPY, ARGS), "PATH in bash")
start("%s/dist/rtlsch %s" % (COPY, ARGS), "with its place")
start("mkdir -p bin\nln -sf %s/dist/rtlsch bin/rtlsch\nPATH=$PWD/bin:$PATH\nrtlsch %s" % (COPY, ARGS), "link in a folder of the PATH")
start("mkdir -p more\nln -sf ../bin/rtlsch more/schem\n./more/schem %s" % ARGS, "link to a link with another name")
start("shopt -s expand_aliases\nalias rtlsch=%s/dist/rtlsch\neval \"rtlsch %s\"" % (COPY, ARGS), "alias in bash")
start("RTLSCH_PYTHON=%s %s/dist/rtlsch %s" % (sys.executable, COPY, ARGS), "RTLSCH_PYTHON")
start("%s %s/dist/rtlsch.py %s" % (sys.executable, COPY, ARGS), "python3 dist/rtlsch.py")
if( shutil.which("tcsh") ):
  start("setenv PATH %s/dist:$PATH ; rtlsch %s" % (COPY, ARGS), "PATH in csh", "tcsh")
  start("env RTLSCH_PYTHON=%s %s/dist/rtlsch %s" % (sys.executable, COPY, ARGS), "RTLSCH_PYTHON in csh", "tcsh")
  # an alias works from the next line on
  start("alias rtlsch %s/dist/rtlsch\nrtlsch %s" % (COPY, ARGS), "alias in csh", "tcsh")
else:
  print("without tcsh: the ways of csh are not tested")


# which Python it takes: small programs that stand in for others
def fake(folder, name, good):
  """A Python that says who it is, and whether it can run the tool"""
  os.makedirs(folder, exist_ok=True)
  path = os.path.join(folder, name)
  with open(path, "w", encoding="utf-8") as fh:
    fh.write("#!/bin/sh\nif [ \"$1\" = \"-c\" ]; then\n  exit %d\nfi\necho \"%s\" \"$@\"\n" % (0 if good else 1, name))
  os.chmod(path, 0o755)


def chosen(path, args="a 'b c'", **more):
  res = subprocess.run(["/bin/sh", "-c", COPY+"/dist/rtlsch "+args], capture_output=True, text=True, env={"PATH": path, **more})
  return res


tools = os.path.join(TMP, "tools")
os.makedirs(tools)
for name in ("sh", "dirname", "readlink"):
  os.symlink(shutil.which(name), os.path.join(tools, name))
old = os.path.join(TMP, "old")
fake(old, "python3", False)
res = chosen(old+":"+tools)
ok(res.returncode==1 and "no Python 3.11 or later with pyslang" in res.stderr, "no Python that fits: "+res.stderr)
fake(old, "python3.12", True)
res = chosen(old+":"+tools)
ok(res.stdout.split()[0]=="python3.12", "python3 is too old, python3.12 fits: "+res.stdout)
ok(res.stdout.strip().endswith("dist/rtlsch.py a b c"), "arguments: "+res.stdout)
new = os.path.join(TMP, "new")
fake(new, "python3", True)
fake(new, "python3.12", True)
ok(chosen(new+":"+tools).stdout.split()[0]=="python3", "python3 before the others")
fake(os.path.join(TMP, "mine"), "mypy", True)
ok(chosen(new+":"+tools, RTLSCH_PYTHON=os.path.join(TMP, "mine", "mypy")).stdout.split()[0]=="mypy", "RTLSCH_PYTHON before all others")
for place in (os.path.join(COPY, ".venv", "bin"), os.path.join(COPY, "dist", ".venv", "bin")):
  fake(place, "python3", True)
  with open(os.path.join(place, "python3"), "a", encoding="utf-8") as fh:
    fh.write("echo from "+place+"\n")
  ok("from "+place in chosen(new+":"+tools).stdout, "own environment in "+place)
shutil.rmtree(os.path.join(COPY, "dist", ".venv"))
shutil.rmtree(os.path.join(COPY, ".venv"))

# what it returns
ok(shell("rtlsch --version").stdout.strip()=="rtlsch "+version, "--version")
res = subprocess.run(["rtlsch"], cwd=WORK, capture_output=True, text=True, env=env)
ok(res.returncode==2 and "examples:" in res.stderr and not res.stdout, "without arguments: the help")
for args, code, text in (
    ("sample/none", 2, "no readable RTL"), ("--top nothing sample/rtl", 2, "no module has this name"), ("--top u_noc_ss sample/rtl", 2, "Write --top noc_ss"), ("--log none.log", 2, "log not found")
   ,("--upf none.upf sample/rtl", 2, "not readable"), ("--view README.md sample/rtl", 2, "--view"), ("--test none "+LISTS, 1, "no test none")
   ,("--uvm-home sample "+LISTS, 1, "no uvm_pkg.sv"), ("sample/rtl -o /proc/none/a.html", 1, "cannot write")):
  res = subprocess.run(["bash", "-c", "rtlsch "+args], cwd=COPY, capture_output=True, text=True, env=env)
  ok(res.returncode==code and text in res.stderr, "exit code of "+args+": "+str(res.returncode)+" "+res.stderr[-200:])
mode = os.stat(os.path.join(ROOT, "dist", "rtlsch")).st_mode
ok(mode & stat.S_IXUSR and mode & stat.S_IXOTH, "the command may be run by everybody")

shutil.rmtree(TMP)
print("test_manual: %d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
