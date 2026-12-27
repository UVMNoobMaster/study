#!/usr/bin/env python3
"""A UVM testbench and its design in a real browser: the choice of the test, the
switches, the UVM tab, details, and the way between figure and source."""
import json
import os
import subprocess
import sys
import tempfile

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIM = os.path.join(ROOT, "sample", "project", "verif", "project", "sim")
TMP = tempfile.mkdtemp()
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
  subprocess.run([sys.executable, os.path.join(ROOT, "dist", "rtlsch.py"), "-o", os.path.join(TMP, name)]+args, check=True, stdout=subprocess.DEVNULL, env={**os.environ, "UVM_HOME": ""})
  return "file://"+os.path.join(TMP, name)


PAGE = make("bench.html", ["-F", os.path.join(SIM, "bulid", "design_rtl.f"), "-F", os.path.join(SIM, "bulid", "testbench.f"), "--upf", os.path.join(SIM, "upf", "testbench.upf")])
WRONG = os.path.join(TMP, "wrong.sv")
with open(os.path.join(ROOT, "tests", "uvm_ports.sv"), encoding="utf-8") as fh:
  with open(WRONG, "w", encoding="utf-8") as out:
    out.write(fh.read().replace("        d.seq_item_port.connect( sqr.seq_item_export );\n", ""))
BAD = make("bad.html", [WRONG])
DARK = make("dark.html", [os.path.join(ROOT, "tests", "uvm_dark.sv")])
errors = []
ENV = "$root/uvm_test_top/tb_env"

