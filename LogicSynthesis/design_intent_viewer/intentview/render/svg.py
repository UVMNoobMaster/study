"""SVG rendering of schematic geometry and of the power timeline."""

import re
from html import escape

from ..ja import schematic as tips
from ..ja.timeline import group_tip, segment_tip, track_tip, violation_row_tip, violation_tip
from ..schematic.layout import DECO_H, HEADER, PIN_PITCH, open_boxes, pin_text, scope_label_anchor
from .style import (ISO_FILL, ISO_STROKE, LS_FILL, LS_STROKE, OPEN_RULE, STATE_FILL, STATE_TEXT, WIRE_COLORS,
                    gate_path, open_fill, state_color, wire_width)

FONT = "font-family='DejaVu Sans Mono, Menlo, Consolas, monospace'"


NO_POINTER = "pointer-events='none'"


def _t( x, y, text, size=10, anchor='start', weight='normal', fill='#222', extra='', title=None ):
  tip = '<title>%s</title>' % escape(title) if title else ''
  return ("<text x='%.1f' y='%.1f' font-size='%s' text-anchor='%s' font-weight='%s' fill='%s' %s %s>%s%s</text>"
          % (x, y, size, anchor, weight, fill, FONT, extra, escape(str(text)), tip))


def tip_for( text, hints='static' ):
  """Explanation for a viewer without the GUI's actions.

  hints='static' (SVG file, draw.io): no "click / double-click" lines.  hints='html' (HTML report): keeps the
  double-click to the statement (the report opens it in its statements section), drops the other actions.
  """
  if( hints=='gui' or not text ):
    return text
  keep = []
  for line in text.split('\n'):
    if( line.startswith(('ダブルクリック', 'クリック')) ):
      opens_statement = hints=='html' and line.startswith('ダブルクリック') and '記述へ' in line
      if( not opens_statement ):
        continue
    keep.append(line)
  return '\n'.join(keep)


