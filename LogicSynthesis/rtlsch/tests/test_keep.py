#!/usr/bin/env python3
"""The view is kept when the browser is closed: with a real profile folder, and
the browser started again for every step."""
import json
import os
import shutil
import subprocess
import sys
import tempfile

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = tempfile.mkdtemp()
RTL = os.path.join(TMP, "rtl")
UPF = os.path.join(ROOT, "sample", "upf")
SDC = os.path.join(ROOT, "sample", "sdc", "soc_top.sdc")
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
  ok(got==want, name if got==want else name+": "+repr(got)[:600]+" instead of "+repr(want)[:600])


def make(name, *more):
  subprocess.run([sys.executable, os.path.join(ROOT, "dist", "rtlsch.py"), "--top", "soc_top", RTL, "-o", os.path.join(TMP, name)]+list(more), check=True, stdout=subprocess.DEVNULL)
  return "file://"+os.path.join(TMP, name)


shutil.copytree(os.path.join(ROOT, "sample", "rtl"), RTL)
FULL = make("full.html", "--upf", os.path.join(UPF, "soc_top.upf"), "--sdc", SDC)
BARE = make("bare.html")
STATE = """()=>{const r=rtlsch.get(),v=i=>!document.getElementById(i).classList.contains('off');return {S:r.S,cam:r.cam,sel:r.sel&&[r.sel.t,r.sel.id],
  panels:[v('side'),v('tree'),v('code')],tab:document.querySelector('#tabs .sel').dataset.t,texts:[...document.querySelectorAll('#ctabs .sel')].map(e=>e.dataset.d),
  width:document.getElementById('right').offsetWidth,open:[...document.querySelectorAll('#tree [data-o]')].map(e=>e.textContent+e.dataset.o),
  at:Object.keys(r.docs).map(k=>[k,r.docs[k].files[r.docs[k].f].n,Math.round(r.docs[k].top)]),upf:(r.D.upf||[]).map(f=>f.n),
  fig:JSON.stringify([r.G.w,r.G.h,r.G.n])}}"""
errors = []


class Browser:
  """The browser with a profile folder. Leaving it closes the browser."""

  def __init__(self, p, url, profile="profile", size=(1500, 900), script=None, **more):
    self.args = (p, url, os.path.join(TMP, profile), size, script, more)

  def __enter__(self):
    p, url, folder, size, script, more = self.args
    self.ctx = p.chromium.launch_persistent_context(folder, viewport={"width": size[0], "height": size[1]}, accept_downloads=True, **more)
    self.page = self.ctx.pages[0] if self.ctx.pages else self.ctx.new_page()
    self.page.on("pageerror", lambda e: errors.append(str(e)))
    self.page.on("console", lambda m: errors.append(m.text) if m.type=="error" else None)
    if( script ):
      self.page.add_init_script(script)
    self.page.goto(url)
    self.settle()
    return self

  def __exit__(self, *_):
    self.ctx.close()

  def settle(self, ms=350):
    self.page.wait_for_timeout(120)
    self.page.wait_for_function("()=>window.rtlsch&&rtlsch.get().G&&rtlsch.get().idle", timeout=60000)
    self.page.wait_for_timeout(ms)

  def click(self, sel):
    self.page.locator(sel).first.click()
    self.settle()

  def state(self):
    return self.page.evaluate(STATE)

  def said(self):
    return self.page.locator("#msg").inner_text()

  def menu(self, block, text):
    """Right click on a block or port, and one entry of the menu."""
    self.page.evaluate("i=>{const e=[...document.querySelectorAll('#rs [data-n],#rs [data-p]')].filter(x=>(x.dataset.n||x.dataset.p)===i)[0];e.dispatchEvent(new MouseEvent('contextmenu',{bubbles:true,clientX:600,clientY:300}))}", block)
    self.page.locator("#menu button", has_text=text).first.click()
    self.settle()

  def saves(self, sel, name):
    with self.page.expect_download() as info:
      self.page.locator(sel).first.click()
    path = os.path.join(TMP, name)
    info.value.save_as(path)
    return path, info.value.suggested_filename


