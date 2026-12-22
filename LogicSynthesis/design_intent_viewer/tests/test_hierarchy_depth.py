"""Block diagram hierarchy depth: boxes drawn open with the next level inside (UPF and SDC), the layout rules of
nested boxes, the GUI's depth controls (- / + / all / one, + / - on a box, right-click menu), and --depth of the
command line / HTML report."""

import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

import pytest

from conftest import DEMO, ROOT

DEEP_SV = os.path.join(ROOT, 'tests', 'data', 'deep_hier.sv')
SDC_DEMO = os.path.join(ROOT, 'examples', 'sdc_demo')


@pytest.fixture(scope='module')
def deep():
  from intentview.design import load_design
  return load_design([DEEP_SV], backend='builtin')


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


def _view( db, path, exp, plan=None ):
  from intentview.schematic.build import ScopeView
  return ScopeView(db, plan, path, None, None, True, exp).geometry()


# ----- layout rules of nested boxes -----------------------------------------------------------------------------
def _overlap( a, b, pad=0.5 ):
  """a, b = (x0, x1, y0, y1)"""
  return min(a[1], b[1]) - max(a[0], b[0])>pad and min(a[3], b[3]) - max(a[2], b[2])>pad


def _inside( r, box, tol=0.6 ):
  return r[0]>=box[0] - tol and r[1]<=box[1] + tol and r[2]>=box[2] - tol and r[3]<=box[3] + tol


def _belongs( n, path ):
  """Is node n drawn inside the open box of instance path?"""
  pre = path + '/'
  if( n.kind in ('port_in', 'port_out') ):
    return n.meta.get('path')==path or n.meta.get('path', '').startswith(pre)
  if( n.kind=='inst' ):
    return n.meta.get('path', '').startswith(pre)
  if( n.kind in ('upf_in', 'upf_out') ):
    return n.id.split(':', 1)[1].startswith(pre)
  return False


def _texts( geo ):
  """(what, x0, x1, y0, y1) of the names drawn outside module boxes: scope ports, edge ports, stubs."""
  from intentview.schematic.layout import (LABEL_CHAR_W, PIN_PITCH, STUB_CHAR_W, pin_text, scope_label_anchor,
                                           text_width)
  out = []
  for n in geo.nodes.values():
    if( n.kind in ('scope_in', 'scope_out') ):
      x, y, align = scope_label_anchor(n)
      w = len(n.title) * LABEL_CHAR_W * 0.92
      out.append(('scope %s' % n.title,) + ((x - w, x) if align=='right' else (x, x + w)) + (y - 5, y + 5))
    elif( n.kind in ('port_in', 'port_out') ):
      pin = (n.outputs or n.inputs)[0]
      w = text_width(pin_text(pin)) * 0.92
      y = n.y + PIN_PITCH / 2.0
      if( n.kind=='port_in' ):
        x = n.x + 6 + n.in_deco * 28
        out.append(('port %s' % n.id, x, x + w, y - 5, y + 5))
      else:
        x = n.x + n.w - 6 - n.out_deco * 28
        out.append(('port %s' % n.id, x - w, x, y - 5, y + 5))
  for s in geo.stubs:
    w = len(s.label) * STUB_CHAR_W * 0.92
    if( s.side=='out' ):
      out.append(('stub %s' % s.label, s.x2 + 3, s.x2 + 3 + w, s.y1 - 5, s.y1 + 5))
    else:
      out.append(('stub %s' % s.label, s.x1 - 3 - w, s.x1 - 3, s.y1 - 5, s.y1 + 5))
  return out