def render_schematic_svg( geo, dom_colors, state=None, title=None, interactive=False, hints='static' ):
  """Return an SVG document string; state = analysis.state_at(t) or None.

  hints: 'static' (SVG file) or 'html' (HTML report: double-clicking a cell / badge / tag opens its statement).
  """
  state = state or {}
  w = geo.width
  h = geo.height + 24
  out = ["<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 %.0f %.0f' width='%.0f' height='%.0f'>" % (w, h, w, h)]
  out.append("<defs><pattern id='hatch' patternUnits='userSpaceOnUse' width='6' height='6' patternTransform='rotate(45)'>"
             "<line x1='0' y1='0' x2='0' y2='6' stroke='#9AA0A6' stroke-width='1.2'/></pattern></defs>")
  out.append("<rect x='0' y='0' width='%.0f' height='%.0f' fill='#FFFFFF'/>" % (w, h))
  if( title ):
    out.append(_t(10, 16, title, 12, weight='bold'))
  if( geo.frame is not None ):
    fx, fy, fw, fh = geo.frame
    fdom = geo.frame_meta.get('domain', '')
    stroke = dom_colors.get(fdom, ('#555555', '#FFFFFF'))[0]
    out.append("<rect x='%.1f' y='%.1f' width='%.1f' height='%.1f' fill='none' stroke='%s' stroke-width='1.6' rx='4' data-domain='%s'/>"
               % (fx, fy, fw, fh, stroke, escape(fdom)))
    label = geo.frame_title
    if( geo.frame_meta.get('domain_label') ):
      label += '   {%s}' % geo.frame_meta['domain_label']
    out.append(_t(fx + 8, fy + 15, label, 11, weight='bold', fill=stroke, title=tips.frame_tip(geo)))
  boxes = open_boxes(geo)          # boxes that show their inside: drawn first, outermost first
  open_ids = set(n.id for n in boxes)
  for node in boxes:
    out.extend(_open_box_back(node, dom_colors, state, interactive))
  for node in geo.nodes.values():
    if( node.kind in ('inst', 'switch', 'domain', 'supply') and node.id not in open_ids ):
      dname = node.meta.get('domain', '')
      stroke, fill = dom_colors.get(dname, ('#888888', '#F2F2F2'))
      if( node.kind=='supply' ):
        stroke, fill = ('#C0392B', '#FBE3E0')
      out.append("<rect x='%.1f' y='%.1f' width='%.1f' height='%.1f' rx='7' fill='%s' stroke='%s' stroke-width='1.2' "
                 "stroke-dasharray='%s' data-halo='%s'><title>%s</title></rect>"
                 % (node.x - 6, node.y - 6, node.w + 12, node.h + 12, fill, stroke,
                    '4 2' if node.kind=='switch' else 'none', escape(dname), escape(tips.halo_tip(node))))
  by_net = {wr.net: wr for wr in geo.wires}
  for wire in geo.wires:
    color = wire.meta.get('color') or WIRE_COLORS.get(wire.kind, '#202020')
    sw = wire_width(wire.kind, wire.width) + (0.6 if wire.meta.get('color') else 0.0)
    attrs = ''
    grp = wire.meta.get('group')
    if( grp ):
      st = state.get('supply:' + grp)
      if( st=='OFF' ):
        color = '#AAAAAA'
      attrs = " data-supply='%s'" % escape(grp)
    d = ' '.join('M %.1f %.1f L %.1f %.1f' % (a[0], a[1], b[0], b[1]) for a, b in wire.segments)
    tip = tips.wire_tip(wire)
    out.append("<path d='%s' fill='none' stroke='%s' stroke-width='%.1f' stroke-linecap='square'%s><title>%s</title></path>"
               % (d, color, sw, attrs, escape(tip)))
  for x, y, net in geo.junctions:
    wire = by_net.get(net)
    color = (wire.meta.get('color') or WIRE_COLORS.get(wire.kind, '#202020')) if wire is not None else '#202020'
    out.append("<circle cx='%.1f' cy='%.1f' r='3.2' fill='%s'><title>分岐点: ネット %s がここで枝分かれします</title></circle>"
               % (x, y, color, escape(net)))
  for s in geo.stubs:
    wire = by_net.get(s.net)
    color = (wire.meta.get('color') if wire is not None else None) or WIRE_COLORS.get(s.kind, '#202020')
    stip = tips.stub_tip(s)
    out.append("<line x1='%.1f' y1='%.1f' x2='%.1f' y2='%.1f' stroke='%s' stroke-width='1.2' stroke-dasharray='3 2'>"
               "<title>%s</title></line>" % (s.x1, s.y1, s.x2, s.y2, color, escape(stip)))
    if( s.side=='out' ):
      out.append(_t(s.x2 + 3, s.y1 + 3.5, s.label, 9, fill='#555', title=stip))
    else:
      out.append(_t(s.x1 - 3, s.y1 + 3.5, s.label, 9, 'end', fill='#555', title=stip))
  decos_at = {}
  for dg in geo.decos:
    decos_at.setdefault((dg.deco.node, dg.deco.pin, dg.deco.side), []).append(dg.deco)
  for node in geo.nodes.values():
    if( node.id in open_ids ):
      out.extend(_open_box_front(node, geo, dom_colors, state, interactive))
      continue
    out.extend(_node_svg(node, geo, dom_colors, state, interactive, decos_at))
  for d in geo.decos:
    out.extend(_deco_svg(d, state))
  if( state.get('__time_label') ):
    out.append(_t(w - 10, 16, state['__time_label'], 11, 'end', 'bold', '#B45F06'))
  out.append('</svg>')
  svg = '\n'.join(out)
  if( hints!='gui' ):
    svg = re.sub(r'<title>(.*?)</title>', lambda m: '<title>%s</title>' % tip_for(m.group(1), hints), svg, flags=re.S)
  return svg


def _halo_svg( node, dom_colors ):
  dname = node.meta.get('domain', '')
  stroke, fill = dom_colors.get(dname, ('#888888', '#F2F2F2'))
  return ("<rect x='%.1f' y='%.1f' width='%.1f' height='%.1f' rx='7' fill='%s' stroke='%s' stroke-width='1.2' "
          "stroke-dasharray='none' data-halo='%s'><title>%s</title></rect>"
          % (node.x - 6, node.y - 6, node.w + 12, node.h + 12, fill, stroke, escape(dname), escape(tips.halo_tip(node))))


