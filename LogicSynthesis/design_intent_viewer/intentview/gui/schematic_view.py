"""Qt schematic view (QGraphicsScene built from layout geometry)."""

import math

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QAction, QBrush, QColor, QFontDatabase, QKeySequence, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QGraphicsPathItem, QGraphicsRectItem, QGraphicsScene, QGraphicsSimpleTextItem,
                               QGraphicsView, QHBoxLayout, QLabel, QSpinBox, QStyle, QToolButton, QVBoxLayout, QWidget)

from ..render.style import (ISO_FILL, ISO_STROKE, LS_FILL, LS_STROKE, STATE_FILL, STATE_TEXT, WIRE_COLORS,
                            wire_width)
from ..ja import schematic as tips
from ..schematic.layout import scope_label_anchor


def wire_color( wire ):
  """Colour of a wire: per-wire override (meta['color'], e.g. the SDC clock) or the kind colour."""
  if( wire is None ):
    return '#202020'
  return wire.meta.get('color') or WIRE_COLORS.get(wire.kind, '#202020')


def mono( size=9, bold=False ):
  f = QFontDatabase.systemFont(QFontDatabase.FixedFont)
  f.setPointSizeF(size)
  f.setBold(bold)
  return f


def _text( scene, x, y, text, size=8.0, color='#222222', bold=False, anchor='left' ):
  item = QGraphicsSimpleTextItem(str(text))
  item.setFont(mono(size, bold))
  item.setBrush(QBrush(QColor(color)))
  br = item.boundingRect()
  if( anchor=='right' ):
    x -= br.width()
  elif( anchor=='center' ):
    x -= br.width() / 2.0
  item.setPos(x, y - br.height() / 2.0)
  scene.addItem(item)
  return item


def gate_qpath( kind, clamp, x, y, w, h ):
  p = QPainterPath()
  if( kind=='LS' ):
    p.moveTo(x, y)
    p.lineTo(x + w, y + h / 2.0)
    p.lineTo(x, y + h)
    p.closeSubpath()
    return p
  if( clamp=='1' ):
    p.moveTo(x, y)
    p.quadTo(x + w * 0.3, y + h / 2.0, x, y + h)
    p.quadTo(x + w * 0.72, y + h, x + w, y + h / 2.0)
    p.quadTo(x + w * 0.72, y, x, y)
    p.closeSubpath()
    return p
  if( clamp in ('latch', 'Z', 'z') ):
    p.addRect(x, y, w, h)
    return p
  r = h / 2.0
  p.moveTo(x, y)
  p.lineTo(x + w - r, y)
  p.arcTo(QRectF(x + w - 2 * r, y, 2 * r, 2 * r), 90, -180)
  p.lineTo(x, y + h)
  p.closeSubpath()
  return p


class NodeItem( QGraphicsRectItem ):

  def __init__( self, node, view ):
    super().__init__(node.x, node.y, node.w, node.h)
    self.node = node
    self.view = view
    self.setAcceptHoverEvents(True)
    self.setPen(QPen(QColor('#000000'), 1.3))
    self.setBrush(QBrush(QColor('#FFFFFF')))
    self.setToolTip(tips.node_tip(node))
    self.setCursor(Qt.PointingHandCursor)

  def mouseDoubleClickEvent( self, ev ):
    path = self.node.meta.get('path')
    if( path is not None and self.node.kind=='inst' ):
      self.view.openScope.emit(path)
    super().mouseDoubleClickEvent(ev)

  def hoverEnterEvent( self, ev ):
    self.setPen(QPen(QColor('#E69138'), 2.4))
    super().hoverEnterEvent(ev)

  def hoverLeaveEvent( self, ev ):
    self.setPen(QPen(QColor('#000000'), 1.3))
    super().hoverLeaveEvent(ev)


