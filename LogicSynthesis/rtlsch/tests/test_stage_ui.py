#!/usr/bin/env python3
"""Stages and modes in a real browser: the bar, the figure, the tab, texts of
UPF and SDC, undo, saving, dropped files, exports, and a narrow screen.
usage: python3 tests/test_stage_ui.py"""
import os
import re
import subprocess
import sys
import tempfile

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FLOW = os.path.join(ROOT, "sample", "flow")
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
  subprocess.run([sys.executable, os.path.join(ROOT, "dist", "rtlsch.py"), "-o", os.path.join(TMP, name)]+args, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env={**os.environ, "UVM_HOME": ""})
  return "file://"+os.path.join(TMP, name)


def write(name, text):
  with open(os.path.join(TMP, name), "w", encoding="utf-8") as fh:
    fh.write(text)
  return os.path.join(TMP, name)


PAGE = make("isp.html", [os.path.join(FLOW, "rtl"), "--flow", os.path.join(FLOW, "isp_top_flow.tcl")])
BENCH = make("bench.html", ["-F", os.path.join(SIM, "bulid", "design_rtl.f"), "-F", os.path.join(SIM, "bulid", "testbench.f"), "--test", "img_ss__crop", "--flow", write("bench.tcl", "macro img_scale\nstage sim { upf "+SIM+"/upf/testbench.upf }\nstage syn { }\n")])
CELLS = make("cells.html", [os.path.join(ROOT, "sample", "cells", "rtl"), "--flow", os.path.join(ROOT, "sample", "cells", "cell_examples_flow.tcl")])
PLAIN = make("plain.html", [os.path.join(FLOW, "rtl"), "--sdc", os.path.join(FLOW, "sdc", "clocks.sdc")])
WRONG = make("wrong.html", [os.path.join(FLOW, "rtl"), "--flow", write("wrong.tcl", "macro nowhere\nstage syn { sdc nothing.sdc }\nstage sta { sdc "+FLOW+"/sdc/clocks.sdc }\n")])
OWN = write("own.sdc", "create_clock -name mine -period 5 [get_ports clk_test]\n")
errors = []
CTRL = "isp_top/u_clk_rst_ctrl"
GATE = CTRL+"/u_prim_clk_gate"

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

  def tags():
    return get("Object.fromEntries(V.order.filter(i=>V.nodes[i].role).map(i=>[i.replace('isp_top/',''),V.nodes[i].tag]))")

  def pane():
    return page.locator("#pane").inner_text()

  def stage():
    """Pressed button, mode, files of the texts on the right"""
    return [page.locator("#opts [data-sg][aria-pressed=true]").inner_text(), page.locator("#omode").input_value() if page.locator("#omode").count() else ""]

  def files(k):
    return get("(D."+k+"||[]).map(q=>q.n.split('/').pop())")

  # ------------------------------------------------------------ the first view
  visit(PAGE)
  same(page.locator("#opts [data-sg]").all_inner_texts(), ["RTL", "論理合成", "DFT 挿入", "P&R (CTS 前)", "P&R (CTS 後)", "STA"], "a button for each stage")
  same(stage(), ["論理合成", ""], "it opens with the first one")
  same(tags(), {"u_perf_monitor": "対象外", "u_sva_axis_hold": "対象外"}, "what is left out is marked in the figure")
  ok("合成の対象外" in page.locator("#leg").inner_text() and "標準セル" not in page.locator("#leg").inner_text(), "the legend has the kinds that are seen")
  same(page.locator("#tabs [data-t=flow]").count(), 1, "a tab for the stages")
  same(page.evaluate("()=>document.querySelector('#bar').offsetHeight<50"), True, "the tool bar takes one line at 1600 px")
  # ------------------------------------------------------------ levels
  page.locator("#depth").fill("9")
  page.locator("#depth").dispatch_event("change")
  settle()
  got = tags()
  same([got.get(k) for k in ("u_clk_rst_ctrl/u_prim_clk_gate", "u_clk_rst_ctrl/u_pll_ip", "u_isp_core/u_line_buf/g_line[0].u_sram_1rw_1024x24")], ["CELL", "MACRO", "MACRO"], "cells and macros")
  same(get("[!!V.nodes['"+GATE+"'].open,!!V.nodes['isp_top/u_isp_core/u_line_buf'].open]"), [False, True], "they stay closed when all levels are open")
  page.locator("#opts [data-op=syn]").uncheck()
  settle()
  same([tags(), get("V.nodes['"+GATE+"'].open")], [{}, True], "without the treatment")
  page.locator("#opts [data-op=syn]").check()
  settle()
  # ------------------------------------------------------------ another stage
  click("#opts [data-sg=place]")
  same(stage(), ["P&R (CTS 前)", "func"], "P&R, with a choice of modes")
  same([files("upf"), files("sdc")], [["isp_top_impl.upf", "isp_top.upf"], ["clocks.sdc", "io.sdc", "exceptions.sdc", "func.sdc", "pre_cts.sdc"]], "other files")
  click("#bUpf")
  ok(get("V.order.filter(i=>V.nodes[i].kind==='iso').length")>0, "with the UPF of the stage in the figure")
  page.locator("#omode").select_option("scan_shift")
  settle()
  same(files("sdc"), ["scan.sdc", "scan_shift.sdc", "pre_cts.sdc"], "another mode")
  click("#bSdc")
  page.locator("#omode").select_option("func")
  settle()
  click("#opts [data-sg=route]")
  same([stage(), files("sdc")[-1], get("S.sdc&&S.upf")], [["P&R (CTS 後)", "func"], "post_cts.sdc", True], "the mode stays when the stage changes, and so does what is shown")
  click("#opts [data-sg='-']")
  same([stage()[0], files("sdc"), tags(), page.locator("#bUpf").get_attribute("aria-pressed")], ["RTL", [], {}, "false"], "the RTL alone")
  click("#bUpf")
  ok("UPF" in page.locator("#msg").inner_text(), "a note where there is no UPF: "+page.locator("#msg").inner_text())
  for _ in range(3):
    click("#bUndo")
  same([stage(), files("sdc")[-1]], [["P&R (CTS 前)", "scan_shift"], "pre_cts.sdc"] if stage()[1]=="scan_shift" else [["P&R (CTS 前)", "func"], "pre_cts.sdc"], "undo takes stage and mode back")
  click("#bRedo")
  # ------------------------------------------------------------ the RTL of a stage
  click("#opts [data-sg=sta]")
  page.locator("#opts [data-op=var]").check()
  settle()
  ok(not get("!!V.nodes['isp_top/u_sva_axis_hold']") and "u_sva_axis_hold" not in page.locator("#tree").inner_text(), "with SYNTHESIS the assertions are gone")
  page.evaluate("()=>{const q=document.querySelector('#q');q.value='EX_ICG';q.dispatchEvent(new Event('input'))}")
  page.locator("#hits button").first.click()
  settle()
  same(get("[g.sel.id,V.nodes['"+GATE+"'].open]"), [GATE+"/u_ex_icg_x4", True], "and the wrapper has its cell")
  click("#bInit")
  same([stage(), get("S['var']")], [["STA", "func"], False], "the first view keeps the stage")
  # ------------------------------------------------------------ the tab
  click("#opts [data-sg=place]")
  click("#tabs [data-t=flow]")
  text = pane()
  ok(all(w in text for w in ("P&R (CTS 前) / 通常動作", "Innovus", "定義 isp_top_flow.tcl:", "func_ss", "ss_125c_cmax", "段階ごとに読むファイル", "モジュールの扱い", "ほかの段階との違い", "合成する FF 75 bit")), "the tab: "+text[:200])
  ok("確認事項" not in text, "nothing to look at in the sample")
  click("#pane [data-rp='cell:2']")
  same(sorted(page.evaluate("()=>[...document.querySelectorAll('#rs .nd.on,#rs .nd.sel')].map(e=>e.dataset.n)")), ["isp_top/u_clk_rst_ctrl/u_prim_sync2", "isp_top/u_isp_csr/u_prim_sync2"], "an entry selects its blocks and opens the levels above")
  click("#pane .lk:has-text('syn.sdc')")
  same([stage()[0], page.locator("#cbox select option:checked").first.inner_text()], ["論理合成", "5/5 syn.sdc"], "a file of another stage: the page goes there and shows it")
  click("#opts [data-sg=route]")
  text = pane()
  ok("追加 2 / 変更 1 / 無くなる 1" in text and "set_propagated_clock" in text, "differences from the stage before")
  page.locator("#pane [data-op=vs]").select_option("sta|func")
  settle()
  ok("set_timing_derate" in pane() and "無し" in pane(), "or from a chosen one")
  click("#pane .li[data-st^='sdc:']")
  same(page.evaluate("()=>{const d=rtlsch.get().docs.sdc;return [d.hits.length>0,d.files[d.hits[0].f].n.split('/').pop()]}"), [True, "post_cts.sdc"], "a difference shows its statement")
  # ------------------------------------------------------------ details and search
  click("#bInit")
  page.evaluate("()=>{const q=document.querySelector('#q');q.value='u_prim_clk_gate';q.dispatchEvent(new Event('input'))}")
  page.locator("#hits button").first.click()
  settle()
  click("#tabs [data-t=info]")
  text = pane()
  ok("論理合成での扱い" in text and "EX_ICG_X4" in text and "クロックゲート" in text, "details of a cell")
  # ------------------------------------------------------------ files that are dropped
  click("#opts [data-sg=sta]")
  page.locator("#file").set_input_files(OWN)
  settle(800)
  same([stage(), files("sdc")], [["STA", "func"], ["own.sdc"]], "a file opened in the page is that of the stage")
  page.locator("#omode").select_option("scan_shift")
  settle()
  same(files("sdc"), ["scan.sdc", "scan_shift.sdc", "signoff.sdc"], "the other modes keep theirs")
  # ------------------------------------------------------------ the page is opened again
  page.wait_for_timeout(700)
  visit(PAGE)
  same([stage(), files("sdc")], [["STA", "scan_shift"], ["scan.sdc", "scan_shift.sdc", "signoff.sdc"]], "the page comes back with its stage")
  page.locator("#omode").select_option("func")
  settle()
  same(files("sdc"), ["own.sdc"], "and with the file that was opened")
  click("#opts [data-op=var]")
  click("#bKeep")
  with page.expect_download() as got:
    page.locator("#keep [data-kp=page]").click()
  copy = os.path.join(TMP, "copy.html")
  got.value.save_as(copy)
  page.keyboard.press("Escape")
  visit("file://"+copy)
  same([stage(), files("sdc"), get("S['var']"), page.locator("#opts [data-sg]").count()], [["STA", "func"], ["own.sdc"], True, 6], "a page that was saved begins with this stage")
  click("#opts [data-sg='-']")
  same([files("sdc"), get("!!V.nodes['isp_top/u_sva_axis_hold']")], [[], True], "and still has the RTL without a stage")
  click("#opts [data-sg=dft]")
  click("#tabs [data-t=flow]")
  ok("モジュールの扱い" in pane() and "prim_clk_gate" in pane(), "with all that belongs to the stages")
  visit(PAGE)
  # ------------------------------------------------------------ exports
  click("#opts [data-sg=syn]")
  page.locator("#opts [data-op=var]").uncheck()
  settle()
  click("#bOut")
  with page.expect_download() as got:
    page.locator("#out [data-ox=svg]").click()
    page.locator("#out [data-os]").click()
  svg = open(got.value.path(), encoding="utf-8").read()
  ok(svg.count("対象外")==2 and re.search(r'stroke-dasharray="1\.5', svg), "the marks are in an export")
  page.keyboard.press("Escape")

  # ------------------------------------------------------------ others
  visit(BENCH)
  same([page.locator("#opts [data-sg]").all_inner_texts(), stage()[0]], [["RTL", "シミュレーション", "論理合成"], "シミュレーション"], "stages of a testbench")
  page.locator("#depth").fill("9")
  page.locator("#depth").dispatch_event("change")
  settle()
  ok(get("V.order.filter(i=>V.nodes[i].role).length")>0 and get("V.order.every(i=>!V.nodes[i].role||i.indexOf('$root/hw_top/u_img_ss/')===0)"), "and nothing of the testbench")
  click("#opts [data-sg=syn]")
  same(files("upf"), [], "the synthesis of it has no UPF")
  ok(page.locator("#tabs [data-t=flow] .bd").inner_text()=="1", "which is told at the tab")
  # ------------------------------------------------------------ constraints that name pins of standard cells
  visit(CELLS)
  click("#bSdc")
  click("[data-doc=sdc]")
  names = lambda: page.locator("#cbox .txf option").all_inner_texts()
  same(names(), ["1/5 global.sdc", "2/5 clock.sdc", "3/5 delay.sdc", "4/5 exception.sdc", "5/5 syn.sdc"], "the order in which the files are read, and their number")
  text = lambda n: page.evaluate("n=>[...document.querySelectorAll('.nd[data-n=\"'+n+'\"] text,#rs text')].map(t=>t.textContent).filter(t=>t.indexOf('FP')>=0)", n)
  ok("d[3:0] ⟨FP⟩" in "|".join(text("cell_examples/u_sync_bits")), "the mark is at the port of the wrapper: "+str(text("cell_examples/u_sync_bits")))
  at = page.evaluate("()=>{const V=rtlsch.get().V,e=V.edges.find(e=>[e.a,e.b].some(q=>V.ports[q].node==='cell_examples/u_sync_bits'&&V.ports[q].name==='d'));const w=document.querySelector('[data-e=\"'+e.id+'\"] .w'),q=w.getPointAtLength(w.getTotalLength()*0.4),m=w.getScreenCTM();return [q.x*m.a+m.e,q.y*m.d+m.f]}")
  page.mouse.click(at[0], at[1])
  settle()
  same(page.locator("#cbox .txf option:checked").inner_text(), "4/5 exception.sdc", "the line leads to the statement")
  told = page.locator("#cbox .txi").inner_text()
  ok("u_sync_bits/g_bit[0].u_ex_sync2_x1/D" in told and "包むブロックの端子" in told, "with the names of the cells, and where they are: "+told)
  click("#opts [data-sg=sta]")
  same(names()[-1], "5/5 sta.sdc", "another stage, another file")
  page.locator("#opts [data-op=var]").check()
  settle()
  ok(get("M.twin===null&&M.C.exc[0].to[0].p.join('/')")=="cell_examples/u_sync_bits/g_bit[0].u_ex_sync2_x1", "with the RTL of the synthesis the cell itself is meant")
  visit(PLAIN)
  same([page.locator("#opts [data-sg]").count(), page.locator("#tabs [data-t=flow]").count(), files("sdc")], [0, 0, ["clocks.sdc"]], "a page without stages is as before")
  click("[data-doc=sdc]")
  same(page.locator("#cbox .txf option").all_inner_texts(), ["clocks.sdc"], "a single file has no number")
  visit(WRONG)
  click("#tabs [data-t=flow]")
  text = pane()
  ok("確認事項 (5)" in text and "大きな配列が FF になります: sram_1rw_1024x24 の mem" in text, "mistakes are told: "+text[:300].replace("\n", " "))
  ok("nothing.sdc" in text and "設計に無い名前: nowhere" in text, "with their names")
  click("#opts [data-sg=sta]")
  ok("set_propagated_clock がありません" in pane() and "nothing.sdc" not in pane(), "each stage has its own")

  # ------------------------------------------------------------ a narrow screen
  phone = ctx.new_page()
  phone.on("pageerror", lambda e: errors.append(str(e)))
  phone.set_viewport_size({"width": 390, "height": 844})
  phone.goto(PAGE)
  phone.wait_for_function("()=>window.rtlsch&&rtlsch.get().G&&rtlsch.get().idle", timeout=60000)
  phone.wait_for_timeout(400)
  same(phone.evaluate("()=>[document.documentElement.scrollWidth<=390,document.querySelector('#opts').offsetHeight<60]"), [True, True], "phone: the bar takes one line and scrolls")
  phone.locator("#opts [data-sg=sta]").click()
  phone.wait_for_timeout(500)
  same(phone.evaluate("()=>rtlsch.get().S.stage"), "sta", "phone: a stage is chosen")
  ctx.close()

same(errors, [], "no script error")
print("test_stage_ui: %d passed, %d failed (%s)" % (passed, failed, TMP))
sys.exit(1 if failed else 0)