def check_nested( geo, where='' ):
  """Everything a drawing with open boxes must keep."""
  from intentview.schematic.layout import HEADER, PIN_PITCH, open_boxes
  # 1. wires are horizontal / vertical, horizontal pieces of different nets never lie on each other (except the
  #    nets that run into one bundle pin, e.g. separate AXI ports of the scope into the AXI pin of a child)
  ends = {}
  for w in geo.wires:
    ends[w.net] = set([tuple(w.meta['driver'])] if w.meta.get('driver') else []) | set(map(tuple, w.meta.get('loads', [])))
  horiz = []
  for w in geo.wires:
    for (x1, y1), (x2, y2) in w.segments:
      assert abs(x1 - x2)<1e-6 or abs(y1 - y2)<1e-6, '%s: slanted wire %s' % (where, w.net)
      if( abs(y1 - y2)<1e-6 and abs(x1 - x2)>1e-6 ):
        horiz.append((round(y1, 1), min(x1, x2), max(x1, x2), w.net))
  horiz.sort()
  for i, a in enumerate(horiz):
    for b in horiz[i + 1:]:
      if( b[0]!=a[0] ):
        break
      if( a[3]!=b[3] and not (ends[a[3]] & ends[b[3]]) ):
        assert min(a[2], b[2]) - max(a[1], b[1])<=0.5, '%s: %s and %s overlap at y=%s' % (where, a[3], b[3], a[0])
  boxes = open_boxes(geo)
  for b in boxes:
    path = b.meta['path']
    pre = path + '/'
    content = (b.x, b.x + b.w, b.y + HEADER, b.y + b.h)
    inner = [n for n in geo.nodes.values() if _belongs(n, path)]
    assert inner, '%s: open box %s is empty' % (where, path)
    # 2. the inside stays inside the box, below its title band (module boxes with their halo)
    for n in inner:
      halo = 6 if n.kind=='inst' else 0
      assert _inside((n.x - halo, n.x + n.w + halo, n.y - halo, n.y + n.h + halo), content), \
          '%s: %s sticks out of %s' % (where, n.id, path)
    # 3. edge ports touch the box edges and sit at the box pins
    ports = [n for n in inner if n.kind in ('port_in', 'port_out') and n.meta.get('path')==path]
    pins = set((side, p.name) for side, lst in (('in', b.inputs), ('out', b.outputs)) for p in lst)
    names = set(('in' if n.kind=='port_in' else 'out', (n.outputs or n.inputs)[0].name) for n in ports)
    assert pins==names, '%s: pins of %s %s != edge ports %s' % (where, path, sorted(pins), sorted(names))
    for n in ports:
      pin = (n.outputs or n.inputs)[0]
      if( n.kind=='port_in' ):
        assert abs(n.x - b.x)<0.01, '%s: %s not on the left edge' % (where, n.id)
        pg = geo.pins[(b.id, pin.name, 'in')]
      else:
        assert abs(n.x + n.w - b.x - b.w)<0.01, '%s: %s not on the right edge' % (where, n.id)
        pg = geo.pins[(b.id, pin.name, 'out')]
      assert abs(pg.y - (n.y + PIN_PITCH / 2.0))<0.01, '%s: box pin %s not at its edge port' % (where, pin.name)
    # 4. wires: the inside ones stay inside, the others never enter the box; nothing crosses the title band
    band = (b.x + 0.5, b.x + b.w - 0.5, b.y + 0.5, b.y + HEADER - 0.5)
    interior = (b.x + 0.5, b.x + b.w - 0.5, b.y + 0.5, b.y + b.h - 0.5)
    for w in geo.wires:
      mine = w.net.startswith(pre)
      for (x1, y1), (x2, y2) in w.segments:
        seg = (min(x1, x2), max(x1, x2), min(y1, y2), max(y1, y2))
        if( mine ):
          assert _inside(seg, content), '%s: wire %s leaves %s' % (where, w.net, path)
        else:
          assert not _overlap(seg, interior, 0.0), '%s: wire %s runs through %s' % (where, w.net, path)
        assert not _overlap(seg, band, 0.0), '%s: wire %s crosses the title of %s' % (where, w.net, path)
    for s in geo.stubs:
      if( s.net.startswith(pre) ):
        assert _inside((min(s.x1, s.x2), max(s.x1, s.x2), s.y1, s.y2), content), '%s: stub %s' % (where, s.net)
    for d in geo.decos:
      owner = geo.nodes.get(d.deco.node)
      if( owner is not None and _belongs(owner, path) ):
        assert _inside((d.x, d.x + d.w, d.y, d.y + d.h), content), '%s: cell %s' % (where, d.deco.label)
      if( owner is not None and owner.kind=='port_in' ):      # cells of an edge port: between the edge and the name
        assert owner.x - 0.01<=d.x and d.x + d.w<=owner.x + 6 + owner.in_deco * 28 + 0.01, '%s: cell %s' % (where, d.deco.label)
      elif( owner is not None and owner.kind=='port_out' ):
        assert owner.x + owner.w - 6 - owner.out_deco * 28 - 0.01<=d.x and d.x + d.w<=owner.x + owner.w + 0.01, \
            '%s: cell %s' % (where, d.deco.label)
  # 5. module boxes (with halos) of different branches never overlap
  insts = [n for n in geo.nodes.values() if n.kind=='inst']
  for i, a in enumerate(insts):
    for c in insts[i + 1:]:
      pa = a.meta['path']
      pc = c.meta['path']
      related = pc.startswith(pa + '/') or pa.startswith(pc + '/')
      if( not related ):
        ra = (a.x - 6, a.x + a.w + 6, a.y - 6, a.y + a.h + 6)
        rc = (c.x - 6, c.x + c.w + 6, c.y - 6, c.y + c.h + 6)
        assert not _overlap(ra, rc), '%s: %s overlaps %s' % (where, pa, pc)
  # 6. names: never on each other, never under a cell, no wire through them
  texts = _texts(geo)
  cells = [(d.x, d.x + d.w, d.y, d.y + d.h) for d in geo.decos]
  for i, t in enumerate(texts):
    for u in texts[i + 1:]:
      assert not _overlap(t[1:], u[1:]), '%s: %s overlaps %s' % (where, t[0], u[0])
    for c in cells:
      assert not _overlap(t[1:], c), '%s: %s under a cell' % (where, t[0])
    for w in geo.wires:
      for (x1, y1), (x2, y2) in w.segments:
        seg = (min(x1, x2), max(x1, x2), min(y1, y2), max(y1, y2))
        own_stub = t[0].startswith('stub') and t[0][5:] in (w.net.split('/')[-1], w.net)
        if( not own_stub ):
          assert not _overlap(seg, t[1:], 0.2), '%s: wire %s crosses %s' % (where, w.net, t[0])
  return boxes