class WireItem( QGraphicsPathItem ):

  def __init__( self, wire, view ):
    path = QPainterPath()
    for a, b in wire.segments:
      path.moveTo(a[0], a[1])
      path.lineTo(b[0], b[1])
    super().__init__(path)
    self.wire = wire
    self.view = view
    self.color = QColor(wire_color(wire))
    self.width = wire_width(wire.kind, wire.width) + (0.6 if wire.meta.get('color') else 0.0)
    self.setPen(self._pen(self.color, self.width))
    self.setAcceptHoverEvents(True)
    self.setToolTip(tips.wire_tip(wire))
    self.setZValue(1)

  @staticmethod
  def _pen( color, width ):
    pen = QPen(color, width)
    pen.setCapStyle(Qt.SquareCap)
    pen.setCosmetic(False)
    return pen

  def shape( self ):
    from PySide6.QtGui import QPainterPathStroker
    st = QPainterPathStroker()
    st.setWidth(6)
    return st.createStroke(self.path())

  def hoverEnterEvent( self, ev ):
    self.setPen(self._pen(QColor('#FF6D00'), self.width + 1.6))
    super().hoverEnterEvent(ev)

  def hoverLeaveEvent( self, ev ):
    self.setPen(self._pen(self.color, self.width))
    super().hoverLeaveEvent(ev)

  def set_color( self, color ):
    self.color = QColor(color)
    self.setPen(self._pen(self.color, self.width))

  def set_emphasis( self, on, color=None ):
    """Thick glow for a highlighted clock (SDC: timeline / statement selection)."""
    if( on ):
      self.setPen(self._pen(QColor(color or self.color), self.width + 3.0))
      self.setZValue(1.5)
    else:
      self.setPen(self._pen(self.color, self.width))
      self.setZValue(1)


