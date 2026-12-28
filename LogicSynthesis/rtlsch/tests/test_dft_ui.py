#!/usr/bin/env python3
"""Circuits and signals of the test in a real browser: colours, badges and the
legend, the tab with its reasons, decisions of the user, undo, a page that is
opened again, exports, a testbench, and a narrow screen.
usage: python3 tests/test_dft_ui.py"""
import os
import re
import subprocess
import sys
import tempfile

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DFT = os.path.join(ROOT, "sample", "dft")
SIM = os.path.join(ROOT, "sample", "project", "verif", "project", "sim")
TMP = tempfile.mkdtemp()
PINK, BROWN, CYAN = "#e6398b", "#7c2d12", "#0891b2"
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


FILES = ["-F", os.path.join(DFT, "sim", "dft.f"), "--top", "isp_top"]
PAGE = make("dft.html", FILES+["--flow", os.path.join(DFT, "isp_dft_flow.tcl")])
PLAIN = make("plain.html", [os.path.join(ROOT, "tests", "dft_cases.sv"), "--top", "dft_cases"])
NONE = make("none.html", [os.path.join(ROOT, "sample", "flow", "rtl", "perf_monitor.sv")])
BENCH = make("bench.html", ["-F", os.path.join(SIM, "bulid", "design_rtl.f"), "-F", os.path.join(SIM, "bulid", "testbench.f"), "--test", "img_ss__crop"])
errors = []