# ----- expansion -----------------------------------------------------------------------------------------------
def test_expansion_rules( deep ):
  from intentview.schematic.build import Expansion, max_depth, open_paths, visible_instances
  e = Expansion(2, opened=['a/b/c'], closed=['a/x', 'a/b/c'])
  assert e.is_open('a', 1) and not e.is_open('a/b', 2) and e.is_open('a/b/c', 3)
  assert not e.is_open('a/x', 1)                     # closed wins over the depth
  assert 'a/b/c' not in e.closed                     # opened and closed never both
  assert e.key('a/b')==(2, ('a/b/c',), ())            # only the overrides below the scope count
  assert Expansion(1).is_default() and not Expansion(1, ['a']).is_default()
  top = deep.top
  assert max_depth(top)==4 and max_depth(deep.find('u_subsys'))==3
  assert max_depth(deep.find('u_subsys/u_cluster_0/u_axi_slave'))==1
  assert max_depth(deep.find('u_leaf'))==1             # nothing to open
  assert [visible_instances(top, Expansion(d)) for d in (1, 2, 3, 4, 5)]==[2, 5, 13, 15, 15]
  assert visible_instances(top, Expansion(1, ['u_subsys']))==5
  # the black box and the leaves are not opened, the generate instance is a child of the cluster
  assert open_paths(deep.find('u_subsys'))==['u_subsys', 'u_subsys/u_cluster_1', 'u_subsys/u_cluster_1/u_axi_slave',
                                              'u_subsys/u_cluster_0', 'u_subsys/u_cluster_0/u_axi_slave']


