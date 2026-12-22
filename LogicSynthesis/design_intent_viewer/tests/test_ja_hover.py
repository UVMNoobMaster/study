"""Japanese hover explanations (statements, block diagrams, time chart), scope label placement and the SDC
clock highlight from the time chart."""

import os
import re
import subprocess
import sys

import pytest

from conftest import DEMO, ROOT

SDC_DEMO = os.path.join(ROOT, 'examples', 'sdc_demo')
JA = re.compile('[ぁ-んァ-ン一-龥]')


def has_ja( text ):
  return bool(JA.search(text or ''))


def english_sentence( text ):
  """True when a run of three plain English words is left (identifiers / paths / numbers are ignored)."""
  plain = re.sub(r'\S*[/:_.\[\]{}<>=@$-]\S*', '', text)
  return re.search(r'\b[A-Za-z]{3,} [a-z]{3,} [a-z]{3,}\b', plain) is not None


@pytest.fixture(scope='module')
def upf_session():
  from intentview.session import Session, SessionConfig
  cwd = os.getcwd()
  os.chdir(DEMO)
  try:
    s = Session(SessionConfig.load('upfview_lp_demo.json'))
    s.load()
  finally:
    os.chdir(cwd)
  return s


@pytest.fixture(scope='module')
def sdc_session():
  from intentview.sdc.session import SdcConfig, SdcSession
  cwd = os.getcwd()
  os.chdir(SDC_DEMO)
  try:
    s = SdcSession(SdcConfig.load('sdcview.json')).load()
  finally:
    os.chdir(cwd)
  return s


# ----- scope labels ------------------------------------------------------------------------------------------
def _boxes( geo ):
  """(kind, name, x0, x1, y0, y1) of the texts outside module boxes and of the cells (ISO / LS / tags)."""
  from intentview.schematic.layout import LABEL_CHAR_W, STUB_CHAR_W, pin_text, scope_label_anchor  # noqa: F401
  out = []
  for n in geo.nodes.values():
    if( n.kind in ('scope_in', 'scope_out') ):
      x, y, align = scope_label_anchor(n)
      w = len(n.title) * LABEL_CHAR_W * 0.92
      x0, x1 = (x - w, x) if align=='right' else (x, x + w)
      out.append(('scope', n.title, x0, x1, y - 5, y + 5))
  for s in geo.stubs:
    w = len(s.label) * STUB_CHAR_W * 0.92
    if( s.side=='out' ):
      out.append(('stub', s.label, s.x2 + 3, s.x2 + 3 + w, s.y1 - 5, s.y1 + 5))
    else:
      out.append(('stub', s.label, s.x1 - 3 - w, s.x1 - 3, s.y1 - 5, s.y1 + 5))
  for dg in geo.decos:
    out.append(('cell', '%s %s/%s' % (dg.deco.label, dg.deco.node, dg.deco.pin), dg.x, dg.x + dg.w, dg.y, dg.y + dg.h))
  return out


def _overlap( a, b, pad=0.5 ):
  return min(a[3], b[3]) - max(a[2], b[2])>pad and min(a[5], b[5]) - max(a[4], b[4])>pad


def _check_labels( geo, where ):
  boxes = _boxes(geo)
  texts = [b for b in boxes if b[0]!='cell']
  cells = [b for b in boxes if b[0]=='cell']
  for i, a in enumerate(texts):
    for b in texts[i + 1:] + cells:
      assert not _overlap(a, b), '%s: %s %r overlaps %s %r' % (where, a[0], a[1], b[0], b[1])
  for s in geo.stubs:          # a stub line never runs under a cell
    for c in cells:
      assert not (min(max(s.x1, s.x2), c[3]) - max(min(s.x1, s.x2), c[2])>3.0 and c[4]<s.y1<c[5]), \
          '%s: stub %s under %s' % (where, s.label, c[1])
  for w in geo.wires:          # no wire crosses a scope port name or a stub label
    for (x1, y1), (x2, y2) in w.segments:
      seg = ('wire', w.net, min(x1, x2), max(x1, x2), min(y1, y2), max(y1, y2))
      for t in texts:
        if( t[0]=='stub' and t[1] in (w.net, w.net.split('/')[-1]) ):
          continue
        assert not _overlap(seg, t, pad=0.2), '%s: wire %s crosses %s %r' % (where, w.net, t[0], t[1])