def _open_box_back( node, dom_colors, state, interactive ):
  """Halo, background and title band of a box that shows its inside (under everything inside it)."""
  out = [_halo_svg(node, dom_colors)]
  dname = node.meta.get('domain', '')
  dstate = state.get('domain:' + dname) if dname else None
  tip = escape(tips.node_tip(node))
  out.append("<rect x='%.1f' y='%.1f' width='%.1f' height='%.1f' fill='%s' stroke='#000' stroke-width='1.3' "
             "data-open='%s'><title>%s</title></rect>"
             % (node.x, node.y, node.w, node.h, open_fill(node.meta.get('nest')), escape(node.meta.get('path', '')),
                tip))
  out.append("<rect x='%.1f' y='%.1f' width='%.1f' height='%.1f' fill='%s' stroke='none' data-domain='%s'>"
             "<title>%s</title></rect>"
             % (node.x + 0.65, node.y + 0.65, node.w - 1.3, HEADER - 0.65, STATE_FILL.get(dstate, '#FFFFFF'),
                escape(dname), tip))
  show_hatch = dstate in ('OFF', 'UNKNOWN')
  if( show_hatch or (interactive and dname) ):
    out.append("<rect x='%.1f' y='%.1f' width='%.1f' height='%.1f' fill='url(#hatch)' opacity='0.55' "
               "pointer-events='none' data-hatch-domain='%s' visibility='%s'/>"
               % (node.x + 0.65, node.y + 0.65, node.w - 1.3, HEADER - 0.65, escape(dname),
                  'visible' if show_hatch else 'hidden'))
  out.append("<line x1='%.1f' y1='%.1f' x2='%.1f' y2='%.1f' stroke='%s' stroke-width='0.8'/>"
             % (node.x, node.y + HEADER, node.x + node.w, node.y + HEADER, OPEN_RULE))
  return out


def _open_box_front( node, geo, dom_colors, state, interactive ):
  """Title, domain / clocks, badges, state and pin ticks of an open box (its pin names are inside)."""
  out = []
  dname = node.meta.get('domain', '')
  dstate = state.get('domain:' + dname) if dname else None
  out.append(_t(node.x + 6, node.y + 14, node.title, 11, weight='bold', extra=NO_POINTER))
  if( node.subtitle ):
    stroke = dom_colors.get(dname, ('#666666', ''))[0]
    out.append(_t(node.x + 6, node.y + 27, node.subtitle, 9.5, fill=stroke, extra=NO_POINTER))
  out.extend(_badges_svg(node, state))
  if( dstate in STATE_TEXT or (interactive and dname) ):
    out.append(_t(node.x + node.w - 8, node.y + 29, STATE_TEXT.get(dstate, ''), 12, 'end', 'bold', '#7F7F7F',
                  "data-state-domain='%s' %s" % (escape(dname), NO_POINTER)))
  for p in node.inputs:
    pg = geo.pins.get((node.id, p.name, 'in'))
    if( pg is not None ):
      out.append("<line x1='%.1f' y1='%.1f' x2='%.1f' y2='%.1f' stroke='#000' stroke-width='1.2'/>"
                 % (pg.x, pg.y, pg.x + 4, pg.y))
  for p in node.outputs:
    pg = geo.pins.get((node.id, p.name, 'out'))
    if( pg is not None ):
      out.append("<line x1='%.1f' y1='%.1f' x2='%.1f' y2='%.1f' stroke='#000' stroke-width='1.2'/>"
                 % (pg.x - 4, pg.y, pg.x, pg.y))
  return out


def _edge_port_svg( node, decos_at ):
  """Name of a port on the edge of an open box, next to the cells inside the box (no glyph)."""
  pin = (node.outputs or node.inputs)[0]
  side = 'out' if node.kind=='port_in' else 'in'
  tip = tips.edge_port_tip(node, decos_at.get((node.id, pin.name, side), []))
  y = node.y + PIN_PITCH / 2.0
  if( node.kind=='port_in' ):
    return [_t(node.x + 6 + node.in_deco * 28, y + 3.5, pin_text(pin), 9.5, title=tip)]
  return [_t(node.x + node.w - 6 - node.out_deco * 28, y + 3.5, pin_text(pin), 9.5, 'end', title=tip)]


