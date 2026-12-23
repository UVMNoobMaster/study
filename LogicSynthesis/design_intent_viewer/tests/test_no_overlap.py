"""Nothing in a block diagram is drawn on top of something else: wires and the dashed ends of unconnected nets
(stubs) of different nets, wires through module boxes, names on lines / cells / boxes / other names, the frame
title and what is inside the frame.  Every scope of both samples (leaf modules and black boxes included), the open
boxes of deeper diagrams, the power network and random hierarchical designs are checked.

Version 1.0.0 drew the scope of a leaf module (no submodules, e.g. u_cpu_core) with the input and output ports
next to each other, so their dashed lines and names were drawn on top of each other."""

import os
import random

import pytest

from conftest import DEMO, ROOT

SDC_DEMO = os.path.join(ROOT, 'examples', 'sdc_demo')
DEEP_SV = os.path.join(ROOT, 'tests', 'data', 'deep_hier.sv')


def _ov( a, b, pad=0.5 ):
  """a, b = (x0, x1, y0, y1)"""
  return min(a[1], b[1]) - max(a[0], b[0])>pad and min(a[3], b[3]) - max(a[2], b[2])>pad


def overlaps( geo, where='' ):
  """Everything drawn on top of something else (an empty list when the drawing is clean)."""
  from intentview.schematic.layout import (LABEL_CHAR_W, PIN_PITCH, STUB_CHAR_W, frame_label_width, pin_text,
                                           scope_label_anchor, text_width)
  out = []
  ends = {}
  segs = []
  for w in geo.wires:
    e = set([tuple(w.meta['driver'])] if w.meta.get('driver') else []) | set(map(tuple, w.meta.get('loads', [])))
    ends[w.net] = e
    for (x1, y1), (x2, y2) in w.segments:
      segs.append((w.net, 'wire', min(x1, x2), max(x1, x2), min(y1, y2), max(y1, y2)))
  for s in geo.stubs:
    segs.append((s.net, 'stub', min(s.x1, s.x2), max(s.x1, s.x2), s.y1, s.y2))
  # lines of different nets on top of each other (nets into one bundle pin share their last piece)
  for i, a in enumerate(segs):
    for b in segs[i + 1:]:
      if( a[0]==b[0] or (ends.get(a[0], set()) & ends.get(b[0], set())) ):
        continue
      if( abs(a[4] - a[5])<1e-6 and abs(b[4] - b[5])<1e-6 and abs(a[4] - b[4])<0.6 and
          min(a[3], b[3]) - max(a[2], b[2])>0.5 ):
        out.append('%s: %s %s / %s %s on top of each other at y=%.1f' % (where, a[1], a[0], b[1], b[0], a[4]))
      if( abs(a[2] - a[3])<1e-6 and abs(b[2] - b[3])<1e-6 and abs(a[2] - b[2])<0.6 and
          min(a[5], b[5]) - max(a[4], b[4])>0.5 ):
        out.append('%s: %s / %s on top of each other at x=%.1f' % (where, a[0], b[0], a[2]))
  # lines through module boxes and UPF tags (an open box only holds the lines of its inside)
  boxes = [(n.id, (n.x, n.x + n.w, n.y, n.y + n.h), n.inner is not None, n.meta.get('path', ''))
           for n in geo.nodes.values() if n.kind in ('inst', 'switch', 'domain', 'supply', 'upf_in', 'upf_out')]
  for bid, r, is_open, path in boxes:
    inner = (r[0] + 0.6, r[1] - 0.6, r[2] + 0.6, r[3] - 0.6)
    for s in segs:
      if( not (is_open and s[0].startswith(path + '/')) and _ov(s[2:], inner, 0.0) ):
        out.append('%s: %s %s runs through %s' % (where, s[1], s[0], bid))
  # names: scope ports (outside the frame), ports on the edges of open boxes, ends of unconnected nets
  texts = []
  for n in geo.nodes.values():
    if( n.kind in ('scope_in', 'scope_out') ):
      x, y, align = scope_label_anchor(n)
      w = len(n.title) * LABEL_CHAR_W * 0.92
      texts.append(('port %s' % n.title, None) + ((x - w, x) if align=='right' else (x, x + w)) + (y - 5, y + 5))
    elif( n.kind in ('port_in', 'port_out') ):
      pin = (n.outputs or n.inputs)[0]
      w = text_width(pin_text(pin)) * 0.92
      y = n.y + PIN_PITCH / 2.0
      x = n.x + 6 + n.in_deco * 28 if n.kind=='port_in' else n.x + n.w - 6 - n.out_deco * 28 - w
      texts.append(('edge port %s' % n.id, None, x, x + w, y - 5, y + 5))
  for s in geo.stubs:
    w = len(s.label) * STUB_CHAR_W * 0.92
    x = s.x2 + 3 if s.side=='out' else s.x1 - 3 - w
    texts.append(('name %s' % s.label, s.net, x, x + w, s.y1 - 5, s.y1 + 5))
  cells = [((d.x, d.x + d.w, d.y, d.y + d.h), d.deco.label) for d in geo.decos]
  for i, t in enumerate(texts):
    for u in texts[i + 1:]:
      if( _ov(t[2:], u[2:]) ):
        out.append('%s: %s on %s' % (where, t[0], u[0]))
    for c, label in cells:
      if( _ov(t[2:], c) ):
        out.append('%s: %s under cell %s' % (where, t[0], label))
    for s in segs:
      if( s[0]!=t[1] and _ov(s[2:], t[2:], 0.2) ):
        out.append('%s: %s %s crosses %s' % (where, s[1], s[0], t[0]))
    for bid, r, is_open, _ in boxes:
      if( not is_open and _ov(t[2:], r) ):
        out.append('%s: %s on box %s' % (where, t[0], bid))
  # the frame: as wide as its title (in the drawing), everything inside it stays inside
  if( geo.frame is not None ):
    fx, fy, fw, fh = geo.frame
    need = frame_label_width(geo.frame_title, geo.frame_meta)
    if( need>fw + 0.5 or fx + need>geo.width + 0.5 ):
      out.append('%s: frame title (%.0f px) wider than the frame (%.0f px)' % (where, need, fw))
    for s in segs:
      if( s[2]<fx - 0.6 or s[3]>fx + fw + 0.6 ):
        out.append('%s: %s %s leaves the frame' % (where, s[1], s[0]))
    for t in texts:
      if( t[0].startswith('name') and (t[2]<fx or t[3]>fx + fw) ):
        out.append('%s: %s leaves the frame' % (where, t[0]))
    for bid, r, _, _ in boxes:
      if( r[0]<fx or r[1]>fx + fw ):
        out.append('%s: %s leaves the frame' % (where, bid))
  return out


