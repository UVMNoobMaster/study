"""draw.io (.drawio / mxfile XML) export of schematic geometry.

One page per view.  Module boxes are white with black outline and the
module name in one line at the top-left; the power domain is shown as a
coloured halo behind the box.  Wires are connectors attached to the boxes
(clock = green, data = blue, reset / others = black, bundled buses thick),
branch points get a dot.  Isolation cells, level shifters, UPF tags and
retention / power switch badges are separate shapes.
"""

from collections import defaultdict, deque
from html import escape

from ..ja import schematic as tips
from ..schematic.layout import HEADER, open_boxes, pin_text, scope_label_anchor
from .style import ISO_STROKE, LS_FILL, LS_STROKE, OPEN_RULE, WIRE_COLORS, open_fill, wire_width
from .svg import tip_for

FONT = 'fontFamily=Courier New;'


class _Writer:

  def __init__( self ):
    self.cells = []
    self.n = 2

  def new_id( self ):
    self.n += 1
    return 'c%d' % self.n

  def _cell( self, cid, value, tooltip, attrs, inner ):
    """mxCell, wrapped in <object> (label + tooltip) when it has a tooltip (draw.io file format 2.6)."""
    tip = tip_for(tooltip or '', 'static')
    if( tip ):
      html_tip = '<br>'.join(escape(line) for line in tip.split('\n'))   # draw.io shows tooltips as (sanitised) HTML
      self.cells.append('<object id="%s" label="%s" tooltip="%s"><mxCell %s>%s</mxCell></object>'
                        % (cid, escape(value, quote=True), escape(html_tip, quote=True), attrs, inner))
    else:
      self.cells.append('<mxCell id="%s" value="%s" %s>%s</mxCell>' % (cid, escape(value, quote=True), attrs, inner))

  def vertex( self, value, style, x, y, w, h, parent='1', tooltip=None ):
    cid = self.new_id()
    self._cell(cid, value, tooltip, 'style="%s" vertex="1" parent="%s"' % (style, parent),
               '<mxGeometry x="%.1f" y="%.1f" width="%.1f" height="%.1f" as="geometry"/>' % (x, y, w, h))
    return cid

  def edge( self, style, src=None, tgt=None, p0=None, p1=None, points=None, value='', tooltip=None ):
    cid = self.new_id()
    attrs = ''
    if( src ):
      attrs += ' source="%s"' % src
    if( tgt ):
      attrs += ' target="%s"' % tgt
    inner = ''
    if( p0 is not None ):
      inner += '<mxPoint x="%.1f" y="%.1f" as="sourcePoint"/>' % p0
    if( p1 is not None ):
      inner += '<mxPoint x="%.1f" y="%.1f" as="targetPoint"/>' % p1
    if( points ):
      inner += '<Array as="points">%s</Array>' % ''.join('<mxPoint x="%.1f" y="%.1f"/>' % p for p in points)
    self._cell(cid, value, tooltip, 'style="%s" edge="1" parent="1"%s' % (style, attrs),
               '<mxGeometry relative="1" as="geometry">%s</mxGeometry>' % inner)
    return cid


def _r( p ):
  return (round(p[0], 1), round(p[1], 1))


def _on_seg( p, a, b ):
  if( abs(a[0] - b[0])<0.05 ):
    return abs(p[0] - a[0])<0.05 and min(a[1], b[1]) - 0.05<=p[1]<=max(a[1], b[1]) + 0.05
  if( abs(a[1] - b[1])<0.05 ):
    return abs(p[1] - a[1])<0.05 and min(a[0], b[0]) - 0.05<=p[0]<=max(a[0], b[0]) + 0.05
  return False


