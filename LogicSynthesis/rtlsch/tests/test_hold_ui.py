#!/usr/bin/env python3
"""The button that switches the automatic arrangement on and off, in a real
browser: signals come and go while the figure and the window stay as they are,
undo, commands that arrange the figure all the same, other levels, a page that
is opened again, files, the list of signals, exports, a testbench, and a narrow
screen.
usage: python3 tests/test_hold_ui.py [folder for pictures]"""
import os
import re
import subprocess
import sys
import tempfile

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLE = os.path.join(ROOT, "sample")
SIM = os.path.join(SAMPLE, "project", "verif", "project", "sim")
TMP = tempfile.mkdtemp()
SHOTS = sys.argv[1] if len(sys.argv)>1 else ""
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


def make(name, args):
  subprocess.run([sys.executable, os.path.join(ROOT, "dist", "rtlsch.py"), "-o", os.path.join(TMP, name)]+args, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env={**os.environ, "UVM_HOME": ""})
  return "file://"+os.path.join(TMP, name)


PAGE = make("soc.html", ["--top", "soc_top", os.path.join(SAMPLE, "rtl"), "--upf", os.path.join(SAMPLE, "upf", "soc_top.upf"), "--sdc", os.path.join(SAMPLE, "sdc", "soc_top.sdc")])
DFT = make("dft.html", ["-F", os.path.join(SAMPLE, "dft", "sim", "dft.f"), "--top", "isp_top", "--flow", os.path.join(SAMPLE, "dft", "isp_dft_flow.tcl")])
BENCH = make("bench.html", ["-F", os.path.join(SIM, "bulid", "design_rtl.f"), "-F", os.path.join(SIM, "bulid", "testbench.f")])


def narrow():
  """A view with the figure of the manual, fixed, whose channels are narrow"""
  path = os.path.join(TMP, "narrow.json")
  text = """var load = require( process.argv[1] );
    var D = load.sample();
    var M = load.model( D );
    var dma = load.dma( M, D );
    var f = load.figure( M, D, { grp: dma }, 16/9, 2 );
    var state = Object.assign( RC.defaults( D ), { grp: dma, auto: false, hold: { soc_top: RA.pack( RA.places( f.V, f.G ) ) } } );
    require( 'fs' ).writeFileSync( process.argv[2], JSON.stringify( { fmt: 'rtlsch-view-1', state: state } ) );"""
  subprocess.run(["node", "-e", text, os.path.join(ROOT, "tests", "load.js"), path], check=True)
  return path


FIGURE = """()=>{const r=rtlsch.get(),G=r.G,V=r.V,o={win:[r.cam.x,r.cam.y,r.cam.k].map(v=>Math.round(v*1000)/1000),n:{},p:{},e:{}};
  V.order.forEach(i=>{const g=G.n[i];o.n[i]=[g.x,g.y,g.w].concat(V.nodes[i].open?[]:[g.h]);V.nodes[i].ports.forEach(p=>{const q=G.p[p];o.p[p]=[q.x,q.y,q.side];});});
  V.edges.forEach(e=>{o.e[e.a+'>'+e.b]=G.e[e.id].pts;});return o;}"""
# without the marks of what is selected
STATE = """()=>{const r=rtlsch.get(),bare=c=>c.split(' ').filter(x=>!/^(dim|on|sel|via)$/.test(x)).join(' ');
  return {svg:document.getElementById('vp').innerHTML.replace(/class="([^"]*)"/g,(m,c)=>'class="'+bare(c)+'"'),cam:r.cam,auto:r.S.auto,wires:r.V.edges.length,root:r.V.root,
  button:[document.getElementById('bAuto').getAttribute('aria-label'),document.getElementById('bAuto').getAttribute('aria-pressed')]}}"""
errors = []


def moved(a, b):
  """What both figures show, but not at the same place"""
  out = [] if a["win"]==b["win"] else ["window"]
  for kind in "npe":
    for k in a[kind]:
      if( k in b[kind] and a[kind][k][:3]!=b[kind][k][:3] ):
        out.append(kind+" "+k)
  return out