def test_depth_one_is_the_one_level_view( deep, upf_session ):
  from intentview.render.svg import render_schematic_svg
  from intentview.schematic.build import Expansion
  for path in ('', 'u_subsys', 'u_subsys/u_cluster_0'):
    a = render_schematic_svg(_view(deep, path, None), {})
    b = render_schematic_svg(_view(deep, path, Expansion(1)), {})
    assert a==b
  s = upf_session
  assert s.scope_geometry('', Expansion(1)) is s.scope_geometry('')       # same cached diagram


def test_nested_layout_deep_design( deep ):
  from intentview.schematic.build import Expansion
  for path in ('', 'u_subsys', 'u_subsys/u_cluster_1'):
    for d in (1, 2, 3, 4):
      boxes = check_nested(_view(deep, path, Expansion(d)), '%s depth %d' % (path or 'top', d))
      assert (len(boxes)==0)==(d==1)
  geo = _view(deep, '', Expansion(4))
  opened = sorted(n.meta['path'] for n in geo.nodes.values() if n.inner is not None)
  assert opened==['u_subsys', 'u_subsys/u_cluster_0', 'u_subsys/u_cluster_0/u_axi_slave', 'u_subsys/u_cluster_1',
                  'u_subsys/u_cluster_1/u_axi_slave']
  nests = {n.meta['path']: n.meta['nest'] for n in geo.nodes.values() if n.kind=='inst'}
  assert nests['u_subsys']==0 and nests['u_subsys/u_cluster_0']==1 and nests['u_subsys/u_cluster_0/u_axi_slave/u_leaf']==3
  # per-box overrides: one cluster open below a closed subsys is not drawn; a closed box inside an open one is
  e = Expansion(2, opened=['u_subsys/u_cluster_1'], closed=['u_subsys/u_cluster_0'])
  geo = _view(deep, '', e)
  check_nested(geo, 'overrides')
  opened = sorted(n.meta['path'] for n in geo.nodes.values() if n.inner is not None)
  assert opened==['u_subsys', 'u_subsys/u_cluster_1']
  # ids and net names stay unique in the merged drawing
  assert len(set(w.net for w in geo.wires))==len(geo.wires)


def test_bundles_and_constants_at_box_edges( deep ):
  from intentview.schematic.build import Expansion
  geo = _view(deep, '', Expansion(2))
  box = geo.nodes['i:u_subsys']
  assert 'axi[AXI]' in [p.name for p in box.inputs]
  port = geo.nodes['pin:u_subsys/axi[AXI]']
  assert port.kind=='port_in' and len(port.outputs[0].meta['bundle'])==9
  # a bundle pin with a wire has no stubs (no names drawn over each other)
  assert not [s for s in geo.stubs if s.y1==geo.pins[('i:u_subsys', 'axi[AXI]', 'in')].y and s.x2<=box.x + 0.5]
  # constants on one bundle pin share one stub
  geo = _view(deep, 'u_subsys', None)
  stubs = [s for s in geo.stubs if s.net.startswith('const:u_subsys/u_cluster_1.')]
  assert len(stubs)==1 and stubs[0].label=="32'h0 +2" and stubs[0].more==["1'b0", "1'b1"]
  from intentview.ja.schematic import stub_tip
  assert "32'h0, 1'b0, 1'b1" in stub_tip(stubs[0]) and '3 本' in stub_tip(stubs[0])


