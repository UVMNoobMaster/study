#!/usr/bin/env python3
"""Borders, text sizes and output files, in a real browser. Every format is
saved through the window of the page, and the files are opened again."""
import json
import os
import re
import struct
import subprocess
import sys
import tempfile
import zipfile
import zlib
from xml.dom import minidom

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = tempfile.mkdtemp()
IMG = "soc_top/u_img_ss"
CPU = "soc_top/u_cpu_ss"
NOC = "soc_top/u_noc_ss"
passed = 0
failed = 0


def ok(cond, name):
  global passed, failed
  if( cond ):
    passed += 1
  else:
    failed += 1
    print("FAIL", name)


def same(have, want, name):
  ok(have==want, name+": "+str(have)[:300]+(" instead of "+str(want)[:300] if have!=want else ""))


def tool(*args):
  """Output of a program, or None where it is not installed."""
  try:
    return subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120).stdout.decode("utf-8", "replace")
  except FileNotFoundError:
    return None


def png(data):
  """Width, height, dpi and the pixels of a PNG file with 8 bits per colour."""
  at = 8
  info = {"dpi": 0}
  body = b""
  while( at<len(data) ):
    size, kind = struct.unpack(">I4s", data[at:at+8])
    part = data[at+8:at+8+size]
    if( zlib.crc32(kind+part)!=struct.unpack(">I", data[at+8+size:at+12+size])[0] ):
      return None
    if( kind==b"IHDR" ):
      info["w"], info["h"], info["bits"], info["type"] = struct.unpack(">IIBB", part[:10])
    elif( kind==b"pHYs" ):
      info["dpi"] = round(struct.unpack(">I", part[:4])[0]*0.0254)
    elif( kind==b"IDAT" ):
      body += part
    at += 12+size
  info["raw"] = zlib.decompress(body)
  return info


def jpeg(data):
  """Width, height and dpi of a JPEG file."""
  at = 2
  info = {"dpi": 0}
  while( at<len(data) ):
    mark, size = struct.unpack(">HH", data[at:at+4])
    if( mark==0xffe0 and data[at+4:at+9]==b"JFIF\0" ):
      info["unit"], info["dpi"] = struct.unpack(">BH", data[at+11:at+14])
    if( mark in (0xffc0, 0xffc1, 0xffc2) ):
      info["h"], info["w"] = struct.unpack(">HH", data[at+5:at+9])
      return info
    at += 2+size
  return info


subprocess.run([sys.executable, os.path.join(ROOT, "dist", "rtlsch.py"), "--top", "soc_top", os.path.join(ROOT, "sample", "rtl"), "--upf", os.path.join(ROOT, "sample", "upf", "soc_top.upf"), "--sdc", os.path.join(ROOT, "sample", "sdc", "soc_top.sdc"), "-o", TMP+"/s.html"], check=True, stdout=subprocess.DEVNULL)


