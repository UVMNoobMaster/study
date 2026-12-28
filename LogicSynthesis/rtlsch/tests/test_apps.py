#!/usr/bin/env python3
"""Opens the files that rtlsch writes with other programs, and compares what
they draw with the figure: does every wire run where it should, and is every
text in its place?

  LibreOffice  PowerPoint, Excel and Word files   soffice, pdftoppm
  Poppler      PDF against the wires of the figure pdftoppm, pdftotext
  draw.io      draw.io files                       DRAWIO=/path/to/drawio

Programs that are not installed are left out. Needs numpy and Pillow.
usage: python3 tests/test_apps.py"""
import html
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
TMP = tempfile.mkdtemp()
VIEWS = ("plain", "sizes", "power", "logic", "supply", "limits", "bench", "stage", "dft")
EMU = 9525
passed = 0
failed = 0
Image.MAX_IMAGE_PIXELS = None


def ok(cond, name):
  global passed, failed
  if( cond ):
    passed += 1
  else:
    failed += 1
    print("FAIL", name)


def run(*args):
  env = dict(os.environ, HOME=TMP)
  return subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env, timeout=300).stdout.decode("utf-8", "replace")


def path(name, end):
  return os.path.join(TMP, name+"."+end)


def picture(pdf, dpi):
  """First page of a PDF file, and the number of its pages."""
  run("pdftoppm", "-r", str(dpi), "-png", "-singlefile", pdf, pdf[:-4])
  pages = int(re.search(r"Pages:\s+(\d+)", run("pdfinfo", pdf)).group(1))
  return np.asarray(Image.open(pdf[:-4]+".png").convert("RGB")).astype(int), pages


def frame(image, box):
  """Scale and place of a figure on a printed sheet, from its outermost block."""
  dark = image.sum(2)<250
  rows = np.where(dark.sum(1)>0.6*image.shape[1])[0]
  cols = np.where(dark.sum(0)>0.5*(rows[-1]-rows[0]))[0]
  scale = (cols[-1]-cols[0]+1)/(box["w"]+box["lw"])
  return scale, (cols[0]+cols[-1])/2-(box["x"]+box["w"]/2)*scale, (rows[0]+rows[-1])/2-(box["y"]+box["h"]/2)*scale


def rgb(col):
  return np.array([int(col[i:i+2], 16) for i in (1, 3, 5)])


def along(wire, step):
  """Places on a wire, between its bends."""
  for a, b in zip(wire["pts"], wire["pts"][1:]):
    steps = max(2, int((abs(a[0]-b[0])+abs(a[1]-b[1]))/step))
    for k in range(1, steps):
      yield a[0]+(b[0]-a[0])*k/steps, a[1]+(b[1]-a[1])*k/steps


def lost(scene, image, scale, dx, dy):
  """Wires that are not to be seen where the figure has them."""
  spots = {}
  for wire in scene["wires"]:
    for x, y in along(wire, 1):
      spots.setdefault((round(x/2), round(y/2)), set()).add(wire["col"])
  bad = []
  for wire in scene["wires"]:
    col = rgb(wire["col"])
    seen = 0
    count = 0
    for x, y in along(wire, 3):
      # another wire may cover this one here
      if( len(spots.get((round(x/2), round(y/2)), ()))>1 ):
        continue
      u = int(round(dx+x*scale))
      v = int(round(dy+y*scale))
      part = image[max(0, v-2):v+3, max(0, u-2):u+3].reshape(-1, 3)
      count += 1
      seen += 1 if len(part) and np.abs(part-col).sum(1).min()<190 else 0
    if( count and seen/count<(0.3 if wire["dash"] else 0.88) ):
      bad.append((wire["name"], round(seen/count, 2)))
  return bad


def missing(texts, said):
  """Texts of the figure that a file does not hold. Letters that LibreOffice
  takes from another font stand elsewhere in the text that pdftotext gives:
  only the parts between them are looked for."""
  said = re.sub(r"\s+", "", said)
  return [t["s"] for t in texts if any(re.sub(r"\s+", "", part) not in said for part in re.split("[^\x20-\x7e]+", t["s"]))]


def office():
  for name in VIEWS:
    scene = json.load(open(path(name, "json"), encoding="utf-8"))
    for end in ("pptx", "xlsx", "docx"):
      out = os.path.join(TMP, "pdf_"+end)
      run("soffice", "-env:UserInstallation=file://"+TMP+"/profile", "--headless", "--convert-to", "pdf", "--outdir", out, path(name, end))
      # fine enough for the thinnest wire to cover two pixels
      dpi = min(900, max(300, round(2*72*12700/scene["page" if end!="pptx" else "slide"])))
      image, pages = picture(os.path.join(out, name+".pdf"), dpi)
      ok(pages==1, name+"."+end+": one page")
      if( end=="xlsx" ):
        scale, dx, dy = frame(image, scene["root"])
      else:
        page = (338.667, 190.5) if end=="pptx" else scene["paper"]
        per = image.shape[1]/(page[0]*36000)
        k = scene["slide" if end=="pptx" else "page"]
        scale = k*per
        dx = (page[0]*36000-scene["w"]*k)/2*per
        dy = (page[1]*36000-scene["h"]*k)/2*per if end=="pptx" else 12.7*36000*per
      bad = lost(scene, image, scale, dx, dy)
      ok(not bad, "%s.%s: %d of %d wires run differently %s" % (name, end, len(bad), len(scene["wires"]), bad[:5]))
      gone = missing(scene["texts"], run("pdftotext", "-raw", os.path.join(out, name+".pdf"), "-"))
      ok(not gone, name+"."+end+": texts are missing "+str(gone[:5]))