# ----- samples -----------------------------------------------------------------------------------------------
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


def _all_scopes( session, tag ):
  """Every instance of the design (leaf modules too: the GUI opens them by double-click) at depth 1 and max."""
  from intentview.schematic.build import Expansion
  problems = []
  for node in session.design.top.walk():
    for d in sorted(set([1, session.max_depth(node.path)])):
      geo = session.scope_geometry(node.path, Expansion(d) if d>1 else None)
      problems += overlaps(geo, '%s %s depth %d' % (tag, node.path or 'top', d))
  return problems


def test_upf_sample_every_scope( upf_session ):
  assert _all_scopes(upf_session, 'upf')==[]
  assert overlaps(upf_session.power_network_geometry(), 'power network')==[]


def test_sdc_sample_every_scope( sdc_session ):
  assert _all_scopes(sdc_session, 'sdc')==[]


def test_leaf_module_scope( upf_session ):
  """The scope of CPU_CORE (no submodules): inputs on the left, outputs on the right, apart, title in the frame."""
  geo = upf_session.scope_geometry('u_cpu_core')
  ins = [n for n in geo.nodes.values() if n.kind=='scope_in']
  outs = [n for n in geo.nodes.values() if n.kind=='scope_out']
  assert len(ins)==4 and len(outs)==3
  right_of_inputs = max(s.x2 + 3 + len(s.label) * 5.8 for s in geo.stubs if s.side=='out')
  left_of_outputs = min(s.x1 - 3 - len(s.label) * 5.8 for s in geo.stubs if s.side=='in')
  assert right_of_inputs + 20<left_of_outputs          # the two sides never meet
  assert overlaps(geo, 'u_cpu_core')==[]


def test_black_box_and_upf_tags_inside_the_frame( upf_session ):
  from intentview.design import load_design
  from intentview.schematic.build import ScopeView
  db = load_design([DEEP_SV], backend='builtin')
  geo = ScopeView(db, None, 'u_subsys/u_analog_macro', None, None, True).geometry()   # only inputs ('?')
  fx, _, fw, _ = geo.frame
  assert all(fx<s.x1 and s.x2 + 3 + len(s.label) * 5.8<fx + fw for s in geo.stubs)
  assert overlaps(geo, 'black box')==[]
  # nets driven by UPF objects (purple tags) are drawn inside the frame, beside the input ports
  geo = upf_session.scope_geometry('')
  fx, _, fw, _ = geo.frame
  tags = [n for n in geo.nodes.values() if n.kind=='upf_in']
  assert len(tags)==2 and all(fx<n.x and n.x + n.w<fx + fw for n in tags)


