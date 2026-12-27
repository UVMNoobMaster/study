#!/usr/bin/env python3
"""Drives the generated page with a real browser, one block per requirement."""
import json
import os
import re
import subprocess
import sys
import tempfile

from playwright.sync_api import sync_playwright

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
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


subprocess.run([sys.executable, os.path.join(ROOT, "dist", "rtlsch.py"), "--top", "soc_top", os.path.join(ROOT, "sample", "rtl"), "-o", TMP+"/s.html"], check=True, stdout=subprocess.DEVNULL)

with sync_playwright() as p:
  browser = p.chromium.launch()
  page = browser.new_page(viewport={"width": 1500, "height": 900})
  # every visit begins with the first view (tests/test_keep.py is about the others)
  page.add_init_script("try{localStorage.clear()}catch(e){}")
  errors = []
  page.on("pageerror", lambda e: errors.append(str(e)))
  page.goto("file://"+TMP+"/s.html")

  def settle():
    page.wait_for_timeout(120)
    page.wait_for_function("()=>window.rtlsch&&rtlsch.get().G&&rtlsch.get().idle", timeout=60000)
    page.wait_for_timeout(450)

  def nodes(kind="inst"):
    return page.evaluate("k=>{const v=rtlsch.get().V;return v.order.filter(i=>v.nodes[i].kind===k)}", kind)

  def ports(node):
    return page.evaluate("n=>{const v=rtlsch.get().V;return v.nodes[n].ports.map(i=>({t:v.ports[i].text,d:v.ports[i].d,k:v.ports[i].kind,n:v.ports[i].name}))}", node)

  def edges():
    return page.evaluate("()=>rtlsch.get().V.edges.map(e=>({a:e.a,b:e.b,c:e.cls,l:e.label,n:Object.keys(e.nets)}))")

  def rclick(attr, key):
    page.locator('['+attr+'="'+key.replace('"', '\\"')+'"]').first.dispatch_event("contextmenu", {"clientX": 500, "clientY": 300})
    page.wait_for_timeout(60)

  def choose(text):
    page.locator("#menu button", has_text=text).first.click()
    settle()

  def output(kind, path, *options):
    """Save the figure through the window for output. options: ("scale", 2)"""
    page.locator("#bOut").click()
    page.locator("#out [data-ox="+kind+"]").click()
    for key, i in options:
      page.locator('#out [data-oo=%s][data-i="%d"]' % (key, i)).click()
    with page.expect_download() as info:
      page.locator("#out [data-os]").click()
    info.value.save_as(path)
    page.wait_for_timeout(60)
    return info.value.suggested_filename

  def view(path):
    page.locator("#tabs [data-t=view]").click()
    page.locator("#pane [data-x=keep]").click()
    with page.expect_download() as info:
      page.locator("#keep [data-kp=file]").click()
    info.value.save_as(path)

  settle()
  img = "soc_top/u_img_ss"
  noc = "soc_top/u_noc_ss"
  # inputs and outputs of a module
  pt = ports("soc_top/u_cpu_ss")
  ok({"t": "irq[3:0]", "d": "i", "k": "port", "n": "irq"} in pt, "input port with width")
  def marks():
    """Direction, side and drawn arrow (1 right, -1 left) of every port."""
    return page.evaluate(r"""()=>{
      const r = rtlsch.get();
      return [...document.querySelectorAll( '.pt' )].map( e => {
        const p = r.V.ports[e.dataset.p];
        const x = e.querySelector( 'path' ).getAttribute( 'd' ).match( /[\d.]+(?=,)/g ).map( Number );
        const left = x[1]<x[0];
        return { d: p.d, side: r.G.p[p.id].side, to: left ? -1 : 1, node: p.node };
      } );
    }""")

  def straight():
    return page.evaluate("()=>{const r=rtlsch.get();return RC.score(r.V,r.G).straight}")

  every = marks()
  ok(len(every)>40 and all((q["to"]==1)==((q["d"]=="i")==(q["side"]=="W")) for q in every), "arrows show inputs and outputs on both sides")
  ok(all((q["d"]=="i")==(q["side"]=="W") for q in every if q["node"]=="soc_top"), "top module: inputs left, outputs right")
  # straight wires: all but the branches of the three interrupts and of rx_axis
  free = straight()
  ok(free==33, "33 of 40 wires are straight: "+str(free))
  forks = page.evaluate("""()=>{const r=rtlsch.get();const n={};r.V.edges.forEach(e=>[e.a,e.b].forEach(p=>{n[p]=(n[p]||0)+1}));
    return r.V.edges.filter(e=>r.G.e[e.id].pts.some(p=>p.length>2)&&n[e.a]<2&&n[e.b]<2).map(e=>e.a+'>'+e.b)}""")
  ok(forks==[], "every wire without a branch is straight "+str(forks))
  # the sides can be fixed, at the price of bends
  page.locator("#tabs [data-t=view]").click()
  page.locator("#pane [data-k=strict]").select_option("io")
  settle()
  ok(all((q["d"]=="i")==(q["side"]=="W") for q in marks()), "inputs left, outputs right on request")
  ok(straight()<free, "fixed sides leave fewer straight wires: "+str(straight()))
  page.locator("#pane [data-k=strict]").select_option("")
  settle()
  ok(straight()==free, "free sides again: "+str(straight()))
  # interfaces are one wire
  ok(any(q["t"]=="m_axi <AXI>" for q in pt), "AXI grouped")
  axi = [e for e in edges() if e["a"].startswith("soc_top/u_cpu_ss|") and e["b"].startswith(noc+"|")]
  ok(len(axi)==1 and len(axi[0]["n"])==21, "21 AXI signals drawn as one wire")
  # hierarchy depth
  base = nodes()
  ok(len(base)==10, "depth 1 shows top and 9 blocks")
  page.locator("#bMore").click()
  settle()
  ok(len(nodes())>len(base) and noc+"/u_axi_demux" in nodes(), "depth 2")
  page.locator("#bLess").click()
  settle()
  ok(nodes()==base, "back to depth 1")
  # context menu on one block only
  rclick("data-n", img)
  page.locator('#menu [data-lv="1"]').click()
  settle()
  ok(img+"/u_img_csr" in nodes() and noc+"/u_axi_demux" not in nodes(), "only u_img_ss opened")
  ok(not any("sync_fifo" in n for n in nodes()), "one level only")
  rclick("data-n", img)
  page.locator("#menu .lv input").fill("2")
  page.locator('#menu [data-lv="in"]').click()
  settle()
  ok(any(n.endswith("u_sync_fifo") for n in nodes()), "typed level count 2")
  # undo / redo / collapse
  page.locator("#bUndo").click()
  settle()
  ok(not any("sync_fifo" in n for n in nodes()), "undo to one level")
  page.locator("#bUndo").click()
  settle()
  ok(nodes()==base, "undo to start")
  page.locator("#bRedo").click()
  settle()
  ok(img+"/u_img_csr" in nodes(), "redo")
  rclick("data-n", img)
  choose("閉じる")
  ok(nodes()==base, "collapse from the menu")
  # blackbox
  page.locator("#depth").fill("3")
  page.locator("#depth").press("Enter")
  settle()
  ok(any("sync_fifo" in n for n in nodes()), "depth 3 reaches the FIFO")
  rclick("data-n", img)
  choose("blackbox にする (このインスタンス)")
  ok(not any(n.startswith(img+"/") for n in nodes()), "blackbox hides the contents")
  ok(noc+"/u_axi_demux" in nodes(), "other blocks stay open")
  rclick("data-n", img)
  choose("blackbox を解除 (このインスタンス)")
  ok(any(n.startswith(img+"/") for n in nodes()), "blackbox released")
  rclick("data-n", img+"/g_lane[0].u_img_scale")
  choose("blackbox にする (全 img_scale)")
  ok(not any("sync_fifo" in n for n in nodes()), "blackbox by module covers both lanes")
  page.locator("#bInit").click()
  settle()
  # registers
  page.locator(".nm[data-g='"+img+"']").click()
  settle()
  page.locator("#depth").fill("2")
  page.locator("#depth").press("Enter")
  settle()
  ok(nodes("reg")==[], "registers hidden by default")
  page.locator("#tabs [data-t=ff]").click()
  page.locator("#pane [data-r='img_crop:col_q']").check()
  settle()
  ok(len(nodes("reg"))==2, "one chosen register appears in both lanes")
  page.locator("#pane [data-r='img_crop:col_q']").uncheck()
  settle()
  ok(nodes("reg")==[], "chosen register hidden again")
  page.locator("#fft").fill("*phase*")
  page.locator("[data-ff='1']").click()
  settle()
  names = page.evaluate("()=>{const v=rtlsch.get().V;return v.order.filter(i=>v.nodes[i].kind==='reg').map(i=>v.nodes[i].name)}")
  ok(names==["phase_q", "phase_q"], "pattern selects registers")
  reg = nodes("reg")[0]
  rclick("data-n", reg)
  choose("この FF を隠す")
  ok(nodes("reg")==[], "register hidden from the menu")
  page.locator("#pane [data-k=reg]").select_option("all")
  settle()
  want = page.evaluate("""()=>{const r=rtlsch.get();return r.V.order.map(i=>r.V.nodes[i]).filter(n=>n.kind==='inst'&&n.open).reduce((s,n)=>s+r.M.mod(n.mid).regs.length,0)}""")
  ok(len(nodes("reg"))==want and want==2+2*1+2*2+3, "all registers shown: "+str(want))
  page.locator("#bInit").click()
  settle()
  # names and widths of single ports and signals
  key = "soc_top/u_cpu_ss|irq"
  rclick("data-p", key)
  choose("ビット幅を隠す")
  ok(any(q["t"]=="irq" for q in ports("soc_top/u_cpu_ss")), "port width hidden")
  rclick("data-p", key)
  choose("ポート名を隠す")
  ok(any(q["n"]=="irq" and q["t"]=="" for q in ports("soc_top/u_cpu_ss")), "port name hidden")
  ok(any(q["t"].startswith("s_axi_cpu") for q in ports(noc)), "other ports unchanged")
  lab = [e["l"] for e in edges()]
  ok("irq_per" in lab, "signal name shown")
  eid = page.evaluate("()=>rtlsch.get().V.edges.find(e=>e.label==='irq_per').id")
  rclick("data-e", eid)
  choose("信号名を隠す")
  ok("irq_per" not in [e["l"] for e in edges()] and "pcie_err" in [e["l"] for e in edges()], "one signal name hidden")
  page.locator("#tabs [data-t=view]").click()
  ok(page.locator("#pane [data-del]").count()==3, "individual settings are listed")
  page.locator("#pane [data-del=hNet]").click()
  settle()
  ok("irq_per" in [e["l"] for e in edges()], "restored from the list")
  page.locator("#pane [data-k=net]").uncheck()
  settle()
  ok(all(not e["l"] for e in edges()), "all signal names off")
  page.locator("#pane [data-k=bundle]").uncheck()
  settle()
  ok(len(edges())>50, "ungrouped view has the single signals")
  page.locator("#bInit").click()
  settle()

  # rearranging for a frame: the figure gets the ratio, nothing disappears
  def inventory():
    """Everything that is drawn, without its position."""
    return page.evaluate("""()=>{
      const r=rtlsch.get();
      const rs=document.getElementById('rs');
      const seen=[...rs.querySelectorAll('text')].map(t=>t.textContent).sort();
      const off=[...rs.querySelectorAll('.nd,.pt,.ed')].filter(e=>getComputedStyle(e).display==='none'||getComputedStyle(e).visibility!=='visible').length;
      return {blocks:[...rs.querySelectorAll('.nd')].map(e=>e.dataset.n).sort(), ports:[...rs.querySelectorAll('.pt')].map(e=>e.dataset.p).sort(),
              wires:r.V.edges.map(e=>e.a+' > '+e.b).sort(), drawn:[...rs.querySelectorAll('.ed .w')].filter(e=>e.getAttribute('d').length>5).length, texts:seen, off:off}}""")

  def figure():
    return page.evaluate("()=>{const g=rtlsch.get().G;return {w:g.w,h:g.h,r:g.w/g.h,n:JSON.stringify(g.n),e:JSON.stringify(g.e)}}")

  def onscreen():
    return page.evaluate("()=>{const r=rtlsch.get(),c=document.getElementById('cv').getBoundingClientRect();return {x:r.cam.x+c.left,y:r.cam.y+c.top,w:r.G.w*r.cam.k,h:r.G.h*r.cam.k,k:r.cam.k,cw:c.width,ch:c.height,cx:c.left,cy:c.top}}")

  def frame(name):
    page.locator("#bTidy").click()
    page.locator('#pop [data-fr="'+name+'"]').click()
    settle()

  before = inventory()
  flat = figure()
  ok(before["drawn"]==len(before["wires"])==40, "40 wires at the start")
  sizes = {"16:9": 16/9, "4:3": 4/3, "1:1": 1.0, "a-land": 297/210, "a-port": 210/297}
  for name, ratio in sizes.items():
    frame(name)
    now = figure()
    bigger = max(flat["w"]/ratio, flat["h"])/max(now["w"]/ratio, now["h"])
    ok(abs(now["r"]/ratio-1)<0.01, name+": ratio "+str(round(now["r"], 3)))
    ok(inventory()==before, name+": every block, port, wire and text is still there")
    ok(before["off"]==0 and inventory()["off"]==0, name+": nothing is invisible")
    ok(bigger>1.02, name+": texts larger in the same frame, factor "+str(round(bigger, 2)))
    ok(straight()>=(31 if ratio>1 else 28), name+": wires stay straight, "+str(straight())+" of 40")
    print("  %-7s ratio %.3f, texts %.1f times larger" % (name, now["r"], bigger))
  frame("win")
  spot = onscreen()
  ok(abs(figure()["r"]/((spot["cw"]-24)/(spot["ch"]-24))-1)<0.01, "window: ratio of the canvas")
  ok(spot["w"]>0.95*(spot["cw"]-24) and spot["h"]>0.95*(spot["ch"]-24), "window: the figure fills the canvas")
  page.locator("#bTidy").click()
  page.locator("#fw").fill("21")
  page.locator("#fh").fill("9")
  page.locator('#pop [data-fr="free"]').click()
  settle()
  ok(abs(figure()["r"]/(21/9)-1)<0.01 and inventory()==before, "own ratio 21:9")
  # a frame drawn on the screen
  page.locator("#bTidy").click()
  page.locator('#pop [data-fr="draw"]').click()
  page.mouse.move(420, 150)
  page.mouse.down()
  page.mouse.move(600, 400)
  page.mouse.move(820, 750)
  ok(page.locator("#area").is_visible(), "the frame is shown while it is drawn")
  page.mouse.up()
  settle()
  spot = onscreen()
  ok(spot["x"]>=419 and spot["y"]>=149 and spot["x"]+spot["w"]<=821 and spot["y"]+spot["h"]<=751, "the figure lies inside the drawn frame")
  ok(spot["w"]>390 and spot["h"]>590 and inventory()==before, "and fills it, complete")
  # opening a block keeps the frame and its place on the screen
  rclick("data-n", img)
  page.locator('#menu [data-lv="1"]').click()
  settle()
  after = onscreen()
  ok(img+"/u_img_csr" in nodes() and abs(figure()["r"]/(400/600)-1)<0.01, "opened block, same frame")
  ok(max(abs(after[q]-spot[q]) for q in ("x", "y", "w", "h"))<3, "opened block, same place on the screen")
  ok(set(before["blocks"])<=set(inventory()["blocks"]), "no block got lost")
  # undo brings back exactly the figure of before
  frame("16:9")
  first = figure()
  page.locator("#bTidy").click()
  ok(page.locator('#pop [data-fr="next"]').is_visible(), "other arrangements are offered")
  page.locator('#pop [data-fr="next"]').click()
  settle()
  second = figure()
  ok(second["n"]!=first["n"] and abs(second["r"]/(16/9)-1)<0.01, "another arrangement for the same frame")
  page.locator("#bUndo").click()
  settle()
  ok(figure()==first, "undo returns the same figure")
  # asked while the figure is still being calculated
  frame("off")
  page.evaluate("()=>{['bMore','bTidy'].forEach(i=>document.getElementById(i).click());document.querySelector('#pop [data-fr=\"16:9\"]').click()}")
  settle()
  said = page.locator("#msg").inner_text()
  ok(noc+"/u_axi_demux" in nodes() and abs(figure()["r"]/(16/9)-1)<0.01, "rearranged while the next level was being opened")
  ok(said.startswith("16:9 に収めました") and "倍" not in said, "no comparison with a figure of other contents: "+said)
  page.locator("#bLess").click()
  settle()
  ok(set(nodes())==set(base) and abs(figure()["r"]/(16/9)-1)<0.01, "fewer levels, same frame")
  frame("off")
  ok(page.evaluate("()=>rtlsch.get().S.fit")is None and figure()["r"]>1.9, "the frame can be removed")
  page.locator("#bInit").click()
  settle()
  ok(figure()==flat, "initial view as before")
  page.locator("#bTidy").click()
  page.locator("#fw").fill("0")
  page.locator('#pop [data-fr="free"]').click()
  ok(page.locator("#msg").inner_text().startswith("幅と高さは"), "a useless ratio is refused")
  page.keyboard.press("Escape")
  ok(not page.locator("#pop").is_visible(), "Escape closes the little window")
  page.locator("#tabs [data-t=view]").click()
  # clock as wire, colour
  page.locator("#pane [data-k=clk]").select_option("line")
  settle()
  clk = [e for e in edges() if e["c"]=="clk"]
  ok(len(clk)>=7, "clock drawn as wires")
  # search
  page.locator("#q").fill("wptr_q")
  page.locator("#hits button").first.click()
  settle()
  ok(any("sync_fifo" in n for n in nodes()) and len(nodes("reg"))==1, "search opens the path to a register")
  if( len(sys.argv)>1 ):
    page.screenshot(path=sys.argv[1]+"/search.png")
  # exports
  for kind, mark in (("svg", "<svg"), ("drawio", "<mxfile"), ("view", "rtlsch-view-1")):
    path = os.path.join(TMP, "x."+kind)
    if( kind=="view" ):
      view(path)
    else:
      output(kind, path)
    text = open(path, encoding="utf-8").read()
    ok(mark in text, "export "+kind)
    if( kind!="view" ):
      import xml.dom.minidom
      xml.dom.minidom.parseString(text)
      passed += 1
  want = nodes()
  page.locator("#bInit").click()
  settle()
  page.set_input_files("#file", os.path.join(TMP, "x.view"))
  settle()
  ok(nodes()==want, "saved view restored")
  frame("a-land")
  want = figure()
  texts = {}
  view(os.path.join(TMP, "f.view"))
  for kind in ("svg", "drawio"):
    output(kind, os.path.join(TMP, "f."+kind))
    texts[kind] = open(os.path.join(TMP, "f."+kind), encoding="utf-8").read()
  ok('width="297mm" height="210mm"' in texts["svg"], "SVG has the paper size")
  ok('pageWidth="%d" pageHeight="%d"' % (want["w"], want["h"]) in texts["drawio"], "draw.io page has the size of the figure")
  page.locator("#bInit").click()
  settle()
  page.set_input_files("#file", os.path.join(TMP, "f.view"))
  settle()
  ok(figure()==want, "a saved view restores the arrangement")
  # a view that was saved by version 0.1.0
  old = {"fmt": "rtlsch-view-1", "state": {"root": ["soc_top"], "depth": 1, "ex": {img: 1}, "lay": {"seed": 3, "place": "BRANDES_KOEPF", "cyc": "GREEDY", "hier": 1, "gap": 1}}}
  with open(os.path.join(TMP, "old.view"), "w", encoding="utf-8") as f:
    json.dump(old, f)
  page.set_input_files("#file", os.path.join(TMP, "old.view"))
  settle()
  ok(img+"/u_img_csr" in nodes() and page.evaluate("()=>rtlsch.get().S.fit") is None, "a view of version 0.1.0 can be read")
  # signals that the names did not reveal as AXI, bundled by hand
  dma = "soc_top/u_legacy_dma"

  def joint(a=dma, b=noc):
    """Wires between two blocks: class, number of nets, colour on the screen."""
    return page.evaluate("""([a,b])=>{const r=rtlsch.get(),n=p=>r.V.ports[p].node;return r.V.edges.filter(e=>(n(e.a)===a&&n(e.b)===b)||(n(e.a)===b&&n(e.b)===a))
      .map(e=>({c:e.cls,n:Object.keys(e.nets).length,s:document.querySelector('[data-e="'+e.id+'"] .w').getAttribute('stroke')}))}""", [a, b])

  def nets():
    """Names of all signals that are drawn, one by one."""
    return page.evaluate("()=>[...new Set(rtlsch.get().V.edges.flatMap(e=>Object.keys(e.nets).map(n=>e.box+' '+n)))].sort()")

  def spot_on(net):
    """Screen position in the middle of the longest piece of a wire."""
    return page.evaluate("""net=>{
      const r = rtlsch.get();
      const e = r.V.edges.find( q => q.nets[net] );
      const pts = r.G.e[e.id].pts[0];
      const c = document.getElementById( 'cv' ).getBoundingClientRect();
      let best = [0];
      for( let i = 1; i<pts.length; i += 1 ) {
        const p = pts[i-1];
        const q = pts[i];
        const d = Math.abs( q[0]-p[0] )+Math.abs( q[1]-p[1] );
        if( d>best[0] ) {
          best = [d, ( p[0]+q[0] )/2, ( p[1]+q[1] )/2];
        }
      }
      return [c.left+r.cam.x+best[1]*r.cam.k, c.top+r.cam.y+best[2]*r.cam.k];
    }""", net)

  def click(net, **more):
    page.mouse.click(*spot_on(net), **more)
    page.wait_for_timeout(80)

  def go():
    return page.locator("#pane .go").inner_text()

  page.locator("#bInit").click()
  settle()
  ok(len(joint())==21 and all(q["c"]!="bus" for q in joint()), "the example starts with 21 single wires")
  drawn = nets()
  page.locator("#bGrp").click()
  ok(page.locator("#pane [data-bp]").count()==1 and "21 本" in page.locator("#pane [data-bp]").inner_text(), "the pair of blocks is offered")
  page.locator('#pane [data-bp="0"]').click()
  ok(go()=="21 本をまとめる" and page.locator("#bproto").input_value()=="AXI", "21 signals chosen, AXI guessed")
  ok("u_legacy_dma → u_noc_ss" in page.locator("#pane .ends").inner_text(), "source and destination are shown")
  ok(page.locator("#rs .ed.on").count()==21, "and highlighted in the figure")
  click("dma_wd_dat")
  ok(go()=="20 本をまとめる" and page.locator("#rs .ed.can").count()==1, "a click on a wire takes it out")
  click("dma_wd_dat")
  ok(go()=="21 本をまとめる", "a second click takes it in again")
  click("irq_per")
  ok(go()=="21 本をまとめる" and "接続元と接続先が同じ信号だけ" in page.locator("#msg").inner_text(), "a signal between other blocks is refused")
  page.locator("#bfind").fill("*_rd_*")
  ok(page.locator("#pane [data-bs]").count()==5, "filter")
  page.locator('#pane [data-bd="none"]').click()
  ok(go()=="16 本をまとめる", "filtered signals taken out")
  page.locator('#pane [data-bd="all"]').click()
  page.locator("#bfind").fill("")
  page.locator("#bname").fill("m_axi_dma")
  page.locator('#pane [data-bc][data-c="#7c3aed"]').click()
  ok(page.locator("#bname").input_value()=="m_axi_dma", "the name stays when a colour is chosen")
  page.locator('#pane [data-bd="ok"]').click()
  settle()
  ok(joint()==[{"c": "bus", "n": 21, "s": "#7c3aed"}], "one thick wire in the chosen colour")
  ok(nets()==drawn, "every signal is still in the figure")
  ok({"t": "m_axi_dma <AXI>", "d": "o", "k": "bus", "n": "m_axi_dma"} in ports(dma) and any(q["t"]=="m_axi_dma <AXI>" and q["d"]=="i" for q in ports(noc)), "name and kind at both blocks")
  text = page.locator("#pane").inner_text()
  ok("手動でまとめた信号" in text and "wa_adr" in text and "dma_wa_adr[31:0]" in text, "the signals inside are listed")
  if( len(sys.argv)>1 ):
    page.screenshot(path=sys.argv[1]+"/bundle.png")
  page.locator("#bUndo").click()
  settle()
  ok(len(joint())==21, "undo")
  page.locator("#bRedo").click()
  settle()
  ok(len(joint())==1, "redo")
  page.locator("#bMore").click()
  settle()
  ok(joint(noc, noc+"/u_axi_arb2")[0]=={"c": "bus", "n": 21, "s": "#7c3aed"}, "the bundle and its colour go on to the next level")
  page.locator("#bLess").click()
  settle()
  # change it
  click("dma_wa_vld", button="right")
  choose("まとめを編集")
  ok(go()=="21 本をまとめる" and page.locator("#bname").input_value()=="m_axi_dma", "the bundle can be edited")
  page.locator("#bfind").fill("*_rd_*")
  page.locator('#pane [data-bd="none"]').click()
  page.locator("#bproto").select_option("*")
  page.locator("#bown").fill("MyBus")
  page.locator('#pane [data-bd="ok"]').click()
  settle()
  ok(sorted(q["n"] for q in joint())==[1, 1, 1, 1, 1, 16] and any(q["t"]=="m_axi_dma <MyBus>" for q in ports(dma)), "fewer signals and an own kind")
  page.locator("#tabs [data-t=grp]").click()
  ok(page.locator("#pane [data-bx]").count()==1, "bundles made by hand are listed")
  page.locator("#pane [data-bx]").click()
  settle()
  ok(len(joint())==21, "and can be released")
  # from the context menu, and one by one with the shift key
  click("dma_ra_adr", button="right")
  choose("同じ接続の信号をまとめる")
  ok(go()=="21 本をまとめる", "started from a wire")
  page.locator('#pane [data-bd="swap"]').click()
  ok("u_noc_ss → u_legacy_dma" in page.locator("#pane .ends").inner_text(), "direction swapped")
  page.locator('#pane [data-bd="cancel"]').click()
  page.locator("#tabs [data-t=info]").click()
  page.keyboard.down("Shift")
  click("dma_wa_vld")
  page.keyboard.up("Shift")
  ok(go()=="1 本をまとめる" and page.locator("#pane .go").is_disabled(), "one signal is not enough")
  click("dma_wa_rdy")
  click("dma_wa_adr")
  page.locator('#pane [data-bd="ok"]').click()
  settle()
  ok(max(q["n"] for q in joint())==3 and len(joint())==19, "three signals chosen one by one")
  # one more: the older bundle becomes a part of the new one
  click("dma_wa_len", button="right")
  choose("同じ接続の信号をまとめる")
  page.locator('#pane [data-bd="all"]').click()
  page.locator('#pane [data-bd="ok"]').click()
  settle()
  ok(len(joint())==1 and page.evaluate("()=>Object.keys(rtlsch.get().S.grp).length")==1, "a bundle grows and stays the only one")

  page.locator("#bInit").click()
  settle()
  ok(len(joint())==1 and "残しています" in page.locator("#msg").inner_text(), "the initial view keeps the bundles")
  # an edited bundle keeps the direction the user gave it
  click("dma_wa_len", button="right")
  choose("まとめを編集")
  page.locator('#pane [data-bd="swap"]').click()
  page.locator('#pane [data-bd="ok"]').click()
  settle()
  click("dma_wa_len", button="right")
  choose("まとめを編集")
  ok("u_noc_ss → u_legacy_dma" in page.locator("#pane .ends").inner_text(), "the swapped direction is remembered")
  page.locator('#pane [data-bd="cancel"]').click()

  # colours: by kind, for one signal, nothing moves
  page.reload()
  settle()
  still = figure()
  page.locator("#bCol").click()
  listed = [q.split("\n")[0] for q in page.locator("#pane .kd p").all_inner_texts()]
  ok(listed==["AXI", "AXI-Stream", "APB", "Q-Channel", "GPIO", "Serial lanes", "UART", "クロック", "リセット", "データ", "1bit 信号"], "the kinds on display, AMBA first "+str(listed))
  page.locator('#pane [data-ck="AXI"][data-c="#c026a3"]').click()
  page.locator('#pane [data-ck="APB"][data-c="#a16207"]').click()
  shown = page.evaluate("()=>{const r=rtlsch.get();const o={};r.V.edges.forEach(e=>{(o[e.type]=o[e.type]||new Set()).add(document.querySelector('[data-e=\"'+e.id+'\"] .w').getAttribute('stroke'))});return Object.fromEntries(Object.entries(o).map(([k,v])=>[k,[...v]]))}")
  ok(shown["AXI"]==["#c026a3"] and shown["APB"]==["#a16207"] and shown["AXI-Stream"]==["#1f5fd0"], "AXI and APB have their own colours "+str(shown))
  ok("AXI" in page.locator("#leg").inner_text() and "APB" in page.locator("#leg").inner_text(), "the legend follows")
  ok(figure()==still, "colours move nothing")
  page.locator('#pane input[data-ck="AXI"]').evaluate("e=>{e.value='#0a7f5a';e.dispatchEvent(new Event('change',{bubbles:true}))}")
  ok(joint("soc_top/u_cpu_ss", noc)[0]["s"]=="#0a7f5a", "any other colour")
  page.locator("#bUndo").click()
  settle()
  ok(joint("soc_top/u_cpu_ss", noc)[0]["s"]=="#c026a3", "a colour can be undone")
  page.locator('#pane button[data-ck="AXI"][data-c=""]').click()
  ok(joint("soc_top/u_cpu_ss", noc)[0]["s"]=="#1f5fd0", "back to the standard colour")
  click("cpu_awvalid", button="right")
  page.locator('#menu [data-c="#d0312d"]').click()
  page.wait_for_timeout(80)
  ok(joint("soc_top/u_cpu_ss", noc)[0]["s"]=="#d0312d" and joint(noc, "soc_top/u_axi_sram")[0]["s"]=="#1f5fd0", "one AXI only")
  page.locator("#bMore").click()
  settle()
  ok(joint(noc, noc+"/u_axi_demux")[0]["s"]=="#d0312d" and joint("soc_top/u_cpu_ss", "soc_top/u_cpu_ss/u_cpu_core")[-1]["s"]=="#d0312d", "the colour goes on through the levels")
  if( len(sys.argv)>1 ):
    page.screenshot(path=sys.argv[1]+"/colour.png")
  page.locator("#bCol").click()
  ok(page.locator("#pane [data-cp]").count()==1, "coloured signals are listed")
  page.locator("#pane [data-cr]").click()
  ok(page.evaluate("()=>{const s=rtlsch.get().S;return Object.keys(s.colK).length+Object.keys(s.paint).length}")==0, "all colours back to standard")

  # clock and reset wires
  page.reload()
  settle()

  def count(kind):
    return len([e for e in edges() if e["c"]==kind])

  ok(count("clk")==0 and page.locator("#bClk").get_attribute("aria-pressed")=="false", "no clock wires at the start")
  page.locator("#bClk").click()
  settle()
  ok(count("clk")==10 and count("rst")==0 and page.locator("#bClk").get_attribute("aria-pressed")=="true", "clock wires on")
  page.locator("#bRst").click()
  settle()
  ok(count("clk")==10 and count("rst")==11, "reset wires on")
  page.locator("#bClk").click()
  settle()
  ok(count("clk")==0 and count("rst")==11 and any(q["t"]=="clk = clk_sys" for q in ports(noc)), "clock wires off again, the names are back")
  page.locator("#bRst").click()
  settle()
  rclick("data-p", "soc_top/u_periph_ss|clk")
  choose("この信号を線で表示")
  ok([e["n"] for e in edges() if e["c"]=="clk"]==[["clk_per"]], "a single clock as a wire")
  click("irq_per", button="right")
  choose("線をやめて名前だけ表示")
  ok(not any(e["n"]==["irq_per"] for e in edges()) and any(q["t"]=="irq = irq_per" for q in ports("soc_top/u_periph_ss")), "another signal as a name")
  page.locator("#tabs [data-t=view]").click()
  ok(page.locator("#pane [data-del=wire]").count()==2, "both are listed as individual settings")
  # with a frame: bundling keeps it, colours keep the figure
  page.reload()
  settle()
  frame("16:9")
  page.locator("#bGrp").click()
  page.locator('#pane [data-bp="0"]').click()
  page.locator('#pane [data-bd="ok"]').click()
  settle()
  ok(len(joint())==1 and abs(figure()["r"]/(16/9)-1)<0.01, "bundled inside the frame")
  still = figure()
  click("dma_wa_vld", button="right")
  page.locator('#menu [data-c="#12893b"]').click()
  page.wait_for_timeout(80)
  ok(joint()[0]["s"]=="#12893b" and figure()==still, "coloured inside the frame")
  made = {}
  view(os.path.join(TMP, "b.view"))
  for kind in ("svg", "drawio"):
    output(kind, os.path.join(TMP, "b."+kind))
    made[kind] = open(os.path.join(TMP, "b."+kind), encoding="utf-8").read()
  ok('class="w bus"' in made["svg"] and made["svg"].count('stroke="#12893b"/>')>=1 and "strokeColor=#12893b;strokeWidth=3" in made["drawio"], "colour and bundle in the saved files")
  page.reload()
  settle()
  page.set_input_files("#file", os.path.join(TMP, "b.view"))
  settle()
  ok(joint()==[{"c": "bus", "n": 21, "s": "#12893b"}] and figure()==still, "a saved view brings them back")
  subprocess.run([sys.executable, os.path.join(ROOT, "dist", "rtlsch.py"), "--top", "soc_top", "--view", os.path.join(TMP, "b.view"), os.path.join(ROOT, "sample", "rtl"), "-o", TMP+"/v.html"], check=True, stdout=subprocess.DEVNULL)
  page.goto("file://"+TMP+"/v.html")
  settle()
  ok(joint()==[{"c": "bus", "n": 21, "s": "#12893b"}] and figure()==still, "a page made with --view opens with them")
  page.goto("file://"+TMP+"/s.html")
  settle()
  ok(errors==[], "no script errors "+str(errors))
  # phone size with touch
  ctx = browser.new_context(viewport={"width": 390, "height": 780}, has_touch=True, is_mobile=True)
  page = ctx.new_page()
  page.on("pageerror", lambda e: errors.append(str(e)))
  page.goto("file://"+TMP+"/s.html")
  settle()
  box = page.locator('.nd[data-n="'+img+'"] > rect').bounding_box()
  cdp = ctx.new_cdp_session(page)
  pos = {"x": box["x"]+box["width"]/2, "y": box["y"]+box["height"]-3}
  cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [pos]})
  page.wait_for_timeout(700)
  cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
  page.wait_for_timeout(100)
  ok(page.locator("#menu").count()==1 and nodes()==base, "long press opens the menu, lifting the finger chooses nothing")
  if( len(sys.argv)>1 ):
    page.screenshot(path=sys.argv[1]+"/phone.png")
  page.locator('#menu [data-lv="1"]').tap()
  settle()
  ok(img+"/u_img_csr" in nodes(), "long press menu works")
  page.locator("#bInit").tap()
  settle()
  small = onscreen()["k"]
  page.locator("#bTidy").tap()
  box = page.locator("#pop").bounding_box()
  ok(box["x"]>=0 and box["x"]+box["width"]<=390, "the little window fits on the phone")
  page.locator('#pop [data-fr="win"]').tap()
  settle()
  print("  phone: texts %.1f times larger" % (onscreen()["k"]/small))
  ok(onscreen()["k"]>1.5*small, "phone: texts at least 1.5 times as large")
  page.locator("#bInit").tap()
  settle()
  page.locator("#bGrp").tap()
  page.wait_for_timeout(150)
  sheet = page.locator("#side").bounding_box()
  spot = onscreen()
  ok(sheet["y"]>300 and spot["y"]+spot["h"]<=sheet["y"], "phone: the figure stays visible above the panel")
  page.locator('#pane [data-bp="0"]').tap()
  page.wait_for_timeout(150)
  ok(onscreen()["k"]>0.45, "phone: the two blocks are brought close enough to touch a wire")
  page.touchscreen.tap(*spot_on("dma_wd_dat"))
  page.wait_for_timeout(150)
  ok(go()=="20 本をまとめる", "phone: a touched wire is taken out")
  page.touchscreen.tap(*spot_on("dma_wd_dat"))
  page.wait_for_timeout(150)
  page.locator('#pane [data-bc][data-c="#7c3aed"]').tap()
  page.locator('#pane [data-bd="ok"]').tap()
  settle()
  ok(joint()==[{"c": "bus", "n": 21, "s": "#7c3aed"}] and not page.locator("#side").is_visible(), "phone: bundled and coloured")
  ok(errors==[], "no script errors on the phone "+str(errors))
  # viewer without data
  page = browser.new_page()
  page.goto("file://"+os.path.join(ROOT, "dist", "rtlsch_viewer.html"))
  page.wait_for_function("()=>!document.getElementById('drop').classList.contains('off')", timeout=20000)
  ok(True, "empty viewer asks for data")
  browser.close()
print("test_ui: %d passed, %d failed (%s)" % (passed, failed, TMP))
sys.exit(1 if failed else 0)