def _paths( wire, geo ):
  """Polylines from the driver pin to each load pin (or None)."""
  segs = [(_r(a), _r(b)) for a, b in wire.segments]
  pts = set()
  for a, b in segs:
    pts.add(a)
    pts.add(b)
  adj = defaultdict(set)
  for a, b in segs:
    on = [p for p in pts if _on_seg(p, a, b)]
    on.sort(key=lambda p: abs(p[0] - a[0]) + abs(p[1] - a[1]))
    for p, q in zip(on, on[1:]):
      if( p!=q ):
        adj[p].add(q)
        adj[q].add(p)
  drv = wire.meta.get('driver')
  if( not drv ):
    return None
  dp = geo.pins.get((drv[0], drv[1], 'out'))
  if( dp is None ):
    return None
  start = _r((dp.x, dp.y))
  if( start not in adj ):
    return None
  out = []
  for ld in wire.meta.get('loads', []):
    lp = geo.pins.get((ld[0], ld[1], 'in'))
    if( lp is None ):
      continue
    goal = _r((lp.x, lp.y))
    prev = {start: None}
    q = deque([start])
    while( q ):
      cur = q.popleft()
      if( cur==goal ):
        break
      for nb in adj[cur]:
        if( nb not in prev ):
          prev[nb] = cur
          q.append(nb)
    if( goal not in prev ):
      continue
    path = []
    cur = goal
    while( cur is not None ):
      path.append(cur)
      cur = prev[cur]
    path.reverse()
    simple = [path[0]]
    for i in range(1, len(path) - 1):
      a, b, c = simple[-1], path[i], path[i + 1]
      collinear = (abs(a[0] - b[0])<0.05 and abs(b[0] - c[0])<0.05) or (abs(a[1] - b[1])<0.05 and abs(b[1] - c[1])<0.05)
      if( not collinear ):
        simple.append(b)
    simple.append(path[-1])
    out.append((ld, simple))
  return out


def _open_box( w, node, dom_colors ):
  """Halo, box, title band, title, domain / clocks and badges of a box that shows its inside."""
  dname = node.meta.get('domain', '')
  stroke, fill = dom_colors.get(dname, ('#888888', '#F2F2F2'))
  ntip = tips.node_tip(node)
  w.vertex('', 'rounded=1;arcSize=2;fillColor=%s;strokeColor=%s;html=1;' % (fill, stroke),
           node.x - 6, node.y - 6, node.w + 12, node.h + 12, tooltip=tips.halo_tip(node))
  cid = w.vertex('', 'rounded=0;html=1;fillColor=%s;strokeColor=#000000;' % open_fill(node.meta.get('nest')),
                 node.x, node.y, node.w, node.h, tooltip=ntip)
  w.vertex(node.title, 'rounded=0;html=1;whiteSpace=nowrap;fillColor=#FFFFFF;strokeColor=none;align=left;'
           'verticalAlign=top;spacingLeft=6;spacingTop=1;fontStyle=1;fontSize=11;%s' % FONT,
           0.65, 0.65, node.w - 1.3, HEADER - 0.65, parent=cid, tooltip=ntip)
  w.edge('endArrow=none;html=1;strokeColor=%s;strokeWidth=0.8;' % OPEN_RULE, p0=(node.x, node.y + HEADER),
         p1=(node.x + node.w, node.y + HEADER))
  if( node.subtitle ):
    color = dom_colors.get(dname, ('#666666', ''))[0]
    w.vertex(node.subtitle, 'text;html=1;align=left;verticalAlign=middle;fontSize=9;fontColor=%s;%s' % (color, FONT),
             6, 18, node.w - 12, 13, parent=cid, tooltip=ntip)
  bx = node.w - 4
  for b in node.meta.get('badges', []):
    bx -= 30
    w.vertex(b.kind, 'rounded=1;fillColor=#FFF2CC;strokeColor=#7F6000;fontSize=8;html=1;%s' % FONT,
             bx, 4, 28, 13, parent=cid, tooltip=tips.badge_tip(b))
  return cid


