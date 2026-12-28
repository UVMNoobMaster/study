#!/usr/bin/env python3
"""Bundle src/ into dist/rtlsch_viewer.html, and copy the command, which is
the shell script rtlsch, with its Python files.
dist/uvm-core.zip is made by make_uvm_pack.py and stays as it is."""
import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# every script only uses those before it when the page is loaded
SCRIPTS = ("core", "level", "layout", "hold", "tcl", "find", "upf", "sdc", "weave", "link", "text", "panes", "draw", "drawio", "pack", "font", "pdf", "office", "export", "look", "keep", "bench", "stage", "dft", "signals", "ui")


def read(*parts):
  with open(os.path.join(ROOT, *parts), encoding="utf-8") as fh:
    return fh.read()


def script(text):
  return "<script>\n"+text.replace("</script", "<\\/script")+"\n</script>\n"


def main():
  body = "".join(script(read("src", name+".js")) for name in SCRIPTS)
  page = read("src", "viewer.html").replace("<!--SCRIPTS-->", body)
  os.makedirs(os.path.join(ROOT, "dist"), exist_ok=True)
  with open(os.path.join(ROOT, "dist", "rtlsch_viewer.html"), "w", encoding="utf-8") as fh:
    fh.write(page)
  for name in ("rtlsch", "rtlsch.py", "rtlsch_tcl.py", "rtlsch_flow.py", "rtlsch_uvm.py"):
    shutil.copy(os.path.join(ROOT, "src", name), os.path.join(ROOT, "dist", name))
  print("built dist/rtlsch_viewer.html", len(page))


if( __name__=="__main__" ):
  main()