def test_upf_cells_move_to_the_box_edge( deep ):
  """Isolation cells (-location self) of a switched domain: on the box pins when closed, inside the box next to the
  edge ports when the box is open; the title band carries the domain state."""
  from intentview.power.cells import plan_cells
  from intentview.power.supply import SupplyNetwork
  from intentview.render.svg import render_schematic_svg
  from intentview.schematic.build import Expansion, ScopeView
  from intentview.upf.builder import load_upf
  pi = load_upf(os.path.join(ROOT, 'tests', 'data', 'deep_hier.upf'), backend='mini')
  net = SupplyNetwork(pi)
  plan = plan_cells(pi, net, deep)
  geos = [ScopeView(deep, plan, '', pi, net, True, Expansion(d)).geometry() for d in (1, 2, 3)]
  for d, geo in zip((1, 2, 3), geos):
    check_nested(geo, 'upf depth %d' % d)
  closed = sorted((d.deco.node, d.deco.pin) for d in geos[0].decos if d.deco.kind=='ISO')
  assert len(closed)==7 and set(n for n, _ in closed)=={'i:u_subsys'}
  opened = sorted((d.deco.node, d.deco.pin) for d in geos[1].decos if d.deco.kind=='ISO')
  assert len(opened)==7 and not [n for n, _ in opened if n=='i:u_subsys']
  assert ('pout:u_subsys/dout', 'dout') in opened and opened.count(('pin:u_subsys/axi[AXI]', 'axi[AXI]'))==4
  box = geos[1].nodes['i:u_subsys']
  assert [b.kind for b in box.meta['badges']]==['PSW'] and box.meta['domain']=='PD_SUB'
  svg = render_schematic_svg(geos[1], {}, {'domain:PD_SUB': 'OFF', 'iso:PD_SUB:ISO_SUB': 'ACTIVE'})
  assert re.search(r"data-hatch-domain='PD_SUB' visibility='visible'", svg)
  assert re.search(r"data-state-domain='PD_SUB'[^>]*>OFF<", svg)
  assert svg.count("data-iso='PD_SUB:ISO_SUB'")==7 and svg.count("fill='#FF8C1A'")==7


def test_nested_upf_and_sdc_samples( upf_session, sdc_session ):
  from intentview.schematic.build import Expansion
  geo = upf_session.scope_geometry('', Expansion(2))
  boxes = check_nested(geo, 'upf top')
  assert [b.meta['path'] for b in boxes]==['u_pmu']
  inner = [n.meta['path'] for n in geo.nodes.values() if n.kind=='inst' and n.meta['nest']==1]
  assert inner==['u_pmu/u_pwr_fsm_0', 'u_pmu/u_pwr_fsm_1']
  assert len(geo.decos)==14                           # the cells of the one-level view are all still there
  assert len(upf_session.scope_geometry('').decos)==14
  geo = sdc_session.scope_geometry('', Expansion(2))
  boxes = check_nested(geo, 'sdc top')
  assert [b.meta['path'] for b in boxes]==['u_core']
  # the CDC tag of u_core/rx_data moved from the box pin to its edge port inside the box
  tags = [(d.deco.node, d.deco.label) for d in geo.decos if d.deco.label=='CDC']
  assert ('pin:u_core/rx_data', 'CDC') in tags and ('i:u_core', 'CDC') not in tags
  # the SDC colours / tooltips of the inside: the clock net inside the box carries the clock colour
  clk = next(w for w in geo.wires if w.net=='u_core/clk')
  assert clk.meta['clocks']==['CLK_SYS'] and clk.meta['color']
  assert sdc_session.max_depth('')==2 and sdc_session.max_depth('u_core')==1


def test_open_box_tooltips( upf_session ):
  from intentview.ja.schematic import edge_port_tip, node_tip
  from intentview.render.svg import tip_for
  from intentview.schematic.build import Expansion
  geo = upf_session.scope_geometry('', Expansion(2))
  tip = node_tip(geo.nodes['i:u_pmu'])
  assert 'その場で展開して表示しています' in tip and 'クリック (左上の −): たたむ' in tip
  assert 'たたむ' not in tip_for(tip)                   # no GUI actions in SVG / HTML / draw.io
  tip = node_tip(upf_session.scope_geometry('').nodes['i:u_pmu'])
  assert 'クリック (左下の ＋)' in tip
  ptip = edge_port_tip(geo.nodes['pin:u_pmu/cpu_sleep_req'])
  assert ptip.startswith('u_pmu の入力ポート cpu_sleep_req') and '箱の縁の端子' in ptip