def _node_svg( node, geo, dom_colors, state, interactive=False, decos_at=None ):
  out = []
  decos_at = decos_at or {}
  if( node.kind in ('port_in', 'port_out') ):
    return _edge_port_svg(node, decos_at)
  if( node.kind in ('upf_in', 'upf_out') ):
    tip = tips.node_tip(node)
    out.append("<g><rect x='%.1f' y='%.1f' width='%.1f' height='%.1f' rx='8' fill='#F3EEFB' stroke='#7A4EAB' "
               "stroke-dasharray='3 2'/>%s<title>%s</title></g>"
               % (node.x, node.y + 1, node.w, node.h - 2, _t(node.x + node.w / 2.0, node.y + node.h - 5.5, node.title, 9,
                                                              'middle', fill='#5B2C8F'), escape(tip)))
    return out
  if( node.kind=='scope_in' or node.kind=='scope_out' ):
    x, y, w, h = node.x, node.y, node.w, node.h
    pts = '%.1f,%.1f %.1f,%.1f %.1f,%.1f %.1f,%.1f %.1f,%.1f' % (x, y + 2, x + w - 5, y + 2, x + w, y + h / 2.0,
                                                                   x + w - 5, y + h - 2, x, y + h - 2)
    ptip = tips.scope_port_tip(node, geo.frame_title)
    out.append("<polygon points='%s' fill='#FFFFFF' stroke='#333' stroke-width='1'><title>%s</title></polygon>"
               % (pts, escape(ptip)))
    lx, ly, align = scope_label_anchor(node)
    out.append(_t(lx, ly + 3.4, node.title, 9.5, 'end' if align=='right' else 'start', fill='#333', title=ptip))
    return out
  dname = node.meta.get('domain', '')
  dstate = state.get('domain:' + dname) if dname else None
  if( node.kind=='domain' ):
    dstate = state.get('domain:' + node.meta.get('domain', ''))
  if( node.kind=='switch' ):
    st = state.get('switch:' + node.meta.get('switch', ''))
    fill = '#D9EAD3' if st=='ON' else ('#D0D3D6' if st=='OFF' else '#FFFFFF')
  else:
    fill = STATE_FILL.get(dstate, '#FFFFFF')
  attrs = " data-domain='%s'" % escape(dname) if node.kind in ('inst', 'domain') else ''
  if( node.kind=='switch' ):
    attrs = " data-switch='%s'" % escape(node.meta.get('switch', ''))
  out.append("<rect x='%.1f' y='%.1f' width='%.1f' height='%.1f' fill='%s' stroke='#000' stroke-width='1.3'%s>"
             "<title>%s</title></rect>" % (node.x, node.y, node.w, node.h, fill, attrs, escape(tips.node_tip(node))))
  show_hatch = dstate in ('OFF', 'UNKNOWN') and node.kind in ('inst', 'domain')
  if( show_hatch or (interactive and node.kind in ('inst', 'domain') and dname) ):
    out.append("<rect x='%.1f' y='%.1f' width='%.1f' height='%.1f' fill='url(#hatch)' opacity='0.55' pointer-events='none' "
               "data-hatch-domain='%s' visibility='%s'/>" % (node.x, node.y, node.w, node.h, escape(dname),
                                                            'visible' if show_hatch else 'hidden'))
  # texts on the box let the mouse through, so the box's explanation (<title>) shows over them too
  out.append(_t(node.x + 6, node.y + 14, node.title, 11, weight='bold', extra=NO_POINTER))
  if( node.subtitle ):
    stroke = dom_colors.get(dname, ('#666666', ''))[0]
    out.append(_t(node.x + 6, node.y + 27, node.subtitle, 9.5, fill=stroke, extra=NO_POINTER))
  out.extend(_badges_svg(node, state))
  if( node.kind in ('inst', 'domain') and (dstate in STATE_TEXT or (interactive and dname)) ):
    out.append(_t(node.x + node.w - 8, node.y + node.h - 6, STATE_TEXT.get(dstate, ''), 12, 'end', 'bold', '#7F7F7F',
                  "data-state-domain='%s' %s" % (escape(dname), NO_POINTER)))
  in_off = 6 + node.in_deco * 28
  out_off = 6 + node.out_deco * 28
  for p in node.inputs:
    pg = geo.pins.get((node.id, p.name, 'in'))
    if( pg is None ):
      continue
    lab = p.label or p.name
    if( p.width and p.width>1 and 'bundle' not in p.meta ):
      lab += ' [%d]' % p.width
    out.append("<line x1='%.1f' y1='%.1f' x2='%.1f' y2='%.1f' stroke='#000' stroke-width='1.2'/>" % (pg.x, pg.y, pg.x + 4, pg.y))
    out.append(_t(node.x + in_off, pg.y + 3.5, lab, 9.5,
                  title=tips.pin_tip(node, p, 'in', decos_at.get((node.id, p.name, 'in'), []))))
  for p in node.outputs:
    pg = geo.pins.get((node.id, p.name, 'out'))
    if( pg is None ):
      continue
    lab = p.label or p.name
    if( p.width and p.width>1 and 'bundle' not in p.meta ):
      lab += ' [%d]' % p.width
    out.append("<line x1='%.1f' y1='%.1f' x2='%.1f' y2='%.1f' stroke='#000' stroke-width='1.2'/>" % (pg.x - 4, pg.y, pg.x, pg.y))
    out.append(_t(node.x + node.w - out_off, pg.y + 3.5, lab, 9.5, 'end',
                  title=tips.pin_tip(node, p, 'out', decos_at.get((node.id, p.name, 'out'), []))))
  return out