class SchematicView( QGraphicsView ):
  """Draws one Geometry; apply_state() recolours for a time point."""

  openScope = Signal(str)
  zoomChanged = Signal(float)
  cellActivated = Signal(str, str)   # double-click on a UPF cell / badge: kind (iso, ls, ret, switch), strategy key

  MIN_ZOOM = 0.05
  MAX_ZOOM = 8.0

  def __init__( self, parent=None ):
    super().__init__(parent)
    self.setScene(QGraphicsScene(self))
    self.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
    self.setDragMode(QGraphicsView.ScrollHandDrag)
    self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
    self.setBackgroundBrush(QBrush(QColor('#FFFFFF')))
    self.geo = None
    self.colors = {}
    self.highlight_clock_name = None
    self.highlight_clock_color = None
    self._reset_refs()

  def _reset_refs( self ):
    self.dom_rects = []
    self.dom_hatch = []
    self.dom_text = []
    self.iso_items = []
    self.switch_items = []
    self.psw_badges = []
    self.ret_badges = []
    self.supply_wires = []
    self.time_label = None
    self.upf_items = {}       # graphics item -> (kind, key) of the UPF statement behind it
    self.deco_items = []      # (strategy key, item, normal pen)
    self.dyn_tips = []        # (item, function(state) -> tooltip): tooltips that show the state at the cursor
    self.wire_items = []
    self.clock_items = []     # (clock name, item, normal pen): SDC clock tags / badges
    self._decos_at = {}

  # ----- building ------------------------------------------------------------------
  def show_geometry( self, geo, colors, keep_view=False ):
    sc = self.scene()
    sc.clear()
    self._reset_refs()
    self.geo = geo
    self.colors = colors
    for d in geo.decos:
      self._decos_at.setdefault((d.deco.node, d.deco.pin, d.deco.side), []).append(d.deco)
    if( geo.frame is not None ):
      fx, fy, fw, fh = geo.frame
      fdom = geo.frame_meta.get('domain', '')
      stroke = QColor(colors.get(fdom, ('#555555', ''))[0])
      fr = sc.addRect(fx, fy, fw, fh, QPen(stroke, 1.6))
      fr.setZValue(-10)
      label = geo.frame_title + ('   {%s}' % geo.frame_meta['domain_label'] if geo.frame_meta.get('domain_label') else '')
      ft = _text(sc, fx + 8, fy + 11, label, 9.5, stroke.name(), True)
      ft.setToolTip(tips.frame_tip(geo))
    for node in geo.nodes.values():
      if( node.kind not in ('inst', 'switch', 'domain', 'supply') ):
        continue
      dname = node.meta.get('domain', '')
      stroke, fill = self.colors.get(dname, ('#888888', '#F2F2F2'))
      if( node.kind=='supply' ):
        stroke, fill = ('#C0392B', '#FBE3E0')
      path = QPainterPath()
      path.addRoundedRect(QRectF(node.x - 6, node.y - 6, node.w + 12, node.h + 12), 7, 7)
      pen = QPen(QColor(stroke), 1.2)
      if( node.kind=='switch' ):
        pen.setStyle(Qt.DashLine)
      halo = sc.addPath(path, pen, QBrush(QColor(fill)))
      halo.setZValue(-5)
      halo.setToolTip(tips.halo_tip(node))
    for wire in geo.wires:
      item = WireItem(wire, self)
      sc.addItem(item)
      self.wire_items.append(item)
      if( wire.meta.get('group') ):
        self.supply_wires.append((wire.meta['group'], item))
        self.dyn_tips.append((item, lambda st, w=wire: tips.wire_tip(w, st)))
    by_net = {wr.net: wr for wr in geo.wires}
    for x, y, net in geo.junctions:
      color = QColor(wire_color(by_net.get(net)))
      dot = sc.addEllipse(x - 3.2, y - 3.2, 6.4, 6.4, QPen(Qt.NoPen), QBrush(color))
      dot.setZValue(2)
      dot.setToolTip('分岐点: ネット %s がここで枝分かれします' % net)
    for s in geo.stubs:
      wr = by_net.get(s.net)
      pen = QPen(QColor(wire_color(wr) if wr is not None else WIRE_COLORS.get(s.kind, '#202020')), 1.2)
      pen.setStyle(Qt.DashLine)
      ln = sc.addLine(s.x1, s.y1, s.x2, s.y2, pen)
      ln.setToolTip(tips.stub_tip(s))
      if( s.side=='out' ):
        lt = _text(sc, s.x2 + 3, s.y1, s.label, 7.0, '#555555')
      else:
        lt = _text(sc, s.x1 - 3, s.y1, s.label, 7.0, '#555555', anchor='right')
      lt.setToolTip(tips.stub_tip(s))
    for node in geo.nodes.values():
      self._add_node(node)
    for d in geo.decos:
      self._add_deco(d)
    self.time_label = _text(sc, geo.width - 10, 16, 't', 9.5, '#B45F06', True, 'right')
    self.time_label.setText('')
    self.time_label.setToolTip('表示している時刻 (タイムラインのカーソルの位置)。色はこの時刻の状態です')
    if( self.highlight_clock_name ):
      self.highlight_clock(self.highlight_clock_name, self.highlight_clock_color)
    self.time_label.setZValue(20)
    sc.setSceneRect(QRectF(0, 0, geo.width + 20, geo.height + 30))
    if( not keep_view ):
      self.fit()

  def _add_node( self, node ):
    sc = self.scene()
    if( node.kind in ('upf_in', 'upf_out') ):
      path = QPainterPath()
      path.addRoundedRect(QRectF(node.x, node.y + 1, node.w, node.h - 2), 8, 8)
      pen = QPen(QColor('#7A4EAB'), 1.0)
      pen.setStyle(Qt.DashLine)
      it = sc.addPath(path, pen, QBrush(QColor('#F3EEFB')))
      it.setToolTip(tips.node_tip(node))
      it.setZValue(3)
      t = _text(sc, node.x + node.w / 2.0, node.y + node.h / 2.0, node.title, 7.2, '#5B2C8F', anchor='center')
      t.setZValue(4)
      t.setToolTip(tips.node_tip(node))
      return
    if( node.kind in ('scope_in', 'scope_out') ):
      x, y, w, h = node.x, node.y, node.w, node.h
      path = QPainterPath()
      path.moveTo(x, y + 2)
      path.lineTo(x + w - 5, y + 2)
      path.lineTo(x + w, y + h / 2.0)
      path.lineTo(x + w - 5, y + h - 2)
      path.lineTo(x, y + h - 2)
      path.closeSubpath()
      it = sc.addPath(path, QPen(QColor('#333333'), 1.0), QBrush(QColor('#FFFFFF')))
      it.setZValue(3)
      tip = tips.scope_port_tip(node, self.geo.frame_title if self.geo is not None else '')
      it.setToolTip(tip)
      lx, ly, align = scope_label_anchor(node)
      lab = _text(sc, lx, ly, node.title, 7.6, '#333333', anchor=align)
      lab.setZValue(4)
      lab.setToolTip(tip)
      return
    item = NodeItem(node, self)
    item.setZValue(3)
    sc.addItem(item)
    if( node.kind in ('inst', 'domain', 'switch') ):
      self.dyn_tips.append((item, lambda st, n=node: tips.node_tip(n, st)))
    dname = node.meta.get('domain', '')
    if( node.kind=='switch' ):
      self.switch_items.append((node.meta.get('switch', ''), item))
    elif( node.kind in ('inst', 'domain') and dname ):
      self.dom_rects.append((dname, item))
      hatch = sc.addRect(node.x, node.y, node.w, node.h, QPen(Qt.NoPen), QBrush(QColor('#8A9099'), Qt.BDiagPattern))
      hatch.setZValue(3.5)
      hatch.setVisible(False)
      hatch.setAcceptedMouseButtons(Qt.NoButton)
      self.dom_hatch.append((dname, hatch))
      st = _text(sc, node.x + node.w - 8, node.y + node.h - 12, 'OFF', 9.5, '#7F7F7F', True, 'right')
      st.setText('')
      st.setZValue(4)
      self.dom_text.append((dname, st, node.x + node.w - 8))
      self.dyn_tips.append((st, lambda state, d=dname: tips.state_tip(d, (state or {}).get('domain:' + d))))
    t = _text(sc, node.x + 6, node.y + 10, node.title, 8.6, '#111111', True)
    t.setZValue(4)
    if( node.subtitle ):
      color = self.colors.get(dname, ('#666666', ''))[0]
      t2 = _text(sc, node.x + 6, node.y + 23, node.subtitle, 7.4, color)
      t2.setZValue(4)
    bx = node.x + node.w - 4
    for b in node.meta.get('badges', []):
      bx -= 30
      fill = getattr(b, 'fill', None) or '#FFF2CC'
      stroke = getattr(b, 'stroke', None) or '#7F6000'
      r = sc.addRect(bx, node.y + 4, 28, 13, QPen(QColor(stroke), 0.8), QBrush(QColor(fill)))
      r.setZValue(5)
      nav = getattr(b, 'nav', None)
      r.setToolTip(tips.badge_tip(b))
      txt = _text(sc, bx + 14, node.y + 10.5, b.kind, 6.4, '#222222', anchor='center')
      txt.setZValue(6)
      txt.setAcceptedMouseButtons(Qt.NoButton)
      if( not nav ):
        self.dyn_tips.append((r, lambda st, bb=b: tips.badge_tip(bb, st)))
      if( nav ):
        self.upf_items[r] = tuple(nav)
        self.deco_items.append((nav[1], r, QPen(r.pen())))
        if( nav[0]=='clock' ):
          self.clock_items.append((nav[1], r, QPen(r.pen())))
        continue
      self.upf_items[r] = ('switch' if b.kind=='PSW' else 'ret', b.detail.get('key', ''))
      self.deco_items.append((b.detail.get('key', ''), r, QPen(r.pen())))
      if( b.kind=='PSW' ):
        self.psw_badges.append((b.detail.get('key', ''), r, txt))
      else:
        self.ret_badges.append((b.detail.get('key', ''), r, txt))
    in_off = 6 + node.in_deco * 28
    out_off = 6 + node.out_deco * 28
    for p in node.inputs:
      pg = self.geo.pins.get((node.id, p.name, 'in'))
      if( pg is None ):
        continue
      lab = (p.label or p.name) + (' [%d]' % p.width if p.width and p.width>1 and 'bundle' not in p.meta else '')
      tt = _text(self.scene(), node.x + in_off, pg.y, lab, 7.4)
      tt.setZValue(4)
      tt.setToolTip(tips.pin_tip(node, p, 'in', self._decos_at.get((node.id, p.name, 'in'), [])))
    for p in node.outputs:
      pg = self.geo.pins.get((node.id, p.name, 'out'))
      if( pg is None ):
        continue
      lab = (p.label or p.name) + (' [%d]' % p.width if p.width and p.width>1 and 'bundle' not in p.meta else '')
      tt = _text(self.scene(), node.x + node.w - out_off, pg.y, lab, 7.4, anchor='right')
      tt.setZValue(4)
      tt.setToolTip(tips.pin_tip(node, p, 'out', self._decos_at.get((node.id, p.name, 'out'), [])))

  def _add_tag( self, dg ):
    """Generic labelled tag (SDC: clock source, I/O delay, exception, case analysis, crossing)."""
    sc = self.scene()
    c = dg.deco.meta
    color = QColor(getattr(c, 'color', '#555555'))
    path = QPainterPath()
    path.addRoundedRect(QRectF(dg.x, dg.y, dg.w, dg.h), 3.5, 3.5)
    pen = QPen(color, 1.1)
    if( getattr(c, 'dashed', False) ):
      pen.setStyle(Qt.DashLine)
    item = sc.addPath(path, pen, QBrush(QColor(getattr(c, 'fill', '#FFFFFF'))))
    item.setZValue(7)
    nav = getattr(c, 'nav', None)
    item.setToolTip(tips.tag_tip(c))
    if( nav ):
      self.upf_items[item] = tuple(nav)
      self.deco_items.append((nav[1], item, QPen(pen)))
      if( nav[0]=='clock' ):
        self.clock_items.append((nav[1], item, QPen(pen)))
    t = _text(sc, dg.x + dg.w / 2.0, dg.y + dg.h / 2.0, dg.deco.label, 5.9, color.name(), True, 'center')
    t.setZValue(8)
    t.setAcceptedMouseButtons(Qt.NoButton)      # the tag shape below carries the tooltip

  def _add_deco( self, dg ):
    if( dg.deco.kind=='TAG' ):
      self._add_tag(dg)
      return
    sc = self.scene()
    d = dg.deco
    c = d.meta
    clamp = c.clamp if (c is not None and d.kind=='ISO') else ''
    path = gate_qpath(d.kind, clamp, dg.x, dg.y, dg.w, dg.h)
    if( d.kind=='ISO' ):
      pen = QPen(QColor(ISO_STROKE), 1.2)
      brush = QBrush(QColor('#FFFFFF'))
    else:
      pen = QPen(QColor(LS_STROKE), 1.2)
      brush = QBrush(QColor(LS_FILL))
    if( c is not None and c.placement=='fanout_load' ):
      pen.setStyle(Qt.DashLine)
    item = sc.addPath(path, pen, brush)
    item.setZValue(7)
    item.setToolTip(tips.deco_tip(d))
    if( c is not None ):
      self.upf_items[item] = (d.kind.lower(), c.strategy)
      if( d.kind=='ISO' ):
        self.dyn_tips.append((item, lambda st, dd=d: tips.deco_tip(dd, st)))
      self.deco_items.append((c.strategy, item, QPen(pen)))
    label = clamp if (d.kind=='ISO' and clamp in ('0', '1')) else ('LS' if d.kind=='LS' else 'L')
    t = _text(sc, dg.x + dg.w * (0.42 if d.kind=='ISO' else 0.33), dg.y + dg.h / 2.0, label, 6.2,
              pen.color().name(), True, 'center')
    t.setZValue(8)
    t.setAcceptedMouseButtons(Qt.NoButton)      # no tooltip of its own: the cell below shows the (live) explanation
    if( d.kind=='ISO' and c is not None ):
      self.iso_items.append((c.strategy, item))

  # ----- state ------------------------------------------------------------------
  def apply_state( self, state ):
    state = state or {}
    for dname, item in self.dom_rects:
      st = state.get('domain:' + dname)
      item.setBrush(QBrush(QColor(STATE_FILL.get(st, '#FFFFFF'))))
    for dname, hatch in self.dom_hatch:
      st = state.get('domain:' + dname)
      hatch.setVisible(st in ('OFF', 'UNKNOWN'))
    for dname, text, right in self.dom_text:
      st = state.get('domain:' + dname)
      text.setText(STATE_TEXT.get(st, ''))
      text.setX(right - text.boundingRect().width())
    for key, item in self.iso_items:
      st = state.get('iso:' + key)
      item.setBrush(QBrush(QColor(ISO_FILL.get(st, '#FFFFFF'))))
    for name, item in self.switch_items:
      st = state.get('switch:' + name)
      item.setBrush(QBrush(QColor('#D9EAD3' if st=='ON' else ('#D0D3D6' if st=='OFF' else '#FFFFFF'))))
    for key, rect, txt in self.psw_badges:
      st = state.get('switch:' + key)
      rect.setBrush(QBrush(QColor('#B6D7A8' if st=='ON' else ('#CCCCCC' if st=='OFF' else '#FFF2CC'))))
    for key, rect, txt in self.ret_badges:
      sv = state.get('save:' + key)
      rv = state.get('restore:' + key)
      if( sv=='ACTIVE' ):
        rect.setBrush(QBrush(QColor('#9FC5E8')))
        txt.setText('SAVE')
      elif( rv=='ACTIVE' ):
        rect.setBrush(QBrush(QColor('#B6D7A8')))
        txt.setText('RSTR')
      else:
        rect.setBrush(QBrush(QColor('#FFF2CC')))
        txt.setText('RET')
    for gid, item in self.supply_wires:
      st = state.get('supply:' + gid)
      item.set_color('#AAAAAA' if st=='OFF' else WIRE_COLORS['supply'])
    for item, fn in self.dyn_tips:
      item.setToolTip(fn(state))
    if( self.time_label is not None ):
      label = state.get('__time_label', '')
      self.time_label.setText(label)
      if( self.geo is not None ):
        self.time_label.setX(self.geo.width - 10 - self.time_label.boundingRect().width())

  # ----- navigation ----------------------------------------------------------------
  def zoom_level( self ):
    return self.transform().m11()

  def set_zoom( self, z ):
    """Absolute zoom (1.0 = 100 %), kept within MIN_ZOOM..MAX_ZOOM."""
    z = max(self.MIN_ZOOM, min(self.MAX_ZOOM, float(z)))
    cur = self.zoom_level()
    if( cur<=0 ):
      self.resetTransform()
      cur = 1.0
    if( abs(z - cur)>1e-9 ):
      self.scale(z / cur, z / cur)
    self.zoomChanged.emit(self.zoom_level())

  def zoom( self, factor ):
    self.set_zoom(self.zoom_level() * factor)

  def fit( self ):
    """Whole diagram in the view."""
    rect = self.scene().sceneRect()
    if( rect.width()>0 ):
      self.fitInView(rect, Qt.KeepAspectRatio)
      z = self.zoom_level()
      if( z<self.MIN_ZOOM or z>self.MAX_ZOOM ):
        self.set_zoom(z)
        return
    self.zoomChanged.emit(self.zoom_level())

  def scrollbar_extent( self ):
    return self.style().pixelMetric(QStyle.PM_ScrollBarExtent)

  def fit_width( self, max_view_height=None ):
    """Diagram width = view width (scroll vertically for the rest)."""
    rect = self.scene().sceneRect()
    if( rect.width()<=0 ):
      return
    avail = self.viewport().width() + (self.verticalScrollBar().width() if self.verticalScrollBar().isVisible() else 0) - 4
    z = avail / rect.width()
    limit = max_view_height if max_view_height is not None else self.viewport().height()
    if( rect.height() * z>limit ):
      z = (avail - self.scrollbar_extent()) / rect.width()
    self.set_zoom(z)
    self.horizontalScrollBar().setValue(self.horizontalScrollBar().minimum())

  def content_size( self ):
    rect = self.scene().sceneRect()
    z = self.zoom_level()
    return rect.width() * z, rect.height() * z

  def wheelEvent( self, ev ):
    if( ev.modifiers() & Qt.ControlModifier ):
      self.zoom(1.18 if ev.angleDelta().y()>0 else 1 / 1.18)
      ev.accept()
      return
    super().wheelEvent(ev)

  def mouseDoubleClickEvent( self, ev ):
    item = self.itemAt(ev.pos())
    if( item is not None and item in self.upf_items ):
      kind, key = self.upf_items[item]
      self.cellActivated.emit(kind, key)
      ev.accept()
      return
    super().mouseDoubleClickEvent(ev)

  def highlight_strategy( self, key ):
    """Outline the cells / badges of one strategy (key '' clears)."""
    found = None
    for k, item, pen in self.deco_items:
      if( key and k==key ):
        hp = QPen(QColor('#1F5FBF'), 3.0)
        item.setPen(hp)
        if( found is None ):
          found = item
      else:
        item.setPen(pen)
    if( found is not None ):
      self.ensureVisible(found, 40, 40)
    return found is not None

  def highlight_clock( self, name, color=None ):
    """Emphasise the wires that carry one SDC clock (None clears); True when such a wire is in this view."""
    self.highlight_clock_name = name
    self.highlight_clock_color = color
    found = None
    for item in self.wire_items:
      on = bool(name) and name in (item.wire.meta.get('clocks') or [])
      item.set_emphasis(on, color)
      if( on and found is None ):
        found = item
    for ck, item, pen in self.clock_items:
      if( name and ck==name ):
        item.setPen(QPen(QColor(color or '#E69138'), 2.6))
        found = found or item
      else:
        item.setPen(pen)
    return found is not None

  def center_on_path( self, path ):
    if( self.geo is None ):
      return False
    for node in self.geo.nodes.values():
      if( node.meta.get('path')==path and node.kind=='inst' ):
        self.centerOn(QPointF(node.x + node.w / 2.0, node.y + node.h / 2.0))
        return True
    return False

  def render_png( self, path, scale=2.0 ):
    from PySide6.QtGui import QImage
    rect = self.scene().sceneRect()
    img = QImage(int(rect.width() * scale), int(rect.height() * scale), QImage.Format_ARGB32)
    img.fill(QColor('#FFFFFF'))
    painter = QPainter(img)
    painter.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
    self.scene().render(painter, QRectF(0, 0, img.width(), img.height()), rect)
    painter.end()
    return img.save(path)