class Page:
  """The page with a few steps that the tests share."""

  def __init__(self, browser, script="", **more):
    self.p = browser.new_page(**(more or {"viewport": {"width": 1500, "height": 900}}))
    self.errors = []
    self.p.on("pageerror", lambda e: self.errors.append(str(e)))
    if( script ):
      self.p.add_init_script(script)
    self.p.goto("file://"+TMP+"/s.html")
    self.settle()

  def settle(self):
    self.p.wait_for_timeout(120)
    self.p.wait_for_function("()=>window.rtlsch&&rtlsch.get().G&&rtlsch.get().idle", timeout=60000)
    self.p.wait_for_timeout(470)

  def get(self, what, *args):
    return self.p.evaluate("a=>{const r=rtlsch.get();return "+what+"}", list(args))

  def said(self):
    return self.p.locator("#msg").inner_text()

  def click(self, where):
    self.p.locator(where).first.click()
    self.settle()

  def window(self, kind, *options):
    """Open the window for output and choose. options: ("scale", 2)"""
    if( self.p.locator("#out").evaluate("e=>e.classList.contains('off')") ):
      self.p.locator("#bOut").click()
    self.p.locator("#out [data-ox="+kind+"]").click()
    for key, i in options:
      self.p.locator('#out [data-oo=%s][data-i="%d"]' % (key, i)).click()
    return self.p.locator("#out .now").inner_text()

  def output(self, kind, *options):
    """Name and bytes of a file that the page saves."""
    self.window(kind, *options)
    with self.p.expect_download(timeout=60000) as info:
      self.p.locator("#out [data-os]").click()
    path = os.path.join(TMP, "file")
    info.value.save_as(path)
    self.p.wait_for_function("()=>document.getElementById('out').classList.contains('off')")
    with open(path, "rb") as fh:
      return info.value.suggested_filename, fh.read()

  def block(self, id, more=False):
    """Click a block at its upper edge; more: with the shift key."""
    b = self.p.locator('.nd[data-n="'+id+'"] > .box').bounding_box()
    if( more ):
      self.p.keyboard.down("Shift")
    self.p.mouse.click(b["x"]+b["width"]/2, b["y"]+4)
    if( more ):
      self.p.keyboard.up("Shift")
    self.settle()

  def right(self, attr, key):
    self.p.locator('['+attr+'="'+key.replace('"', '\\"')+'"]').first.dispatch_event("contextmenu", {"clientX": 500, "clientY": 200})
    self.p.wait_for_timeout(80)

  def border(self, id):
    return float(self.p.locator('.nd[data-n="'+id+'"] > .box, .nd[data-n="'+id+'"] > .cloud').first.get_attribute("stroke-width"))

  def text(self, attr, key, i=0):
    """Size of a text of a block, port or wire on the screen."""
    return float(self.p.locator('['+attr+'="'+key+'"] text').nth(i).get_attribute("font-size"))


def office(name, data):
  """Parts of an Office file. Every XML part has to be well formed."""
  path = os.path.join(TMP, "office.zip")
  with open(path, "wb") as fh:
    fh.write(data)
  with zipfile.ZipFile(path) as z:
    ok(z.testzip() is None, name+": all parts can be read")
    parts = {n: z.read(n) for n in z.namelist()}
  bad = []
  for n, body in parts.items():
    if( re.search(r"\.(xml|rels|vml)$", n) ):
      try:
        minidom.parseString(body)
      except Exception as err:
        bad.append(n+": "+str(err))
  ok(not bad, name+": well formed "+str(bad))
  return parts


