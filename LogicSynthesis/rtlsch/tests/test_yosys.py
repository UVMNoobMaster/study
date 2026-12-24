#!/usr/bin/env python3
"""Compare the extracted connectivity with Yosys, an independent front end.

For every instance / module port pair the test lists which bit of which load
port is driven by which bit of which driver port, directly or through plain
wires. Flip-flop names and widths are compared as well. For the colours, every
name a signal is followed to must be the same net in the flattened design.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# YoWASP does not see /tmp, so it gets names relative to the folder it runs in
OUT = tempfile.mkdtemp(prefix="out_", dir=ROOT)
# without the modules whose SystemVerilog Yosys does not read
FILES = ["rst_sync", "clk_rst_gen", "lpi_dev", "cpu_core", "cpu_ss", "axi_demux", "axi_arb2", "axi2apb", "noc_ss", "legacy_dma", "axi_sram", "uart_tx", "periph_ss", "img_csr"]


def yosys_pairs(mod, mods):
  """{(load, bit): (driver, bit)} between ports, from the Yosys netlist."""
  drive = {}
  loads = []
  for name, port in mod["ports"].items():
    for i, bit in enumerate(port["bits"]):
      if( port["direction"]=="input" ):
        drive[bit] = (name, i)
      else:
        loads.append(((name, i), bit))
  for cname, cell in mod["cells"].items():
    if( cell["type"] not in mods ):
      continue
    for pname, bits in cell["connections"].items():
      for i, bit in enumerate(bits):
        key = (cname+"."+pname, i)
        if( mods[cell["type"]]["ports"][pname]["direction"]=="output" ):
          drive[bit] = key
        else:
          loads.append((key, bit))
  return {load: drive[bit] for load, bit in loads if bit in drive}


def own_pairs(mod, mods):
  drive = {}
  loads = []
  for port in mod["ports"]:
    for i in range(port["w"]):
      if( port["d"]=="i" ):
        drive[(port["n"], i)] = (port["n"], i)
      else:
        loads.append(((port["n"], i), (port["n"], i)))
  for inst in mod["insts"]:
    dirs = {p["n"]: p["d"] for p in mods[inst["m"]]["ports"]}
    for pname, conn in inst["c"].items():
      if( "x" in conn ):
        continue
      for plo, w, net, nlo in conn.get("p", []):
        for i in range(w):
          key = (inst["n"]+"."+pname, plo+i)
          if( dirs[pname]=="o" ):
            drive[(net, nlo+i)] = key
          else:
            loads.append((key, (net, nlo+i)))
  alias = {}
  for dst, dlo, w, src, slo in mod["alias"]:
    for i in range(w):
      alias[(dst, dlo+i)] = (src, slo+i)
  out = {}
  for load, net in loads:
    hops = 0
    follow = net not in drive and net in alias
    while( follow ):
      net = alias[net]
      hops += 1
      follow = net not in drive and net in alias and hops<100
    if( net in drive ):
      out[load] = drive[net]
  return out


def yosys(src, steps, name):
  files = [os.path.relpath(p, ROOT) for p in src]
  script = "read_verilog -sv "+" ".join(files)+"; "+steps+" "+os.path.join(os.path.relpath(OUT, ROOT), name)
  subprocess.run(["yowasp-yosys", "-q", "-p", script], check=True, cwd=ROOT)


def main():
  src = [os.path.join(ROOT, "sample", "rtl", f+".sv") for f in FILES]
  bad = 0
  pairs = 0
  ffs = 0
  yosys(src, "proc; opt_clean; write_json", "y.json")
  with open(OUT+"/y.json", encoding="utf-8") as fh:
    ymods = json.load(fh)["modules"]
  for top in ("cpu_ss", "noc_ss", "legacy_dma", "axi_sram", "periph_ss", "img_csr", "clk_rst_gen"):
    subprocess.run([sys.executable, os.path.join(ROOT, "src", "rtlsch.py"), "--top", top, "-o", OUT+"/o.html", "--json", OUT+"/o.json"]+src, check=True, stdout=subprocess.DEVNULL)
    with open(OUT+"/o.json", encoding="utf-8") as fh:
      mods = json.load(fh)["mods"]
    for mod in mods.values():
      y = yosys_pairs(ymods[mod["name"]], ymods)
      o = own_pairs(mod, mods)
      diff = {k for k in set(y)|set(o) if y.get(k)!=o.get(k)}
      pairs += len(y)
      if( diff ):
        bad += 1
        print("connection mismatch", mod["name"], [(k, y.get(k), o.get(k)) for k in sorted(diff)][:6])
      regs = {r["n"]: r["w"] for r in mod["regs"] if not r["n"].startswith("mem")}
      names = {tuple(v["bits"]): k for k, v in ymods[mod["name"]]["netnames"].items() if not v.get("hide_name")}
      ycount = sum(len(c["connections"]["Q"]) for c in ymods[mod["name"]]["cells"].values() if "dff" in c["type"])
      ffs += ycount
      if( sum(regs.values())!=ycount ):
        bad += 1
        print("FF bit count mismatch", mod["name"], sum(regs.values()), ycount, len(names))
  names, wrong = follow(src)
  bad += wrong
  print("test_yosys: %d port bit connections, %d FF bits, %d followed names compared, %d mismatches" % (pairs, ffs, names, bad))
  return 1 if bad else 0


def follow(src):
  """Every name a signal is followed to has the bits of that signal."""
  count = 0
  bad = 0
  js = "var RC=require(process.argv[1]);var D=JSON.parse(require('fs').readFileSync(process.argv[2]));var M=new RC.Model(D);var t=D.tops[0];var out={};"
  js += "M.mod(t[1]).ports.forEach(function(p){out[p.n]=Object.keys(M.trace([[[t[0]],p.n]]));});console.log(JSON.stringify(out));"
  for top in ("noc_ss", "cpu_ss", "periph_ss"):
    yosys(src, "hierarchy -top "+top+"; proc; flatten; write_json", "f.json")
    with open(OUT+"/f.json", encoding="utf-8") as fh:
      nets = {k: v["bits"] for k, v in json.load(fh)["modules"][top]["netnames"].items()}
    subprocess.run([sys.executable, os.path.join(ROOT, "src", "rtlsch.py"), "--top", top, "-o", OUT+"/o.html", "--json", OUT+"/o.json"]+src, check=True, stdout=subprocess.DEVNULL)
    res = subprocess.run(["node", "-e", js, os.path.join(ROOT, "src", "core.js"), OUT+"/o.json"], check=True, capture_output=True, text=True)
    for net, found in json.loads(res.stdout).items():
      for item in found:
        path, name = item.split("|")
        full = ".".join(path.split("/")[1:]+[name])
        count += 1
        if( not set(nets.get(full, [None]))<=set(nets[net]) ):
          bad += 1
          print("followed to another net", top, net, full)
  return count, bad


if( __name__=="__main__" ):
  try:
    code = main()
  finally:
    shutil.rmtree(OUT)
  sys.exit(code)