def test_svg_and_drawio_of_open_boxes( deep, upf_session, tmp_path ):
  from intentview.render.drawio import export_drawio
  from intentview.render.svg import render_schematic_svg
  from intentview.schematic.build import Expansion
  geo = upf_session.scope_geometry('', Expansion(2))
  svg = render_schematic_svg(geo, upf_session.colors, upf_session.state_at(0), None, True, hints='html')
  ET.fromstring(svg)
  assert svg.count("data-open='u_pmu'")==1
  # the state of the domain of an open box colours its title band (not the inside, the boxes there have their own)
  off = render_schematic_svg(geo, upf_session.colors, {'domain:PD_AON': 'OFF'})
  band = re.search(r"<rect [^>]*fill='([^']+)' stroke='none' data-domain='PD_AON'>", off)
  assert band and band.group(1)=='#D0D3D6'
  assert re.search(r"data-hatch-domain='PD_AON' visibility='visible'", off)
  # the open box is drawn before what is inside it (SVG paints in document order)
  assert svg.index("data-open='u_pmu'")<svg.index('PWR_FSM (u_pwr_fsm_0)')
  assert '>cpu_sleep_req<title>' in svg
  pages = [('deep', _view(deep, '', Expansion(4))), ('upf', geo)]
  out = tmp_path / 'nested.drawio'
  export_drawio(pages, upf_session.colors, str(out))
  root = ET.parse(str(out)).getroot()
  diagrams = root.findall('diagram')
  assert len(diagrams)==2
  labels = [o.get('label') for o in root.iter('object')] + [c.get('value') for c in root.iter('mxCell')]
  assert 'axi_slave (u_axi_slave)' in labels and 'cpu_sleep_req' in labels and 's_axi[AXI]' in labels


def _run( args, cwd ):
  env = dict(os.environ, PYTHONPATH=ROOT, QT_QPA_PLATFORM='offscreen')
  return subprocess.run([sys.executable, '-m', 'intentview'] + args, cwd=cwd, env=env, stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE, encoding='utf-8', errors='replace')


def test_cli_depth( tmp_path ):
  r = _run(['upf', 'report', '-c', 'upfview_lp_demo.json', '--depth', 'max', '-o', str(tmp_path / 'u.html'),
            '--drawio', str(tmp_path / 'u.drawio'), '--svg-dir', str(tmp_path / 'svg')], DEMO)
  assert r.returncode==0, r.stderr
  html = (tmp_path / 'u.html').read_text(encoding='utf-8')
  assert 'id="schdepth" data-depth="2"' in html and 'function schDepth' in html
  views = re.findall(r'<div class="view">(.*?)(?=<div class="view">|</section>)', html, flags=re.S)
  assert [v.count('class="dv"') for v in views]==[2, 1, 1]   # top: depth 1 and 2, u_pmu: 1, power network: 1
  assert "data-open='u_pmu'" in (tmp_path / 'svg' / 'LP_DEMO.svg').read_text(encoding='utf-8')
  assert 'PWR_FSM (u_pwr_fsm_0)' in (tmp_path / 'u.drawio').read_text(encoding='utf-8')
  r = _run(['sdc', 'report', '-c', 'sdcview.json', '--depth', '2', '-o', str(tmp_path / 's.html'), '--svg-dir',
            str(tmp_path / 'ssvg')], SDC_DEMO)
  assert r.returncode==0, r.stderr
  html = (tmp_path / 's.html').read_text(encoding='utf-8')
  assert 'id="schdepth" data-depth="2"' in html and html.count('class="dv"')==3
  assert "data-open='u_core'" in (tmp_path / 'ssvg' / 'top.svg').read_text(encoding='utf-8')
  # depth 1 (default): no depth switch, the classic one-level report
  r = _run(['sdc', 'report', '-c', 'sdcview.json', '-o', str(tmp_path / 's1.html')], SDC_DEMO)
  assert r.returncode==0 and 'id="schdepth"' not in (tmp_path / 's1.html').read_text(encoding='utf-8')
  r = _run(['upf', 'report', '-c', 'upfview_lp_demo.json', '--depth', '0', '-o', str(tmp_path / 'x.html')], DEMO)
  assert r.returncode==2 and 'depth' in r.stderr


