#!/usr/bin/env python3
"""runregression : runs every scenario of a list below sim/vm_testlist

  runregression -t img_ss__tracking.lst
"""
import argparse
import os
import subprocess
import sys

import runsim


def read_list(path):
  """Names of the scenarios in a list; # begins a comment"""
  with open(path, encoding="utf-8") as fh:
    names = [line.split("#")[0].strip() for line in fh]
  return [name for name in names if name]


def main():
  par = argparse.ArgumentParser(prog="runregression", description="runs every scenario of a list")
  par.add_argument("-t", "--testlist", required=True, help="file below sim/vm_testlist, or a path")
  par.add_argument("--tool", default=os.environ.get("TOOL", runsim.TOOLS[0]), choices=runsim.TOOLS)
  args = par.parse_args()
  here = os.path.dirname(os.path.realpath(__file__))
  sim = runsim.find_sim(os.getcwd()) or runsim.find_sim(here)
  if( sim is None ):
    print("runregression: no folder verif/<project>/sim found", file=sys.stderr)
    return 2
  path = args.testlist
  if( not os.path.isfile(path) ):
    path = os.path.join(sim, "vm_testlist", args.testlist)
  if( not os.path.isfile(path) ):
    print("runregression: no such list: "+args.testlist, file=sys.stderr)
    return 2
  names = read_list(path)
  failed = 0
  for name in names:
    print("=== "+name, flush=True)
    log = os.path.join(sim, "tests", name, "regression.log")
    cmd = [sys.executable, os.path.join(here, "runsim.py"), "-t", name, "--tool", args.tool]
    with open(log, "w", encoding="utf-8") as fh:
      code = subprocess.call(cmd, stdout=fh, stderr=subprocess.STDOUT)
    if( code!=0 ):
      failed += 1
    print("    "+("PASSED" if code==0 else "FAILED, see "+log), flush=True)
  print("%d of %d scenarios passed" % (len(names)-failed, len(names)))
  return 1 if failed else 0


if( __name__=="__main__" ):
  sys.exit(main())
