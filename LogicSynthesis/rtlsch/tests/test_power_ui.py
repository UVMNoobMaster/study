#!/usr/bin/env python3
"""UPF, SDC and the text tabs in a real browser, one block per requirement."""
import json
import os
import subprocess
import sys
import tempfile
import xml.dom.minidom

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TMP = tempfile.mkdtemp()
RTL = os.path.join(ROOT, "sample", "rtl")
UPF = os.path.join(ROOT, "sample", "upf", "soc_top.upf")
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
  ok(got==want, name if got==want else name+": "+repr(got)[:400]+" instead of "+repr(want)[:400])


def make(name, *more, top="soc_top", rtl=RTL):
  subprocess.run([sys.executable, os.path.join(ROOT, "dist", "rtlsch.py"), "--top", top, rtl, "-o", os.path.join(TMP, name)]+list(more), check=True, stdout=subprocess.DEVNULL)
  return "file://"+os.path.join(TMP, name)


def lines(path):
  with open(path, encoding="utf-8") as fh:
    return fh.read().split("\n")


def find(path, text):
  """Number of the first line with a text."""
  return next(i+1 for i, t in enumerate(lines(path)) if text in t)


FULL = make("full.html", "--upf", UPF, "--sdc", SDC)
BARE = make("bare.html")
CLOSED = make("closed.html", "--upf", UPF, "--no-source")
VECTOR = os.path.join(ROOT, "tests", "power_vector")
MANY = make("many.html", "--upf", VECTOR+".upf", top="vector_top", rtl=VECTOR+".sv")
LATE = make("late.html", top="vector_top", rtl=VECTOR+".sv")
BENCH = make("bench.html", "--upf", os.path.join(ROOT, "sample", "upf", "testbench.upf"))

