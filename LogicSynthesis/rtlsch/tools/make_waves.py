#!/usr/bin/env python3
"""Draw the WaveDrom descriptions of doc/<name>.md as <name>_wave.svg, the
second one of a file as <name>_wave2.svg and so on.

usage: pip install yowasp-wavedrom && python3 tools/make_waves.py
"""
import glob
import json
import os
import re
import subprocess

DOC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "doc")


def main():
  for path in sorted(glob.glob(os.path.join(DOC, "*.md"))):
    with open(path, encoding="utf-8") as fh:
      found = re.findall(r"```wavedrom\n(.*?)```", fh.read(), re.S)
    for i, text in enumerate(found):
      wave = json.dumps(json.loads(text))
      svg = subprocess.run(["yowasp-wavedrom"], input=wave, capture_output=True, text=True, check=True).stdout
      name = path[:-3]+"_wave"+(str(i+1) if i else "")+".svg"
      with open(name, "w", encoding="utf-8") as fh:
        fh.write(svg)
      print("wrote", os.path.basename(name))


main()
