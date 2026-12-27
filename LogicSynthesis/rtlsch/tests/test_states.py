#!/usr/bin/env python3
"""States that rtlsch.py extracts from the RTL, compared with a simulation.

Every module with a state machine gets random inputs in Verilator. Whatever
the simulation does must be in the extracted table: the states, the steps from
one to the next, and the value of every control signal that the table states.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SAMPLE = os.path.join(ROOT, "sample", "rtl")
CYCLES = 100000
passed = 0
failed = 0

# module, files, control signals that lead to its state machines
CASES = [
  ("pmu_dom", [os.path.join(SAMPLE, "pmu_dom.sv")], ["pwr_on", "isolate"])
 ,("ctl", [os.path.join(HERE, "power_cases.sv")], ["pwr_a", "iso_b"])
 ,("dom_ctl", [os.path.join(HERE, "power_vector.sv")], ["pwr", "iso"])
 ,("shared_ctl", [os.path.join(HERE, "state_cases.sv")], ["pwr_shared", "both_off"])
 ,("legacy_ctl", [os.path.join(HERE, "state_cases.sv")], ["pwr_on"])
 ,("busy_ctl", [os.path.join(HERE, "state_cases.sv")], ["pwr_on"])
]


def ok(cond, name):
  global passed, failed
  if( cond ):
    passed += 1
  else:
    failed += 1
    print("FAIL", name)


def same(got, want, name):
  ok(got==want, name if got==want else name+": "+repr(got)[:600]+" instead of "+repr(want)[:600])


def extract(tmp, top, files, names):
  upf = os.path.join(tmp, "names.upf")
  with open(upf, "w", encoding="utf-8") as fh:
    fh.write("".join("set_isolation_control i -isolation_signal "+n+"\n" for n in names))
  out = os.path.join(tmp, "d.json")
  subprocess.run([sys.executable, os.path.join(ROOT, "src", "rtlsch.py"), "--top", top, *files, "--upf", upf, "-o", os.path.join(tmp, "d.html"), "--json", out], check=True, stdout=subprocess.DEVNULL)
  with open(out, encoding="utf-8") as fh:
    data = json.load(fh)
  return data["mods"][data["tops"][0][1]]


def simulate(tmp, top, files, mod):
  """What the simulation shows before each clock edge: {signal: bits}"""
  # a bit is counted from the lowest one, whatever range is declared
  asked = [f["r"] for f in mod["fsm"]]+sorted({re.sub(r"\[\d+\]$", "", s) for f in mod["fsm"] for s in f["sig"]})
  calm = dict(pair for f in mod["fsm"] for pair in f.get("as", []))
  ins = [p for p in mod["ports"] if p["d"]=="i"]
  free = [p for p in ins if p["n"] not in ("clk", "rst_n") and p["n"] not in calm]
  text = ["module tb;"]
  text += ["  logic ["+str(p["w"]-1)+":0] "+p["n"]+" = "+("'1" if calm.get(p["n"]) else "'0")+";" for p in ins]
  text += ["  "+top+" dut ("+", ".join("."+p["n"]+"("+p["n"]+")" for p in ins)+");"]
  text += ["  always begin", "    #5 clk = !clk;", "  end"]
  text += ["  initial begin", "    repeat( 3 ) @( posedge clk );", "    #1 rst_n = 1'b1;", "    repeat( "+str(CYCLES)+" ) @( posedge clk );", "    $finish;", "  end"]
  text += ["  always @( negedge clk ) begin"]
  for i, p in enumerate(free):
    # slow and fast inputs, so that counters can end as well, and vectors that
    # are often 0
    rand = "$urandom()" if p["w"]==1 else "($urandom_range( 0, 2 )==0 ? 32'd0 : $urandom()&$urandom())"
    text += ["    if( $urandom_range( 0, "+str(3+9*(i%3))+" )==0 ) begin", "      "+p["n"]+" = "+str(p["w"])+"'("+rand+");", "    end"]
  text += ["    #4", "    if( rst_n ) begin", '      $display("@ '+" ".join("%b" for _ in asked)+'", '+", ".join("dut."+s for s in asked)+");", "    end"]
  text += ["  end", "endmodule"]
  tb = os.path.join(tmp, "tb.sv")
  with open(tb, "w", encoding="utf-8") as fh:
    fh.write("\n".join(text)+"\n")
  obj = os.path.join(tmp, "obj")
  res = subprocess.run(["verilator", "--binary", "--timing", "-CFLAGS", "-std=gnu++20", "-Wno-fatal", "-Wno-lint", "-Wno-style", "--top-module", "tb", "-Mdir", obj, tb, *files], capture_output=True, text=True)
  if( res.returncode!=0 ):
    print(res.stderr[-2000:])
    sys.exit(1)
  out = subprocess.run([os.path.join(obj, "Vtb")], capture_output=True, text=True, check=True).stdout
  rows = [line[2:].split() for line in out.split("\n") if line.startswith("@ ")]
  return [dict(zip(asked, row)) for row in rows]


def value(row, sig):
  bit = re.search(r"\[(\d+)\]$", sig)
  return row[sig] if sig in row else row[sig[:bit.start()]][-1-int(bit.group(1))]


def compare(top, mod, rows):
  seen_all = 0
  loose = []
  for f in mod["fsm"]:
    name = top+"."+f["r"]
    at = {bits: i for i, (_, bits) in enumerate(f["st"])}
    states = set()
    steps = set()
    vals = {}
    wrong = []
    for k, row in enumerate(rows):
      i = at.get(row[f["r"]])
      if( i is None ):
        wrong.append("state "+row[f["r"]])
        continue
      states.add(i)
      if( k and rows[k-1][f["r"]] in at ):
        steps.add((at[rows[k-1][f["r"]]], i))
      for c, sig in enumerate(f["sig"]):
        want = f["v"][i][c]
        got = value(row, sig)
        vals.setdefault((i, sig), set()).add(got)
        if( want!="x" and got!=want ):
          wrong.append(sig+" in "+f["st"][i][0])
    wrong += ["step "+f["st"][a][0]+" > "+f["st"][b][0] for a, b in steps if a!=b and b not in f["nx"][a]]
    same(sorted(set(wrong)), [], name+": all that happens is in the table")
    same(sorted(f["st"][i][0] for i in range(len(f["st"])) if i not in states), [], name+": every state happens")
    table = {(a, b) for a, nx in enumerate(f["nx"]) for b in nx}
    same(sorted(f["st"][a][0]+" > "+f["st"][b][0] for a, b in table-steps), [], name+": every step happens")
    loose += [sig+" in "+f["st"][i][0] for (i, sig), v in vals.items() if f["v"][i][f["sig"].index(sig)]=="x" and len(v)==1]
    seen_all += len(states)
  same(sorted(loose), [], top+": what the table leaves open is open")
  return seen_all


def main():
  if( shutil.which("verilator") is None ):
    print("test_states: verilator is not installed, nothing compared")
    return
  total = 0
  for top, files, names in CASES:
    with tempfile.TemporaryDirectory() as tmp:
      mod = extract(tmp, top, files, names)
      ok("fsm" in mod, top+": a state machine is found")
      if( "fsm" in mod ):
        total += compare(top, mod, simulate(tmp, top, files, mod))
  print("test_states:", passed, "passed,", failed, "failed,", total, "states in", len(CASES), "modules")
  sys.exit(1 if failed else 0)


main()