# ----- GUI -----------------------------------------------------------------------------------------------------
@pytest.fixture(scope='module')
def qapp():
  pytest.importorskip('PySide6')
  os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
  from PySide6.QtWidgets import QApplication
  return QApplication.instance() or QApplication([])


def _window( qapp, cls, cfg, where ):
  cwd = os.getcwd()
  os.chdir(where)
  try:
    w = cls()
    w.resize(1500, 980)
    w.show()
    w.load_config(cfg, sync=True)
    qapp.processEvents()
  finally:
    os.chdir(cwd)
  return w


def _settle( qapp ):
  for _ in range(4):
    qapp.processEvents()


def test_gui_depth_controls_upf( qapp ):
  from intentview.gui.app import MainWindow
  from intentview.session import SessionConfig
  w = _window(qapp, MainWindow, SessionConfig.load(os.path.join(DEMO, 'upfview_lp_demo.json')), DEMO)
  try:
    pane = w.schematic_pane
    view = w.schematic
    assert pane.depth_label.text()=='深さ 1 / 2' and pane.act_depth_more.isEnabled()
    assert not pane.act_depth_less.isEnabled() and not pane.act_depth_one.isEnabled()
    assert set(view.toggle_items)=={'u_pmu'} and not view.toggle_items['u_pmu'].opened
    # + : u_pmu is drawn open, with its two state machines inside
    pane.act_depth_more.trigger()
    _settle(qapp)
    assert pane.depth_label.text()=='深さ 2 / 2' and not pane.act_depth_more.isEnabled()
    assert view.geo.nodes['i:u_pmu'].inner is not None and 'i:u_pmu/u_pwr_fsm_1' in view.geo.nodes
    assert view.toggle_items['u_pmu'].opened
    # the state of the domain colours the title band of the open box (u_pmu is in PD_AON)
    view.apply_state({'domain:PD_AON': 'OFF'})
    bands = [item for d, item in view.dom_rects if d=='PD_AON' and abs(item.rect().height() - 33.35)<0.5]
    assert bands and bands[0].brush().color().name().upper()=='#D0D3D6'
    assert any(d=='PD_AON' and h.isVisible() for d, h in view.dom_hatch)
    w.set_time(0)
    assert bands[0].brush().color().name().upper()=='#FFFFFF'
    # - of the box: it closes in place (same place on the screen), the depth stays
    before = view.anchor_of('u_pmu')
    view.toggleExpand.emit('u_pmu')
    _settle(qapp)
    assert pane.expansion.depth==2 and pane.expansion.closed==frozenset(['u_pmu'])
    assert pane.depth_label.text()=='深さ 2 / 2 *' and view.geo.nodes['i:u_pmu'].inner is None
    after = view.anchor_of('u_pmu')
    assert abs(before.x() - after.x())<=1 and abs(before.y() - after.y())<=1
    # back to one level, then + on the box opens just that box
    pane.act_depth_one.trigger()
    _settle(qapp)
    assert pane.expansion.is_default()
    view.toggleExpand.emit('u_pmu')
    _settle(qapp)
    assert pane.expansion.opened==frozenset(['u_pmu']) and view.geo.nodes['i:u_pmu'].inner is not None
    # right-click menu of the open box
    menu = view.node_menu(view.geo.nodes['i:u_pmu'])
    texts = [a.text() for a in menu.actions() if not a.isSeparator()]
    assert texts==['この箱をたたむ (中を隠す)', 'この中を下まですべて展開', 'このモジュールの階層へ移動 (ダブルクリック)']
    assert view.node_menu(view.geo.nodes['i:u_pmu/u_pwr_fsm_0']) is None       # a leaf: nothing to do
    # - : back to the one-level view (the opened box closes too)
    pane.act_depth_less.trigger()
    _settle(qapp)
    assert pane.expansion.is_default() and view.geo.nodes['i:u_pmu'].inner is None
    # real mouse clicks: + of the box opens it, - closes it, a double-click on the box opens its scope
    from PySide6.QtCore import QPointF, Qt
    from PySide6.QtTest import QTest

    def click_toggle():
      r = view.toggle_items['u_pmu'].rect()
      QTest.mouseClick(view.viewport(), Qt.LeftButton, Qt.NoModifier,
                       view.mapFromScene(QPointF(r.x() + r.width() / 2, r.y() + r.height() / 2)))
      _settle(qapp)
    view.set_zoom(1.0)
    node = view.geo.nodes['i:u_pmu']
    view.centerOn(QPointF(node.x + node.w / 2, node.y + node.h / 2))
    _settle(qapp)
    click_toggle()
    assert pane.expansion.opened==frozenset(['u_pmu']) and view.geo.nodes['i:u_pmu'].inner is not None
    click_toggle()
    assert pane.expansion.is_default() and view.geo.nodes['i:u_pmu'].inner is None
    node = view.geo.nodes['i:u_pmu']
    QTest.mouseDClick(view.viewport(), Qt.LeftButton, Qt.NoModifier, view.mapFromScene(QPointF(node.x + 60, node.y + 12)))
    _settle(qapp)
    assert w.view==('scope', 'u_pmu') and pane.depth_label.text()=='深さ 1 / 1'
    # no hierarchy in the power network
    w.show_power_network()
    _settle(qapp)
    assert pane.depth_label.text()=='-' and not pane.act_depth_more.isEnabled()
    w.show_scope('')
    _settle(qapp)
    # the menu of the main window has the same actions
    titles = [a.text() for m in w.menuBar().findChildren(type(menu)) for a in m.actions()]
    assert '1 階層深く (箱の中を描く)' in titles and '一番下まですべて展開' in titles
  finally:
    w.close()


