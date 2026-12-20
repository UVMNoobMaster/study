"""UPF source dock: which statements are in effect, and what is active at the cursor time."""

import os
from html import escape

from PySide6.QtCore import QEvent, QRect, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QFontDatabase, QPainter, QTextCharFormat, QTextCursor, QTextFormat
from PySide6.QtWidgets import (QCheckBox, QComboBox, QHBoxLayout, QHeaderView, QLabel, QPlainTextEdit, QSplitter,
                               QTabWidget, QTableWidget, QTableWidgetItem, QTextBrowser, QTextEdit, QToolButton, QToolTip,
                               QVBoxLayout, QWidget)

from ..ja.gui import candidate_ja, clause_ja, live_ja, port_cells_ja, statements_summary, status_label
from ..ja.reasons import reason_ja, status_ja
from ..ja.statements import RELATION_JA
from ..power.effect import PROBLEM_STATUSES, STATUS_INFO

TINT = {'partial': '#FFF3D6', 'overridden': '#F8E6DA', 'no_effect': '#ECEFF2', 'error': '#FCE1DE',
        'unmodeled': '#E9EFF7'}
ACTIVE_BG = '#FFD54F'
ACTIVE_GUTTER = '#FFE2A8'
SELECT_BG = '#DCEAFB'
LIVE_BG = '#FFF4D6'
LIVE_FG = '#7A4A00'


def _where_ja( text ):
  """'line 70' (same file) -> '70 行目'; 'file.upf:70' is kept."""
  return '%s 行目' % text[5:] if text.startswith('line ') else text


def _mono( size=9.0 ):
  f = QFontDatabase.systemFont(QFontDatabase.FixedFont)
  f.setPointSizeF(size)
  return f


class _Gutter( QWidget ):

  def __init__( self, view ):
    super().__init__(view)
    self.view = view

  def paintEvent( self, ev ):
    self.view.paint_gutter(ev)

  def mousePressEvent( self, ev ):
    self.view.gutter_clicked(ev.position().y())

  def event( self, ev ):
    if( ev.type()==QEvent.ToolTip ):
      block = self.view.firstVisibleBlock()
      top = self.view.blockBoundingGeometry(block).translated(self.view.contentOffset()).top()
      while( block.isValid() ):
        bottom = top + self.view.blockBoundingRect(block).height()
        if( top<=ev.pos().y()<bottom ):
          self.view.show_line_tip(block.blockNumber() + 1, ev.globalPos(), self)
          return True
        block = block.next()
        top = bottom
      QToolTip.hideText()
      return True
    return super().event(ev)


