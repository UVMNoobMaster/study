#!/usr/bin/env python3
"""UVM testbenches: the hierarchy that rtlsch finds without a simulation against
what simulations printed, and what the page is told about the tests."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TESTS = os.path.join(ROOT, "tests")
PROJECT = os.path.join(ROOT, "sample", "project")
SIM = os.path.join(PROJECT, "verif", "project", "sim")
TMP = tempfile.mkdtemp()
LISTS = ["-F", os.path.join(SIM, "bulid", "design_rtl.f"), "-F", os.path.join(SIM, "bulid", "testbench.f")]
sys.path.insert(0, os.path.join(ROOT, "src"))
import rtlsch            # noqa: E402
import rtlsch_uvm as uvm  # noqa: E402

passed = 0
failed = 0


def ok(cond, name):
  global passed, failed
  if( cond ):
    passed += 1
  else:
    failed += 1
    print("FAIL", name)


def same(got, want, name):
  ok(got==want, name if got==want else name+": "+repr(got)[:500]+" instead of "+repr(want)[:500])


def run(args, **env):
  """Result of the program, and its JSON"""
  out = os.path.join(TMP, "o.json")
  if( os.path.exists(out) ):
    os.remove(out)
  res = subprocess.run([sys.executable, os.path.join(ROOT, "src", "rtlsch.py"), "-o", os.path.join(TMP, "o.html"), "--json", out]+args, cwd=TMP, capture_output=True, text=True, env={**os.environ, "UVM_HOME": "", **env})
  data = None
  if( os.path.exists(out) ):
    with open(out, encoding="utf-8") as fh:
      data = json.load(fh)
  return res, data


def expected():
  """{(design, test): ({path: type}, {(from, to)})}"""
  out = {}
  with open(os.path.join(TESTS, "uvm_topology.txt"), encoding="utf-8") as fh:
    for line in fh:
      line = line.strip()
      if( line.startswith("#") or not line ):
        continue
      if( line[0]=="[" ):
        now = out[tuple(line[1:-1].split())] = ({}, set())
      elif( " -> " in line ):
        now[1].add(tuple(line.split(" -> ")))
      else:
        path, kind = line.split(" ", 1)
        now[0][path] = kind
  return out


def bench_of(args):
  """The testbench as the program elaborates it"""
  inp = rtlsch.Inputs()
  inp.single_unit = "-F" in args
  rtlsch.consume(list(args), TMP, inp, [])
  rtlsch.drop_included(inp)
  rtlsch.uvm_library(inp, "")

  class Options:
    top = None
    G = None

  drv, comp, root = rtlsch.elaborate(inp, Options)
  bench = uvm.Bench(comp, root, drv.sourceManager, inp.plus)
  bench.keep = (drv, comp, root)
  return bench


def shown(bench):
  """{path: names of the class and its bases} of what print_topology prints"""
  out = {}

  def walk(o):
    for kid in o.kids.values():
      sym = kid.cls.find("print_enabled") if kid.cls is not None else None
      if( sym is None or kid.v.get(sym)!=0 ):
        out[kid.full] = [q.name for q in kid.cls.chain] if kid.cls is not None else [kid.tname]
        walk(kid)

  walk(bench.top)
  return out


# ---------------------------------------------------------------- against simulations
os.environ["UVM_HOME"] = ""
want = expected()
benches = {"sample": bench_of(LISTS), "cases": bench_of([os.path.join(TESTS, "uvm_cases.sv")])}
for (kind, test), (comps, links) in want.items():
  bench = benches[kind]
  bench.elaborate(test)
  mine = shown(bench)
  same(sorted(mine), sorted(comps), kind+" "+test+": components and ports as in the simulation ("+str(len(comps))+")")
  odd = [(p, k, list(mine[p])) for p, k in comps.items() if p in mine and k not in mine[p]]
  ok(not odd, kind+" "+test+": their classes "+str(odd[:3]))
  if( links ):
    joined = {(o.full, link.to.full) for o in bench.lib.every() for link in o.links}
    same(sorted(joined), sorted(links), kind+" "+test+": connections as in the simulation ("+str(len(links))+")")
same(sorted(benches["sample"].tests()), ["img_ss__bypass", "img_ss__crop", "img_ss__lpi", "img_ss__scale", "img_ss_base_test"], "tests of the sample")

# ---------------------------------------------------------------- what the page is told
res, D = run(LISTS)
ok(D is not None and "uvm" in D and D["meta"]["diag"]["err"]==0, "the sample without errors "+res.stderr[:200])
U = D["uvm"]
tests = {t["n"]: t for t in U["tests"]}
same(D["tops"][0][0], "$root", "one root for testbench and design")
same(U["dut"], ["hw_top", "u_img_ss"], "the design under test is found")
same([U["from"], U["lib"][:9]], ["bundled", "Accellera"], "the library that comes with the tool")
same(len(tests), 5, "five tests")
ok(all(len(t["comps"])==38 for t in tests.values()), "38 components in every test")


def info(test, path):
  return U["pool"][tests[test]["comps"][path]]


def mod(test, path):
  """Record of a component"""
  rec = D["mods"][tests[test]["top"]]
  for name in path.split("."):
    rec = D["mods"][next(i["m"] for i in rec["insts"] if i["n"]==name)]
  return rec


drv = info("img_ss__bypass", "uvm_test_top.tb_env.rx_env.agent_0.driver")
same([drv["vif"][0][1], drv["vif"][0][3]], ["hw_top.u_axis_if_0", ["tdata", "tlast", "tvalid"]], "signals that the driver writes")
ok("tready" in drv["vif"][0][4], "and one that it reads")
same(drv["tlm"], [["seq_item_port", "port", "axis_item", ["uvm_test_top.tb_env.rx_env.agent_0.sequencer.seq_item_export"], []]], "TLM connection of the driver")
same([p[0] for p in drv["ph"]], ["build_phase", "run_phase"], "phases of the driver")
rec = mod("img_ss__bypass", "uvm_test_top.tb_env.rx_env.agent_0.driver")
same([(p["n"], p["k"], p["d"]) for p in rec["ports"]], [("seq_item_port", "tlm", "i"), ("vif", "vif", "o")], "ports of the driver: data comes from the sequencer")
same([rec["u"]["k"], rec["u"]["o"]], ["driver", "own"], "kind and origin of the driver")
same(mod("img_ss__bypass", "uvm_test_top.tb_env.apb_env.active_requester")["u"], {"k": "agent", "o": "vip"}, "a VIP is told apart")
scale = tests["img_ss__scale"]
same([(o["from"], o["to"], o["use"]) for o in scale["over"]], [("img_ss_uvc_target_driver", "slow_target_driver", ["uvm_test_top.tb_env.tx_agent_1.target_driver"])], "factory override by instance")
same(mod("img_ss__scale", "uvm_test_top.tb_env.tx_agent_1.target_driver")["name"], "slow_target_driver", "the figure has the class of the override")
ok(mod("img_ss__scale", "uvm_test_top.tb_env.tx_agent_1.target_driver")["u"].get("over")==1 and "over" not in mod("img_ss__scale", "uvm_test_top.tb_env.tx_agent_0.target_driver")["u"], "and marks only that one")
ok(all(e["use"] for e in scale["cfg"]), "every setting of uvm_config_db is used")
ok(not [m for t in tests.values() for m in t.get("msg", []) if m["sev"]!="info"], "nothing to complain about in the sample")
seqs = tests["img_ss__crop"]["seq"]
ok(any(s["c"]=="axis_seq" and s["on"].endswith("rx_env.agent_0.sequencer") for s in seqs) and any(s["c"]=="axis_seq" and s["on"].endswith("rx_env.agent_1.sequencer") for s in seqs), "sequences on both lanes")
ok(any(s.get("how")=="default_sequence" for s in seqs), "the sequence that uvm_config_db starts")
# places in the source
env = mod("img_ss__bypass", "uvm_test_top.tb_env")


def text(at):
  return D["src"][at[0]].split("\n")[at[1]-1]


nets = {n: s for n, s in env["sig"].items() if s[4]=="tlm"}
ok(nets and all(".connect(" in text(s[5][0]) for s in nets.values()), "a TLM wire knows its connect statement")
hands = {n: s for n, s in env["sig"].items() if s[4]=="han"}
ok(hands and all("virtual_sequencer." in text(s[5][0]) for s in hands.values()), "a reference to a sequencer knows its assignment")
ok(all("::type_id::create(" in text(i["loc"]) or "new(" in text(i["loc"]) for i in env["insts"]), "a component knows the line that creates it")
ok(all("(" not in f and not f.startswith("..") for f in D["files"]) and any(f.startswith("uvm/") for f in D["files"]), "short names of the files, the library has its own folder")
# assertions that are bound to the design
dut = D["mods"][next(i["m"] for i in D["mods"][next(i["m"] for i in D["mods"][D["tops"][0][1]]["insts"] if i["n"]=="hw_top")]["insts"] if i["n"]=="u_img_ss")]
same([i["n"] for i in dut["insts"] if i.get("b")], ["u_sva_wrap"], "the bound module is marked")

# ---------------------------------------------------------------- options
_, d = run(["--test", "img_ss__lpi"]+LISTS)
same([t["n"] for t in d["uvm"]["tests"]], ["img_ss__lpi"], "--test")
res, d = run(["--test", "nothing"]+LISTS)
ok(d is None and res.returncode!=0 and "img_ss__crop" in res.stderr, "an unknown test names the known ones")
_, d = run(["+UVM_TESTNAME=img_ss__crop"]+LISTS)
same(d["uvm"]["tests"][0]["n"], "img_ss__crop", "+UVM_TESTNAME comes first")
_, d = run(["--no-uvm"]+LISTS)
ok("uvm" not in d and d["meta"]["diag"]["err"]==0 and [t[0] for t in d["tops"]]==["hw_top", "tb_top"], "--no-uvm: the modules without errors")
_, d = run([PROJECT])
same(sorted(t["n"] for t in d["uvm"]["tests"]), sorted(tests), "a folder as the only input")
home = os.path.join(TMP, "lib")
with zipfile.ZipFile(os.path.join(ROOT, "dist", "uvm-core.zip")) as zf:
  zf.extractall(home)
for args, env, name in ((["--uvm-home", os.path.join(home, "uvm-core")], {}, "--uvm-home"), ([], {"UVM_HOME": os.path.join(home, "uvm-core")}, "UVM_HOME"), (["-uvmhome", os.path.join(home, "uvm-core")], {}, "-uvmhome of xrun")):
  _, d = run(args+["--test", "img_ss__crop"]+LISTS, **env)
  ok(d is not None and d["uvm"]["from"]!="bundled" and len(d["uvm"]["tests"][0]["comps"])==38, name+" chooses the library")
res, d = run(["--uvm-home", TMP+"/no"]+LISTS)
ok(d is None and "uvm_pkg.sv" in res.stderr, "a wrong folder is told")

# ---------------------------------------------------------------- log of a simulation
rows = want[("sample", "img_ss__crop")][0]


def topology(names, path):
  """A log with the table of print_topology"""
  lines = ["UVM_INFO @ 0: reporter [RNTST] Running test img_ss__crop...", "UVM_INFO @ 0: reporter [UVMTOP] UVM testbench topology:", "-"*60, "Name  Type  Size  Value", "-"*60]
  for i, name in enumerate(sorted(names)):
    lines.append("  "*name.count(".")+name.split(".")[-1]+"  "+names[name]+"  -  @"+str(100+i))
  with open(path, "w", encoding="utf-8") as fh:
    fh.write("\n".join(lines+["-"*60, ""]))


log = os.path.join(TMP, "run.log")
topology(rows, log)
_, d = run(["--log", log]+LISTS)
same([d["uvm"]["tests"][0]["n"], d["uvm"]["tests"][0]["sim"]], ["img_ss__crop", {"rows": 85, "more": [], "less": []}], "the topology of the log agrees")
topology({**rows, "uvm_test_top.tb_env.extra": "my_extra", "uvm_test_top.tb_env.extra.mon": "my_monitor"}, log)
_, d = run(["--log", log]+LISTS)
sim = d["uvm"]["tests"][0]["sim"]
same(sim["more"], ["uvm_test_top.tb_env.extra", "uvm_test_top.tb_env.extra.mon"], "components that only the log knows")
ok("uvm_test_top.tb_env.extra.mon" in d["uvm"]["tests"][0]["comps"], "are drawn as well")

# ---------------------------------------------------------------- parts without source
res, d = run([os.path.join(TESTS, "uvm_dark.sv")])
t = d["uvm"]["tests"][0]
pool = d["uvm"]["pool"]
got = {k: pool[v] for k, v in t["comps"].items()}
same(got["uvm_test_top.e.ahb.active_master"]["vif"], [["vif", "top.u_ahb", "ahb_if", [], [], [], 1]], "uvm_config_db tells the interface of a VIP without source")
same(got["uvm_test_top.e.ahb.passive_slave"]["vif"][0][1:3], ["top.u_cdn", "cdnAhbInterface"], "also when the interface has no source")
same(got["uvm_test_top.e.score"]["tlm"], [["imp", "imp", "denaliAhbTransaction", [], ["uvm_test_top.e.ahb.active_master.monitor.EndedCbPort"]]], "a port inside of the VIP")
same(got["uvm_test_top.e.nest"]["vif"][0][1:4], ["top.u_nest.decoder", "part_if", ["hready"]], "an interface inside of an interface")
same([e.get("to") for e in t["cfg"]], [["uvm_test_top.e.ahb.active_master"]]*2+[["uvm_test_top.e.ahb.passive_slave"], None], "the settings name whom they are meant for")
top = d["mods"][next(i["m"] for i in d["mods"][d["tops"][0][1]]["insts"] if i["n"]=="top")]
cdn = d["mods"][next(i["m"] for i in top["insts"] if i["n"]=="u_cdn")]
ok(cdn["u"]["k"]=="iface" and cdn["u"]["gone"]==1 and any(p["n"]=="virtual" for p in cdn["ports"]), "the interface without source is a block with a pin")
nest = d["mods"][next(i["m"] for i in top["insts"] if i["n"]=="u_nest")]
same(sorted(p["n"] for p in nest["ports"]), ["decoder.hready", "hclk", "virtual decoder"], "pins of the interface that holds another one")
ok(any(p["k"]=="han" and p["n"]=="ahb_sqr" for p in d["mods"][next(i["m"] for i in d["mods"][next(i["m"] for i in d["mods"][next(i["m"] for i in d["mods"][d["tops"][0][1]]["insts"] if i["n"]=="uvm_test_top")]["insts"] if i["n"]=="e")]["insts"] if i["n"]=="v")]["ports"]), "a reference to a sequencer inside of the VIP")

# ---------------------------------------------------------------- UVM 1.1, interfaces as ports
res, d = run([os.path.join(TESTS, "uvm_old.sv")])
t = d["uvm"]["tests"][0]
same(sorted(t["comps"]), ["uvm_test_top", "uvm_test_top.env"]+["uvm_test_top.env.agents[%d]%s" % (i, k) for i in (0, 1) for k in ("", ".driver", ".sequencer")], "a testbench in the style of UVM 1.1")
same([(s["c"], s["on"][-12:]) for s in t["seq"]], [("spi_seq", "[0].sequencer"[1:]), ("spi_seq", "[1].sequencer"[1:])], "its sequences")
ok(not any("macro" in m for m in d["meta"]["diag"]["msgs"]), "its macros are known")
res, d = run([os.path.join(TESTS, "uvm_ports.sv")])
top = d["mods"][next(i["m"] for i in d["mods"][d["tops"][0][1]]["insts"] if i["n"]=="tb")]
box = {i["n"]: d["mods"][i["m"]] for i in top["insts"] if d["mods"][i["m"]].get("u")}
same(sorted(box), ["m_if", "s_if"], "blocks for the interfaces")
same([(p["n"], p["d"]) for p in box["s_if"]["ports"] if "if" in p], [("device", "o"), ("virtual", "i")], "the design takes the interface as a whole: pin with the name of the modport")

sqr = [m for m in d["mods"].values() if m["name"].startswith("uvm_sequencer")]
ok(len(sqr)==1 and sqr[0]["u"]=={"k": "sequencer", "o": "uvm"}, "a class of the library is told apart")

# ---------------------------------------------------------------- what a simulation would complain about
with open(os.path.join(TESTS, "uvm_ports.sv"), encoding="utf-8") as fh:
  code = fh.read()


def bad(old, new, name):
  """The same testbench with one mistake; returns its checks"""
  assert old in code
  path = os.path.join(TMP, name+".sv")
  with open(path, "w", encoding="utf-8") as fh:
    fh.write(code.replace(old, new))
  _, data = run([path])
  return data["uvm"]["tests"][0].get("msg", [])


msg = bad("        d.seq_item_port.connect( sqr.seq_item_export );\n", "", "unconnected")
same([(m["k"], m["sev"], m["who"], m["port"]) for m in msg], [("free", "warn", "uvm_test_top.e.host.d", "seq_item_port")], "a driver without a sequencer")
msg = bad("    uvm_analysis_port #( item ) ap;\n", "    uvm_analysis_port #( item ) ap;\n    uvm_blocking_put_port #( item ) pp = new( \"pp\", this );\n", "open")
same(sorted((m["k"], m["sev"], m["who"], m["port"], m["least"]) for m in msg), [("open", "error", "uvm_test_top.e."+k+".m", "pp", 1) for k in ("dev", "host")], "a port that must be connected")
msg = bad('null, "uvm_test_top.e.host.*", "vif", s_if', 'null, "uvm_test_top.e.hots.*", "vif", s_if', "scope")
kinds = {(m["k"], m["sev"]) for m in msg}
ok(("unused", "warn") in kinds and ("log", "error") in kinds and ("miss", "error") in kinds, "a scope with a typing error: setting without use, fatal message of the driver "+str(sorted(kinds)))
msg = bad("uvm_config_db#( virtual bus_if )::set( null, \"uvm_test_top.e.dev.*\"", "uvm_config_db#( virtual bus_if.host )::set( null, \"uvm_test_top.e.dev.*\"", "type")
near = [m for m in msg if m["k"]=="miss" and m["near"]]
ok(len(near)==1 and near[0]["who"]=="uvm_test_top.e.dev.m", "another type under the same name is told "+str(msg)[:300])

shutil.rmtree(TMP, True)
print("test_uvm: %d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