def sizes(browser):
  page = Page(browser)
  p = page.p
  # one block in the context menu
  first = page.get("r.G.n[a[0]]", NOC)
  page.right("data-n", NOC)
  same(p.locator("#menu .sz").count(), 2, "menu of a block: border and texts")
  for i in range(4):
    p.locator('#menu [data-lk=b][data-d="1"]').click()
    page.settle()
  same(page.border(NOC), 3.0, "four steps make a border of 3 px")
  same(page.border(CPU), 1.2, "other blocks keep theirs")
  ok(p.locator("#menu").count()==1, "the menu stays open for more steps")
  p.locator('#menu [data-lk=a][data-d="1"]').click()
  page.settle()
  p.locator('#menu [data-lk=a][data-d="1"]').click()
  page.settle()
  same(page.text("data-n", NOC), 13.75, "two steps make the name 1.25 times as large")
  same(page.text("data-p", NOC+"|{s_axi_cpu}"), 12.5, "and the names of its ports")
  same(page.text("data-n", CPU), 11.0, "other names stay")
  same(p.locator('#menu [data-lv=a]').input_value(), "125", "the menu shows the size")
  p.locator('#menu [data-lk=b][data-d="-1"]').click()
  page.settle()
  same(page.border(NOC), 2.5, "a step back")
  p.locator('#menu [data-lk=b][data-d="0"]').click()
  page.settle()
  same(page.border(NOC), 1.2, "the border is the standard one again")
  p.locator('#menu [data-lv=b]').fill("4.4")
  p.keyboard.press("Enter")
  page.settle()
  same(page.border(NOC), 4.4, "a typed width")
  p.keyboard.press("Escape")
  same(page.get("r.S.look"), {"n": {NOC: {"t": 1.25, "p": 1.25, "b": 4.4}}, "m": {}, "s": {}}, "what is stored")
  now = page.get("r.G.n[a[0]]", NOC)
  ok(now["h"]>=first["h"] and now["w"]>first["w"], "the block grows with its texts")

  # several blocks in the panel
  page.click("#bCol")
  page.block(CPU)
  page.block("soc_top/u_periph_ss", True)
  ok("2 個を選択中" in p.locator("#pane").inner_text(), "two blocks are chosen")
  p.locator("#pane [data-lv=t]").fill("160")
  p.keyboard.press("Enter")
  page.settle()
  same([page.text("data-n", i) for i in (CPU, "soc_top/u_periph_ss", "soc_top/u_pmu")], [17.6, 17.6, 11.0], "a size for two blocks")
  same(p.locator(".chosen rect").count(), 2, "the chosen blocks have frames")
  page.click('#pane [data-lk=b][data-d="1"]')
  same([page.border(i) for i in (CPU, "soc_top/u_periph_ss")], [1.6, 1.6], "a step for two blocks")
  page.click("#pane [data-ln0]")
  page.click("#pane [data-lm]")
  page.block("soc_top/u_pmu")
  page.block("soc_top/u_axi_sram")
  p.locator('.pt[data-p="'+CPU+'|irq"]').click()
  page.settle()
  ok("3 個を選択中" in p.locator("#pane").inner_text(), "blocks and a signal are chosen one after the other")
  page.click('#pane [data-lk=b][data-d="-1"]')
  page.click('#pane [data-lk=z][data-d="1"]')
  same([page.border(i) for i in ("soc_top/u_pmu", "soc_top/u_axi_sram")], [0.8, 0.8], "thinner borders")
  same(page.text("data-p", CPU+"|irq"), 11.0, "the text of the signal")
  page.click("#pane [data-lm]")
  page.click("#pane [data-ln0]")

  # all blocks of a module
  p.locator("#bMore").click()
  page.settle()
  lanes = [IMG+"/g_lane["+str(i)+"].u_img_crop" for i in (0, 1)]
  page.block(lanes[0])
  page.click('#pane [data-lk=b][data-d="1"]')
  same([page.border(i) for i in lanes], [1.6, 1.2], "one instance")
  page.click('#pane [data-la="1"]')
  p.locator("#pane [data-lv=b]").fill("3")
  p.keyboard.press("Enter")
  page.settle()
  same([page.border(i) for i in lanes], [3.0, 3.0], "all instances of a module")
  same(page.get("r.S.look.m"), {"img_crop": {"b": 3}}, "stored for the module")
  same(page.get("r.S.look.n[a[0]]||null", lanes[0]), None, "the older setting of one instance has gone")
  page.click('#pane [data-la="0"]')
  page.click('#pane [data-lk=b][data-d="-1"]')
  same([page.border(i) for i in lanes], [2.5, 3.0], "one instance against its module")

  # a signal keeps its size through the levels
  page.click("#pane [data-ln0]")
  wire = page.get("r.V.edges.filter(e=>e.nets.img_qreqn&&e.box==='soc_top')[0].id")
  page.right("data-e", wire)
  p.locator("#menu [data-lv=z]").fill("200")
  p.keyboard.press("Enter")
  page.settle()
  p.keyboard.press("Escape")
  big = page.get("Object.keys(r.V.ports).filter(i=>r.V.ports[i].z===2).map(i=>r.V.ports[i].node+':'+r.V.ports[i].name)")
  same(sorted(big), [IMG+"/u_lpi_dev:q-channel", IMG+":q-channel", "soc_top/u_pmu/u_pmu_dom_1:q-channel", "soc_top/u_pmu:img"], "the signal is large in all levels")

  # the list, undo and redo, the initial view, a stored view
  page.click("#bCol")
  same(p.locator("#pane [data-lx]").count(), 9, "all settings are listed")
  page.click('#pane [data-lx=s] >> nth=0')
  same(p.locator("#pane [data-lx]").count(), 8, "one is taken back")
  before = page.get("r.S.look")
  page.click("#pane [data-lr]")
  same(page.get("RY.count(r.S)"), 0, "all are taken back")
  same(page.border(lanes[1]), 1.2, "standard borders")
  page.click("#bUndo")
  same(page.get("r.S.look"), before, "undo brings them back")
  page.click("#bRedo")
  same(page.get("RY.count(r.S)"), 0, "redo")
  page.click("#bUndo")
  page.click("#bInit")
  same(page.get("r.S.look"), before, "the initial view keeps them")
  page.click('#pane [data-lg="'+NOC+'"]')
  same(page.get("r.sel.id"), NOC, "a name in the list leads to the block")
  p.locator("#tabs [data-t=view]").click()
  p.locator("#pane [data-x=keep]").click()
  with p.expect_download() as info:
    p.locator("#keep [data-kp=file]").click()
  info.value.save_as(TMP+"/view.json")
  other = Page(browser)
  other.p.locator("#file").set_input_files(TMP+"/view.json")
  other.settle()
  same(other.get("r.S.look"), before, "a stored view brings them along")
  same(other.border(NOC), 4.4, "and the figure shows them")
  same(page.errors+other.errors, [], "no errors")
  other.p.close()
  # the files show what the screen shows
  data = page.output("svg")[1].decode()
  ok('stroke-width="4.4"' in data and 'font-size="17.6"' in data, "the sizes are in the files")
  p.close()