class Browser:
  """The browser with a profile folder. Leaving it closes the browser."""

  def __init__(self, p, url, profile="profile", size=(1600, 1000), **more):
    self.args = (p, url, os.path.join(TMP, profile), size, more)

  def __enter__(self):
    p, url, folder, size, more = self.args
    self.ctx = p.chromium.launch_persistent_context(folder, viewport={"width": size[0], "height": size[1]}, accept_downloads=True, **more)
    self.page = self.ctx.pages[0]
    self.page.on("pageerror", lambda e: errors.append(str(e)))
    self.page.on("console", lambda m: errors.append(m.text) if m.type=="error" else None)
    self.page.goto(url)
    self.settle()
    return self

  def __exit__(self, *_):
    self.ctx.close()

  def settle(self, ms=250):
    self.page.wait_for_timeout(120)
    self.page.wait_for_function("()=>window.rtlsch&&rtlsch.get().G&&rtlsch.get().idle", timeout=60000)
    self.page.wait_for_timeout(ms)

  def click(self, sel):
    self.page.locator(sel).first.click()
    self.settle()

  def tab(self, name):
    self.click("#tabs [data-t="+name+"]")

  def figure(self):
    return self.page.evaluate(FIGURE)

  def state(self):
    return self.page.evaluate(STATE)

  def said(self):
    return self.page.locator("#msg").inner_text()

  def quiet(self):
    self.page.evaluate("()=>{document.getElementById('msg').textContent=''}")

  def pane(self):
    return self.page.locator("#pane").inner_text()

  def box(self, name):
    """Check box of a signal in the list"""
    return self.page.locator("#pane .sig label").filter(has=self.page.locator("span", has_text=re.compile("^"+re.escape(name)))).locator("input").first

  def switch(self, name):
    self.box(name).click()
    self.settle()

  def menu(self, hit, text=None):
    """Right click on a block, a port or a wire, and one entry of the menu."""
    self.page.evaluate("i=>{const e=[...document.querySelectorAll('#rs [data-n],#rs [data-p],#rs [data-e]')].filter(x=>(x.dataset.n||x.dataset.p||x.dataset.e)===i)[0];e.dispatchEvent(new MouseEvent('contextmenu',{bubbles:true,clientX:600,clientY:300}))}", hit)
    if( text is None ):
      out = self.page.locator("#menu button").all_inner_texts()
      self.page.keyboard.press("Escape")
      return out
    self.page.locator("#menu button", has_text=text).first.click()
    self.settle()
    return []

  def wire(self, net):
    return self.page.evaluate("n=>(rtlsch.get().V.edges.find(e=>e.nets[n])||{id:''}).id", net)

  def saves(self, sel, name):
    with self.page.expect_download() as info:
      self.page.locator(sel).first.click()
    path = os.path.join(TMP, name)
    info.value.save_as(path)
    return path