def test_deep_design_every_scope_and_depth():
  from intentview.design import load_design
  from intentview.schematic.build import Expansion, ScopeView
  db = load_design([DEEP_SV], backend='builtin')
  problems = []
  for node in db.top.walk():
    for d in (1, 2, 3, 4):
      problems += overlaps(ScopeView(db, None, node.path, None, None, True, Expansion(d)).geometry(),
                           '%s depth %d' % (node.path or 'top', d))
  assert problems==[]


# ----- random hierarchical designs ----------------------------------------------------------------------------
def random_design( seed, levels=4, max_children=3 ):
  """SystemVerilog text of a random hierarchy (random ports, AXI port groups, constants, unconnected and
  multi-driven nets, inouts)."""
  rnd = random.Random(seed)
  mods = []
  count = [0]

  def module( level ):
    count[0] += 1
    name = 'm%d_l%d' % (count[0], level)
    ports = [('input', rnd.choice([1, 1, 4, 8]), 'i%d' % k) for k in range(rnd.randint(0, 4))]
    ports += [('output', rnd.choice([1, 1, 4, 8]), 'o%d' % k) for k in range(rnd.randint(0, 4))]
    if( not ports ):
      ports.append(('input', 1, 'i0'))
    if( rnd.random()<0.25 ):
      for sig, d in (('awvalid', 'input'), ('awready', 'output'), ('wdata', 'input'), ('wvalid', 'input'),
                     ('wready', 'output')):
        ports.append((d, 32 if sig=='wdata' else 1, 'm_axi_' + sig))
    if( rnd.random()<0.15 ):
      ports.append(('inout', 1, 'io0'))
    kids = [module(level + 1) for _ in range(rnd.randint(1 if level==1 else 0, max_children))] if level<levels else []
    mods.append((name, ports, kids))
    return (name, ports, kids)

  module(1)
  text = []
  for name, ports, kids in mods:
    lines = ['module %s (' % name]
    for k, (d, w, pn) in enumerate(ports):
      lines.append('%s%s logic %s%s' % ('  ' if k==0 else ' ,', d, '' if w==1 else '[%d:0] ' % (w - 1), pn))
    lines.append(');')
    nets = ['n%d' % k for k in range(rnd.randint(1, 4))]
    for n in nets:
      lines.append('  logic [%d:0] %s;' % (rnd.choice([1, 4, 8]) - 1, n))
    sigs = [pn for _, _, pn in ports] + nets
    for k, (cname, cports, _) in enumerate(kids):
      conns = []
      for d, w, pn in cports:
        r = rnd.random()
        expr = '' if r<0.12 else ("%d'h0" % w if (r<0.2 and d=='input') else rnd.choice(sigs))
        conns.append('.%s ( %s )' % (pn, expr))
      lines.append('  %s u_%s_%d (' % (cname, cname, k))
      lines.append('     ' + '\n    ,'.join(conns))
      lines.append('  );')
    lines.append('endmodule')
    text.append('\n'.join(lines))
  return '\n\n'.join(text) + '\n'


@pytest.mark.parametrize('seed', range(12))
def test_random_designs( tmp_path, seed ):
  from intentview.design import load_design
  from intentview.schematic.build import Expansion, ScopeView, max_depth
  f = tmp_path / 'r.sv'
  f.write_text(random_design(seed))
  db = load_design([str(f)], backend='builtin')
  problems = []
  for node in db.top.walk():
    for d in sorted(set([1, max_depth(node)])):
      problems += overlaps(ScopeView(db, None, node.path, None, None, True, Expansion(d) if d>1 else None).geometry(),
                           'seed %d %s depth %d' % (seed, node.path or 'top', d))
  assert problems==[]


# ----- GUI ---------------------------------------------------------------------------------------------------
def test_qt_texts_fit_their_room():
  """A screen font wider than the layout assumes is narrowed to the room the layout reserved."""
  pytest.importorskip('PySide6')
  os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
  from PySide6.QtWidgets import QApplication, QGraphicsScene
  from intentview.gui.schematic_view import _text
  QApplication.instance() or QApplication([])
  sc = QGraphicsScene()
  t = _text(sc, 100, 50, 'a_very_long_stub_label_name', 7.0, max_w=40)
  assert t.sceneBoundingRect().width()<=40.5 and abs(t.sceneBoundingRect().left() - 100)<0.5
  t = _text(sc, 100, 50, 'a_very_long_stub_label_name', 7.0, anchor='right', max_w=40)
  assert abs(t.sceneBoundingRect().right() - 100)<0.5
  t = _text(sc, 100, 50, 'clk', 7.0, max_w=40)                  # fits: unchanged
  assert t.transform().isIdentity()
