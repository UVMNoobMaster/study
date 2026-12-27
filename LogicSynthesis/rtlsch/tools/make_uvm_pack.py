#!/usr/bin/env python3
"""Pack the UVM library for dist/uvm-core.zip.

  python3 tools/make_uvm_pack.py <folder of https://github.com/accellera-official/uvm-core>

Only the sources, the license and the notice go into the pack. The C code of the
DPI and the documentation are not needed to read a testbench."""
import os
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEEP = ("LICENSE.txt", "NOTICE.txt")


def main():
  if( len(sys.argv)!=2 or not os.path.isfile(os.path.join(sys.argv[1], "src", "uvm_pkg.sv")) ):
    sys.exit(__doc__)
  home = sys.argv[1]
  names = [n for n in KEEP if os.path.isfile(os.path.join(home, n))]
  for root, dirs, files in os.walk(os.path.join(home, "src")):
    dirs.sort()
    names += [os.path.relpath(os.path.join(root, n), home) for n in sorted(files) if n.endswith((".sv", ".svh"))]
  out = os.path.join(ROOT, "dist", "uvm-core.zip")
  with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
    for name in names:
      # a fixed date, so that the same sources give the same file
      info = zipfile.ZipInfo("uvm-core/"+name.replace(os.sep, "/"), (2024, 9, 3, 0, 0, 0))
      info.compress_type = zipfile.ZIP_DEFLATED
      info.external_attr = 0o644<<16
      with open(os.path.join(home, name), "rb") as fh:
        zf.writestr(info, fh.read())
  print("built dist/uvm-core.zip", len(names), "files", os.path.getsize(out), "bytes")


if( __name__=="__main__" ):
  main()