class SchematicPane( QWidget ):
  """Schematic view with its own zoom bar.

  Zooming only scales the block diagram.  With "Auto height" on, the pane asks
  to shrink or grow with the zoomed diagram (heightRequest), so zooming out
  hands the freed space to the timeline below.
  """

  heightRequest = Signal(int)    # preferred pane height for the current zoom
  expandRequest = Signal()       # make the pane as tall as allowed before fitting

  def __init__( self, parent=None ):
    super().__init__(parent)
    self.view = SchematicView()
    self.bar = QWidget()
    self.bar.setObjectName('schbar')
    self.bar.setStyleSheet('#schbar{background:#F3F6F9;border-bottom:1px solid #D5DCE3}')
    hb = QHBoxLayout(self.bar)
    hb.setContentsMargins(6, 2, 6, 2)
    hb.setSpacing(4)
    title = QLabel('ブロック図')
    title.setStyleSheet('font-weight:bold;color:#1F3B5B')
    hb.addWidget(title)
    self.act_zoom_out = self._action('\u2212', 'ブロック図を縮小 (Ctrl+-)', lambda: self.view.zoom(1 / 1.25),
                                     [QKeySequence.ZoomOut, 'Ctrl+-'])
    self.act_zoom_in = self._action('+', 'ブロック図を拡大 (Ctrl++)', lambda: self.view.zoom(1.25),
                                    [QKeySequence.ZoomIn, 'Ctrl++', 'Ctrl+=', 'Ctrl+;'])
    self.act_fit = self._action('全体表示', '図の全体をペインに収める (F)', self.fit, ['F'])
    self.act_fit_width = self._action('幅に合わせる', '図の幅をペインの幅に合わせる (Shift+F)', self.fit_width, ['Shift+F'])
    self.act_100 = self._action('100%', '実寸で表示 (Ctrl+1)', lambda: self.view.set_zoom(1.0), ['Ctrl+1'])
    self.act_auto = self._action('高さ自動', '倍率に合わせてこのペインの高さを変え、空いた分をタイムチャートに回します '
                                 '(ペインの下のバーをドラッグすると最大の高さを決められます)', self._auto_toggled)
    self.act_auto.setCheckable(True)
    self.act_auto.setChecked(True)
    hb.addWidget(self._button(self.act_zoom_out, 26))
    self.spin = QSpinBox()
    self.spin.setRange(int(SchematicView.MIN_ZOOM * 100), int(SchematicView.MAX_ZOOM * 100))
    self.spin.setSuffix(' %')
    self.spin.setSingleStep(10)
    self.spin.setKeyboardTracking(False)
    self.spin.setToolTip('ブロック図の倍率 (値を入れて Enter)')
    self.spin.setFixedWidth(80)
    hb.addWidget(self.spin)
    hb.addWidget(self._button(self.act_zoom_in, 26))
    for act in (self.act_fit, self.act_fit_width, self.act_100, self.act_auto):
      hb.addWidget(self._button(act))
    hint = QLabel('Ctrl+ホイール: 拡大・縮小   ドラッグ: 移動   ダブルクリック: モジュールを開く   下のバー: ペインの高さ')
    hint.setStyleSheet('color:#6B7785')
    hb.addStretch(1)
    hb.addWidget(hint)
    lay = QVBoxLayout(self)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(0)
    lay.addWidget(self.bar)
    lay.addWidget(self.view, 1)
    self.view.zoomChanged.connect(self._zoomed)
    self.spin.valueChanged.connect(lambda v: self.view.set_zoom(v / 100.0))
    self.max_view_height = None

  def _action( self, text, tip, slot, keys=() ):
    act = QAction(text, self)
    act.setToolTip(tip)
    act.triggered.connect(slot)
    seqs = []
    for k in keys:
      for seq in QKeySequence.keyBindings(k) if isinstance(k, QKeySequence.StandardKey) else [QKeySequence(k)]:
        if( not seq.isEmpty() and seq.toString() not in [x.toString() for x in seqs] ):
          seqs.append(seq)
    if( seqs ):
      act.setShortcuts(seqs)
    return act

  def _button( self, act, width=None ):
    btn = QToolButton()
    btn.setDefaultAction(act)
    btn.setAutoRaise(False)
    if( width ):
      btn.setFixedWidth(width)
    return btn

  @property
  def auto_height( self ):
    return self.act_auto.isChecked()

  def _auto_toggled( self ):
    if( self.auto_height ):
      self.heightRequest.emit(self.preferred_height())
    else:
      self.expandRequest.emit()

  def _zoomed( self, z ):
    self.spin.blockSignals(True)
    self.spin.setValue(int(round(z * 100)))
    self.spin.blockSignals(False)
    if( self.auto_height ):
      self.heightRequest.emit(self.preferred_height())

  def chrome_height( self ):
    """Bar + view frame: pane height minus the diagram area."""
    return self.bar.sizeHint().height() + 2 * self.view.frameWidth()

  def preferred_height( self ):
    cw, ch = self.view.content_size()
    view_w = self.view.width() - 2 * self.view.frameWidth()
    extra = self.view.scrollbar_extent() if cw>view_w + 0.5 else 0
    return int(math.ceil(self.chrome_height() + ch + extra + 4))

  def fit( self ):
    self.expandRequest.emit()
    self.view.fit()

  def fit_width( self ):
    self.expandRequest.emit()
    limit = self.max_view_height if self.max_view_height is not None else None
    self.view.fit_width(limit)