with sync_playwright() as p:
  browser = p.chromium.launch()
  page = browser.new_page(viewport={"width": 1600, "height": 950})
  # every visit begins with the first view (tests/test_keep.py is about the others)
  page.add_init_script("try{localStorage.clear()}catch(e){}")
  errors = []

  def watch(pg):
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.on("console", lambda m: errors.append(m.text) if m.type=="error" else None)

  watch(page)

  def settle(ms=450):
    page.wait_for_timeout(120)
    page.wait_for_function("()=>window.rtlsch&&rtlsch.get().G&&rtlsch.get().idle", timeout=60000)
    page.wait_for_timeout(ms)

  def kinds():
    return page.evaluate("()=>{const v=rtlsch.get().V;const o={};v.order.forEach(i=>{const k=v.nodes[i].kind;o[k]=(o[k]||0)+1});return o}")

  def figure():
    """All positions. The text of a supply (key t) depends on the state."""
    return page.evaluate("()=>{const g=rtlsch.get().G;return JSON.stringify([g.w,g.h,g.n,g.e],(k,v)=>k==='t'?undefined:v)}")

  def lit():
    """Highlighted blocks, ports and wires."""
    return page.evaluate("()=>({n:[...document.querySelectorAll('#rs .nd.on')].map(e=>e.dataset.n).sort(),p:[...document.querySelectorAll('#rs .pt.on')].map(e=>e.dataset.p).sort(),e:[...document.querySelectorAll('#rs .ed.on')].length})")

  def marked(k):
    """Marked lines of a text tab, [file, line], and the present one."""
    return page.evaluate("k=>{const d=rtlsch.get().docs[k];return {all:d.hits.map(h=>[d.files[h.f].n,h.a]),now:d.at<0?null:[d.files[d.hits[d.at].f].n,d.hits[d.at].a]}}", k)

  def doc(k):
    return page.locator('.tx[aria-label="'+k.upper()+' の記述"]')

  def line(k, name, n, word=None):
    """Click a line of a text, or a word in it."""
    page.evaluate("([k,f,n])=>{const d=rtlsch.get().docs[k];d.show(d.files.map(x=>x.n).indexOf(f),n)}", [k, name, n])
    page.wait_for_timeout(80)
    row = doc(k).locator('.ln[data-l="'+str(n)+'"]')
    if( word ):
      row.locator("u", has_text=word).first.click()
    else:
      row.click(position={"x": 60, "y": 8})
    settle(250)

  def at(selector_js):
    """Screen position of a wire or a block."""
    return page.evaluate("()=>{const r=rtlsch.get();const e=("+selector_js+")(r.V);const el=[...document.querySelectorAll('#rs [data-e],#rs [data-n],#rs [data-p]')].filter(x=>(x.dataset.e||x.dataset.n||x.dataset.p)===e.id)[0];const w=el.querySelector('.w');if(w){const q=w.getPointAtLength(w.getTotalLength()*0.4),m=w.getScreenCTM();return [q.x*m.a+m.e,q.y*m.d+m.f]}const b=el.querySelector('rect,path').getBoundingClientRect();return [b.x+b.width/2,b.y+b.height*(el.dataset.n?0.94:0.5)]}")

  def click(js, **more):
    page.mouse.click(*at(js), **more)
    settle(250)

  def block(name):
    return "v=>({id:'soc_top/"+name+"'})"

  def text(sel):
    # an SVG element has no innerText
    return page.locator(sel).text_content() if sel.startswith("#rs") else page.locator(sel).inner_text()

  # ---------------------------------------------------------------- at start
  page.goto(FULL)
  settle()
  flat = figure()
  same(kinds(), {"inst": 10}, "at first the figure shows the RTL only")
  ok(not page.locator("#opts").is_visible() and not page.locator("#code").is_visible(), "no bar and no texts at first")
  # ------------------------------------------------------- UPF in the figure
  page.locator("#bUpf").click()
  settle()
  same(kinds(), {"inst": 10, "iso": 10, "ret": 1}, "isolation, level shifters and retention appear")
  ok(page.locator("#bUpf").get_attribute("aria-pressed")=="true" and page.locator("#opts").is_visible(), "the button is pressed, the bar is there")
  ok("PD_IMG" in text('#rs .nd[data-n="soc_top/u_img_ss"]'), "the domain stands at the block")
  joined = page.evaluate("()=>{const v=rtlsch.get().V;return v.edges.filter(e=>e.upf==='ctl').map(e=>v.ports[e.a].node.split('/').pop()+'>'+v.nodes[v.ports[e.b].node].name)}")
  ok("u_pmu>ISO_CPU" in joined and "u_img_ss>RET_IMG" in joined, "control signals run from the PMU to the cells: "+str(joined))
  page.locator('#opts [data-op="upc"]').uncheck()
  settle()
  same(page.evaluate("()=>rtlsch.get().V.edges.filter(e=>e.upf==='ctl').length"), 0, "control signals as names")
  ok("isolate_cpu_ss" in text('#rs .nd[data-n="soc_top/u_cpu_ss|{m_axi}~out"]'), "the name stands in the cell")
  page.locator('#opts [data-op="upc"]').check()
  settle()
  # a selected cell shows its signal and its control
  click("v=>({id:'soc_top/u_cpu_ss|{m_axi}~out'})")
  now = lit()
  ok(now["n"]==["soc_top/u_cpu_ss|{m_axi}~out"] and "soc_top/u_cpu_ss|{m_axi}" in now["p"] and "soc_top/u_noc_ss|{s_axi_cpu}" in now["p"] and "soc_top/u_pmu|isolate_cpu_ss" in now["p"], "a cell is highlighted with its source, its destination and its control "+str(now))
  said = text("#pane")
  ok("アイソレーションセル ISO_CPU" in said and "u_pmu/isolate_cpu_ss" in said and "m_axi_awvalid" in said and "VDD_AON" in said, "its details")
  # a signal is followed through the cell
  click("v=>v.edges.filter(e=>v.ports[e.b].node==='soc_top/u_noc_ss'&&/m_axi}~out/.test(e.a))[0]")
  now = lit()
  ok("soc_top/u_cpu_ss|{m_axi}" in now["p"] and "soc_top/u_noc_ss|{s_axi_cpu}" in now["p"] and now["e"]==2, "a signal goes on behind the cell "+str(now))
  # ------------------------------------------------------------ power states
  still = figure()
  options = page.locator("#osta option").all_inner_texts()
  same(options, ["指定しない", "RUN", "CPU_OFF", "IMG_OFF", "SLEEP", "RTL の状態で指定"], "states of the UPF table, and those of the RTL")
  page.locator("#osta").select_option("row:0:2")
  settle(150)

  def dark():
    return page.evaluate("()=>[...document.querySelectorAll('#rs .nd.dark')].map(e=>e.dataset.n)")

  same(dark(), ["soc_top/u_img_ss"], "IMG_OFF: this block has no power")
  ok("PD_IMG が OFF" in text("#opts") and "PD_IMG OFF" in text('#rs .nd[data-n="soc_top/u_img_ss"]') and "電源 OFF" in text("#leg"), "said in the bar, at the block and in the legend")
  same(figure(), still, "a state moves nothing")
  page.locator("#osta").focus()
  page.keyboard.press("ArrowDown")
  settle(150)
  same(dark(), ["soc_top/u_cpu_ss", "soc_top/u_img_ss", "soc_top/u_pcie_phy_ip"], "the arrow key goes on to SLEEP")
  page.locator("#osta").select_option("fsm")
  settle(150)
  same(dark(), [], "RTL: all machines in their reset state")
  page.locator('#opts [data-op="at"]').nth(1).select_option(label="ST_OFF")
  settle(150)
  same(dark(), ["soc_top/u_img_ss"], "RTL: ST_OFF of the image domain")
  ok("IMG_OFF" in text("#opts .fit"), "and the row of the UPF table that fits")
  active = page.evaluate("()=>rtlsch.get().V.order.map(i=>rtlsch.get().V.nodes[i]).filter(n=>n.kind==='iso'&&n.on===1).length")
  same(active, 4, "its isolation is active")
  page.locator("#tabs [data-t=upf]").click()
  page.locator('tr[data-pw$="pmu_dom_0#state_q:7"] button').click()
  settle(150)
  same(dark(), ["soc_top/u_cpu_ss", "soc_top/u_img_ss"], "a row of the table: both machines in ST_OFF")
  page.locator("#bUndo").click()
  settle(150)
  same(dark(), ["soc_top/u_img_ss"], "a state can be undone")
  # --------------------------------------------------- supplies from the pads
  page.locator('#opts [data-v="add"]').click()
  settle()
  same(kinds(), {"inst": 10, "iso": 10, "ret": 1, "psw": 2}, "signals and supplies: the switches appear")
  page.locator('#opts [data-v="only"]').click()
  settle()
  same(kinds(), {"inst": 10, "ret": 1, "psw": 2}, "supplies only")
  pads = page.evaluate("()=>{const v=rtlsch.get().V;return v.nodes.soc_top.ports.map(p=>v.ports[p].name).sort()}")
  same(pads, ["VDD_AON 0.75 V", "VDD_CORE 0.75 V", "VDD_HSIF 0.9 V"], "the terminals of the chip")
  same(page.evaluate("()=>rtlsch.get().V.edges.filter(e=>!e.upf).length"), 0, "no signals in this view")
  ok("VDD_IMG_SW OFF" in text("#rs"), "the supply behind the open switch is off")
  click("v=>v.edges.filter(e=>/VDD_CORE/.test(e.rail)&&/SW_CPU/.test(e.b))[0]")
  now = lit()
  ok("soc_top~sw:SW_CPU" in now["n"] and any("u_cpu_ss|~v" in q for q in now["p"]) and any("u_noc_ss|~v" in q for q in now["p"]), "a supply is followed through its switches "+str(now))
  ok("チップの端子 VDD_CORE" in text("#pane") and "SW_CPU → VDD_CPU_SW" in text("#pane"), "where it comes from and where it goes")
  page.locator('#opts [data-op="gnd"]').check()
  settle()
  ok(any("VSS" in q for q in page.evaluate("()=>{const v=rtlsch.get().V;return v.nodes.soc_top.ports.map(p=>v.ports[p].name)}")), "ground on request")
  for kind, mark in (("svg", "<svg"), ("drawio", "<mxfile")):
    page.locator("#bOut").click()
    page.locator("#out [data-ox="+kind+"]").click()
    with page.expect_download() as info:
      page.locator("#out [data-os]").click()
    path = os.path.join(TMP, "p."+kind)
    info.value.save_as(path)
    body = "\n".join(lines(path))
    xml.dom.minidom.parseString(body)
    ok(mark in body and "VDD_IMG_SW OFF" in body and "SW_CPU" in body, "saved as "+kind)
  page.locator("#bInit").click()
  settle()
  same(figure(), flat, "the initial view: exactly as before")
  page.locator("#bUpf").click()
  settle()
  page.locator("#bUpf").click()
  settle()
  same(figure(), flat, "UPF on and off again: the same figure")
  # ------------------------------------------------------- SDC in the figure
  page.locator("#bSdc").click()
  settle()
  drawn = text("#rs")
  ok("clk_ref ⟨400 MHz⟩" in drawn and "⟨MCP 4⟩" in drawn and "⟨=0 固定⟩" in drawn and "in/out 0.1〜1 ns" in drawn, "clocks, exceptions, constants and delays are written to the ports")
  same(page.evaluate("()=>document.querySelectorAll('#rs .w[stroke-dasharray=\"7 4\"]').length"), 6, "wires between unrelated clocks are dashed")
  ok("タイミングを確認しない線" in text("#leg"), "and explained")
  page.locator('#opts [data-v="delay"]').uncheck()
  settle()
  ok("0.1〜1 ns" not in text("#rs") and "⟨MCP 4⟩" in text("#rs"), "each kind can be left out")
  page.locator('#opts [data-v="delay"]').check()
  settle()
  # ------------------------------------------------- text tabs, one by one
  for k in ("rtl", "upf", "sdc"):
    page.locator("#bar [data-doc="+k+"]").click()
    settle(150)
  same([q.split("\n")[0].strip()[:3] for q in page.locator("#ctabs [data-d]").all_inner_texts()], ["RTL", "UPF", "SDC"], "three tabs on the right")
  ok(doc("sdc").is_visible() and not doc("upf").is_visible(), "the last one is in front")
  page.locator("[data-pile]").click()
  settle(150)
  ok(all(doc(k).is_visible() for k in ("rtl", "upf", "sdc")), "all three one above the other")
  page.locator("[data-pile]").click()
  page.locator("#bar [data-doc=upf]").click()
  settle(150)
  same(page.locator("#ctabs [data-d]").count(), 2, "one tab hidden")
  page.locator("[data-shut]").click()
  settle(150)
  ok(not page.locator("#code").is_visible() and page.locator("#side").is_visible(), "all texts closed, the panel stays")
  page.locator("#bar [data-doc=upf]").click()
  settle(150)
  whole = "".join(doc("upf").locator(".ln").evaluate_all("l=>l.map(e=>e.childNodes.length>1?[...e.childNodes].slice(1).map(c=>c.textContent).join(''):'').join('\\n')"))
  ok(lines(UPF)[2] in whole, "the text of the file")
  # --------------------------------------------------- statement -> figure
  page.locator("#bInit").click()
  settle()
  line("upf", "soc_top.upf", find(UPF, "set_isolation ISO_CPU")+2)
  now = lit()
  same(now["p"], ["soc_top/u_cpu_ss|{Q-Channel}", "soc_top/u_cpu_ss|{m_axi}", "soc_top/u_pmu|isolate_cpu_ss"], "without cells: the ports and the control signal")
  ok("アイソレーション ISO_CPU" in doc("upf").locator(".txi").inner_text(), "explained below the text")
  same(marked("upf")["all"], [["soc_top.upf", find(UPF, "set_isolation ISO_CPU")]], "any line of the statement chooses all of it")
  same(doc("upf").locator(".ln.now").count(), 7, "all its lines are marked")
  doc("upf").locator(".txi [data-on=upf]").click()
  settle()
  now = lit()
  ok(len(now["n"])==2 and all("u_cpu_ss" in q for q in now["n"]) and now["e"]==6, "shown in the figure: cells with their wires "+str(now))
  line("upf", "soc_top.upf", find(UPF, "PD_AON  -elements"))
  same(lit()["n"], ["soc_top/u_clk_rst_gen", "soc_top/u_periph_ss", "soc_top/u_pmu"], "blocks of a domain")
  page.keyboard.press("ArrowDown")
  settle(200)
  same(lit()["n"], ["soc_top/u_cpu_ss"], "the arrow key goes to the next statement")
  same(marked("upf")["now"], ["soc_top.upf", find(UPF, "PD_CPU  -elements")], "which is marked")
  page.locator("#bar [data-doc=sdc]").click()
  settle(150)
  line("sdc", "soc_top.sdc", find(SDC, "set_multicycle_path 4"))
  same(lit()["p"], ["soc_top/u_noc_ss|{m_apb_per}", "soc_top/u_periph_ss|{s_apb}"], "a multicycle path between clocks: the wires between them")
  line("sdc", "soc_top.sdc", find(SDC, "create_clock"))
  ok("soc_top/u_cpu_ss|clk" in lit()["p"] and "soc_top/u_pmu|clk" not in lit()["p"], "a clock: where it goes")
  # --------------------------------------------------- figure -> statements
  click(block("u_cpu_ss"))
  same(marked("upf")["now"], ["soc_top.upf", find(UPF, "PD_CPU  -elements")], "a block: its domain in the UPF")
  same(marked("sdc")["now"], ["soc_top.sdc", find(SDC, "set_max_delay")], "and the statement that names it in the SDC")
  ok("2" in page.locator("#ctabs [data-d=upf] .bd").inner_text(), "the tab tells how many statements there are")
  page.locator("#ctabs [data-d=upf]").click()
  doc("upf").locator('[data-mv="1"]').click()
  settle(150)
  same(marked("upf")["now"], ["soc_top.upf", find(UPF, "set_isolation ISO_CPU")], "on to the next one")
  ok(doc("upf").locator(".ln.now").first.is_visible(), "which is scrolled into view")
  click("v=>v.edges.filter(e=>/m_apb_per/.test(e.a))[0]")
  same(marked("sdc")["now"], ["soc_top.sdc", find(SDC, "set_multicycle_path 4")], "a wire: its exception")
  click("v=>v.edges.filter(e=>/m_apb_img/.test(e.a))[0]")
  ok(marked("upf")["now"][0]=="img_ss.upf" and doc("upf").locator(".txf option:checked").inner_text()=="2/2 img_ss.upf", "the file changes when the statement is in another one")
  # ----------------------------------------------------------- the RTL tab
  page.locator("#bar [data-doc=rtl]").click()
  settle(150)
  click(block("u_noc_ss"))
  top = os.path.join(RTL, "soc_top.sv")
  same(marked("rtl"), {"all": [["soc_top.sv", find(top, "noc_ss u_noc_ss")], ["noc_ss.sv", 2]], "now": ["noc_ss.sv", 2]}, "a block: its module, and the place where it is used")
  line("rtl", "soc_top.sv", find(top, "irq_per;"), "irq_per")
  same(lit()["p"], ["soc_top/u_cpu_ss|irq", "soc_top/u_periph_ss|irq", "soc_top/u_pmu|wake_cpu"], "a signal in the RTL")
  line("rtl", "soc_top.sv", find(top, "u_legacy_dma ("), "u_legacy_dma")
  same(lit()["n"], ["soc_top/u_legacy_dma"], "an instance in the RTL")
  csr = os.path.join(RTL, "img_csr.sv")
  line("rtl", "img_csr.sv", find(csr, "ctrl_q"), "ctrl_q")
  ok(lit()["n"]==["soc_top/u_img_ss"] and "図に出ていない対象" in doc("rtl").locator(".txi").inner_text(), "a register in a closed block: the block, and a hint")
  doc("rtl").locator("[data-far]").click()
  settle()
  ok("soc_top/u_img_ss/u_img_csr" in page.evaluate("()=>rtlsch.get().V.order") and any("u_img_csr" in q for q in lit()["n"]+lit()["p"]) or lit()["e"]>0, "opened down to the register")
  page.locator("#bUndo").click()
  settle()
  # search in the texts
  doc("rtl").locator(".txq").fill("wptr_q")
  settle(150)
  hits = sum(t.count("wptr_q")>0 for t in lines(os.path.join(RTL, "sync_fifo.sv")))
  ok(doc("rtl").locator(".txn").inner_text().endswith("/ "+str(hits)) and marked("rtl")["now"][0]=="sync_fifo.sv", "search in all files")
  doc("rtl").locator(".txq").press("Enter")
  ok(doc("rtl").locator(".txn").inner_text().startswith("2 /"), "Enter goes to the next one")
  doc("rtl").locator(".txq").fill("")
  # ----------------------------------------------------------- context menu
  click(block("u_cpu_ss"), button="right")
  items = page.locator("#menu button").all_inner_texts()
  ok("RTL の記述を表示" in items and "UPF の記述を表示" in items and "SDC の記述を表示" in items, "the menu leads to the texts")
  page.locator("#menu button", has_text="UPF の記述を表示").click()
  settle(150)
  ok(page.locator("#ctabs [data-d=upf]").get_attribute("aria-selected")=="true" and doc("upf").locator(".ln.now").is_visible(), "and shows the statement")
  # ------------------------------------------- the panel for power and timing
  page.locator("#tabs [data-t=upf]").click()
  page.locator("#pane .li", has_text="PD_HSIF").first.click()
  settle(200)
  same(lit()["n"], ["soc_top/u_pcie_phy_ip"], "a domain in the list")
  ok(page.locator("#pane .li.cur").count()==1 and page.locator("#tabs [data-t=upf]").get_attribute("aria-selected")=="true", "the list stays open")
  page.locator("#tabs [data-t=sdc]").click()
  page.locator("#pane .li", has_text="clk_per").first.click()
  settle(200)
  ok("soc_top/u_periph_ss|clk" in lit()["p"] and "soc_top/u_cpu_ss|clk" not in lit()["p"], "a clock in the list")
  # -------------------------------------- bundling and colours with cells on
  page.locator("#bInit").click()
  settle()
  page.locator("#bUpf").click()
  settle()
  page.locator("#bGrp").click()
  settle(100)
  page.locator('#pane [data-bp="0"]').click()
  page.locator('#pane [data-bd="ok"]').click()
  settle()
  same(page.evaluate("()=>{const v=rtlsch.get().V;return v.edges.filter(e=>v.ports[e.a].node==='soc_top/u_legacy_dma'||v.ports[e.b].node==='soc_top/u_legacy_dma').length}"), 1, "bundled by hand while the UPF is shown")
  click("v=>v.edges.filter(e=>/tx_axis}/.test(e.a)&&/s_axis}/.test(e.b))[0]", button="right")
  page.locator('#menu [data-c="#d0312d"]').click()
  settle(150)
  hues = page.evaluate("()=>rtlsch.get().V.edges.filter(e=>/tx_axis}|s_axis}/.test(e.a+e.b)&&!e.upf).map(e=>e.col)")
  ok(len(hues)>=3 and set(hues)=={"#d0312d"}, "a colour goes on through the cells "+str(hues))
  click("v=>v.edges.filter(e=>e.upf==='ctl')[0]", button="right")
  ok(page.locator("#menu .sw").count()==0 and "UPF の制御信号" in text("#menu h4"), "what the UPF adds is no signal of the RTL")
  page.keyboard.press("Escape")
  # every kind of element can be selected and has a menu
  page.locator('#opts [data-v="add"]').click()
  settle()
  every = page.evaluate("()=>[...document.querySelectorAll('#rs .nd,#rs .pt,#rs .ed')].map(e=>e.dataset.n?['n',e.dataset.n]:e.dataset.p?['p',e.dataset.p]:['e',e.dataset.e])")
  for kind, key in every[::3]:
    page.evaluate("([k,i])=>{const e=[...document.querySelectorAll('#rs [data-'+k+']')].filter(x=>x.dataset[k]===i)[0];e.dispatchEvent(new MouseEvent('contextmenu',{bubbles:true,clientX:500,clientY:300}))}", [kind, key])
    page.evaluate("()=>{const m=document.getElementById('menu');if(m)m.remove()}")
  same(errors, [], "a menu for each of "+str(len(every[::3]))+" elements without an error")
  # ------------------------------------------------------------ saved view
  page.locator("#osta").select_option("row:0:1")
  settle(150)
  page.locator("#tabs [data-t=view]").click()
  page.locator("#pane [data-x=keep]").click()
  with page.expect_download() as info:
    page.locator("#keep [data-kp=file]").click()
  info.value.save_as(os.path.join(TMP, "p.json"))
  want = [figure(), dark()]
  page.goto(FULL)
  settle()
  page.set_input_files("#file", os.path.join(TMP, "p.json"))
  settle()
  same([figure(), dark()], want, "a saved view brings back power intent, supplies and state")
  # ------------------------------------------------ files given to the page
  page.goto(BARE)
  settle()
  page.locator("#bUpf").click()
  ok("UPF がありません" in text("#msg"), "without UPF the button says what to do")
  page.set_input_files("#file", [os.path.join(ROOT, "sample", "upf", "img_ss.upf"), UPF, SDC])
  settle(900)
  ok(kinds().get("iso")==10 and "clk_ref" in text("#rs") and page.locator("#ctabs [data-d]").count()==2, "UPF and SDC dropped onto the page "+str(kinds()))
  same(page.evaluate("()=>[rtlsch.get().M.U.warns.length,rtlsch.get().M.C.warns.length]"), [0, 0], "in any order")
  # --------------------------------------- UPF files that load other files
  want = figure()
  page.goto(BENCH)
  settle()
  same(page.evaluate("()=>rtlsch.get().D.upf.map(f=>f.n)"), ["testbench.upf", "soc_top.upf", "img_ss.upf"], "the UPF of a testbench, and what it loads")
  page.locator("#bSdc").click()
  ok("SDC がありません" in text("#msg"), "it has no SDC")
  page.set_input_files("#file", SDC)
  settle(900)
  page.locator("#bUpf").click()
  settle(900)
  same(figure(), want, "the figure is that of the design's own UPF")
  page.locator("#tabs [data-t=upf]").click()
  ok("hw_top/u_soc_top" in text("#pane"), "the panel names the place of the design in the testbench")
  page.locator("#bar [data-doc=upf]").click()
  settle(200)
  load = find(os.path.join(ROOT, "sample", "upf", "testbench.upf"), "load_upf")
  line("upf", "testbench.upf", load)
  same(lit()["n"], ["soc_top"], "load_upf in the testbench leads to the design")
  ok("この図の soc_top" in text("#pane"), "and says so: "+text("#pane")[:200])
  with open(os.path.join(TMP, "names.tcl"), "w", encoding="utf-8") as fh:
    fh.write("set dut hw_top/u_dut\n")
  with open(os.path.join(TMP, "bench.upf"), "w", encoding="utf-8") as fh:
    fh.write("upf_version 2.1\nsource $env(VERIF)/upf/names.tcl\nforeach ip {soc_top} {\n  load_upf $env(VERIF)/upf/$ip.upf -scope $dut\n}\n")
  page.goto(BARE)
  settle()
  page.set_input_files("#file", [os.path.join(ROOT, "sample", "upf", "img_ss.upf"), os.path.join(TMP, "names.tcl"), UPF, os.path.join(TMP, "bench.upf"), SDC])
  settle(900)
  same([figure(), page.evaluate("()=>rtlsch.get().M.U.warns.map(w=>w.m)")], [want, []], "the same files dropped onto the page, with paths from the environment")
  page.goto(CLOSED)
  settle()
  page.locator("#bar [data-doc=rtl]").click()
  ok("--no-source" in text("#msg") and not page.locator("#code").is_visible(), "a page without the RTL text")
  page.locator("#bar [data-doc=upf]").click()
  settle(150)
  click(block("u_cpu_ss"))
  ok(marked("upf")["now"] is not None, "still has its UPF")
  # -------------------------------- a state machine for each power domain
  page.goto(MANY)
  settle()
  page.locator("#bUpf").click()
  settle()
  page.locator("#osta").select_option("fsm")
  settle(150)
  same([q.split("\n")[0].strip() for q in page.locator('#opts label:has([data-op="at"])').all_inner_texts()], ["gen_dom[0]", "gen_dom[1]", "gen_dom[2]"], "a choice for each machine, with short names")
  page.locator('#opts [data-op="at"]').nth(1).select_option(label="P_OFF")
  settle(150)
  same(dark(), ["vector_top/gen_unit[1].u_unit"], "controls that are bits of vectors: the right block is off")
  click("v=>v.edges.filter(e=>e.nets['iso[3]'])[0]")
  ok("gen_dom[2].state_q" in text("#pane") and "u_dom_ctl.iso[3]" in text("#pane"), "the machine behind a control signal")
  page.goto(LATE)
  settle()
  page.set_input_files("#file", VECTOR+".upf")
  settle(900)
  page.locator("#tabs [data-t=upf]").click()
  ok("画面で読み込んだもの" in text("#pane") and "u_pmu/sw_en[2]" in text("#pane"), "a UPF that comes later: why states are missing")
  # ------------------------------------------------------------- on a phone
  ctx = browser.new_context(viewport={"width": 390, "height": 780}, has_touch=True, is_mobile=True)
  page = ctx.new_page()
  watch(page)
  page.goto(FULL)
  settle()
  page.locator("#bUpf").tap()
  settle()
  page.locator("#bar [data-doc=upf]").tap()
  settle(200)
  box = page.locator("#code").bounding_box()
  fig = page.evaluate("()=>{const r=rtlsch.get(),c=document.getElementById('cv').getBoundingClientRect();return {x:r.cam.x,y:c.top+r.cam.y,w:r.G.w*r.cam.k,h:r.G.h*r.cam.k}}")
  ok(box["y"]>300 and fig["y"]+fig["h"]<=box["y"]+1 and fig["x"]+fig["w"]<=391, "phone: the figure stays visible above the text")
  page.evaluate("n=>rtlsch.get().docs.upf.show(0,n)", find(UPF, "PD_CPU  -elements"))
  doc("upf").locator('.ln[data-l="'+str(find(UPF, "PD_CPU  -elements"))+'"]').tap()
  settle(200)
  same(lit()["n"], ["soc_top/u_cpu_ss"], "phone: a tapped statement")
  page.locator("#bSide").tap()
  settle(200)
  ok(page.locator("#side").is_visible() and not page.locator("#code").is_visible(), "phone: panel and texts take turns")
  same(errors, [], "no script errors")
  if( len(sys.argv)>1 ):
    page.screenshot(path=os.path.join(sys.argv[1], "power_phone.png"))
  browser.close()
print("test_power_ui: %d passed, %d failed (%s)" % (passed, failed, TMP))
sys.exit(1 if failed else 0)