class UpfCodeView( QPlainTextEdit ):
  """Read-only UPF text with a status gutter, status tints, active clauses and inline live state."""

  lineClicked = Signal(int)
  lineDoubleClicked = Signal(int)

  def __init__( self, parent=None ):
    super().__init__(parent)
    self.setReadOnly(True)
    self.setLineWrapMode(QPlainTextEdit.NoWrap)
    self.setFont(_mono(9.0))
    self.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
    self.gutter = _Gutter(self)
    self.line_info = {}      # line -> (sid, status, first, last)
    self.live = {}           # line -> inline text
    self.active_lines = set()
    self._static = []
    self._active = []
    self._select = []
    self.tip_provider = None   # line -> HTML (Japanese explanation of the statement) or None
    self.blockCountChanged.connect(self._update_margin)
    self.updateRequest.connect(self._update_gutter)
    self._update_margin()

  # ----- tooltip (Japanese explanation of the statement under the mouse) ------------------------
  def show_line_tip( self, line, global_pos, widget ):
    html = self.tip_provider(line) if self.tip_provider is not None else None
    if( html ):
      QToolTip.showText(global_pos, html, widget)
    else:
      QToolTip.hideText()

  def viewportEvent( self, ev ):
    if( ev.type()==QEvent.ToolTip ):
      line = self.cursorForPosition(ev.pos()).blockNumber() + 1
      self.show_line_tip(line, ev.globalPos(), self.viewport())
      return True
    return super().viewportEvent(ev)

  # ----- gutter ---------------------------------------------------------------------
  def gutter_width( self ):
    digits = max(3, len(str(max(1, self.blockCount()))))
    return 8 + self.fontMetrics().horizontalAdvance('9') * digits + 24

  def _update_margin( self, *args ):
    self.setViewportMargins(self.gutter_width(), 0, 0, 0)

  def _update_gutter( self, rect, dy ):
    if( dy ):
      self.gutter.scroll(0, dy)
    else:
      self.gutter.update(0, rect.y(), self.gutter.width(), rect.height())

  def resizeEvent( self, ev ):
    super().resizeEvent(ev)
    cr = self.contentsRect()
    self.gutter.setGeometry(QRect(cr.left(), cr.top(), self.gutter_width(), cr.height()))

  def paint_gutter( self, ev ):
    p = QPainter(self.gutter)
    p.fillRect(ev.rect(), QColor('#F3F5F7'))
    w = self.gutter.width()
    numw = w - 24
    block = self.firstVisibleBlock()
    num = block.blockNumber()
    top = round(self.blockBoundingGeometry(block).translated(self.contentOffset()).top())
    bottom = top + round(self.blockBoundingRect(block).height())
    bold = QFont(self.font())
    bold.setBold(True)
    while( block.isValid() and top<=ev.rect().bottom() ):
      if( block.isVisible() and bottom>=ev.rect().top() ):
        line = num + 1
        h = bottom - top
        info = self.line_info.get(line)
        if( line in self.active_lines ):
          p.fillRect(0, top, w, h, QColor(ACTIVE_GUTTER))
        p.setFont(self.font())
        p.setPen(QColor('#9AA5B1'))
        p.drawText(0, top, numw - 4, h, Qt.AlignRight | Qt.AlignVCenter, str(line))
        if( info is not None ):
          sid, status, first, last = info
          if( status!='tcl' ):
            color = QColor(STATUS_INFO[status][2])
            y0 = top + (2 if first else 0)
            y1 = bottom - (2 if last else 0)
            p.fillRect(numw + 1, y0, 3, max(1, y1 - y0), color)
            if( first ):
              p.setFont(bold)
              p.setPen(color)
              p.drawText(numw + 6, top, 16, h, Qt.AlignLeft | Qt.AlignVCenter, STATUS_INFO[status][0])
      block = block.next()
      top = bottom
      bottom = top + round(self.blockBoundingRect(block).height())
      num += 1
    p.end()

  def gutter_clicked( self, y ):
    block = self.firstVisibleBlock()
    top = self.blockBoundingGeometry(block).translated(self.contentOffset()).top()
    while( block.isValid() ):
      bottom = top + self.blockBoundingRect(block).height()
      if( top<=y<bottom ):
        self.lineClicked.emit(block.blockNumber() + 1)
        return
      block = block.next()
      top = bottom

  # ----- inline live state ---------------------------------------------------------------
  def paintEvent( self, ev ):
    super().paintEvent(ev)
    if( not self.live ):
      return
    p = QPainter(self.viewport())
    fm = self.fontMetrics()
    off = self.contentOffset()
    margin = self.document().documentMargin()
    block = self.firstVisibleBlock()
    while( block.isValid() ):
      geo = self.blockBoundingGeometry(block).translated(off)
      if( geo.top()>ev.rect().bottom() ):
        break
      text = self.live.get(block.blockNumber() + 1)
      if( text and geo.bottom()>=ev.rect().top() ):
        layout = block.layout()
        lw = layout.lineAt(0).naturalTextWidth() if layout.lineCount() else 0
        tw = fm.horizontalAdvance(text) + 12
        x = geo.left() + margin + lw + 16
        right = self.viewport().width() - tw - 4
        if( x>right ):
          x = max(right, self.viewport().width() * 0.35)     # keep the tag in view over a long line
        r = QRectF(x, geo.top() + 1, tw, geo.height() - 2)
        p.setPen(Qt.NoPen)
        p.setBrush(QBrush(QColor(LIVE_BG)))
        p.drawRoundedRect(r, 4, 4)
        p.setPen(QColor(LIVE_FG))
        p.drawText(r.adjusted(6, 0, 0, 0), Qt.AlignLeft | Qt.AlignVCenter | Qt.TextDontClip, text)
      block = block.next()
    p.end()

  def mouseReleaseEvent( self, ev ):
    super().mouseReleaseEvent(ev)
    if( not self.textCursor().hasSelection() ):
      self.lineClicked.emit(self.cursorForPosition(ev.position().toPoint()).blockNumber() + 1)

  def mouseDoubleClickEvent( self, ev ):
    self.lineDoubleClicked.emit(self.cursorForPosition(ev.position().toPoint()).blockNumber() + 1)

  # ----- selections --------------------------------------------------------------------
  def _line_sel( self, line, color ):
    sel = QTextEdit.ExtraSelection()
    blk = self.document().findBlockByNumber(line - 1)
    cur = QTextCursor(blk)
    sel.cursor = cur
    sel.format.setBackground(QBrush(QColor(color)))
    sel.format.setProperty(QTextFormat.FullWidthSelection, True)
    return sel

  def _range_sel( self, line, col0, col1, fmt ):
    blk = self.document().findBlockByNumber(line - 1)
    if( not blk.isValid() ):
      return None
    cur = QTextCursor(blk)
    cur.setPosition(blk.position() + max(0, col0))
    cur.setPosition(blk.position() + max(col0, min(col1, blk.length() - 1)), QTextCursor.KeepAnchor)
    sel = QTextEdit.ExtraSelection()
    sel.cursor = cur
    sel.format = fmt
    return sel

  def set_static( self, stmts ):
    """stmts: (sid, status, line0, line1, ranges) for the shown file."""
    self.line_info = {}
    sels = []
    dim = QTextCharFormat()
    dim.setForeground(QBrush(QColor('#9AA3AD')))
    dim.setFontItalic(True)
    for sid, status, l0, l1, ranges in stmts:
      for ln in range(l0, l1 + 1):
        self.line_info[ln] = (sid, status, ln==l0, ln==l1)
        if( status in TINT ):
          sels.append(self._line_sel(ln, TINT[status]))
      if( status=='not_executed' ):
        for ln, c0, c1 in ranges:
          s = self._range_sel(ln, c0, c1, dim)
          if( s is not None ):
            sels.append(s)
    self._static = sels
    self._apply()

  def set_active( self, spans, lines, live ):
    fmt = QTextCharFormat()
    fmt.setBackground(QBrush(QColor(ACTIVE_BG)))
    sels = []
    for ln, c0, c1 in spans:
      s = self._range_sel(ln, c0, c1, fmt)
      if( s is not None ):
        sels.append(s)
    self._active = sels
    self.active_lines = set(lines)
    self.live = dict(live)
    self._apply()
    self.gutter.update()
    self.viewport().update()

  def set_selected( self, l0, l1 ):
    self._select = [self._line_sel(ln, SELECT_BG) for ln in range(l0, l1 + 1)] if l0 else []
    self._apply()

  def _apply( self ):
    self.setExtraSelections(self._static + self._select + self._active)

  def goto_line( self, line ):
    blk = self.document().findBlockByNumber(max(0, line - 1))
    cur = QTextCursor(blk)
    self.setTextCursor(cur)
    self.centerCursor()