def _badges_svg( node, state ):
  out = []
  bx = node.x + node.w - 4
  for b in node.meta.get('badges', []):
    label = b.kind
    bw = 30
    bx -= bw
    battr = ''
    nav = getattr(b, 'nav', None)
    if( nav ):
      bfill = getattr(b, 'fill', None) or '#FFF2CC'
      battr = " data-nav='%s|%s'" % (escape(str(nav[0])), escape(str(nav[1])))
      tip = tips.badge_tip(b)
      out.append("<g class='nav'%s><rect x='%.1f' y='%.1f' width='%d' height='13' rx='3' fill='%s' stroke='%s' "
                 "stroke-width='0.8'/>%s<title>%s</title></g>"
                 % (battr, bx, node.y + 4, bw - 2, bfill, getattr(b, 'stroke', None) or '#7F6000',
                    _t(bx + (bw - 2) / 2.0, node.y + 13.5, label, 8, 'middle'), escape(tip)))
      continue
    if( b.kind=='PSW' ):
      st = state.get('switch:' + b.detail.get('key', ''))
      bfill = '#B6D7A8' if st=='ON' else ('#CCCCCC' if st=='OFF' else '#FFF2CC')
      battr = " data-psw='%s'" % escape(b.detail.get('key', ''))
      gattr = " class='nav' data-nav='switch|%s'" % escape(b.detail.get('key', ''))
    else:
      battr = " data-ret='%s'" % escape(b.detail.get('key', ''))
      gattr = " class='nav' data-nav='ret|%s'" % escape(b.detail.get('key', ''))
      key = b.detail.get('key', '')
      if( state.get('save:' + key)=='ACTIVE' ):
        bfill = '#9FC5E8'
        label = 'SAVE'
      elif( state.get('restore:' + key)=='ACTIVE' ):
        bfill = '#B6D7A8'
        label = 'RSTR'
      else:
        bfill = '#FFF2CC'
    tip = tips.badge_tip(b)
    out.append("<g%s><rect x='%.1f' y='%.1f' width='%d' height='13' rx='3' fill='%s' stroke='#7F6000' stroke-width='0.8'%s/>%s"
               "<title>%s</title></g>" % (gattr, bx, node.y + 4, bw - 2, bfill, battr,
                                          _t(bx + (bw - 2) / 2.0, node.y + 13.5, label, 8, 'middle', extra='data-badge-text="1"'),
                                          escape(tip)))
  return out