def pdf():
  for name in VIEWS:
    scene = json.load(open(path(name, "json"), encoding="utf-8"))
    image, pages = picture(path(name, "pdf"), 192)
    ok(pages==1 and abs(image.shape[1]-2*scene["w"])<=2, name+".pdf: one page in the size of the figure")
    bad = lost(scene, image, 2, 0, 0)
    ok(not bad, "%s.pdf: %d wires run differently %s" % (name, len(bad), bad[:5]))
    said = re.sub(r"\s+", "", run("pdftotext", "-raw", path(name, "pdf"), "-"))
    # without a browser there are no stencils: other letters are question marks
    gone = [t["s"] for t in scene["texts"] if re.sub(r"\s+", "", re.sub("[\u3000-\uffff]", "?", t["s"].replace("\u301c", "~"))) not in said]
    ok(not gone, name+".pdf: texts are missing "+str(gone[:5]))
    if( shutil.which("qpdf") ):
      ok("No syntax or stream encoding errors" in run("qpdf", "--check", path(name, "pdf")), name+".pdf: qpdf finds errors")


def corners(pts):
  """Points without those that lie on a straight line."""
  out = []
  for p in pts:
    if( out and max(abs(out[-1][0]-p[0]), abs(out[-1][1]-p[1]))<0.6 ):
      continue
    if( len(out)>1 ):
      a, b = out[-2], out[-1]
      if( min(max(abs(a[0]-b[0]), abs(b[0]-p[0])), max(abs(a[1]-b[1]), abs(b[1]-p[1])))<0.6 ):
        out[-1] = p
        continue
    out.append(p)
  return out


def drawio(tool):
  for name in VIEWS:
    scene = json.load(open(path(name, "json"), encoding="utf-8"))
    for end in ("drawio", "drawio.svg"):
      out = path(name+"_"+end.replace(".", "_"), "svg")
      run("xvfb-run", "-a", tool, "-x", "-f", "svg", "-o", out, path(name, end), "--no-sandbox", "--disable-gpu")
      if( not os.path.exists(out) ):
        ok(False, name+"."+end+": draw.io writes nothing")
        continue
      body = open(out, encoding="utf-8").read()
      cells = {m.group(1): m.group(2) for m in re.finditer(r'<g data-cell-id="([^"]+)">(.*?)(?=<g data-cell-id=|$)', body, re.S)}
      first = re.search(r'<rect x="([\d.-]+)" y="([\d.-]+)"', cells["c1"])
      dx = float(first.group(1))-scene["root"]["x"]
      dy = float(first.group(2))-scene["root"]["y"]
      ids = re.findall(r'<mxCell id="(c\d+)"[^>]*edge="1"', open(path(name, "drawio"), encoding="utf-8").read())
      bad = []
      for i, wire in zip(ids, scene["wires"]):
        v = [float(x) for x in re.findall(r"-?\d+\.?\d*", re.search(r'<path d="([^"]+)"', cells[i]).group(1))]
        have = corners([(v[k]-dx, v[k+1]-dy) for k in range(0, len(v), 2)])
        want = corners([tuple(p) for p in wire["pts"]])
        if( len(have)!=len(want) or max(max(abs(p[0]-q[0]), abs(p[1]-q[1])) for p, q in zip(have, want))>1.1 ):
          bad.append(wire["name"])
      ok(len(ids)==len(scene["wires"]) and not bad, "%s.%s: %d of %d wires run differently %s" % (name, end, len(bad), len(ids), bad[:5]))
      texts = [(html.unescape(t[2]), float(t[0])-dx, float(t[1])-dy) for t in re.findall(r'<text x="([\d.-]+)" y="([\d.-]+)">([^<]*)</text>', body)]
      off = []
      for t in scene["texts"]:
        # module names stand behind the instance names, symbols have their own lines
        other = t["mod"] or t["dom"] or t["name"] not in ("inst", "port", "wire")
        if( other ):
          continue
        near = [q for q in texts if q[0].startswith(t["s"]) and max(abs(q[1]-t["x"]), abs(q[2]-t["y"]))<2.2]
        if( not near ):
          off.append(t["s"])
      ok(not off, "%s.%s: %d texts are not in their places %s" % (name, end, len(off), off[:5]))


made = run("node", os.path.join(HERE, "make_output.js"), TMP)
ok(made.split()==list(VIEWS), "files are made "+made[-300:])
if( shutil.which("pdftoppm") ):
  pdf()
  if( shutil.which("soffice") ):
    office()
  else:
    print("LibreOffice is not installed: Office files are not opened")
else:
  print("Poppler is not installed: PDF and Office files are not opened")
if( os.environ.get("DRAWIO") ):
  drawio(os.environ["DRAWIO"])
else:
  print("DRAWIO is not set: draw.io files are not opened")
print("test_apps: %d passed, %d failed (%s)" % (passed, failed, TMP))
sys.exit(1 if failed else 0)