def test_scope_labels_do_not_overlap( pi, network, design, sdc_session ):
  from intentview.power.cells import plan_cells
  from intentview.schematic.build import ScopeView
  plan = plan_cells(pi, network, design)
  for path in ('', 'u_pmu', 'u_dsp_core', 'u_cpu_core', 'u_out_mux'):
    geo = ScopeView(design, plan, path, pi, network).geometry()
    _check_labels(geo, 'upf %s' % (path or 'top'))
  for path in sdc_session.scope_paths() + ['u_rx_if', 'u_sync2', 'u_clkdiv', 'u_slow_ctrl']:
    _check_labels(sdc_session.scope_geometry(path), 'sdc %s' % (path or 'top'))


def test_scope_port_names_are_outside_the_frame( pi, network, design ):
  from intentview.power.cells import plan_cells
  from intentview.schematic.build import ScopeView
  from intentview.schematic.layout import scope_label_anchor
  geo = ScopeView(design, plan_cells(pi, network, design), 'u_dsp_core', pi, network).geometry()
  fx, fy, fw, fh = geo.frame
  for n in geo.nodes.values():
    if( n.kind=='scope_in' ):
      x, y, align = scope_label_anchor(n)
      assert align=='right' and x<=fx, n.title
    elif( n.kind=='scope_out' ):
      x, y, align = scope_label_anchor(n)
      assert align=='left' and x>=fx + fw, n.title
  # the level shifters drawn inside the frame come before the stubs of the leaf module
  ls_end = {dg.deco.pin: dg.x + dg.w for dg in geo.decos if dg.deco.kind=='LS' and dg.deco.side=='out'}
  for s in geo.stubs:
    if( s.side=='out' and s.label in ls_end ):
      assert s.x1>=ls_end[s.label] - 0.5, s.label


# ----- block diagram tooltips -----------------------------------------------------------------------------------
def test_isolation_and_level_shifter_tooltips( pi, network, design ):
  from intentview.ja import schematic as tips
  from intentview.power.cells import plan_cells
  from intentview.schematic.build import ScopeView
  geo = ScopeView(design, plan_cells(pi, network, design), '', pi, network).geometry()
  iso = next(dg.deco for dg in geo.decos if dg.deco.kind=='ISO' and dg.deco.pin=='cpu_data')
  tip = tips.deco_tip(iso, {'iso:' + iso.meta.strategy: 'ACTIVE'})
  for word in ('isolation セル', 'set_isolation ISO_CPU', 'cpu_data を 0 に固定し', 'u_pmu/isolate_CPU_CORE が 1 (high)',
               '置き場所: parent', 'カーソルの時刻: 有効 (固定中)', 'ダブルクリック'):
    assert word in tip, word
  assert 'カーソルの時刻: 無効' in tips.deco_tip(iso, {'iso:' + iso.meta.strategy: 'INACTIVE'})
  irq = next(dg.deco for dg in geo.decos if dg.deco.kind=='ISO' and dg.deco.pin=='cpu_irq_n')
  assert 'cpu_irq_n を 1 に固定し' in tips.deco_tip(irq) and 'このポートで負けた方針: ISO_CPU' in tips.deco_tip(irq)
  ls = next(dg.deco for dg in geo.decos if dg.deco.kind=='LS' and dg.deco.pin=='clk')
  tip = tips.deco_tip(ls)
  assert 'レベルシフタ' in tip and '0.90V → 0.72V' in tip and 'high_to_low' in tip
  # the pin label next to the cell names it too
  node = geo.nodes[iso.node]
  pin = next(p for p in node.outputs if p.name=='cpu_data')
  assert 'isolation セル ISO_CPU: 電源断のあいだ 0 に固定します' in tips.pin_tip(node, pin, 'out', [iso])


def _svg_titles( svg ):
  import html
  return [html.unescape(t) for t in re.findall(r'<title>(.*?)</title>', svg, re.S)]


def test_svg_titles_are_japanese( upf_session, sdc_session ):
  from intentview.render.svg import render_schematic_svg, render_timeline_svg
  s = upf_session
  t = 1150000
  geos = [s.scope_geometry(p) for p in ('', 'u_pmu', 'u_dsp_core')] + [s.power_network_geometry()]
  for geo in geos:
    titles = _svg_titles(render_schematic_svg(geo, s.colors, s.state_at(t)))
    assert len(titles)>10
    assert all(has_ja(x) for x in titles if x.strip()), [x for x in titles if not has_ja(x)][:5]
  for p in sdc_session.scope_paths():
    titles = _svg_titles(render_schematic_svg(sdc_session.scope_geometry(p), {}, {}))
    assert all(has_ja(x) for x in titles if x.strip()), [x for x in titles if not has_ja(x)][:5]
  tl = render_timeline_svg(s.analysis, s.fmt_time)
  assert '電源ドメイン PD_CPU の電源状態' in tl and 'PD_CPU: OFF (' in tl and 'エラー PST_ILLEGAL' in tl