def _deco_svg( dg, state ):
  d = dg.deco
  c = d.meta
  out = []
  if( d.kind=='TAG' ):
    color = getattr(c, 'color', '#555555')
    nav = getattr(c, 'nav', None)
    attr = " class='nav' data-nav='%s|%s'" % (escape(str(nav[0])), escape(str(nav[1]))) if nav else ''
    dash = " stroke-dasharray='2 1.5'" if getattr(c, 'dashed', False) else ''
    out.append("<g%s><rect x='%.1f' y='%.1f' width='%.1f' height='%.1f' rx='3.5' fill='%s' stroke='%s' "
               "stroke-width='1.1'%s/>%s<title>%s</title></g>"
               % (attr, dg.x, dg.y, dg.w, dg.h, getattr(c, 'fill', '#FFFFFF'), color, dash,
                  _t(dg.x + dg.w / 2.0, dg.y + DECO_H - 4, d.label, 7.4, 'middle', 'bold', color),
                  escape(tips.tag_tip(c))))
    return out
  if( d.kind=='ISO' ):
    st = state.get('iso:' + c.strategy) if c is not None else None
    fill = ISO_FILL.get(st, '#FFFFFF')
    stroke = ISO_STROKE
    clamp = c.clamp if c is not None else '0'
  else:
    fill = LS_FILL
    stroke = LS_STROKE
    clamp = ''
  path = gate_path(d.kind, clamp, dg.x, dg.y, dg.w, dg.h)
  dash = " stroke-dasharray='2 1.5'" if (c is not None and c.placement=='fanout_load') else ''
  attr = " data-iso='%s'" % escape(c.strategy) if (c is not None and d.kind=='ISO') else ''
  gattr = " class='nav' data-nav='%s|%s'" % (d.kind.lower(), escape(c.strategy)) if c is not None else ''
  out.append("<g%s><path d='%s' fill='%s' stroke='%s' stroke-width='1.2'%s%s/>%s<title>%s</title></g>"
             % (gattr, path, fill, stroke, dash, attr,
                _t(dg.x + dg.w * (0.42 if d.kind=='ISO' else 0.34), dg.y + DECO_H - 3.5,
                   (clamp if d.kind=='ISO' and clamp in ('0', '1') else ('LS' if d.kind=='LS' else 'L')), 8, 'middle',
                   'bold', stroke),
                escape(tips.deco_tip(d)) if c is not None else ''))
  return out