def pictures(page):
  w, h = page.get("[r.G.w,r.G.h].map(Math.round)")
  s = page.get("(s=>[s.w,s.h])(RD.scene(r.V,r.G))")
  ok(abs(s[0]-w)<200 and abs(s[1]-h)<200, "size of the figure")
  w, h = s
  for i in (0, 1, 3):
    now = page.window("png", ("scale", i))
    ok(f"{w*(i+1):,} × {h*(i+1):,} px" in now, "the window says how large it becomes "+now)
    name, data = page.output("png", ("scale", i))
    pic = png(data)
    same([name, pic["w"], pic["h"], pic["dpi"]], ["soc_top.png", w*(i+1), h*(i+1), 96*(i+1)], "PNG, scale "+str(i+1))
    ok(f"{w*(i+1):,} × {h*(i+1):,} px" in page.said(), "and the page tells it")
  # white or no ground: the browser paints the file on yellow
  look = """async a=>{
    const m = new Image();
    m.src = a[0];
    await m.decode();
    const c = new OffscreenCanvas( m.width, m.height );
    const g = c.getContext( '2d' );
    g.fillStyle = '#ff0';
    g.fillRect( 0, 0, m.width, m.height );
    g.drawImage( m, 0, 0 );
    const d = g.getImageData( 0, 0, m.width, m.height ).data;
    let dark = 0;
    for( let i=0; i<d.length; i+=4 ) dark += d[i]+d[i+1]+d[i+2]<250 ? 1 : 0;
    return { corner: Array.from( d.slice( 0, 3 ) ), dark: dark/( m.width*m.height ), w: m.width, h: m.height };
  }"""
  def painted(kind, data):
    import base64
    return page.p.evaluate(look, ["data:"+kind+";base64,"+base64.b64encode(data).decode()])
  solid = painted("image/png", page.output("png", ("scale", 1), ("clear", 0))[1])
  open_ = painted("image/png", page.output("png", ("scale", 1), ("clear", 1))[1])
  same(solid["corner"], [255, 255, 255], "white ground")
  same(open_["corner"], [255, 255, 0], "no ground")
  ok(solid["dark"]>0.01 and abs(solid["dark"]-open_["dark"])<0.01, "both show the figure "+str([solid, open_]))
  name, data = page.output("jpg", ("scale", 1))
  pic = jpeg(data)
  same([name, pic["w"], pic["h"], pic["dpi"], pic["unit"]], ["soc_top.jpg", 2*w, 2*h, 192, 1], "JPEG")
  shown = painted("image/jpeg", data)
  ok(max(abs(v-255) for v in shown["corner"])<4 and abs(shown["dark"]-solid["dark"])<0.01, "JPEG shows the figure on white "+str(shown))
  # SVG
  name, data = page.output("svg", ("clear", 0))
  same(name, "soc_top.svg", "name of the SVG file")
  root = minidom.parseString(data).documentElement
  same([root.getAttribute("width"), root.getAttribute("height"), root.getAttribute("viewBox")], [str(w), str(h), "0 0 %d %d" % (w, h)], "SVG has the size of the figure")
  same(painted("image/svg+xml", data)["corner"], [255, 255, 255], "SVG on white")
  same(painted("image/svg+xml", page.output("svg", ("clear", 1))[1])["corner"], [255, 255, 0], "SVG without ground")
  # a browser that cannot paint large pictures makes a smaller one
  page.p.evaluate("""()=>{
    const old = CanvasRenderingContext2D.prototype.getImageData;
    window.back = () => { CanvasRenderingContext2D.prototype.getImageData = old; };
    CanvasRenderingContext2D.prototype.getImageData = function ( x, y, a, b ) {
      const c = this.canvas;
      return c.width*c.height>4e6 ? { data: new Uint8ClampedArray( 4*a*b ) } : old.call( this, x, y, a, b );
    };
  }""")
  pic = png(page.output("png", ("scale", 3), ("clear", 0))[1])
  k = pic["w"]/w
  ok(1<k<4 and pic["w"]*pic["h"]<=4e6 and pic["w"]*pic["h"]>2.5e6 and abs(pic["h"]-h*k)<=1 and abs(pic["dpi"]-96*k)<=1, "a smaller picture "+str([k, pic["dpi"]]))
  ok("上限に合わせて小さくしました" in page.said(), "the page says so "+page.said())
  page.p.evaluate("()=>back()")