class UpfSourcePanel( QWidget ):
  """Annotated UPF source (statement status + live state) with details and the port decisions."""

  objectRequested = Signal(str, str)   # kind, key: show in the schematic
  timeRequested = Signal(int)
  stmtSelected = Signal(int)           # sid of the statement the user selected (click / navigation)
  guideRequested = Signal(str)         # help topic (SDC: how to decide the values)

  def __init__( self, parent=None ):
    super().__init__(parent)
    self.rep = None
    self.fmt = lambda t: str(t)
    self.cur_time = None
    self.cur_file = None
    self.sel_sid = None
    lay = QVBoxLayout(self)
    lay.setContentsMargins(2, 2, 2, 2)
    lay.setSpacing(3)
    bar = QHBoxLayout()
    bar.setSpacing(3)
    self.file_combo = QComboBox()
    self.file_combo.setMinimumWidth(160)
    self.file_combo.currentIndexChanged.connect(self._file_changed)
    bar.addWidget(self.file_combo, 1)
    self.btn_prev = QToolButton()
    self.btn_prev.setText('\u25c0')
    self.btn_prev.setToolTip('前の、完全には効いていない記述へ (上書き・効果なし・未実行・エラーなど)')
    self.btn_prev.clicked.connect(lambda: self.step_problem(-1))
    self.btn_next = QToolButton()
    self.btn_next.setText('\u25b6')
    self.btn_next.setToolTip('次の、完全には効いていない記述へ (上書き・効果なし・未実行・エラーなど) (Shift+F2)')
    self.btn_next.clicked.connect(lambda: self.step_problem(1))
    bar.addWidget(self.btn_prev)
    bar.addWidget(self.btn_next)
    lay.addLayout(bar)
    chips = QHBoxLayout()
    chips.setSpacing(2)
    self.chips = {}
    for status, info in STATUS_INFO.items():
      if( status=='tcl' ):
        continue
      b = QToolButton()
      b.setAutoRaise(True)
      b.setToolTip('%s: %s\nクリックすると、次のこの状態の記述へ移動します' % (status_label(status), status_ja(status)[1]))
      b.setStyleSheet('QToolButton{color:%s;font-weight:bold;padding:0 3px}' % info[2])
      b.clicked.connect(lambda checked=False, st=status: self.step_status(st))
      chips.addWidget(b)
      self.chips[status] = b
    chips.addStretch(1)
    self.follow = QCheckBox('時刻に追従')
    self.follow.setToolTip('カーソルの時刻が変わったとき、その時刻に動作している記述までスクロールします')
    chips.addWidget(self.follow)
    lay.addLayout(chips)
    self.tabs = QTabWidget()
    split = QSplitter(Qt.Vertical)
    self.code = UpfCodeView()
    self.code.tip_provider = self._tip_for_line
    self._tips = {}
    self.code.lineClicked.connect(self._line_clicked)
    self.code.lineDoubleClicked.connect(self._line_double)
    split.addWidget(self.code)
    self.details = QTextBrowser()
    self.details.setOpenLinks(False)
    self.details.anchorClicked.connect(self._anchor)
    split.addWidget(self.details)
    split.setStretchFactor(0, 3)
    split.setStretchFactor(1, 1)
    split.setSizes([520, 200])
    self.tabs.addTab(split, '記述')
    pw = QWidget()
    pl = QVBoxLayout(pw)
    pl.setContentsMargins(0, 0, 0, 0)
    self.only_cand = QCheckBox('strategy が当てはまる、または競合するポートだけ表示')
    self.only_cand.setChecked(True)
    self.only_cand.toggled.connect(self._fill_ports)
    pl.addWidget(self.only_cand)
    self.ports = QTableWidget(0, 7)
    self.ports.setHorizontalHeaderLabels(['ポート', '種類', '有効な strategy', '優先度', 'セル', '上書きされた strategy',
                                          '対象外の strategy (理由)'])
    self.ports.verticalHeader().setVisible(False)
    self.ports.setEditTriggers(QTableWidget.NoEditTriggers)
    self.ports.setSelectionBehavior(QTableWidget.SelectRows)
    self.ports.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
    self.ports.horizontalHeader().setStretchLastSection(True)
    self.ports.cellDoubleClicked.connect(self._port_double)
    pl.addWidget(self.ports)
    self.tabs.addTab(pw, 'ポート')
    lay.addWidget(self.tabs, 1)
    self.summary = QLabel('')
    self.summary.setWordWrap(True)
    self.summary.setStyleSheet('color:#555')
    lay.addWidget(self.summary)

  # ----- data ---------------------------------------------------------------------------
  def set_report( self, rep, fmt=None ):
    self.rep = rep
    self._tips = {}
    if( fmt is not None ):
      self.fmt = fmt
    keep = self.cur_file
    self.file_combo.blockSignals(True)
    self.file_combo.clear()
    for sf in rep.files():
      cnt = sum(1 for sid in sf.sids if rep.stmt(sid).kind=='upf' and rep.effects[sid].status in PROBLEM_STATUSES)
      label = os.path.basename(sf.path)
      parent = os.path.basename(os.path.dirname(os.path.dirname(sf.path)))
      self.file_combo.addItem('%s/%s%s' % (parent, label, '  (%d)' % cnt if cnt else ''), sf.path)
      self.file_combo.setItemData(self.file_combo.count() - 1, sf.path, Qt.ToolTipRole)
    self.file_combo.blockSignals(False)
    idx = self.file_combo.findData(keep) if keep else -1
    self.file_combo.setCurrentIndex(max(0, idx))
    self._show_file(self.file_combo.currentData())
    cnt = rep.counts()
    for status, b in self.chips.items():
      n = cnt.get(status, 0)
      b.setText('%s %d' % (STATUS_INFO[status][0], n))
      b.setVisible(n>0)
    self.summary.setText(statements_summary(rep) + ('   |   Tcl 変数: ' + ', '.join(self._vars()) if self._vars() else ''))
    self._fill_ports()
    self.set_time(self.cur_time)

  def _vars( self ):
    from ..report.upf_effect import used_variables
    return used_variables(self.rep) if self.rep is not None else []

  def _file_changed( self, idx ):
    self._show_file(self.file_combo.itemData(idx))

  def _show_file( self, path ):
    rep = self.rep
    if( rep is None or not path ):
      return
    self.cur_file = path
    sf = rep.sm.files[path]
    self.code.setPlainText(sf.text if not sf.error else '# cannot read: %s' % sf.error)
    rows = []
    for sid in sf.sids:
      st = rep.stmt(sid)
      e = rep.effects[sid]
      if( st.kind=='control' ):
        l0 = l1 = st.line
      else:
        l0, l1 = st.line, st.end_line
      ranges = []
      if( e.status=='not_executed' ):
        for ln in range(st.line, st.end_line + 1):
          c0 = st.start - sf.line_starts[ln - 1] if ln==st.line else 0
          ln_end = (sf.line_starts[ln] - 1) if ln<len(sf.line_starts) else len(sf.text)
          c1 = (st.end - sf.line_starts[ln - 1]) if ln==st.end_line else ln_end - sf.line_starts[ln - 1]
          ranges.append((ln, c0, c1))
      rows.append((sid, e.status, l0, l1, ranges))
    self.code.set_static(rows)
    self.sel_sid = None
    self.code.set_selected(0, 0)
    self.details.setHtml(self._hint())
    self.set_time(self.cur_time)

  def _hint( self ):
    from ..ja.help import status_table
    return ('<div style="font-size:9pt"><b>記述をクリック</b>すると、効いている・効いていない理由を表示します。'
            '<b>ダブルクリック</b>するとブロック図で表示します。<b>マウスを合わせる</b>と、記述の意味と状態の理由を日本語で表示します。'
            'ブロック図の記号・ポート・配線も、マウスを合わせると日本語で説明します。<br>'
            '黄色 = カーソルの時刻で動作中の部分。行の末尾のタグは、カーソルの時刻の状態です。'
            '<div style="margin-top:4px">%s</div></div>' % status_table(getattr(self.rep, 'tool', 'upf')))

  # ----- time ----------------------------------------------------------------------------
  def set_time( self, t ):
    self.cur_time = t
    rep = self.rep
    if( rep is None or self.cur_file is None ):
      return
    active = rep.active_at(t) if t is not None else set()
    spans = []
    lines = set()
    first_line = None
    for cid in active:
      c = rep.clauses[cid]
      st = rep.stmt(c.sid)
      if( st.file!=self.cur_file ):
        continue
      spans.extend(c.spans)
      for ln, _, _ in c.spans:
        lines.add(ln)
        if( first_line is None or ln<first_line ):
          first_line = ln
    live = {}
    if( t is not None and rep.analysis is not None ):
      sf = rep.sm.files[self.cur_file]
      for sid in sf.sids:
        if( rep.effects[sid].live ):
          txt = rep.live_text(sid, t)
          if( txt ):
            live[rep.stmt(sid).line] = live_ja(txt)
    self.code.set_active(spans, lines, live)
    if( self.follow.isChecked() and first_line is not None ):
      self.code.goto_line(first_line)
    if( self.sel_sid is not None ):
      self._show_details(self.sel_sid)

  # ----- selection / details -------------------------------------------------------------
  def _tip_for_line( self, line ):
    """Japanese explanation of the statement on a line (cached per statement)."""
    sid = self._sid_at_line(line)
    if( sid is None or self.rep is None ):
      return None
    if( sid not in self._tips ):
      try:
        self._tips[sid] = self._make_tip(sid)
      except Exception as exc:           # a tooltip must never break the panel
        self._tips[sid] = '<i>説明を作れませんでした: %s</i>' % escape(str(exc))
    return self._tips[sid]

  def _make_tip( self, sid ):
    from ..ja.statements import statement_tip
    return statement_tip(self.rep, sid)

  def _sid_at_line( self, line ):
    info = self.code.line_info.get(line)
    if( info is not None ):
      return info[0]
    if( self.rep is None or self.cur_file is None ):
      return None
    st = self.rep.sm.enclosing(self.cur_file, line)
    return st.sid if st is not None else None

  def _line_clicked( self, line ):
    sid = self._sid_at_line(line)
    if( sid is not None ):
      self.select(sid, scroll=False)

  def _line_double( self, line ):
    sid = self._sid_at_line(line)
    if( sid is None ):
      return
    self.select(sid, scroll=False)
    nav = self.rep.effects[sid].nav
    if( nav ):
      self.objectRequested.emit(nav[0], nav[1])

  def select( self, sid, scroll=True ):
    rep = self.rep
    if( rep is None ):
      return
    st = rep.stmt(sid)
    if( st.file!=self.cur_file ):
      idx = self.file_combo.findData(st.file)
      if( idx>=0 ):
        self.file_combo.setCurrentIndex(idx)
    self.sel_sid = sid
    self.code.set_selected(st.line, st.end_line if st.kind!='control' else st.line)
    if( scroll ):
      self.code.goto_line(st.line)
    self.tabs.setCurrentIndex(0)
    self._show_details(sid)
    self.stmtSelected.emit(sid)

  def _show_details( self, sid ):
    rep = self.rep
    st = rep.stmt(sid)
    e = rep.effects[sid]
    info = STATUS_INFO[e.status]
    label, meaning = status_ja(e.status)
    fmt = self.fmt
    lines = '%d 行目' % st.line if st.end_line==st.line else '%d〜%d 行目' % (st.line, st.end_line)
    out = ['<div style="font-size:9pt"><b style="color:%s;font-size:11pt">%s %s</b> &nbsp;<code>%s</code><br>'
           % (info[2], info[0], escape(label), escape(st.name))]
    out.append('<span style="color:#666">%s %s &middot; 評価 %d 回</span><br>%s'
               % (escape(os.path.basename(st.file)), lines, e.runs, escape(meaning)))
    if( e.reasons ):
      more = '<li>… (ほか %d 件)</li>' % (len(e.reasons) - 20) if len(e.reasons)>20 else ''
      out.append('<p style="margin:4px 0 0"><b>理由</b></p><ul style="margin:2px 0 4px -18px">%s%s</ul>'
                 % (''.join('<li>%s</li>' % escape(reason_ja(r)) for r in e.reasons[:20]), more))
    if( e.related ):
      out.append('<p style="margin:2px 0"><b>関係する記述</b>: %s</p>' % ' &middot; '.join(
        '%s <a href="stmt:%d">%s</a>' % (escape(RELATION_JA.get(rel, rel)), s, escape(_where_ja(rep.where(s, sid))))
        for rel, s in e.related))
    for key, ports in e.ports.items():
      if( ports['overridden'] ):
        out.append('<p style="margin:2px 0"><b>上書きされたポート</b> (ポート &rarr; 勝った strategy): %s</p>' % '; '.join(
          '%s &rarr; <a href="stmt:%d">%s</a> (%s)' % (escape(p), w, escape(n), escape(candidate_ja(why))) if w is not None
          else escape(p) for p, n, w, why in ports['overridden']))
      if( ports['filtered'] ):
        more = ' … (ほか %d)' % (len(ports['filtered']) - 12) if len(ports['filtered'])>12 else ''
        out.append('<p style="margin:2px 0;color:#777"><b>対象外のポート</b>: %s%s</p>' % ('; '.join(
          '%s (%s)' % (escape(p), escape(candidate_ja(why))) for p, why in ports['filtered'][:12]), more))
    if( e.clauses ):
      active = rep.active_at(self.cur_time) if self.cur_time is not None else set()
      rows = []
      for cid in e.clauses:
        c = rep.clauses[cid]
        ivs = c.intervals
        times = ', '.join('<a href="time:%d">%s</a>&ndash;%s' % (t0, escape(fmt(t0)), escape(fmt(t1))) for t0, t1 in ivs[:6])
        if( len(ivs)>6 ):
          times += ' … (全 %d 区間)' % len(ivs)
        if( rep.analysis is None ):
          times = '(波形なし)'
        elif( not ivs ):
          times = '<span style="color:#C0392B">一度も動作していない</span>'
        mark = '<b style="background:%s">&nbsp;現在&nbsp;</b> ' % ACTIVE_BG if cid in active else ''
        rows.append('<tr><td>%s%s</td><td>%s</td></tr>' % (mark, escape(clause_ja(c.label)), times))
      out.append('<p style="margin:4px 0 0"><b>動作している区間</b> (時刻をクリックすると移動)</p>'
                 '<table cellspacing="0" cellpadding="2">%s</table>' % ''.join(rows))
    live = rep.live_text(sid, self.cur_time) if self.cur_time is not None else ''
    if( live ):
      out.append('<p style="margin:3px 0">時刻 %s の状態: <b>%s</b></p>' % (escape(fmt(self.cur_time)), escape(live_ja(live))))
    if( e.nav ):
      out.append('<p style="margin:3px 0"><a href="obj:%s:%s">ブロック図で表示</a></p>' % (escape(e.nav[0]), escape(e.nav[1])))
    out.append(self._extra_details(sid))
    out.append('</div>')
    self.details.setHtml(''.join(out))

  def _extra_details( self, sid ):
    """More HTML at the end of the details (the SDC panel adds how to decide the values)."""
    return ''

  def _anchor( self, url ):
    text = url.toString()
    kind, _, rest = text.partition(':')
    if( kind=='stmt' ):
      self.select(int(rest))
    elif( kind=='time' ):
      self.timeRequested.emit(int(rest))
    elif( kind=='obj' ):
      k, _, key = rest.partition(':')
      self.objectRequested.emit(k, key)
    elif( kind=='guide' ):
      self.guideRequested.emit(rest)

  # ----- navigation ---------------------------------------------------------------------------
  def _ordered( self ):
    out = []
    for sf in self.rep.files():
      out.extend(sid for sid in sf.sids if self.rep.stmt(sid).kind=='upf')
    return out

  def _step( self, pred, direction ):
    if( self.rep is None ):
      return
    order = [sid for sid in self._ordered() if pred(self.rep.effects[sid].status)]
    if( not order ):
      return
    cur = self.sel_sid
    allsid = self._ordered()
    pos = allsid.index(cur) if cur in allsid else -1
    rank = {sid: i for i, sid in enumerate(allsid)}
    if( direction>0 ):
      nxt = [s for s in order if rank[s]>pos]
      sid = nxt[0] if nxt else order[0]
    else:
      prv = [s for s in order if rank[s]<pos] if pos>=0 else order
      sid = prv[-1] if prv else order[-1]
    self.select(sid)

  def step_problem( self, direction ):
    self._step(lambda s: s in PROBLEM_STATUSES, direction)

  def step_status( self, status ):
    self._step(lambda s: s==status, 1)

  def show_object( self, kind, key ):
    """Select the statement that defines a UPF object (tree / schematic double-click)."""
    rep = self.rep
    if( rep is None ):
      return False
    table = {'iso': 'iso', 'ls': 'ls', 'ret': 'ret', 'switch': 'switch', 'domain': 'domain', 'pst': 'pst'}
    sid = None
    if( kind in table ):
      sid = rep.defining(table[kind], key)
    elif( kind=='pstate' ):
      for (k, okey), items in rep.touch.items():
        if( k=='power_state' and okey[0]==key ):
          sid = items[0][1]
          break
    elif( kind=='supply' ):
      for (k, okey), items in rep.touch.items():
        if( k=='supply_net' ):
          grp = rep.net.group_of_net(okey)
          if( grp is not None and grp.gid==key ):
            sid = items[0][1]
            break
    elif( kind=='file' ):
      idx = self.file_combo.findData(os.path.normpath(key))
      if( idx>=0 ):
        self.file_combo.setCurrentIndex(idx)
        return True
    if( sid is None ):
      return False
    self.select(sid)
    return True

  # ----- ports -------------------------------------------------------------------------------
  def _fill_ports( self ):
    rep = self.rep
    self.ports.setRowCount(0)
    if( rep is None ):
      return
    rows = rep.port_rows()
    if( self.only_cand.isChecked() ):
      rows = [r for r in rows if r['considered'] or r['winner']]
    self.ports.setRowCount(len(rows))
    self._port_rows = rows
    for i, r in enumerate(rows):
      c = port_cells_ja(rep, r)
      vals = [c[0], c[1], c[2], c[3], c[4], '; '.join(c[5]) or '-', '; '.join(c[6]) or '-']
      for j, v in enumerate(vals):
        it = QTableWidgetItem(v)
        it.setToolTip(v.replace('; ', '\n') if j>=5 else v)
        if( j==2 and r['ambiguous'] ):
          it.setForeground(QBrush(QColor('#C0392B')))
        if( j==5 and c[5] ):
          it.setForeground(QBrush(QColor(STATUS_INFO['overridden'][2])))
        self.ports.setItem(i, j, it)
    self.ports.resizeColumnsToContents()
    for j in range(5, 7):
      self.ports.setColumnWidth(j, min(self.ports.columnWidth(j), 360))
    self.tabs.setTabText(1, 'ポート (%d)' % len(rows))

  def _port_double( self, row, col ):
    r = self._port_rows[row]
    if( r['winner_sid'] is not None ):
      self.select(r['winner_sid'])
    else:
      lost = [c for c in r['candidates'] if c.status!='filtered']
      if( lost ):
        sid = self.rep.defining(r['kind'].lower(), lost[0].key)
        if( sid is not None ):
          self.select(sid)