with sync_playwright() as p:
  # ------------------------------------------------------------- the button
  with Browser(p, PAGE) as b:
    start = b.figure()
    first = b.state()
    same([first["auto"], first["button"], b.page.locator("#bAuto").inner_text()], [True, ["自動再配置 ON", "true"], "自動再配置 ON"], "at first the figure is arranged by itself")
    b.click("#bClk")
    ok(len(moved(start, b.figure()))>5, "then clock lines change the figure")
    b.click("#bClk")
    b.click("#bUndo")
    b.click("#bUndo")
    same([x for x in moved(start, b.figure()) if x!="window"], [], "back to the start")
    start = b.figure()
    b.click("#bAuto")
    now = b.state()
    same([now["auto"], now["button"], b.page.locator("#bAuto").inner_text()], [False, ["自動再配置 OFF", "false"], "自動再配置 OFF"], "the button switches it off")
    ok("今の並びを固定しました" in b.said(), "which is said: "+b.said())
    ok("並びを固定中" in b.page.locator("#leg").inner_text(), "and stays visible above the figure")
    same([moved(start, b.figure()), now["svg"]==first["svg"], now["wires"]], [[], True, first["wires"]], "nothing changes in the figure")
    # ------------------------------------------- lines come and go
    b.click("#bClk")
    clk = b.figure()
    ok(len(clk["e"])>=len(start["e"])+8, "clock lines are drawn: "+str(len(start["e"]))+", "+str(len(clk["e"])))
    same(moved(start, clk), [], "nothing moves, neither does the window")
    b.click("#bRst")
    both = b.figure()
    same([moved(clk, both), len(both["e"])>len(clk["e"])], [[], True], "reset lines, too")
    if( SHOTS ):
      b.page.screenshot(path=os.path.join(SHOTS, "hold.png"))
    b.click("#bClk")
    same(moved(both, b.figure()), [], "the clock lines go, the reset lines stay")
    b.click("#bRst")
    same(b.state()["svg"], first["svg"], "without both the drawing is the first one")
    # a closer look at one corner stays as well
    b.page.mouse.move(700, 500)
    b.page.mouse.wheel(0, -500)
    b.page.mouse.wheel(0, -500)
    b.settle(500)
    near = b.figure()
    ok(near["win"][2]>start["win"][2]*1.3, "zoomed in")
    wire = b.wire("dma_wa_adr")
    b.menu(wire, "この線を隠す")
    same([moved(near, b.figure()), b.wire("dma_wa_adr")], [[], ""], "a line is hidden with the menu: figure and window stay")
    same([t for t in b.menu("soc_top/u_legacy_dma|wa_adr") if "線 " in t], ["線 dma_wa_adr[31:0] を表示"], "the menu of its port offers it")
    b.menu("soc_top/u_legacy_dma|wa_adr", "線 dma_wa_adr[31:0] を表示")
    same([moved(near, b.figure()), b.wire("dma_wa_adr")!=""], [[], True], "and shows it again")
    b.click("#bUndo")
    same([moved(near, b.figure()), b.wire("dma_wa_adr")], [[], ""], "undo: figure and window stay")
    b.click("#bRedo")
    same([moved(near, b.figure()), b.state()["svg"]==first["svg"]], [[], True], "redo")
    b.click("#bFit")
    # ------------------------------------------------- the list of signals
    b.tab("sig")
    text = b.pane()
    ok("今の並びを固定しています" in text and "48 本のうち 37 本を線で表示中" in text, "the tab of the signals: "+text[:200].replace("\n", " "))
    ok(not b.page.locator("#pane [data-k=auto]").is_checked(), "with the same switch")
    same([b.box("clk_sys").is_checked(), b.box("dma_rd_dat").is_checked()], [False, True], "check boxes")
    row = b.page.locator("#pane .sig label", has_text="clk_sys").inner_text()
    ok("クロック、名前だけ" in row, "a clock that is a name only: "+row)
    was = b.figure()
    b.switch("dma_rd_dat")
    same([b.wire("dma_rd_dat"), moved(was, b.figure()), b.box("dma_rd_dat").is_checked()], ["", [], False], "one signal is switched off")
    ok("36 本を線で表示中" in b.pane(), "and counted")
    b.page.keyboard.press("Space")
    b.settle()
    same([b.wire("dma_rd_dat")!="", moved(was, b.figure())], [True, []], "the same check box again, from the keyboard")
    b.page.keyboard.press("Tab")
    b.page.keyboard.press("Space")
    b.settle()
    same([b.wire("dma_rd_lst"), b.box("dma_rd_lst").is_checked()], ["", False], "the next one with Tab and Space")
    b.page.fill("#sgt", "dma_w*")
    b.settle()
    same([b.page.locator("#pane [data-sw]").count(), b.page.evaluate("()=>document.activeElement.id")], [12, "sgt"], "to look for some")
    b.click("#pane [data-sg='0']")
    same([b.page.locator("#pane [data-sw]:checked").count(), b.wire("dma_wa_adr"), b.wire("dma_ra_adr")!="", moved(was, b.figure())], [0, "", True, []], "all that were found are hidden")
    ok(b.page.locator("#pane [data-sg='0']").is_disabled(), "then there is nothing left to hide")
    b.page.fill("#sgt", "")
    b.settle()
    b.click("#pane [data-sg='0']")
    same(b.state()["wires"], 0, "all signals are hidden")
    same(moved(was, b.figure()), [], "the blocks stay")
    b.click("#pane [data-sg='1']")
    same([b.page.locator("#pane [data-sw]").count(), b.page.locator("#pane [data-sw]:checked").count(), moved(was, b.figure())], [48, 48, []], "all signals are shown, clocks and resets, too")
    for i in range(6):
      b.click("#bUndo")
    same(b.state()["svg"], first["svg"], "six steps back")
    # --------------------------------------------- arranged all the same
    b.quiet()
    b.click("#bMore")
    deep = b.figure()
    ok(len(moved(start, deep))>5 and "並べ直しました" in b.said(), "opening a level arranges the figure again, and says so: "+b.said())
    same(b.state()["auto"], False, "it stays switched off")
    b.click("#bClk")
    same(moved(deep, b.figure()), [], "the new figure stays as it is")
    b.click("#bUndo")
    b.click("#bUndo")
    same(b.state()["svg"], first["svg"], "undo leads to the figure before")
    b.click("#bTidy")
    ok("自動再配置は OFF のまま" in b.page.locator("#pop").inner_text(), "the window for the frame tells about it")
    b.click('#pop [data-fr="4:3"]')
    b.settle(500)
    framed = b.figure()
    size = b.page.evaluate("()=>rtlsch.get().G.w/rtlsch.get().G.h")
    ok(abs(size-4/3)<0.02 and len(moved(start, framed))>5, "a frame that is asked for counts: "+str(size))
    more = b.page.locator("#pop button[data-fr=next]")
    b.click("#bTidy")
    ok("(1/" in more.inner_text(), "there are other arrangements: "+more.inner_text())
    more.click()
    b.settle(500)
    second = b.figure()
    ok(len(moved(framed, second))>5, "the next one is drawn, although the figure is fixed")
    b.click("#bClk")
    same(moved(second, b.figure()), [], "and is then fixed")
    b.click("#bTidy")
    same(more.inner_text(), "別の並びにする", "with other lines the arrangements from before are no choice any more")
    more.click()
    b.settle(700)
    framed = b.figure()
    ok(len(moved(second, framed))>5, "a new arrangement for what is shown now")
    b.click("#bTidy")
    b.click("#pop [data-fr=off]")
    free = b.figure()
    ok(len(moved(framed, free))>5, "the frame is taken away: a new figure")
    b.page.keyboard.press("Escape")
    b.click("#bRst")
    same(moved(free, b.figure()), [], "fixed again")
    b.tab("view")
    b.page.locator("#pane [data-k=gap]").select_option(index=2)
    b.settle(500)
    wide = b.figure()
    ok(len(moved(free, wide))>5, "wider spaces are a new figure, too")
    b.page.locator("#pane [data-k=strict]").select_option("io")
    b.settle(500)
    sides = b.figure()
    ok(len(moved(wide, sides))>5, "inputs left and outputs right are one as well")
    b.page.locator("#pane [data-k=strict]").select_option("")
    b.settle(500)
    wide = b.figure()
    b.tab("sig")
    b.switch("test_mode")
    same(moved(wide, b.figure()), [], "fixed as well")
    # ----------------------------------------------------- other levels
    b.page.evaluate("()=>{const r=rtlsch.get();window.keepRoot=r.V.root}")
    b.menu("soc_top/u_noc_ss", "ここを最上位")
    b.settle(500)
    noc = b.figure()
    same(b.state()["root"], "soc_top/u_noc_ss", "another level")
    b.click("#bClk")
    same(moved(noc, b.figure()), [], "its figure is fixed, too")
    b.click("#bClk")
    b.page.locator("#where button", has_text="soc_top").first.click()
    b.settle(500)
    now = b.figure()
    same([x for x in moved(wide, now) if x!="window"], [], "back at the first level: its figure is still there")
    # ---------------------------------------------------- and on again
    b.click("#bInit")
    b.settle(400)
    same([b.state()["auto"], b.state()["wires"]], [False, first["wires"]], "the first view again, still switched off")
    was = b.figure()
    b.click("#bClk")
    same(moved(was, b.figure()), [], "and fixed")
    b.tab("sig")
    b.page.locator("#pane [data-k=auto]").check()
    b.settle(500)
    now = b.state()
    same([now["auto"], now["button"][0]], [True, "自動再配置 ON"], "the check box in the tab switches it on")
    ok("自動再配置を ON にしました" in b.said() and "並びを固定中" not in b.page.locator("#leg").inner_text(), "which is said")
    ok(len(moved(was, b.figure()))>5, "the figure is arranged for the clock lines")
    was = b.figure()
    b.click("#bAuto")
    b.click("#bAuto")
    same(moved(was, b.figure()), [], "off and on without a change: nothing moves")
  # ------------------------------------------ room for lines, made once
  with Browser(p, PAGE, "narrow") as b:
    b.page.set_input_files("#file", narrow())
    b.settle(600)
    was = b.figure()
    before = b.state()
    same(before["auto"], False, "a fixed figure with narrow channels, from a file")
    b.click("#bClk")
    same(moved(was, b.figure()), [], "clock lines: nothing moves")
    b.quiet()
    b.click("#bRst")
    now = b.figure()
    ok("ずらしました" in b.said(), "clock and reset lines need more room, which is said: "+b.said())
    same(was["win"], now["win"], "the window stays")
    by = [(now["n"][k][0]-was["n"][k][0], now["n"][k][1]-was["n"][k][1]) for k in sorted(was["n"], key=lambda k: was["n"][k][0])]
    ok(max(x for x, y in by)>0 and all(0<=x<=48 and 0<=y<=48 for x, y in by) and [x for x, y in by]==sorted(x for x, y in by), "blocks move apart a little, in their order: "+str(by))
    same(sorted(k for k in was["e"] if len(was["e"][k][0])!=len(now["e"][k][0])), [], "the lines keep their shape")
    b.quiet()
    b.click("#bRst")
    b.click("#bRst")
    same([moved(now, b.figure()), b.said()], [[], ""], "only once: then the lines come and go, and nothing moves")
    if( SHOTS ):
      b.page.screenshot(path=os.path.join(SHOTS, "hold_narrow.png"))
    for i in range(4):
      b.click("#bUndo")
    same(b.state(), before, "undo leads back to the figure before")
    b.click("#bRedo")
    b.click("#bRedo")
    same(moved(now, b.figure()), [], "redo to the one with more room")
  # --------------------------------------------- the page is opened again
  with Browser(p, PAGE, "second") as b:
    b.click("#bAuto")
    b.click("#bClk")
    b.click("#bRst")
    b.click("#bClk")
    b.tab("sig")
    b.switch("dma_rd_dat")
    b.menu("soc_top/u_cpu_ss", "ここを最上位")
    b.settle(400)
    b.click("#bRst")
    b.page.locator("#where button", has_text="soc_top").first.click()
    b.settle(900)
    want = b.state()
    cpu = b.page.evaluate("()=>Object.keys(rtlsch.get().S.hold)")
    same(sorted(cpu), ["soc_top", "soc_top/u_cpu_ss"], "two levels have their places")
    b.click("#bKeep")
    view = b.saves("#keep [data-kp=file]", "v.json")
    b.page.keyboard.press("Escape")
    b.click("#bKeep")
    own = b.saves("#keep [data-kp=page]", "own.html")
  ok(os.path.getsize(view)<60000, "the file of the view is small: "+str(os.path.getsize(view)))
  with Browser(p, PAGE, "second") as b:
    same(b.state(), want, "after the browser was closed: the same figure, still fixed")
    was = b.figure()
    b.click("#bClk")
    same(moved(was, b.figure()), [], "and signals can be switched")
    b.click("#bClk")
    same(b.state()["svg"], want["svg"], "as before")
  with Browser(p, PAGE, "third") as b:
    b.page.set_input_files("#file", view)
    b.settle(900)
    same(b.state(), want, "the view from the file")
  with Browser(p, "file://"+own, "fourth") as b:
    same(b.state(), want, "the page with this view")
    b.click("#bAuto")
    b.click("#bKeep")
    b.click("#keep [data-kp=reset]")
    b.settle(400)
    same(b.state(), want, "its first view is the fixed one")
  # ------------------------------------------------ the design has changed
  rtl = os.path.join(TMP, "rtl")
  subprocess.run(["cp", "-r", os.path.join(SAMPLE, "rtl"), rtl], check=True)
  mine = make("mine.html", ["--top", "soc_top", rtl])
  with Browser(p, mine, "fifth") as b:
    b.click("#bAuto")
    was = b.figure()
    b.page.wait_for_timeout(700)
  with open(os.path.join(rtl, "soc_top.sv"), encoding="utf-8") as fh:
    text = fh.read()
  text = re.sub(r"\n  legacy_dma #\(.*?\n  \);\n", "\n", text, flags=re.S)
  with open(os.path.join(rtl, "soc_top.sv"), "w", encoding="utf-8") as fh:
    fh.write(text)
  ok("u_legacy_dma" not in text, "a block is taken out of the RTL")
  make("mine.html", ["--top", "soc_top", rtl])
  with Browser(p, mine, "fifth") as b:
    now = b.figure()
    ok("soc_top/u_legacy_dma" in was["n"] and "soc_top/u_legacy_dma" not in now["n"], "the page was made again without it")
    same([x for x in moved(was, now) if x!="window"], [], "all other blocks and lines are where they were")
    ok("設計が変わった" in b.said(), "with the hint: "+b.said())
  # ------------------------------------------------ exports, UPF, a test
  with Browser(p, PAGE, "sixth") as b:
    b.click("#bAuto")
    b.click("#bClk")
    b.click("#bOut")
    b.click("#out [data-ox=svg]")
    with open(b.saves("#out [data-os]", "fig.svg"), encoding="utf-8") as fh:
      text = fh.read()
    lines = b.page.evaluate("()=>rtlsch.get().V.edges.map(e=>rtlsch.get().G.e[e.id].pts.length)")
    ok(text.count("data-e=")==len(lines) or text.count("<path")>=len(lines), "the figure on display can be saved, with all its lines")
    b.page.keyboard.press("Escape")
    b.quiet()
    b.click("#bUpf")
    ok("並べ直しました" in b.said(), "isolation cells need room, the figure is arranged again: "+b.said())
    was = b.figure()
    b.tab("sig")
    b.switch("tx_axis")
    same(moved(was, b.figure()), [], "with UPF signals can be switched, too")
  with Browser(p, DFT, "seventh") as b:
    b.click("#bAuto")
    was = b.figure()
    b.click("#bDft")
    same(moved(was, b.figure()), [], "the marks of the test are drawn into the fixed figure")
    b.tab("sig")
    b.page.fill("#sgt", "scan*")
    b.settle()
    ok(b.page.locator("#pane [data-sw]").count()>0, "scan signals are in the list")
    b.click("#pane [data-sg='0']")
    same([moved(was, b.figure()), b.page.locator("#pane [data-sw]:checked").count()], [[], 0], "and can be hidden together")
  with Browser(p, BENCH, "eighth") as b:
    b.click("#bAuto")
    was = b.figure()
    b.tab("sig")
    ok(b.page.locator("#pane [data-sw]").count()>3, "a testbench: the signals of its modules")
    b.click("#pane [data-sg='0']")
    b.click("#pane [data-sg='1']")
    same(moved(was, b.figure()), [], "hidden and shown, nothing moves")
  # ---------------------------------------------------- sizes of the window
  for width, rows in ((1440, 1), (1600, 1), (1920, 1)):
    with Browser(p, PAGE, "size", (width, 900)) as b:
      same(b.page.evaluate("()=>new Set([...document.querySelectorAll('#bar button')].filter(e=>e.offsetWidth).map(e=>Math.round(e.getBoundingClientRect().top))).size"), rows, "the tool bar has one row at "+str(width))
      ok("OFF" in b.page.locator("#bAuto").inner_text() or "ON" in b.page.locator("#bAuto").inner_text(), "with the state on the button")
  with Browser(p, PAGE, "phone", (390, 780), has_touch=True, is_mobile=True) as b:
    b.page.locator("#bAuto").scroll_into_view_if_needed()
    b.page.locator("#bAuto").tap()
    b.settle()
    same(b.state()["auto"], False, "phone: the button")
    was = b.figure()
    b.page.locator("#bClk").tap()
    b.settle()
    same(moved(was, b.figure()), [], "phone: clock lines, nothing moves")
    b.page.locator("#bSide").tap()
    b.settle()
    b.page.locator("#tabs [data-t=sig]").tap()
    b.settle()
    area = b.page.locator("#side").bounding_box()
    ok(area["y"]>=250 and area["x"]>=0 and area["x"]+area["width"]<=390, "phone: the list leaves the upper half to the figure: "+str(area))
    was = b.figure()
    b.box("dma_rd_dat").tap()
    b.settle()
    same([moved(was, b.figure()), b.wire("dma_rd_dat")], [[], ""], "phone: a signal is switched off in the list")
    ok(b.page.evaluate("()=>document.documentElement.scrollWidth<=innerWidth"), "phone: nothing is wider than the screen")
    if( SHOTS ):
      b.page.screenshot(path=os.path.join(SHOTS, "hold_phone.png"))
same(errors, [], "no script errors")
print("test_hold_ui: %d passed, %d failed (%s)" % (passed, failed, TMP))
sys.exit(1 if failed else 0)
