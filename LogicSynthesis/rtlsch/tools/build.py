#!/usr/bin/env python3
"""Bundle src/ into dist/rtlsch_viewer.html, and copy rtlsch.py."""
import os
import shutil

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def read(*parts):
  with open(os.path.join(ROOT, *parts), encoding="utf-8") as fh:
    return fh.read()


def script(text):
  return "<script>\n"+text.replace("</script", "<\\/script")+"\n</script>\n"


def main():
  body = "".join(script(read("src", name)) for name in ("core.js", "level.js", "layout.js", "ui.js"))
  page = read("src", "viewer.html").replace("<!--SCRIPTS-->", body)
  os.makedirs(os.path.join(ROOT, "dist"), exist_ok=True)
  with open(os.path.join(ROOT, "dist", "rtlsch_viewer.html"), "w", encoding="utf-8") as fh:
    fh.write(page)
  shutil.copy(os.path.join(ROOT, "src", "rtlsch.py"), os.path.join(ROOT, "dist", "rtlsch.py"))
  print("built dist/rtlsch_viewer.html", len(page))


if( __name__=="__main__" ):
  main()