#------------------------------------------------------------------------------
# timeline
#------------------------------------------------------------------------------
def render_timeline_svg( analysis, fmt_time, width=1200, row_h=20, label_w=260, groups=None, t0=0, t1=None ):
  t1 = t1 if t1 is not None else max(analysis.end_time, 1)
  span = max(t1 - t0, 1)
  plot_w = width - label_w - 20
  rows = []
  for gname, tracks in analysis.track_groups().items():
    if( groups is not None and gname not in groups ):
      continue
    rows.append(('header', gname, None))
    for tk in tracks:
      rows.append(('track', tk.label, tk))
  viol_rows = [v for v in analysis.violations if v.end>v.start or v.start>0]
  codes = []
  for v in viol_rows:
    if( v.code not in codes ):
      codes.append(v.code)
  height = 40 + len(rows) * row_h + ((len(codes) + 1) * row_h + 10 if viol_rows else 0) + 20

  def X( t ):
    return label_w + (t - t0) * plot_w / span

  out = ["<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 %d %d' width='%d' height='%d' class='timeline' "
         "data-t0='%d' data-t1='%d' data-x0='%d' data-pw='%d'>" % (width, height, width, height, t0, t1, label_w, plot_w)]
  out.append("<rect x='0' y='0' width='%d' height='%d' fill='#FFFFFF'/>" % (width, height))
  ticks = 10
  for k in range(ticks + 1):
    t = t0 + span * k / ticks
    x = X(t)
    out.append("<line x1='%.1f' y1='24' x2='%.1f' y2='%d' stroke='#EEEEEE'/>" % (x, x, height - 10))
    out.append(_t(x, 18, fmt_time(int(t)), 9, 'middle', fill='#555'))
  y = 30
  for kind, label, tk in rows:
    if( kind=='header' ):
      out.append("<rect x='0' y='%d' width='%d' height='%d' fill='#F3F6FA'/>" % (y, width, row_h))
      out.append(_t(6, y + row_h - 6, label, 10.5, weight='bold', fill='#1F3B5B', title=group_tip(label)))
      y += row_h
      continue
    out.append(_t(14, y + row_h - 6, _short(label, 34), 9.5, title=track_tip(tk, gui=False)))
    if( tk.kind=='signal' ):
      out.extend(_signal_row(tk, X, y, row_h, t0, t1))
    else:
      for a, b, v in tk.intervals(t1):
        if( b<t0 or a>t1 ):
          continue
        xa = X(max(a, t0))
        xb = X(min(b, t1))
        if( xb - xa<0.3 ):
          continue
        out.append("<rect x='%.1f' y='%d' width='%.1f' height='%d' fill='%s' stroke='#FFFFFF' stroke-width='0.6'>"
                   "<title>%s</title></rect>" % (xa, y + 3, xb - xa, row_h - 6, state_color(v),
                                                 escape(segment_tip(tk, v, a, min(b, t1), fmt_time))))
        if( xb - xa>len(str(v)) * 6 + 6 ):
          out.append(_t((xa + xb) / 2.0, y + row_h - 7, v, 8.5, 'middle', fill='#222', extra=NO_POINTER))
    y += row_h
  if( viol_rows ):
    out.append("<rect x='0' y='%d' width='%d' height='%d' fill='#FBEAEA'/>" % (y, width, row_h))
    out.append(_t(6, y + row_h - 6, 'Violations', 10.5, weight='bold', fill='#990000', title=group_tip('Violations')))
    y += row_h
    for code in codes:
      out.append(_t(14, y + row_h - 6, code, 9.5, fill='#990000', title=violation_row_tip(code)))
      for v in viol_rows:
        if( v.code!=code ):
          continue
        xa = X(max(v.start, t0))
        xb = max(X(min(v.end, t1)), xa + 4)
        color = '#CC0000' if v.severity=='error' else '#E69138'
        out.append("<rect x='%.1f' y='%d' width='%.1f' height='%d' fill='%s'><title>%s</title></rect>"
                   % (xa, y + 3, xb - xa, row_h - 6, color, escape(violation_tip(v, fmt_time))))
        out.append("<path d='M %.1f %d l -4 -6 h 8 z' fill='%s'/>" % (xa, y + 3, color))
      y += row_h
  out.append("<line class='cursor' x1='%d' y1='24' x2='%d' y2='%d' stroke='#B45F06' stroke-width='1.5' visibility='hidden'/>"
             % (label_w, label_w, height - 10))
  out.append('</svg>')
  return '\n'.join(out)


def _short( text, n ):
  text = str(text)
  return text if len(text)<=n else '…' + text[-(n - 1):]


def _signal_row( tk, X, y, row_h, t0, t1 ):
  out = []
  ivs = tk.intervals(t1)
  hi = y + 4
  lo = y + row_h - 4
  if( tk.width==1 ):
    pts = []
    for a, b, v in ivs:
      if( b<t0 or a>t1 ):
        continue
      xa = X(max(a, t0))
      xb = X(min(b, t1))
      if( v is None ):
        out.append("<rect x='%.1f' y='%d' width='%.1f' height='%d' fill='#F4CCCC'/>" % (xa, hi, max(xb - xa, 0.5), lo - hi))
        yy = (hi + lo) / 2.0
      else:
        yy = hi if v else lo
      pts.append('%.1f,%.1f %.1f,%.1f' % (xa, yy, xb, yy))
    if( pts ):
      dash = " stroke-dasharray='4 2'" if tk.meta.get('dashed') else ''
      out.append("<polyline points='%s' fill='none' stroke='%s' stroke-width='1.3'%s/>"
                 % (' '.join(pts), tk.meta.get('color') or '#1E8E3E', dash))
  else:
    for a, b, v in ivs:
      if( b<t0 or a>t1 ):
        continue
      xa = X(max(a, t0))
      xb = X(min(b, t1))
      fill = '#F4CCCC' if v is None else '#FFFFFF'
      out.append("<rect x='%.1f' y='%d' width='%.1f' height='%d' fill='%s' stroke='#1E8E3E'/>" % (xa, hi, max(xb - xa, 0.5), lo - hi, fill))
      txt = 'x' if v is None else ('%X' % v if isinstance(v, int) else str(v))
      if( xb - xa>len(txt) * 6 + 4 ):
        out.append(_t((xa + xb) / 2.0, lo - 3, txt, 8.5, 'middle'))
  return out