def test_gui_depth_controls_sdc_and_size_limit( qapp, monkeypatch ):
  from intentview.gui.sdc_app import SdcMainWindow
  from intentview.schematic import build
  from intentview.sdc.session import SdcConfig
  w = _window(qapp, SdcMainWindow, SdcConfig.load(os.path.join(SDC_DEMO, 'sdcview.json')), SDC_DEMO)
  try:
    pane = w.schematic_pane
    view = w.schematic
    pane.act_depth_all.trigger()
    _settle(qapp)
    assert pane.expansion.depth==2 and view.geo.nodes['i:u_core'].inner is not None
    # highlighting a clock also finds the clock wires inside the open box
    assert view.highlight_clock('CLK_SYS', '#1E8E3E')
    thick = [i.wire.net for i in view.wire_items if i.pen().widthF()>i.width + 1]
    assert 'u_core/clk' in thick
    view.highlight_clock(None)
    # "open everything below" from the menu of a box
    pane.act_depth_one.trigger()
    _settle(qapp)
    view.expandBelow.emit('u_core')
    _settle(qapp)
    assert pane.expansion.opened==frozenset(['u_core']) and view.geo.nodes['i:u_core'].inner is not None
    # too many boxes: the deeper diagram is refused with a message in the status bar
    pane.act_depth_one.trigger()
    _settle(qapp)
    monkeypatch.setattr(build, 'MAX_BOXES', 5)
    assert not pane.depth_more()
    _settle(qapp)
    assert pane.expansion.is_default() and '多すぎる' in w.status.text()
    assert not pane.depth_all() or pane.expansion.depth==1
  finally:
    w.close()