with sync_playwright() as p:
  ctx = p.chromium.launch_persistent_context(os.path.join(TMP, "profile"), viewport={"width": 1700, "height": 1000}, accept_downloads=True)
  page = ctx.pages[0]
  page.on("pageerror", lambda e: errors.append(str(e)))
  page.on("console", lambda m: errors.append(m.text) if m.type=="error" else None)

  def settle(ms=450):
    page.wait_for_timeout(120)
    page.wait_for_function("()=>window.rtlsch&&rtlsch.get().G&&rtlsch.get().idle", timeout=60000)
    page.wait_for_timeout(ms)

  def visit(url):
    page.goto(url)
    settle()

  def nodes(js="true"):
    return page.evaluate("()=>{const v=rtlsch.get().V;return v.order.filter(i=>{const n=v.nodes[i];return "+js+"})}")

  def click(sel):
    page.locator(sel).first.click()
    settle()

  def tap(kind, name):
    """A click on a block, a port or a wire of the figure"""
    page.evaluate("""([k,n])=>{const e=[...document.querySelectorAll('#rs ['+k+']')].filter(x=>x.getAttribute(k)===n)[0];
      const r=e.getBoundingClientRect(),o={bubbles:true,button:0,pointerId:1,clientX:r.x+4,clientY:r.y+4};
      e.dispatchEvent(new PointerEvent('pointerdown',o));e.dispatchEvent(new PointerEvent('pointerup',o))}""", [kind, name])
    settle()

  def pane():
    return page.locator("#pane").inner_text()

  def lit():
    """Highlighted blocks"""
    return page.evaluate("()=>[...document.querySelectorAll('#rs .nd.on,#rs .nd.sel')].map(e=>e.dataset.n)")

  # ------------------------------------------------------------ the first view
  visit(PAGE)
  same(nodes("n.open"), ["$root", "$root/uvm_test_top", ENV, "$root/hw_top"], "open at first")
  same(page.locator("#depth").input_value(), "3", "the number of levels tells it")
  ok(page.locator("#opts").is_visible() and page.locator("#otest option").count()==5, "a bar with five tests")
  same(page.locator("#leg").inner_text().count("TLM 接続"), 1, "the legend explains the wires")
  words = page.locator("#leg").inner_text()
  ok(all(w in words for w in ("virtual interface", "シーケンサの参照", "自作", "VIP", "interface")), "and the colours: "+words)
  # ------------------------------------------------------------ switches
  for key, want in (("tlm", "e.cls==='tlm'"), ("vif", "e.vif"), ("han", "e.cls==='han'")):
    count = "()=>rtlsch.get().V.edges.filter(e=>"+want+").length"
    have = page.evaluate(count)
    page.locator("#opts [data-op="+key+"]").uncheck()
    settle()
    gone = page.evaluate(count)
    page.locator("#opts [data-op="+key+"]").check()
    settle()
    ok(have>0 and gone==0 and page.evaluate(count)==have, "switch "+key+" "+str([have, gone]))
  # ------------------------------------------------------------ another test
  page.locator("#otest").select_option("img_ss__scale")
  settle()
  same(page.evaluate("()=>[rtlsch.get().S.test,rtlsch.get().D.tops[0][1]===rtlsch.get().D.uvm.tests.filter(t=>t.n==='img_ss__scale')[0].top]"), ["img_ss__scale", True], "the figure begins with the chosen test")
  click("#tabs [data-t=uvm]")
  text = pane()
  ok("img_ss__scale" in text and "factory の override (1)" in text and "slow_target_driver" in text, "the UVM tab tells the override")
  click("#pane .stm:has-text('slow_target_driver') [data-um]")
  same(page.evaluate("()=>rtlsch.get().sel.id"), ENV+"/tx_agent_1/target_driver", "a click on it opens the levels and selects the component")
  same(page.evaluate("()=>rtlsch.get().V.nodes['"+ENV+"/tx_agent_1/target_driver'].tag"), "OVR DRV", "which is marked")
  ok(ENV in nodes("n.open") and "$root/hw_top" in nodes("n.open"), "other levels stay open")
  click("#bUndo")
  click("#bUndo")
  same(page.evaluate("()=>rtlsch.get().S.test"), "", "undo goes back to the first test")
  same(page.locator("#otest").input_value(), "img_ss__bypass", "and so does the bar")
  # ------------------------------------------------------------ lists
  click("#tabs [data-t=uvm]")
  text = pane()
  ok("シーケンス (6)" in text and "uvm_config_db (" in text and "確認事項 (0)" in text, "lists of the UVM tab")
  page.locator("#umt").fill("u_axis_if")
  settle()
  rows = page.locator("#pane .stm").count()
  page.locator("#umt").fill("")
  settle()
  ok(0<rows<page.locator("#pane .stm").count(), "a filter for the lists "+str(rows))
  same(page.evaluate("()=>document.activeElement.id"), "umt", "typing can go on")
  # ------------------------------------------------------------ details
  page.evaluate("()=>{const q=document.querySelector('#q');q.value='axis_driver';q.dispatchEvent(new Event('input'))}")
  page.locator("#hits button").first.click()
  settle()
  drv = ENV+"/rx_env/agent_0/driver"
  same(page.evaluate("()=>rtlsch.get().sel.id"), drv, "the search finds a component")
  click("#tabs [data-t=info]")
  text = pane()
  ok(all(w in text for w in ("ドライバ / 自作", "uvm_test_top.tb_env.rx_env.agent_0.driver", "継承", "uvm_driver", "virtual interface", "駆動 tdata, tlast, tvalid", "seq_item_port", "build_phase", "run_phase")), "details of a driver: "+text[:300])
  click("#pane [data-um='hw_top.u_axis_if_0']")
  same(page.evaluate("()=>rtlsch.get().sel.id"), "$root/hw_top/u_axis_if_0", "from there to the interface")
  text = pane()
  ok("interface axis_if" in text.replace("\n", " ") and "使うコンポーネント (2)" in text, "which names its users")
  # ------------------------------------------------------------ source text
  click("#bar [data-doc=rtl]")
  tap("data-n", drv)
  same(page.evaluate("()=>{const d=rtlsch.get().docs.rtl;return d.files[d.f].n.split('/').pop()}"), "axis_driver.sv", "a component shows its class")
  wire = page.evaluate("()=>{const e=rtlsch.get().V.edges.filter(e=>e.cls==='tlm'&&e.box.endsWith('rx_env/agent_0'))[0];return e.id}")
  tap("data-e", wire)
  line = page.evaluate("()=>{const d=rtlsch.get().docs.rtl;const h=document.querySelector('#code .ln.hi');return [d.files[d.f].n.split('/').pop(),h?h.textContent:'']}")
  ok(line[0]=="axis_env.sv" and ".connect(" in line[1], "a TLM wire shows its connect statement "+str(line))
  click("#tabs [data-t=info]")
  ok("TLM の接続" in pane(), "and what goes through it")
  # ------------------------------------------------------------ UPF of the design under test
  click("#bUpf")
  tap("data-tg", "$root/hw_top/u_img_ss")
  ok(page.evaluate("()=>rtlsch.get().V.order.some(i=>rtlsch.get().V.nodes[i].kind==='iso')&&rtlsch.get().V.order.some(i=>rtlsch.get().V.nodes[i].kind==='ret')"), "UPF cells inside of the design under test")
  # ------------------------------------------------------------ exports
  page.locator("#bOut").click()
  settle()
  # ------------------------------------------------------------ the state of the last time
  page.locator("body").press("Escape")
  page.locator("#otest").select_option("img_ss__crop")
  settle(900)
  left = page.evaluate("()=>JSON.stringify([rtlsch.get().S,rtlsch.get().V.order])")
  page.reload()
  settle(900)
  same(page.evaluate("()=>rtlsch.get().S.test"), "img_ss__crop", "the page remembers the test")
  ok(page.evaluate("()=>JSON.stringify([rtlsch.get().S,rtlsch.get().V.order])")==left, "and everything else")
  # ------------------------------------------------------------ a mistake in the testbench
  visit(BAD)
  same(page.locator("#tabs [data-t=uvm]").inner_text().replace("\n", ""), "UVM1", "the tab counts what needs a look")
  same(page.evaluate("()=>{const v=rtlsch.get().V;return v.order.map(i=>v.nodes[i]).filter(n=>n.flag).map(n=>[n.name,n.flag])}"), [], "closed blocks do not show it")
  click("#tabs [data-t=uvm]")
  ok("seq_item_port" in pane() and "注意" in pane(), "the tab explains it")
  click("#pane .stm [data-um]")
  same(page.evaluate("()=>{const n=rtlsch.get().V.nodes[rtlsch.get().sel.id];return [n.name,n.tag,n.flag]}"), ["d", "! DRV", "warn"], "and leads to the driver, which is marked")
  # ------------------------------------------------------------ verification IP without source
  visit(DARK)
  click("#bMore")
  ok(page.evaluate("()=>rtlsch.get().V.edges.some(e=>e.vif&&e.guess)"), "assumed connections")
  ok(page.evaluate("()=>[...document.querySelectorAll('#rs [data-e] path,#rs path[data-e]')].some(e=>/8/.test(e.getAttribute('stroke-dasharray')||''))"), "are dashed")
  ctx.close()

ok(not errors, "no errors in the page: "+json.dumps(errors)[:400])
print("test_uvm_ui: %d passed, %d failed (%s)" % (passed, failed, TMP))
sys.exit(1 if failed else 0)
