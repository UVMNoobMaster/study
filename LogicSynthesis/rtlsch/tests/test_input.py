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
ok(ref["meta"]["instances"]==21, "21 module instances")
_, d = run(["-f", "rtl.f", "--top", "soc_top"], SAMPLE)
ok(d is not None and same(d, ref), "file list equals directory")
r, d = run(["--log", LOG], "/")
ok(d is not None and same(d, ref), "log only equals directory")
ok(d["meta"]["log"]["summary"]["Modules"][0]==20, "summary parsed")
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
print("test_input: %d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