def test_static_outputs_drop_gui_actions( upf_session, tmp_path ):
  """SVG files and draw.io have no double-click actions: those lines are left out; the HTML report keeps the
  double-click to the statement (it opens it in the statements section)."""
  import xml.etree.ElementTree as ET
  from intentview.render.drawio import export_drawio
  from intentview.render.svg import render_schematic_svg
  s = upf_session
  geo = s.scope_geometry('')
  static = ' '.join(_svg_titles(render_schematic_svg(geo, s.colors, s.state_at(1150000))))
  assert 'isolation セル' in static and 'クリック' not in static
  html = _svg_titles(render_schematic_svg(geo, s.colors, None, None, True, hints='html'))
  iso = [t for t in html if t.startswith('isolation セル')]
  assert iso and all('ダブルクリック: UPF の記述へ' in t for t in iso)
  assert not any('中の階層を開く' in t for t in html)
  out = tmp_path / 'x.drawio'
  export_drawio([('top', geo), ('pnet', s.power_network_geometry())], s.colors, str(out))
  root = ET.parse(str(out)).getroot()
  objs = list(root.iter('object'))
  assert len(objs)>100 and all(o.get('id') and o.find('mxCell') is not None for o in objs)
  tips = [o.get('tooltip') for o in objs]
  assert any(t.startswith('isolation セル (UPF の set_isolation ISO_CPU') and '<br>' in t for t in tips)
  assert not any('クリック' in t for t in tips)
  cell = next(o for o in objs if (o.get('tooltip') or '').startswith('isolation セル')).find('mxCell')
  assert cell.get('vertex')=='1' and cell.get('id') is None      # the id is on the <object>


def test_qt_free_tips_for_timeline_rows( sdc_session ):
  from intentview.ja.timeline import track_tip
  tk = sdc_session.analysis.tracks['sdc:CLK_DIV2']
  assert 'クリック' in track_tip(tk) and 'クリック' not in track_tip(tk, gui=False)


# ----- statement tooltips --------------------------------------------------------------------------------------
def _check_statements( rep, where ):
  from intentview.ja.reasons import reason_ja
  from intentview.ja.statements import statement_tip
  n = 0
  for st in rep.sm.stmts:
    tip = statement_tip(rep, st.sid)
    assert has_ja(tip), (where, st.line)
    n += 1
    for r in rep.effects[st.sid].reasons:
      ja = reason_ja(r)
      assert not english_sentence(ja), '%s line %d: %s -> %s' % (where, st.line, r, ja)
  return n


def test_statement_tips_upf_and_sdc( upf_session, sdc_session ):
  from intentview.ja.statements import statement_tip
  rep = upf_session.effect()
  assert _check_statements(rep, 'upf')>40
  sid = next(st.sid for st in rep.sm.stmts if st.name=='set_isolation' and 'ISO_CPU ' in rep.text(st.sid))
  tip = statement_tip(rep, sid)
  for word in ('set_isolation ISO_CPU', '一部上書き', 'この記述がすること', '指定の意味', '-clamp_value 0',
               '電源断のときに固定する値', '状態の理由', 'ISO_CPU_IRQ による'):
    assert word in tip, word
  srep = sdc_session.effect()
  assert _check_statements(srep, 'sdc')>20
  sid = next(st.sid for st in srep.sm.stmts if st.name=='create_clock')
  tip = statement_tip(srep, sid)
  assert 'クロックを定義します' in tip and '-period' in tip and 'ポート clk_sys' in tip


def in_page( text, html ):
  """Text in the page, as it is or as JSON escapes (the report data is embedded as JSON)."""
  import json
  return text in html or json.dumps(text)[1:-1] in html