with sync_playwright() as p:
  ctx = p.chromium.launch_persistent_context(os.path.join(TMP, "profile"), viewport={"width": 1600, "height": 1000}, accept_downloads=True)
  page = ctx.pages[0]
  page.on("pageerror", lambda e: errors.append(str(e)))
  page.on("console", lambda m: errors.append(m.text) if m.type=="error" else None)

  def settle(ms=350):
    page.wait_for_timeout(120)
    page.wait_for_function("()=>window.rtlsch&&rtlsch.get().G&&rtlsch.get().idle", timeout=60000)
    page.wait_for_timeout(ms)

  def visit(url):
    page.goto(url)
    settle()

  def click(sel):
    page.locator(sel).first.click()
    settle()

  def get(js):
    return page.evaluate("()=>{const g=rtlsch.get(),V=g.V,S=g.S,D=g.D,M=g.M;return "+js+"}")

  def pane():
    return page.locator("#pane").inner_text()

  def entry(name, button=""):
    """The entry of the tab with this name, or one of its buttons"""
    row = page.locator("#pane .li").filter(has=page.locator("button[data-tj]", has_text=re.compile("^"+re.escape(name)+r"(\[\d+:0\])?$"))).first
    return row.locator("button", has_text=button).last if button else row

  def look(name):
    entry(name).locator("[data-tj]").click()
    settle()

  def lit():
    """Names of what is highlighted"""
    return page.evaluate("()=>{const V=rtlsch.get().V;return [...new Set([...document.querySelectorAll('#rs .ed.on,#rs .ed.sel')].flatMap(e=>Object.keys((V.edges.find(q=>q.id===e.dataset.e)||{nets:{}}).nets)))].sort()}")

  def blocks():
    return page.evaluate("()=>[...document.querySelectorAll('#rs .nd.on,#rs .nd.sel')].map(e=>e.dataset.n)")

  def colours():
    """{colour: number of wires} in the figure"""
    return page.evaluate("()=>{const n={};document.querySelectorAll('#rs .w').forEach(w=>{const c=w.getAttribute('stroke')||'';n[c]=(n[c]||0)+1});return n}")

  def said():
    return page.locator("#msg").inner_text()

  # ------------------------------------------------------------ colours
  visit(PAGE)
  same([get("S.dft"), page.locator("#bDft").get_attribute("aria-pressed"), page.locator("#opts [data-op=dfs]").count()], [False, "false", 0], "at first nothing is marked")
  before = colours()
  same([before.get(c, 0) for c in (PINK, BROWN, CYAN)], [0, 0, 0], "no colour of the test")
  click("#bDft")
  ok(re.search(r"テスト用の信号 \d+ 本、テスト回路 \d+ 個に色を付けました。ほかに候補が 1 種あります", said()), "a note about the result: "+said())
  got = colours()
  ok(all(got.get(c, 0)>3 for c in (PINK, BROWN, CYAN)), "wires in three colours: "+str(got))
  leg = page.locator("#leg").inner_text()
  ok(all("テスト: "+t in leg for t in ("スキャンと共通", "JTAG", "BIST")), "the legend")
  texts = page.evaluate("()=>[...document.querySelectorAll('#rs text')].map(t=>t.textContent)")
  ok(all(t in texts for t in ("COMP", "JTAG", "BIST")), "badges of the blocks")
  ok(page.locator("#tree .dot").count()>=5, "marks in the tree")
  same(page.locator("#opts [data-op=dfs]").all_inner_texts(), ["色を付ける", "ほかを薄く", "テストだけ"], "three ways to show it")
  # ------------------------------------------------------------ options
  page.locator("#opts [data-op=dfk][data-v=jtag]").uncheck()
  settle()
  same([colours().get(BROWN, 0), "テスト: JTAG" in page.locator("#leg").inner_text()], [0, False], "without the JTAG")
  page.locator("#opts [data-op=dfk][data-v=jtag]").check()
  settle()
  names = "V.edges.flatMap(e=>Object.keys(e.nets))"
  same([get(names+".includes('clk_test')"), get(names+".includes('clk_ref')")], [True, False], "the clock of the test is drawn as a wire")
  page.locator("#opts [data-op=dfl]").uncheck()
  settle()
  same(get(names+".includes('clk_test')"), False, "or only named, like the other ones")
  page.locator("#opts [data-op=dfl]").check()
  settle()
  click("#opts [data-op=dfs][data-v=dim]")
  same([page.locator("#opts [data-op=dfs][aria-pressed=true]").inner_text(), get("V.dim")], ["ほかを薄く", True], "the others step back")
  ok(colours().get(PINK, 0)>3 and not set(before)&set(colours()), "their colours are pale: "+str(set(before)&set(colours())))
  click("#opts [data-op=dfs][data-v=only]")
  same([get("!!V.nodes['isp_top/u_perf_monitor']"), get("V.edges.every(e=>!!e.test)")], [False, True], "the test alone")
  ok("テストに関係しないブロック 1 個は省略" in page.locator("#leg").inner_text(), "the legend tells what is missing: "+page.locator("#leg").inner_text()[-80:])
  click("#opts [data-op=dfs][data-v='']")
  ok(get("!!V.nodes['isp_top/u_perf_monitor']"), "and back")
  # ------------------------------------------------------------ the tab
  click("#tabs [data-t=dft]")
  text = pane()
  ok(all(w in text for w in ("テスト用の信号 (", "テストモード", "スキャンイネーブル", "つながりから分かった信号 (", "テスト回路 (25)", "候補 (1)", "u_scan_decompressor")), "the tab: "+text[:200])
  look("pad_mode")
  same([lit(), get("g.sel.t")], [["pad_mode"], "j"], "an entry shows its wire in the figure")
  look("u_mbist_ctrl")
  same(blocks(), ["isp_top/u_mbist_ctrl"], "or its block")
  look("u_clk_rst_ctrl/u_occ_ctrl")
  same([blocks(), get("!!V.nodes['isp_top/u_clk_rst_ctrl'].open")], [["isp_top/u_clk_rst_ctrl/u_occ_ctrl"], True], "the level in which it lies is opened")
  click("#bUndo")
  click("#tabs [data-t=dft]")
  entry("pad_mode").locator("button", has_text="SDC: ").click()
  settle()
  same(page.evaluate("()=>{const d=rtlsch.get().docs.sdc,f=d.files[d.at===undefined?d.f:d.at];return document.querySelector('#cbox').innerText.includes('set_case_analysis 0 [get_ports {test_mode scan_en pad_mode}]')}"), True, "a reason in the SDC opens its line")
  same(page.locator("#cbox .txf option:checked").first.inner_text().split("/")[-1].split(" ")[-1], "func_dft.sdc", "in its file")
  click("#tabs [data-t=dft]")
  click("#pane [data-to=rest]")
  ok("u_clk_rst_ctrl/u_occ_ctrl/start_q" in pane() and "テスト用の信号だけから作られる" in pane(), "signals that follow from others can be opened")
  click("#pane [data-to=rest]")
  ok("u_clk_rst_ctrl/u_occ_ctrl/start_q" not in pane(), "and closed")
  # ------------------------------------------------------------ decisions
  wires = colours()[PINK]
  entry("pad_mode", "外す").click()
  settle()
  same([get("S.dfh.no.map(h=>h.p+' '+h.n)"), entry("pad_mode").count(), "pad_mode は、テスト用として扱いません" in said()], [["isp_top pad_mode"], 0, True], "taken out")
  ok(colours()[PINK]<wires, "its wire has its usual colour again")
  ok("画面で決めたこと (1)" in pane() and "dft_ignore {/pad_mode}" in pane(), "the decision, and the line for the definition file")
  click("#pane [data-tu]")
  same([get("S.dfh.no.length"), entry("pad_mode").count(), colours()[PINK]], [0, 1, wires], "taken back")
  entry("u_mbist_ctrl", "外す").click()
  settle()
  same([get("S.dfh.no.map(h=>h.p)"), get("V.nodes['isp_top/u_mbist_ctrl'].test")], [["isp_top/u_mbist_ctrl"], None], "a block is taken out")
  click("#bUndo")
  same([get("S.dfh.no.length"), get("V.nodes['isp_top/u_mbist_ctrl'].test.tag")], [0, "BIST"], "undo")
  click("#tabs [data-t=dft]")
  entry("u_isp_core/u_line_buf/scan_col_q", "違う").click()
  settle()
  ok("候補" not in pane() and "dft_ignore {u_isp_core/u_line_buf/scan_col_q}" in pane(), "a candidate that is none")
  click("#pane [data-tu]")
  entry("u_isp_core/u_line_buf/scan_col_q", "テスト用").click()
  settle()
  same(get("S.dfh.add.map(h=>h.n+' '+h.k)"), ["scan_col_q etc"], "or one that is of the test")
  ok("画面で指定" in pane() and "dft_signal {u_isp_core/u_line_buf/scan_col_q} -kind other" in pane(), "with its reason")
  click("#pane [data-tu]")
  # ------------------------------------------------------------ candidates in the figure
  page.evaluate("()=>{const q=document.querySelector('#q');q.value='u_line_buf';q.dispatchEvent(new Event('input'))}")
  page.locator("#hits button").first.click()
  settle()
  page.locator("#opts [data-op=dfc]").check()
  settle()
  page.evaluate("()=>{const b=[...document.querySelectorAll('#tree [data-g]')].find(b=>b.dataset.g==='isp_top/u_isp_core');if(b){b.click()}}")
  settle()
  page.locator("#depth").fill("2")
  page.locator("#depth").dispatch_event("change")
  settle()
  weak = "V.edges.filter(e=>e.test&&e.test.weak).length+V.order.filter(i=>V.nodes[i].test&&V.nodes[i].test.weak).length"
  ok(get(weak)>0, "candidates are marked, too")
  page.locator("#opts [data-op=dfc]").uncheck()
  settle()
  same(get(weak), 0, "only when they are asked for")
  click("#bInit")
  same([get("S.dft"), get("S.root.length")], [False, 1], "the first view is without the marks")
  # ------------------------------------------------------------ colours of the groups
  click("#bDft")
  click("#tabs [data-t=dft]")
  page.locator("#pane [data-ck=test-bist][type=color]").evaluate("e=>{e.value='#2e7d32';e.dispatchEvent(new Event('change',{bubbles:true}))}")
  settle()
  same([colours().get(CYAN, 0), colours().get("#2e7d32", 0)>3], [0, True], "another colour for the BIST")
  click("#pane .std[data-ck=test-bist]")
  ok(colours().get(CYAN, 0)>3, "and the usual one again")
  # ------------------------------------------------------------ menu and details
  def right(sel):
    box = page.locator(sel).first.bounding_box()
    page.mouse.click(box["x"]+8, box["y"]+8, button="right")
    settle()

  right('#rs .nd[data-n="isp_top/u_perf_monitor"] rect')
  items = page.locator("#menu button").all_inner_texts()
  ok("テスト回路にする" in items, "the menu of a block: "+str(items))
  page.locator("#menu button", has_text="テスト回路にする").click()
  settle()
  same(get("[S.dfh.add.map(h=>h.p),V.nodes['isp_top/u_perf_monitor'].test.tag]"), [["isp_top/u_perf_monitor"], "TEST"], "a block is declared to be of the test")
  right('#rs .nd[data-n="isp_top/u_perf_monitor"] rect')
  page.locator("#menu button", has_text="テスト回路から外す").click()
  settle()
  same(get("[S.dfh.add.length,S.dfh.no.length,V.nodes['isp_top/u_perf_monitor'].test]"), [0, 1, None], "and taken out again")
  click("#tabs [data-t=info]")
  page.evaluate("()=>{const q=document.querySelector('#q');q.value='test_mode';q.dispatchEvent(new Event('input'))}")
  page.locator("#hits button").first.click()
  settle()
  ok("テスト (DFT)" in pane() and "テストモード" in pane() and "define_test_mode" in pane(), "details of a signal: "+pane()[-300:].replace("\n", " "))
  click("#pane [data-th=no]")
  same(get("S.dfh.no.map(h=>h.n)"), ["", "test_mode"], "the button in the details")
  # ------------------------------------------------------------ the page is opened again
  page.wait_for_timeout(700)
  visit(PAGE)
  same([get("S.dft"), get("S.dfh.no.length"), colours().get(PINK, 0)>0], [True, 2, True], "the page comes back with the marks and the decisions")
  click("#bInit")
  same([get("S.dfh.no.length"), "テスト用の指定は残しています" in said()], [2, True], "the first view keeps the decisions")
  click("#bDft")
  click("#tabs [data-t=dft]")
  for _ in range(2):
    click("#pane [data-tu]")
  same(get("S.dfh.no.length"), 0, "all taken back")
  # ------------------------------------------------------------ files
  with page.expect_download() as got:
    page.locator("#pane [data-ts]").click()
  md = open(got.value.path(), encoding="utf-8").read()
  ok(got.value.suggested_filename=="isp_top_test.md" and "| テストモード | `pad_mode` | 1 | isp_top |" in md, "the lists as a file: "+got.value.suggested_filename)
  click("#bOut")
  with page.expect_download() as got:
    page.locator("#out [data-ox=svg]").click()
    page.locator("#out [data-os]").click()
  svg = open(got.value.path(), encoding="utf-8").read()
  ok(all(t in svg for t in (PINK, BROWN, CYAN, ">COMP<", ">JTAG<", ">BIST<")), "colours and badges are in an export")
  page.keyboard.press("Escape")

  # ------------------------------------------------------------ RTL alone
  visit(PLAIN)
  click("#bDft")
  click("#tabs [data-t=dft]")
  text = pane()
  ok("SDC を渡すと" in text and "u_pick" in text and "TEST MUX" in page.evaluate("()=>[...document.querySelectorAll('#rs text')].map(t=>t.textContent)"), "a design without constraints")
  visit(NONE)
  click("#bDft")
  ok("見つかりませんでした" in said(), "a design without a test: "+said())
  click("#tabs [data-t=dft]")
  ok(pane().count("見つかりませんでした")==2, "and its tab")
  # ------------------------------------------------------------ a testbench
  visit(BENCH)
  click("#bDft")
  ok(get("S.dft") and page.locator("#opts [data-op=dfs]").count()==3, "a testbench")
  click("#opts [data-op=dfs][data-v=only]")
  ok(get("V.order.length")>=1, "and only the test of it")

  # ------------------------------------------------------------ a narrow screen
  phone = ctx.new_page()
  phone.on("pageerror", lambda e: errors.append(str(e)))
  phone.set_viewport_size({"width": 390, "height": 844})
  phone.goto(PLAIN)
  phone.wait_for_function("()=>window.rtlsch&&rtlsch.get().G&&rtlsch.get().idle", timeout=60000)
  phone.wait_for_timeout(400)
  if( not phone.evaluate("()=>rtlsch.get().S.dft") ):
    phone.locator("#bDft").click()
  phone.wait_for_timeout(700)
  same(phone.evaluate("()=>[rtlsch.get().S.dft,document.documentElement.scrollWidth<=390,document.querySelector('#opts').offsetHeight<60]"), [True, True, True], "phone: the marks, and the options in one line")
  phone.locator("#bSide").click()
  phone.wait_for_timeout(400)
  phone.locator("#tabs [data-t=dft]").click()
  phone.wait_for_timeout(400)
  ok("テスト用の信号" in phone.locator("#pane").inner_text() and phone.evaluate("()=>document.querySelector('#pane').scrollWidth<=document.querySelector('#pane').clientWidth+1"), "phone: the tab")
  ctx.close()

same(errors, [], "no script error")
print("test_dft_ui: %d passed, %d failed (%s)" % (passed, failed, TMP))
sys.exit(1 if failed else 0)
