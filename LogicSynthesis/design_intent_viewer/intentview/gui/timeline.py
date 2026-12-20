"""Power timeline widget (domains / supplies / switches / isolation / retention / PST)."""

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QPainter, QPen
from PySide6.QtWidgets import QScrollArea, QScrollBar, QVBoxLayout, QWidget

from ..ja.gui import group_label, track_label_ja
from ..ja.timeline import CLICK_CLOCK, group_tip, label_tips, violation_row_tip, violation_tip
from ..render.style import state_color
from .schematic_view import mono

LABEL_W = 270
ROW_H = 20
RULER_H = 26


class _Rows:

  def __init__( self, analysis ):
    self.rows = []
    self.index = {}
    if( analysis is None ):
      return
    for gname, tracks in analysis.track_groups().items():
      self.rows.append(('header', gname, None))
      for tk in tracks:
        self.index[tk.key] = len(self.rows)
        self.rows.append(('track', tk.label, tk))
    codes = []
    for v in analysis.violations:
      if( v.code!='SIGNAL_NOT_FOUND' and v.code not in codes ):
        codes.append(v.code)
    if( codes ):
      self.rows.append(('header', 'Violations', None))
      for code in codes:
        self.rows.append(('viol', code, [v for v in analysis.violations if v.code==code]))