def test_html_report_has_hover_explanations( tmp_path ):
  out = tmp_path / 'r.html'
  env = dict(os.environ, PYTHONPATH=ROOT)
  subprocess.run([sys.executable, '-m', 'intentview', 'upf', 'report', '-c', 'upfview_lp_demo.json', '-o', str(out)],
                 cwd=DEMO, env=env, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
  html = out.read_text()
  assert '"tj"' in html and "getElementById('jtip')" in html and '#jtip{' in html
  assert in_page('isolation (分離) の方針を定義します', html)
  assert 'マウスを合わせると' in html
  assert "data-nav='iso|PD_CPU:ISO_CPU'" in html and "querySelectorAll('svg [data-nav]')" in html
  out2 = tmp_path / 's.html'
  subprocess.run([sys.executable, '-m', 'intentview', 'sdc', 'report', '-c', 'sdcview.json', '-o', str(out2)],
                 cwd=SDC_DEMO, env=env, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
  html = out2.read_text()
  assert '"tj"' in html and in_page('クロックを定義します', html)


# ----- GUI -----------------------------------------------------------------------------------------------------
@pytest.fixture(scope='module')
def qapp():
  pytest.importorskip('PySide6')
  os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
  from PySide6.QtWidgets import QApplication
  return QApplication.instance() or QApplication([])


@pytest.fixture(scope='module')
def sdc_window( qapp ):
  from intentview.gui.sdc_app import SdcMainWindow
  from intentview.sdc.session import SdcConfig
  cwd = os.getcwd()
  os.chdir(SDC_DEMO)
  try:
    w = SdcMainWindow()
    w.resize(1500, 980)
    w.show()
    w.load_config(SdcConfig.load('sdcview.json'), sync=True)
    qapp.processEvents()
  finally:
    os.chdir(cwd)
  yield w
  w.close()


def _click_row( qapp, tl, key, x=40 ):
  from PySide6.QtCore import QEvent, QPointF, Qt
  from PySide6.QtGui import QMouseEvent
  from intentview.gui.timeline import ROW_H
  row = tl.rows.index[key]
  pos = QPointF(x, row * ROW_H + ROW_H / 2)
  ev = QMouseEvent(QEvent.MouseButtonPress, pos, tl.canvas.mapToGlobal(pos.toPoint()), Qt.LeftButton, Qt.LeftButton,
                   Qt.NoModifier)
  tl.canvas.mousePressEvent(ev)
  qapp.processEvents()


def test_timeline_clock_click_highlights_the_sdc_clock( qapp, sdc_window ):
  from PySide6.QtCore import Qt
  w = sdc_window
  w.show_scope('')
  qapp.processEvents()
  _click_row(qapp, w.timeline, 'sdc:CLK_DIV2')
  e = w.src.rep.effects[w.src.sel_sid]
  assert e.nav==('clock', 'CLK_DIV2') and w.src.rep.stmt(e.sid).name=='create_generated_clock'
  assert w.tree.currentItem().data(0, Qt.UserRole)==('clock', 'CLK_DIV2')
  assert w.timeline.highlight=={'sdc:CLK_DIV2', 'wave:CLK_DIV2'}
  thick = [i.wire.net for i in w.schematic.wire_items if i.pen().widthF()>i.width + 1]
  assert thick==['clk_div2']
  assert any(c=='CLK_DIV2' and it.pen().widthF()>2 for c, it, _ in w.schematic.clock_items)
  assert 'CLK_DIV2' in w.status.text()
  # the measured clock row (waveform plot area) does the same for its clock
  _click_row(qapp, w.timeline, 'wave:CLK_SYS', x=600)
  assert w.src.rep.effects[w.src.sel_sid].nav==('clock', 'CLK_SYS')
  assert [i.wire.net for i in w.schematic.wire_items if i.pen().widthF()>i.width + 1]==['clk_sys']
  # selecting another kind of statement clears the clock highlight
  sid = next(x.sid for x in w.src.rep.effects if x.nav and x.nav[0]=='exception')
  w.src.select(sid)
  qapp.processEvents()
  assert w.timeline.highlight==set()
  assert not [i for i in w.schematic.wire_items if i.pen().widthF()>i.width + 1]
  # and a create_clock statement highlights its clock in the time chart
  w.src.select(w._clock_statement('CLK_EXT'))
  qapp.processEvents()
  assert w.timeline.highlight=={'sdc:CLK_EXT', 'wave:CLK_EXT'}


def test_qt_tooltips_follow_the_cursor_time( qapp ):
  from intentview.gui.app import MainWindow
  from intentview.session import SessionConfig
  cwd = os.getcwd()
  os.chdir(DEMO)
  try:
    w = MainWindow()
    w.resize(1500, 980)
    w.show()
    w.load_config(SessionConfig.load('upfview_lp_demo.json'), sync=True)
    qapp.processEvents()
  finally:
    os.chdir(cwd)
  try:
    w.show_scope('')
    item = next(it for it, key in w.schematic.upf_items.items() if key==('iso', 'PD_CPU:ISO_CPU'))
    w.set_time(1150000)
    assert 'カーソルの時刻: 有効 (固定中)' in item.toolTip()
    w.set_time(100000)
    assert 'カーソルの時刻: 無効' in item.toolTip()
    assert all(has_ja(it.toolTip()) for it in w.schematic.scene().items() if it.toolTip())
    tip = w.upf_src._tip_for_line(63)
    assert 'set_isolation ISO_CPU' in tip and 'この記述がすること' in tip
    assert w.upf_src._tip_for_line(61) is None          # a comment line has no explanation
    assert '電源ドメイン PD_CPU' in w.timeline.label_tips['domain:PD_CPU']
  finally:
    w.close()