with sync_playwright() as p:
  # ------------------------------------------- the view of the last time
  with Browser(p, FULL) as b:
    start = b.state()
    ok("前回" not in b.said(), "the first time: the standard view")
    b.click("#bMore")
    b.click("#bClk")
    b.click("#bUpf")
    b.menu("soc_top/u_cpu_ss", "blackbox")
    b.menu("soc_top/u_noc_ss|clk", "ポート名")
    b.click("#tabs [data-t=view]")
    b.page.locator("#pane [data-k=width]").uncheck()
    b.settle()
    b.click("#bar [data-doc=upf]")
    b.page.evaluate("()=>rtlsch.get().docs.upf.show(1,20)")
    b.click("#tree [data-o='soc_top/u_noc_ss']" if b.page.locator("#tree").is_visible() else "#bTree")
    b.page.mouse.move(500, 500)
    b.page.mouse.wheel(0, -400)
    b.settle(900)
    left = b.state()
    ok(left["S"]["bbI"]=={"soc_top/u_cpu_ss": 1} and left["S"]["upf"] and left["S"]["clk"]=="line" and not left["S"]["width"] and left["S"]["depth"]==2, "many things were changed "+json.dumps({k: v for k, v in left["S"].items() if v!=start["S"][k]})[:300])
  with Browser(p, FULL) as b:
    now = b.state()
    for k in left:
      same(now[k], left[k], "after the browser was closed and opened: "+k)
    ok("前回の続きから" in b.said(), "which is said: "+b.said())
    # a change right before the end
    b.page.locator("#bRst").click()
    b.settle(0)
    rst = b.state()["S"]["rst"]
    b.page.close()
  with Browser(p, FULL) as b:
    same([b.state()["S"]["rst"], rst], ["line", "line"], "the last change, made right before the end, is there")
    other = b.ctx.new_page()
    other.goto(BARE)
    other.wait_for_function("()=>window.rtlsch&&rtlsch.get().G&&rtlsch.get().idle")
    same(other.evaluate("()=>[rtlsch.get().S.depth,rtlsch.get().S.clk]"), [1, "label"], "another page of the same design has a view of its own")
    other.close()
    # ------------------------------------------------- back to the start
    b.click("#bKeep")
    ok("最後の保存" in b.page.locator("#keep").inner_text(), "the window tells when it was saved")
    b.click("#keep [data-kp=reset]")
    now = b.state()
    same([now["S"], now["fig"]], [start["S"], start["fig"]], "back to the first view")
    b.click("#bUndo")
    same(b.state()["S"]["rst"], "line", "which can be undone")
    # ------------------------------------------------- views with a name
    b.click("#bKeep")
    b.click("#keep [data-kp=save]")
    ok("名前を" in b.said(), "a name is needed")
    b.page.fill("#kname", "電源の確認")
    b.page.press("#kname", "Enter")
    b.settle()
    one = b.state()
    b.page.keyboard.press("Escape")
    b.click("#bInit")
    b.click("#bSdc")
    b.click("#bKeep")
    b.page.fill("#kname", "<b>制約</b>")
    b.click("#keep [data-kp=save]")
    two = b.state()
    same(b.page.locator("#keep .vw button:first-child").all_inner_texts()[0].split("\n")[0], "<b>制約</b>", "the list, the newest first")
    same(b.page.locator("#keep .vw").count(), 2, "two views")
  with Browser(p, BARE) as b:
    b.click("#bKeep")
    same(b.page.locator("#keep .vw").count(), 2, "they are there for every page of the design, also after a restart")
  with Browser(p, FULL) as b:
    b.click("#bKeep")
    b.page.locator("#keep [data-kp=open]", has_text="電源の確認").click()
    b.settle(600)
    now = b.state()
    for k in ("S", "cam", "fig", "panels", "tab", "texts"):
      same(now[k], one[k], "a view with a name is opened: "+k)
    ok("電源の確認" in b.said(), "and named")
    b.click("#bKeep")
    same(b.page.locator("#kname").input_value(), "電源の確認", "its name is ready for saving it again")
    b.click("#bMore")
    b.click("#bKeep")
    b.click("#keep [data-kp=save]")
    same(b.page.locator("#keep .vw").count(), 2, "the same name replaces the view")
    b.page.keyboard.press("Escape")
    b.click("#bKeep")
    b.page.locator("#keep [data-kp=open]", has_text="制約").click()
    b.settle(600)
    same([b.state()["S"], b.state()["fig"]], [two["S"], two["fig"]], "the other view")
    b.click("#bKeep")
    b.page.locator("#keep [data-kp=del]").nth(1).click()
    ok(b.page.locator("#keep .vw").count()==2 and b.page.locator("#keep .sure").count()==1, "removing asks once")
    b.page.locator("#keep .sure").click()
    same(b.page.locator("#keep .vw").count(), 1, "then it is gone")
    # ----------------------------------------------------------- as files
    b.page.keyboard.press("Escape")
    b.click("#bInit")
    b.click("#bUpf")
    b.click("#bTidy")
    b.click('#pop [data-fr="4:3"]')
    b.settle(600)
    want = b.state()
    b.click("#bKeep")
    path, name = b.saves("#keep [data-kp=file]", "v.json")
    same(name, "soc_top_view.json", "name of the file")
    b.page.keyboard.press("Escape")
    b.click("#bKeep")
    html, name = b.saves("#keep [data-kp=page]", "own.html")
    same(name, "full_view.html", "name of the page")
    b.click("#keep [data-kp=reset]")
    b.page.set_input_files("#file", path)
    b.settle(900)
    now = b.state()
    same([now["S"], now["fig"], now["cam"]], [want["S"], want["fig"], want["cam"]], "a view from a file")
  with Browser(p, "file://"+html, "empty") as b:
    now = b.state()
    for k in ("S", "fig", "cam", "panels", "tab", "texts", "at"):
      same(now[k], want[k], "a page that begins with the view, in another browser: "+k)
    ok("前回" not in b.said(), "it is no view of the last time")
    b.click("#bMore")
    b.click("#bKeep")
    b.click("#keep [data-kp=reset]")
    same(b.state()["S"], want["S"], "its first view is the one it was saved with")
    b.click("#bKeep")
    again, _ = b.saves("#keep [data-kp=page]", "again.html")
    with open(html, encoding="utf-8") as x, open(again, encoding="utf-8") as y:
      strip = lambda t: t.split('id="design">')[0]+t.split("</script>", 1)[1]
      ok(strip(x.read())==strip(y.read()), "saved again it has the same parts")
  # the file is also taken by the command line
  view = make("viewed.html", "--view", path, "--upf", os.path.join(UPF, "soc_top.upf"), "--sdc", SDC)
  with Browser(p, view, "empty2") as b:
    now = b.state()
    same([now["S"], now["panels"], now["tab"]], [want["S"], want["panels"], want["tab"]], "--view takes the panels, too")
  # ------------------------------------------- the page is made once more
  with Browser(p, BARE, "second") as b:
    b.menu("soc_top/u_periph_ss", "blackbox")
    b.click("#bMore")
    b.menu("soc_top/u_noc_ss", "ここを最上位")
    b.settle(700)
    was = b.state()["S"]
  with open(os.path.join(RTL, "soc_top.sv"), encoding="utf-8") as fh:
    text = fh.read()
  with open(os.path.join(RTL, "soc_top.sv"), "w", encoding="utf-8") as fh:
    fh.write(text.replace("module soc_top", "// changed\nmodule soc_top", 1))
  make("bare.html")
  with Browser(p, BARE, "second") as b:
    same(b.state()["S"], was, "RTL was changed and the page made again: the view stays")
    ok("設計が変わった" in b.said(), "with a hint")
  make("bare.html", "--view", path, "--upf", os.path.join(UPF, "soc_top.upf"), "--sdc", SDC)
  with Browser(p, BARE, "second") as b:
    same(b.state()["S"], want["S"], "made with another view: that one counts")
  make("bare.html")
  # ------------------------------------------------ files opened in the page
  with Browser(p, BARE, "third") as b:
    b.page.set_input_files("#file", [os.path.join(UPF, "soc_top.upf"), os.path.join(UPF, "img_ss.upf"), SDC])
    b.settle(1200)
    was = b.state()
    same(was["upf"], ["soc_top.upf", "img_ss.upf"], "UPF is opened in the page")
  with Browser(p, BARE, "third") as b:
    now = b.state()
    for k in ("S", "fig", "upf", "texts", "at"):
      same(now[k], was[k], "it is there again after a restart: "+k)
    # -------------------------------------------------- not by itself
    b.click("#bKeep")
    b.page.locator("#keep [data-kp=auto]").uncheck()
    b.settle(700)
    ok("自動では保存していません" in b.page.locator("#keep").inner_text(), "saving can be switched off")
  with Browser(p, BARE, "third") as b:
    same([b.state()["S"]["depth"], b.state()["upf"]], [1, []], "then every start is a new one")
    b.click("#bKeep")
    ok(not b.page.locator("#keep [data-kp=auto]").is_checked(), "and stays off")
  # ------------------------------------------------- without a storage
  with Browser(p, BARE, "fourth", script="Object.defineProperty(window,'localStorage',{get(){throw new DOMException('no','SecurityError')}})") as b:
    b.click("#bMore")
    b.click("#bKeep")
    ok("保存できません" in b.page.locator("#keep").inner_text() and b.page.locator("#kname").count()==0, "a browser that forbids it: the window says so")
    path, name = b.saves("#keep [data-kp=file]", "w.json")
    ok(json.load(open(path, encoding="utf-8"))["state"]["depth"]==2, "and files still work")
  with Browser(p, BARE, "fifth", script="(()=>{const s=Storage.prototype.setItem;Storage.prototype.setItem=function(k,v){if(v.length>200)throw new DOMException('full','QuotaExceededError');return s.call(this,k,v)}})()") as b:
    b.page.wait_for_timeout(700)
    ok("いっぱい" in b.said(), "a full storage is reported: "+b.said())
  # ------------------------------------------------------------ on a phone
  with Browser(p, FULL, "phone", (390, 780), has_touch=True, is_mobile=True) as b:
    b.page.locator("#bUpf").tap()
    b.settle()
    b.page.locator("#bar [data-doc=upf]").tap()
    b.settle(700)
    was = b.state()
    b.page.locator("#bKeep").tap()
    box = b.page.locator("#keep").bounding_box()
    ok(box["x"]>=0 and box["x"]+box["width"]<=390 and box["y"]>=0 and box["y"]+box["height"]<=780, "phone: the window fits "+str(box))
    if( len(sys.argv)>1 ):
      b.page.screenshot(path=os.path.join(sys.argv[1], "keep_phone.png"))
  with Browser(p, FULL, "phone", (390, 780), has_touch=True, is_mobile=True) as b:
    now = b.state()
    for k in ("S", "panels", "texts", "at", "cam"):
      same(now[k], was[k], "phone: as before: "+k)
  if( len(sys.argv)>1 ):
    with Browser(p, FULL) as b:
      b.click("#bKeep")
      b.page.fill("#kname", "電源の確認")
      b.click("#keep [data-kp=save]")
      b.page.screenshot(path=os.path.join(sys.argv[1], "keep.png"))
same(errors, [], "no script errors")
print("test_keep (page): %d passed, %d failed (%s)" % (passed, failed, TMP))
sys.exit(1 if failed else 0)