def documents(page):
  # PDF, with letters that its fonts do not have
  w, h = page.get("(s=>[s.w,s.h])(RD.scene(r.V,r.G))")
  japanese = page.get("Object.values(r.V.ports).some(p=>/固定/.test(p.note||p.text))")
  for i, size in ((0, [0.75*w, 0.75*h]), (1, [841.89, 595.276]), (2, [1190.55, 841.89])):
    name, data = page.output("pdf", ("paper", i))
    box = [float(v) for v in re.search(rb"/MediaBox\[0 0 ([\d.]+) ([\d.]+)\]", data).groups()]
    ok(name=="soc_top.pdf" and data[:5]==b"%PDF-" and max(abs(a-b) for a, b in zip(box, size))<0.1, "PDF, paper "+str(i)+" "+str(box))
    with open(TMP+"/a.pdf", "wb") as fh:
      fh.write(data)
    said = tool("pdftotext", "-raw", TMP+"/a.pdf", "-")
    if( said is not None ):
      ok("s_axi_cpu <AXI>" in said and "u_noc_ss" in said, "PDF: texts can be searched")
      ok(not japanese or "固定" in said, "PDF: Japanese letters too")
    checked = tool("qpdf", "--check", TMP+"/a.pdf")
    ok(checked is None or "No syntax or stream encoding errors" in checked, "PDF: structure")
  # Office
  names = page.get("RD.scene(r.V,r.G).blocks.length")
  for i in (0, 1, 2, 3):
    name, data = page.output("pptx", ("kind", 0), ("slide", i))
    parts = office("PowerPoint", data)
    slide = parts["ppt/slides/slide1.xml"].decode()
    size = [int(v) for v in re.search(r'<p:sldSz cx="(\d+)" cy="(\d+)"', parts["ppt/presentation.xml"].decode()).groups()]
    want = [16/9, 4/3, 297/210, w/h][i]
    ok(name=="soc_top.pptx" and abs(size[0]/size[1]-want)<0.01, "PowerPoint, slide "+str(i)+" "+str(size))
    ok("u_noc_ss" in slide and "<p:cxnSp>" in slide and slide.count("<p:grpSp>")>=names-1, "PowerPoint: shapes")
  parts = office("PowerPoint, picture", page.output("pptx", ("kind", 1))[1])
  ok(any(n.endswith(".png") for n in parts) and any(n.endswith(".svg") for n in parts), "PowerPoint: a picture "+str([n for n in parts if "media" in n]))
  ok("<p:cxnSp>" not in parts["ppt/slides/slide1.xml"].decode(), "PowerPoint: no shapes then")
  name, data = page.output("xlsx", ("kind", 0))
  parts = office("Excel", data)
  body = parts["xl/drawings/drawing1.xml"].decode()
  ok(name=="soc_top.xlsx" and "u_noc_ss" in body and "<xdr:cxnSp" in body, "Excel: shapes")
  parts = office("Excel, picture", page.output("xlsx", ("kind", 1))[1])
  ok(any(n.endswith(".png") for n in parts) and "<xdr:cxnSp" not in parts["xl/drawings/drawing1.xml"].decode(), "Excel: a picture")
  for i in (0, 1, 2):
    name, data = page.output("docx", ("kind", 0), ("sheet", i))
    parts = office("Word", data)
    body = parts["word/document.xml"].decode()
    size = [int(v) for v in re.search(r'<w:pgSz w:w="(\d+)" w:h="(\d+)"', body).groups()]
    want = [297/210, 420/297, 0][i]
    ok(name=="soc_top.docx" and ( not want or abs(size[0]/size[1]-want)<0.01 ), "Word, paper "+str(i)+" "+str(size))
    ok("u_noc_ss" in body and "<wpc:wpc" in body and "<v:imagedata" in body, "Word: shapes, and a picture for other programs")
  parts = office("Word, picture", page.output("docx", ("kind", 1))[1])
  ok(any(n.endswith(".png") for n in parts) and "<wpc:wpc" not in parts["word/document.xml"].decode(), "Word: a picture")
  # draw.io
  name, data = page.output("drawio", ("wrap", 0))
  file = minidom.parseString(data).documentElement
  same([name, file.tagName], ["soc_top.drawio", "mxfile"], "draw.io")
  name, both = page.output("drawio", ("wrap", 1))
  picture = minidom.parseString(both).documentElement
  same([name, picture.tagName], ["soc_top.drawio.svg", "svg"], "draw.io as a picture")
  inner = minidom.parseString(picture.getAttribute("content")).documentElement
  same(len(inner.getElementsByTagName("mxCell")), len(file.getElementsByTagName("mxCell")), "which holds the same file")