class _Canvas( QWidget ):

  def __init__( self, owner ):
    super().__init__()
    self.owner = owner
    self.setMouseTracking(True)
    self._drag = None

  def sizeHint( self ):
    from PySide6.QtCore import QSize
    return QSize(800, max(1, len(self.owner.rows.rows)) * ROW_H + 8)

  def paintEvent( self, ev ):
    o = self.owner
    p = QPainter(self)
    p.setRenderHint(QPainter.Antialiasing, False)
    p.fillRect(self.rect(), QColor('#FFFFFF'))
    w = self.width()
    vis_top = ev.rect().top()
    vis_bot = ev.rect().bottom()
    font = mono(7.8)
    bold = mono(8.2, True)
    for i, (kind, label, data) in enumerate(o.rows.rows):
      y = i * ROW_H
      if( y + ROW_H<vis_top or y>vis_bot ):
        continue
      if( kind=='header' ):
        p.fillRect(0, y, w, ROW_H, QColor('#EEF3F8' if label!='Violations' else '#FBEAEA'))
        p.setFont(bold)
        p.setPen(QColor('#1F3B5B' if label!='Violations' else '#990000'))
        p.drawText(6, y + ROW_H - 6, group_label(label))
        continue
      if( kind=='track' and data.key in o.highlight ):
        p.fillRect(0, y, w, ROW_H, QColor('#FFF3B0'))
        p.fillRect(0, y, 4, ROW_H, QColor('#E69138'))
      p.setFont(font)
      p.setPen(QColor('#222222' if kind!='viol' else '#990000'))
      label = track_label_ja(label) if kind=='track' else label
      text = label if len(label)<=38 else '…' + label[-37:]
      p.drawText(14, y + ROW_H - 6, text)
      if( kind=='track' ):
        if( data.kind=='signal' ):
          self._signal(p, data, y)
        else:
          self._states(p, data, y)
      else:
        self._viols(p, data, y)
      p.setPen(QColor('#F2F2F2'))
      p.drawLine(LABEL_W, y + ROW_H - 1, w, y + ROW_H - 1)
    p.setPen(QColor('#C8D0D8'))
    p.drawLine(LABEL_W - 1, 0, LABEL_W - 1, self.height())
    self._overlays(p)
    if( o.cursor is not None ):
      x = o.t2x(o.cursor)
      if( x>=LABEL_W ):
        p.setPen(QPen(QColor('#B45F06'), 1.5))
        p.drawLine(int(x), 0, int(x), self.height())
    p.end()

  def _overlays( self, p ):
    """Arrows between rows (e.g. SDC launch -> capture edges): dicts from, to, t0, t1, kind, label."""
    o = self.owner
    if( not o.overlays ):
      return
    from PySide6.QtCore import QPointF
    from PySide6.QtGui import QPolygonF
    p.setRenderHint(QPainter.Antialiasing, True)
    for k, a in enumerate(o.overlays):
      ra = o.rows.index.get(a['from'])
      rb = o.rows.index.get(a['to'])
      if( ra is None or rb is None ):
        continue
      xa = o.t2x(a['t0'])
      xb = o.t2x(a['t1'])
      if( max(xa, xb)<LABEL_W ):
        continue
      ya = ra * ROW_H + ROW_H / 2.0
      yb = rb * ROW_H + ROW_H / 2.0
      color = QColor('#1F5FBF' if a.get('kind')=='setup' else '#D35400')
      pen = QPen(color, 2.0)
      if( a.get('kind')=='hold' ):
        pen.setStyle(Qt.DashLine)
      p.setPen(pen)
      p.drawLine(QPointF(xa, ya), QPointF(xb, yb))
      thin = QPen(color, 0.8)
      thin.setStyle(Qt.DotLine)
      p.setPen(thin)
      p.drawLine(QPointF(xa, min(ya, yb) - ROW_H / 2.0), QPointF(xa, max(ya, yb) + ROW_H / 2.0))
      p.drawLine(QPointF(xb, min(ya, yb) - ROW_H / 2.0), QPointF(xb, max(ya, yb) + ROW_H / 2.0))
      import math
      ang = math.atan2(yb - ya, xb - xa)
      head = QPolygonF([QPointF(xb, yb), QPointF(xb - 9 * math.cos(ang - 0.4), yb - 9 * math.sin(ang - 0.4)),
                        QPointF(xb - 9 * math.cos(ang + 0.4), yb - 9 * math.sin(ang + 0.4))])
      p.setPen(Qt.NoPen)
      p.setBrush(QBrush(color))
      p.drawPolygon(head)
      label = a.get('label', '')
      if( label ):
        p.setFont(mono(8.0, True))
        fm = p.fontMetrics()
        w = fm.horizontalAdvance(label) + 8
        xm = max(LABEL_W + 2, (xa + xb) / 2.0 - w / 2.0)
        ym = (ya + yb) / 2.0 - 8 + (k % 2) * 14
        p.fillRect(QRectF(xm, ym - 6, w, 13), QColor(255, 255, 255, 230))
        p.setPen(color)
        p.drawText(QRectF(xm, ym - 6, w, 13), Qt.AlignCenter, label)
    p.setRenderHint(QPainter.Antialiasing, False)

  def _clip( self, a, b ):
    o = self.owner
    xa = max(o.t2x(a), LABEL_W)
    xb = min(o.t2x(b), self.width())
    return xa, xb

  def _states( self, p, tk, y ):
    o = self.owner
    fm = p.fontMetrics()
    for a, b, v in tk.intervals(o.end):
      if( b<o.t0 or a>o.t1 ):
        continue
      xa, xb = self._clip(a, b)
      if( xb - xa<0.5 ):
        continue
      p.fillRect(QRectF(xa, y + 3, max(xb - xa, 1.0), ROW_H - 6), QColor(state_color(v)))
      txt = str(v)
      if( xb - xa>fm.horizontalAdvance(txt) + 6 ):
        p.setPen(QColor('#202020'))
        p.drawText(QRectF(xa, y, xb - xa, ROW_H), Qt.AlignCenter, txt)

  def _signal( self, p, tk, y ):
    o = self.owner
    hi = y + 4
    lo = y + ROW_H - 4
    pen = QPen(QColor(tk.meta.get('color') or '#1E8E3E'), 1.3)
    if( tk.meta.get('dashed') ):
      pen.setStyle(Qt.DashLine)
    fm = p.fontMetrics()
    prev_y = None
    for a, b, v in tk.intervals(o.end):
      if( b<o.t0 or a>o.t1 ):
        continue
      xa, xb = self._clip(a, b)
      if( tk.width==1 ):
        if( v is None ):
          p.fillRect(QRectF(xa, hi, max(xb - xa, 1.0), lo - hi), QColor('#F4CCCC'))
          yy = (hi + lo) / 2.0
        else:
          yy = hi if v else lo
        p.setPen(pen)
        p.drawLine(int(xa), int(yy), int(xb), int(yy))
        if( prev_y is not None and prev_y!=yy ):
          p.drawLine(int(xa), int(prev_y), int(xa), int(yy))
        prev_y = yy
      else:
        p.setPen(pen)
        p.setBrush(QBrush(QColor('#F4CCCC' if v is None else '#FFFFFF')))
        p.drawRect(QRectF(xa, hi, max(xb - xa, 1.0), lo - hi))
        txt = 'x' if v is None else ('%X' % v if isinstance(v, int) else str(v))
        if( xb - xa>fm.horizontalAdvance(txt) + 4 ):
          p.setPen(QColor('#202020'))
          p.drawText(QRectF(xa, y, xb - xa, ROW_H), Qt.AlignCenter, txt)

  def _viols( self, p, viols, y ):
    for v in viols:
      xa, xb = self._clip(v.start, max(v.end, v.start))
      if( xb<LABEL_W ):
        continue
      color = QColor('#CC0000' if v.severity=='error' else '#E69138')
      p.fillRect(QRectF(xa, y + 4, max(xb - xa, 4.0), ROW_H - 8), color)

  # ----- interaction ------------------------------------------------------------
  def mousePressEvent( self, ev ):
    o = self.owner
    x = ev.position().x()
    if( ev.button()==Qt.LeftButton ):
      row = int(ev.position().y() // ROW_H)
      on_track = 0<=row<len(o.rows.rows) and o.rows.rows[row][0]=='track'
      if( on_track ):
        o.trackClicked.emit(o.rows.rows[row][2].key)
    if( ev.button()==Qt.LeftButton and x>=LABEL_W ):
      o.set_cursor(o.x2t(x), emit=True)
    elif( ev.button() in (Qt.RightButton, Qt.MiddleButton) ):
      self._drag = (x, o.t0, o.t1)

  def mouseMoveEvent( self, ev ):
    o = self.owner
    x = ev.position().x()
    if( self._drag is not None ):
      x0, t0, t1 = self._drag
      dt = (x0 - x) * (t1 - t0) / max(o.plot_w(), 1)
      o.set_view(t0 + dt, t1 + dt)
    elif( ev.buttons() & Qt.LeftButton and x>=LABEL_W ):
      o.set_cursor(o.x2t(x), emit=True)
    else:
      row = int(ev.position().y() // ROW_H)
      if( 0<=row<len(o.rows.rows) ):
        kind, label, data = o.rows.rows[row]
        tip = label
        if( kind=='header' ):
          tip = group_tip(label)
        elif( kind=='viol' and x<LABEL_W ):
          tip = violation_row_tip(label)
        on_label = kind=='track' and x<LABEL_W and data.key in o.label_tips
        if( on_label ):
          tip = o.label_tips[data.key]
        if( kind=='track' and x>=LABEL_W ):
          t = o.x2t(x)
          val = data.value_at(t)
          tip = '%s\n時刻 %s の値: %s' % (label, o.fmt(t), '不定 (X)' if val is None else val)
          if( data.meta.get('wave') ):
            tip += '\n波形の信号: %s' % data.meta['wave']
          if( data.key.startswith(('sdc:', 'wave:')) ):
            tip += CLICK_CLOCK
        elif( kind=='viol' and x>=LABEL_W ):
          t = o.x2t(x)
          hits = [v for v in data if v.start<=t<=max(v.end, v.start + 1)]
          tip = '\n\n'.join(violation_tip(v, o.fmt) for v in hits) or violation_row_tip(label)
        self.setToolTip(tip)

  def mouseReleaseEvent( self, ev ):
    self._drag = None

  def mouseDoubleClickEvent( self, ev ):
    if( ev.position().x()<LABEL_W ):
      self.owner.fit_all()

  def wheelEvent( self, ev ):
    o = self.owner
    dy = ev.angleDelta().y()
    if( ev.modifiers() & Qt.ControlModifier ):
      t = o.x2t(ev.position().x()) if ev.position().x()>=LABEL_W else (o.t0 + o.t1) / 2.0
      f = 0.8 if dy>0 else 1.25
      o.set_view(t - (t - o.t0) * f, t + (o.t1 - t) * f)
      ev.accept()
      return
    if( ev.modifiers() & Qt.ShiftModifier ):
      span = o.t1 - o.t0
      sh = -span * 0.1 if dy>0 else span * 0.1
      o.set_view(o.t0 + sh, o.t1 + sh)
      ev.accept()
      return
    ev.ignore()


class _Ruler( QWidget ):

  def __init__( self, owner ):
    super().__init__()
    self.owner = owner
    self.setFixedHeight(RULER_H)

  def paintEvent( self, ev ):
    o = self.owner
    p = QPainter(self)
    p.fillRect(self.rect(), QColor('#F7F9FB'))
    p.setFont(mono(7.6))
    span = max(o.t1 - o.t0, 1)
    n = max(2, int(o.plot_w() // 110))
    for k in range(n + 1):
      t = o.t0 + span * k / n
      x = o.t2x(t)
      p.setPen(QColor('#9AA5B1'))
      p.drawLine(int(x), RULER_H - 6, int(x), RULER_H)
      p.setPen(QColor('#3C4A57'))
      p.drawText(int(x) - 40, 2, 80, RULER_H - 8, Qt.AlignCenter, o.fmt(int(t)))
    if( o.cursor is not None ):
      x = o.t2x(o.cursor)
      if( x>=LABEL_W ):
        txt = o.fmt(o.cursor)
        p.setPen(QColor('#B45F06'))
        p.fillRect(int(x) - 44, 1, 88, 14, QColor('#FFF2E0'))
        p.drawText(int(x) - 44, 1, 88, 14, Qt.AlignCenter, txt)
    p.setPen(QColor('#3C4A57'))
    p.drawText(6, 4, LABEL_W - 12, RULER_H - 8, Qt.AlignLeft | Qt.AlignVCenter,
               'Ctrl+ホイール: 拡大 / Shift+ホイール: 移動')
    p.end()


class TimelineView( QWidget ):
  timeChanged = Signal(int)
  trackClicked = Signal(str)       # key of the track row that was clicked (label or waveform)

  def __init__( self, parent=None ):
    super().__init__(parent)
    self.analysis = None
    self.rows = _Rows(None)
    self.end = 1
    self.t0 = 0.0
    self.t1 = 1.0
    self.cursor = None
    self.overlays = []
    self.highlight = set()           # track keys drawn with a highlighted background
    self.label_tips = {}             # track key -> tooltip for the row label (e.g. Japanese explanation)
    self.fmt = lambda t, d=3: str(t)
    lay = QVBoxLayout(self)
    lay.setContentsMargins(0, 0, 0, 0)
    lay.setSpacing(0)
    self.ruler = _Ruler(self)
    self.canvas = _Canvas(self)
    self.area = QScrollArea()
    self.area.setWidget(self.canvas)
    self.area.setWidgetResizable(True)
    self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    self.hbar = QScrollBar(Qt.Horizontal)
    self.hbar.valueChanged.connect(self._hbar_moved)
    lay.addWidget(self.ruler)
    lay.addWidget(self.area, 1)
    lay.addWidget(self.hbar)

  def set_analysis( self, analysis, fmt ):
    self.analysis = analysis
    self.fmt = fmt
    self.rows = _Rows(analysis)
    self.highlight = set()
    self.label_tips = label_tips(self.rows.rows)
    self.end = max(analysis.end_time, 1) if analysis is not None else 1
    self.canvas.setMinimumHeight(len(self.rows.rows) * ROW_H + 8)
    self.fit_all()

  def set_overlays( self, overlays ):
    self.overlays = list(overlays or [])
    self.canvas.update()

  def set_highlight( self, keys ):
    """Highlight the rows of these track keys (empty clears); scrolls the first one into view."""
    self.highlight = set(keys or [])
    rows = [self.rows.index[k] for k in self.highlight if k in self.rows.index]
    if( rows ):
      self.area.ensureVisible(0, min(rows) * ROW_H + ROW_H // 2, 0, ROW_H)
    self.canvas.update()

  def plot_w( self ):
    return max(self.canvas.width() - LABEL_W - 8, 10)

  def t2x( self, t ):
    return LABEL_W + (t - self.t0) * self.plot_w() / max(self.t1 - self.t0, 1e-9)

  def x2t( self, x ):
    return int(round(self.t0 + (x - LABEL_W) * (self.t1 - self.t0) / self.plot_w()))

  def fit_all( self ):
    self.set_view(0, self.end)

  def set_view( self, t0, t1 ):
    span = max(t1 - t0, 2)
    t0 = max(0.0, min(t0, self.end - span)) if span<self.end else 0.0
    t1 = t0 + min(span, max(self.end, 2))
    self.t0 = t0
    self.t1 = t1
    self.hbar.blockSignals(True)
    self.hbar.setRange(0, max(0, int(self.end - (t1 - t0))))
    self.hbar.setPageStep(int(t1 - t0))
    self.hbar.setSingleStep(max(1, int((t1 - t0) / 20)))
    self.hbar.setValue(int(t0))
    self.hbar.blockSignals(False)
    self.canvas.update()
    self.ruler.update()

  def _hbar_moved( self, value ):
    span = self.t1 - self.t0
    self.set_view(value, value + span)

  def set_cursor( self, t, emit=False ):
    t = max(0, min(int(t), self.end))
    self.cursor = t
    if( t<self.t0 or t>self.t1 ):
      span = self.t1 - self.t0
      self.set_view(t - span / 2.0, t + span / 2.0)
    self.canvas.update()
    self.ruler.update()
    if( emit ):
      self.timeChanged.emit(t)

  def zoom( self, factor ):
    c = self.cursor if self.cursor is not None else (self.t0 + self.t1) / 2.0
    self.set_view(c - (c - self.t0) * factor, c + (self.t1 - c) * factor)
