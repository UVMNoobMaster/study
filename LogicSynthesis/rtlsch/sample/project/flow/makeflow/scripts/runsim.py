#!/usr/bin/env python3
"""runsim : runs one scenario

  runsim                      in the folder sim/tests/<IP>__<scenario>
  runsim -t img_ss__crop      from any folder of the project
  runsim -t img_ss__crop --tool xcelium
"""
import argparse
import os
import subprocess
import sys

TOOLS = ("verilator", "xcelium")


def find_sim(start):
  """Folder verif/<project>/sim above or below the start folder, or None"""
  here = os.path.abspath(start)
  while( True ):
    if( os.path.isfile(os.path.join(here, "bulid", "makefile")) ):
      return here
    verif = os.path.join(here, "verif")
    if( os.path.isdir(verif) ):
      for name in sorted(os.listdir(verif)):
        sim = os.path.join(verif, name, "sim")
        if( os.path.isfile(os.path.join(sim, "bulid", "makefile")) ):
          return sim
    above = os.path.dirname(here)
    if( above==here ):
      return None
    here = above


def scenario_of(folder, sim):
  """Name of the scenario whose folder this is, or None"""
  inside = os.path.relpath(os.path.abspath(folder), os.path.join(sim, "tests"))
  if( inside.startswith("..") or inside=="." ):
    return None
  return inside.split(os.sep)[0]


def main():
  par = argparse.ArgumentParser(prog="runsim", description="runs one scenario")
  par.add_argument("-t", "--test", help="name of the scenario (default: the current folder tells it)")
  par.add_argument("--tool", default=os.environ.get("TOOL", TOOLS[0]), choices=TOOLS)
  par.add_argument("--no-waves", action="store_true", help="no waveform file")
  args = par.parse_args()
  sim = find_sim(os.getcwd()) or find_sim(os.path.dirname(os.path.realpath(__file__)))
  if( sim is None ):
    print("runsim: no folder verif/<project>/sim found", file=sys.stderr)
    return 2
  name = args.test or scenario_of(os.getcwd(), sim)
  if( name is None ):
    print("runsim: give a scenario with -t, or call it in the folder of a scenario", file=sys.stderr)
    return 2
  if( not os.path.isfile(os.path.join(sim, "param", name+".ini")) ):
    print("runsim: unknown scenario "+name, file=sys.stderr)
    return 2
  cmd = ["make", "-C", os.path.join(sim, "bulid"), "--no-print-directory", "run", "SCENARIO="+name, "TOOL="+args.tool]
  if( args.no_waves ):
    cmd.append("WAVES=0")
  return subprocess.call(cmd)


if( __name__=="__main__" ):
  sys.exit(main())