def frames(page):
  """The figure can be arranged for the paper from the window."""
  p = page.p
  p.locator("#bLess").click()
  page.settle()
  page.click("#bTidy")
  p.locator("#pop [data-fr=a-port]").click()
  page.settle()
  now = page.window("pptx", ("kind", 0), ("slide", 0))
  button = p.locator("#out [data-or]")
  same(button.count(), 1, "a figure in another shape can be rearranged")
  small = float(re.search(r"約 ([\d.]+) pt", now).group(1))
  button.click()
  page.settle()
  now = p.locator("#out .now").inner_text()
  large = float(re.search(r"約 ([\d.]+) pt", now).group(1))
  same(page.get("r.S.fit.id"), "16:9", "in the shape of the slide")
  ok(large>1.2*small and p.locator("#out [data-or]").count()==0, "which makes the texts larger %s %s" % (small, large))
  same(p.locator("#out [data-ox=pptx]").get_attribute("aria-pressed"), "true", "the window stays open with what was chosen")
  p.keyboard.press("Escape")
  ok(p.locator("#out").evaluate("e=>e.classList.contains('off')"), "Escape closes the window")
  # a size that was fitted to paper is the size of the SVG file
  page.click("#bTidy")
  p.locator("#pop [data-fr=a-land]").click()
  page.settle()
  root = minidom.parseString(page.output("svg", ("clear", 0))[1]).documentElement
  same([root.getAttribute("width"), root.getAttribute("height")], ["297mm", "210mm"], "SVG in the size of the paper")
  p.locator("#tabs [data-t=view]").click()
  p.locator("#pane [data-x=out]").click()
  ok(not p.locator("#out").evaluate("e=>e.classList.contains('off')"), "the window opens from the panel, too")
  p.keyboard.press("Escape")