def _edge_port( w, node, decos_at ):
  """Port name on the edge of an open box; the inside wires attach to its far side."""
  pin = (node.outputs or node.inputs)[0]
  side = 'out' if node.kind=='port_in' else 'in'
  tip = tips.edge_port_tip(node, decos_at.get((node.id, pin.name, side), []))
  if( node.kind=='port_in' ):
    style = 'text;html=1;align=left;verticalAlign=middle;spacingLeft=%d;fontSize=9;%s' % (6 + node.in_deco * 28, FONT)
  else:
    style = 'text;html=1;align=right;verticalAlign=middle;spacingRight=%d;fontSize=9;%s' % (6 + node.out_deco * 28, FONT)
  return w.vertex(pin_text(pin), style, node.x, node.y, node.w, node.h, tooltip=tip)


def _page( geo, dom_colors, name ):
  w = _Writer()
  node_cell = {}
  decos_at = {}
  for dg in geo.decos:
    decos_at.setdefault((dg.deco.node, dg.deco.pin, dg.deco.side), []).append(dg.deco)
  if( geo.frame is not None ):
    fx, fy, fw, fh = geo.frame
    stroke = dom_colors.get(geo.frame_meta.get('domain', ''), ('#555555', ''))[0]
    label = geo.frame_title + ('   {%s}' % geo.frame_meta['domain_label'] if geo.frame_meta.get('domain_label') else '')
    w.vertex(label, 'rounded=1;arcSize=1;fillColor=none;strokeColor=%s;strokeWidth=1.6;align=left;verticalAlign=top;'
             'spacingLeft=8;spacingTop=2;fontStyle=1;fontColor=%s;html=1;whiteSpace=nowrap;%s' % (stroke, stroke, FONT),
             fx, fy, fw, fh, tooltip=tips.frame_tip(geo))
  boxes = open_boxes(geo)            # boxes that show their inside: before everything inside them
  open_ids = set(n.id for n in boxes)
  for node in boxes:
    node_cell[node.id] = _open_box(w, node, dom_colors)
  for node in geo.nodes.values():
    if( node.kind not in ('inst', 'switch', 'domain', 'supply') or node.id in open_ids ):
      continue
    dname = node.meta.get('domain', '')
    stroke, fill = dom_colors.get(dname, ('#888888', '#F2F2F2'))
    if( node.kind=='supply' ):
      stroke, fill = ('#C0392B', '#FBE3E0')
    dash = 'dashed=1;' if node.kind=='switch' else ''
    w.vertex('', 'rounded=1;arcSize=8;fillColor=%s;strokeColor=%s;%shtml=1;' % (fill, stroke, dash),
             node.x - 6, node.y - 6, node.w + 12, node.h + 12, tooltip=tips.halo_tip(node))
  for node in geo.nodes.values():
    if( node.id in open_ids ):
      continue
    if( node.kind in ('port_in', 'port_out') ):
      node_cell[node.id] = _edge_port(w, node, decos_at)
      continue
    if( node.kind in ('scope_in', 'scope_out') ):
      ptip = tips.scope_port_tip(node, geo.frame_title)
      cid = w.vertex('', 'shape=step;perimeter=stepPerimeter;fixedSize=1;size=5;fillColor=#FFFFFF;strokeColor=#333333;html=1;',
                     node.x, node.y + 2, node.w, node.h - 4, tooltip=ptip)
      node_cell[node.id] = cid
      lx, ly, align = scope_label_anchor(node)
      tw = len(node.title) * 6.0 + 8
      w.vertex(node.title, 'text;html=1;align=%s;verticalAlign=middle;fontSize=9;%s' % (align, FONT),
               lx - tw if align=='right' else lx, ly - 7, tw, 14, tooltip=ptip)
      continue
    if( node.kind in ('upf_in', 'upf_out') ):
      cid = w.vertex(node.title, 'rounded=1;arcSize=50;dashed=1;fillColor=#F3EEFB;strokeColor=#7A4EAB;fontColor=#5B2C8F;'
                     'fontSize=9;html=1;whiteSpace=nowrap;%s' % FONT, node.x, node.y + 1, node.w, node.h - 2,
                     tooltip=tips.node_tip(node))
      node_cell[node.id] = cid
      continue
    if( node.kind=='dummy' ):
      continue
    ntip = tips.node_tip(node)
    cid = w.vertex(node.title, 'rounded=0;whiteSpace=nowrap;html=1;fillColor=#FFFFFF;strokeColor=#000000;align=left;'
                   'verticalAlign=top;spacingLeft=6;spacingTop=1;fontStyle=1;fontSize=11;%s' % FONT,
                   node.x, node.y, node.w, node.h, tooltip=ntip)
    node_cell[node.id] = cid
    dname = node.meta.get('domain', '')
    if( node.subtitle ):
      color = dom_colors.get(dname, ('#666666', ''))[0]
      w.vertex(node.subtitle, 'text;html=1;align=left;verticalAlign=middle;fontSize=9;fontColor=%s;%s' % (color, FONT),
               6, 18, node.w - 12, 13, parent=cid, tooltip=ntip)
    bx = node.w - 4
    for b in node.meta.get('badges', []):
      bx -= 30
      w.vertex(b.kind, 'rounded=1;fillColor=#FFF2CC;strokeColor=#7F6000;fontSize=8;html=1;%s' % FONT,
               bx, 4, 28, 13, parent=cid, tooltip=tips.badge_tip(b))
    in_off = 6 + node.in_deco * 28
    out_off = 6 + node.out_deco * 28
    for p in node.inputs:
      pg = geo.pins.get((node.id, p.name, 'in'))
      if( pg is None ):
        continue
      lab = (p.label or p.name) + (' [%d]' % p.width if p.width and p.width>1 and 'bundle' not in p.meta else '')
      w.vertex(lab, 'text;html=1;align=left;verticalAlign=middle;fontSize=9;%s' % FONT,
               in_off, pg.y - node.y - 7, node.w / 2.0, 14, parent=cid,
               tooltip=tips.pin_tip(node, p, 'in', decos_at.get((node.id, p.name, 'in'), [])))
    for p in node.outputs:
      pg = geo.pins.get((node.id, p.name, 'out'))
      if( pg is None ):
        continue
      lab = (p.label or p.name) + (' [%d]' % p.width if p.width and p.width>1 and 'bundle' not in p.meta else '')
      w.vertex(lab, 'text;html=1;align=right;verticalAlign=middle;fontSize=9;%s' % FONT,
               node.w / 2.0 - out_off, pg.y - node.y - 7, node.w / 2.0, 14, parent=cid,
               tooltip=tips.pin_tip(node, p, 'out', decos_at.get((node.id, p.name, 'out'), [])))
  for wire in geo.wires:
    color = WIRE_COLORS.get(wire.kind, '#202020')
    sw = wire_width(wire.kind, wire.width)
    base = 'endArrow=none;html=1;rounded=0;strokeColor=%s;strokeWidth=%.1f;' % (color, sw)
    wtip = tips.wire_tip(wire)
    paths = _paths(wire, geo)
    drawn = False
    if( paths ):
      drv = wire.meta['driver']
      dnode = geo.nodes.get(drv[0])
      for (ld, pts) in paths:
        lnode = geo.nodes.get(ld[0])
        src = node_cell.get(drv[0])
        tgt = node_cell.get(ld[0])
        style = base
        if( src and dnode is not None and dnode.h>0 ):
          style += 'exitX=1;exitY=%.4f;exitDx=0;exitDy=0;' % ((pts[0][1] - dnode.y) / dnode.h)
        if( tgt and lnode is not None and lnode.h>0 ):
          style += 'entryX=0;entryY=%.4f;entryDx=0;entryDy=0;' % ((pts[-1][1] - lnode.y) / lnode.h)
        w.edge(style, src, tgt, p0=pts[0] if not src else None, p1=pts[-1] if not tgt else None, points=pts[1:-1],
               tooltip=wtip)
        drawn = True
    if( not drawn ):
      for a, b in wire.segments:
        w.edge(base, p0=a, p1=b, tooltip=wtip)
  for x, y, net in geo.junctions:
    wire = next((wr for wr in geo.wires if wr.net==net), None)
    color = WIRE_COLORS.get(wire.kind, '#202020') if wire is not None else '#202020'
    w.vertex('', 'ellipse;fillColor=%s;strokeColor=none;html=1;' % color, x - 3.2, y - 3.2, 6.4, 6.4,
             tooltip='分岐点: ネット %s がここで枝分かれします' % net)
  for s in geo.stubs:
    color = WIRE_COLORS.get(s.kind, '#202020')
    stip = tips.stub_tip(s)
    w.edge('endArrow=none;html=1;dashed=1;strokeColor=%s;' % color, p0=(s.x1, s.y1), p1=(s.x2, s.y2), tooltip=stip)
    tw = len(s.label) * 5.6 + 6
    if( s.side=='out' ):
      w.vertex(s.label, 'text;html=1;align=left;verticalAlign=middle;fontSize=8;fontColor=#555555;%s' % FONT,
               s.x2 + 2, s.y1 - 7, tw, 14, tooltip=stip)
    else:
      w.vertex(s.label, 'text;html=1;align=right;verticalAlign=middle;fontSize=8;fontColor=#555555;%s' % FONT,
               s.x1 - tw - 2, s.y1 - 7, tw, 14, tooltip=stip)
  for dg in geo.decos:
    c = dg.deco.meta
    if( dg.deco.kind=='TAG' ):
      color = getattr(c, 'color', '#555555')
      w.vertex(dg.deco.label, 'rounded=1;whiteSpace=nowrap;html=1;fillColor=%s;strokeColor=%s;fontSize=7;fontStyle=1;'
               'fontColor=%s;%s' % (getattr(c, 'fill', '#FFFFFF'), color, color, FONT), dg.x, dg.y, dg.w, dg.h,
               tooltip=tips.tag_tip(c))
      continue
    if( dg.deco.kind=='ISO' ):
      clamp = c.clamp if c is not None else ''
      fill = '#FFF4E6' if clamp=='1' else '#FFFFFF'
      w.vertex(clamp if clamp in ('0', '1') else 'L', 'shape=delay;whiteSpace=wrap;html=1;fillColor=%s;strokeColor=%s;'
               'fontSize=8;fontStyle=1;fontColor=%s;%s' % (fill, ISO_STROKE, ISO_STROKE, FONT), dg.x, dg.y, dg.w, dg.h,
               tooltip=tips.deco_tip(dg.deco))
    else:
      w.vertex('LS', 'triangle;whiteSpace=wrap;html=1;fillColor=%s;strokeColor=%s;fontSize=7;fontColor=%s;align=left;'
               'spacingLeft=1;%s' % (LS_FILL, LS_STROKE, LS_STROKE, FONT), dg.x, dg.y, dg.w, dg.h,
               tooltip=tips.deco_tip(dg.deco))
  model = ('<mxGraphModel dx="%d" dy="%d" grid="1" gridSize="10" guides="1" tooltips="1" connect="1" arrows="1" '
           'fold="1" page="1" pageScale="1" pageWidth="%d" pageHeight="%d" math="0" shadow="0"><root>'
           '<mxCell id="0"/><mxCell id="1" parent="0"/>%s</root></mxGraphModel>'
           % (geo.width, geo.height, max(geo.width, 850), max(geo.height, 1100), ''.join(w.cells)))
  return '<diagram id="%s" name="%s">%s</diagram>' % (escape(name, quote=True)[:40].replace(' ', '_') or 'page',
                                                     escape(name, quote=True), model)


def export_drawio( pages, dom_colors, path, agent='UPF Power Viewer' ):
  """pages: list of (name, geometry)."""
  body = ''.join(_page(geo, dom_colors, name) for name, geo in pages)
  xml = '<mxfile host="intentview" agent="%s">%s</mxfile>\n' % (escape(agent, quote=True), body)
  with open(path, 'w', encoding='utf-8') as fh:
    fh.write(xml)
  return path