def hosted(browser):
  """Inside Claude a file goes through a window of Claude."""
  # the functions for files come late, as they may do in Claude
  mock = """window.kept=[];window.answer=null;window.claude={use:n=>new Promise(done=>setTimeout(()=>done(n==='downloads'?{save:async r=>{
    if( window.answer ) throw { code: window.answer };
    kept.push( { name: r.filename, size: r.data.size, head: await r.data.slice( 0, 4 ).text() } );
    return { status: 'saved' };
  }}:null),3000))}"""
  page = Page(browser, mock)
  p = page.p
  for kind, end, head in (("pptx", "pptx", "PK\x03\x04"), ("pdf", "pdf", "%PDF"), ("svg", "svg", "<svg"), ("drawio", "drawio.svg", "<svg")):
    page.window(kind)
    same(p.locator("#out .fn").inner_text(), "soc_top."+end, "name inside Claude")
    p.locator("#out [data-os]").click()
    p.wait_for_function("e=>kept.some(k=>k.name==='soc_top.'+e)", arg=end)
    last = p.evaluate("()=>kept[kept.length-1]")
    ok(last["name"]=="soc_top."+end and last["head"]==head and last["size"]>2000, "handed to Claude "+str(last))
  same(p.locator("#out [data-oo=wrap]").count(), 0, "no choice of .drawio, which Claude does not take")
  for code, text in (("declined", "保存を取りやめました"), ("rate_limited", "もう一度押してください"), ("unavailable", "保存できません (unavailable)")):
    p.evaluate("c=>{window.answer=c}", code)
    page.window("svg")
    p.locator("#out [data-os]").click()
    p.wait_for_timeout(400)
    ok(text in page.said(), code+": "+page.said())
  same(page.errors, [], "no errors inside Claude")
  p.close()
  none = Page(browser, "window.claude={use:()=>Promise.resolve(null)}")
  none.window("svg")
  none.p.locator("#out [data-os]").click()
  none.p.wait_for_timeout(300)
  ok("ファイルを保存できません" in none.said(), "a view that cannot save files says so")
  none.p.close()


def phone(browser):
  page = Page(browser, viewport={"width": 390, "height": 800}, has_touch=True, is_mobile=True, device_scale_factor=2)
  p = page.p

  def tap(id):
    b = p.locator('.nd[data-n="'+id+'"]').bounding_box()
    p.touchscreen.tap(b["x"]+b["width"]/2, b["y"]+5)
    page.settle()

  p.locator("#bOut").scroll_into_view_if_needed()
  p.locator("#bOut").tap()
  p.wait_for_timeout(200)
  for kind in ("png", "docx", "pptx"):
    p.locator("#out [data-ox="+kind+"]").tap()
    r = p.locator("#out").bounding_box()
    ok(r["x"]>=0 and r["y"]>=0 and r["x"]+r["width"]<=390 and r["y"]+r["height"]<=800, "phone: the window fits "+str(r))
    ok(p.locator("#out").evaluate("e=>e.scrollWidth<=e.clientWidth"), "phone: nothing is cut off")
  with p.expect_download() as info:
    p.locator("#out [data-os]").tap()
  same(info.value.suggested_filename, "soc_top.pptx", "phone: a file")
  p.locator("#bCol").scroll_into_view_if_needed()
  p.locator("#bCol").tap()
  p.wait_for_timeout(300)
  tap(CPU)
  p.locator("#pane [data-lm]").tap()
  tap(NOC)
  p.locator('#pane [data-lk=b][data-d="1"]').tap()
  page.settle()
  same([page.border(CPU), page.border(NOC)], [1.6, 1.6], "phone: borders of two blocks")
  same(page.errors, [], "phone: no errors")
  p.close()


with sync_playwright() as play:
  chrome = play.chromium.launch()
  sizes(chrome)
  view = Page(chrome)
  pictures(view)
  view.click("#bSdc")
  documents(view)
  view.click("#bSdc")
  frames(view)
  same(view.errors, [], "no errors")
  hosted(chrome)
  phone(chrome)
  chrome.close()

print("test_output (page): %d passed, %d failed" % (passed, failed))
sys.exit(1 if failed else 0)
