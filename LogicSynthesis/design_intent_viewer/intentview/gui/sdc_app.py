"""SDC Viewer main window (PySide6): schematic with the constraints, clock timeline, statements in effect."""

import os
import sys
import traceback

from PySide6.QtCore import QObject, Qt, QThread, Signal
from PySide6.QtGui import QAction, QBrush, QColor, QKeySequence
from PySide6.QtWidgets import (QApplication, QComboBox, QDockWidget, QFileDialog, QHBoxLayout, QHeaderView, QLabel,
                               QMainWindow, QMessageBox, QPlainTextEdit, QSplitter, QTabWidget, QTableWidget,
                               QTableWidgetItem, QToolBar, QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from .. import __version__
from ..ja import sdc_guide
from ..ja.gui import (CHECK, DIR, GROUP_KIND, PORT_STATE, ROLE, clock_kind_ja, decision_text, detail_ja, measured_ja,
                      path_status, port_other_ja, progress_ja, sdc_session_summary)
from ..report.sdc_text import STATUS_TEXT, clock_rows, path_rows, port_rows
from ..schematic.build import depth_guard, open_paths
from ..sdc.clocks import fmt_ns
from ..sdc.session import SdcConfig, SdcSession
from .help import HelpDialog
from .panels import FindingsTable
from .schematic_view import SchematicPane
from .timeline import TimelineView
from .upf_source import UpfSourcePanel
from .wavefile import ask_cadence_folder, ask_wave_file, show_wave_failure, wave_label

STATUS_BG = {'timed': '#E8F4EA', 'multicycle': '#EFE6F6', 'false_path': '#ECEFF2', 'clock_groups': '#ECEFF2',
             'unconstrained': '#FDECEA', 'max_delay': '#E5EEF7', 'min_delay': '#E5EEF7'}

class _Loader( QObject ):
  progress = Signal(str)
  done = Signal(object, str)

  def __init__( self, cfg ):
    super().__init__()
    self.cfg = cfg

  def run( self ):
    s = SdcSession(self.cfg)
    try:
      s.load(self.progress.emit)
      self.done.emit(s, '')
    except Exception:
      self.done.emit(None, traceback.format_exc())


class SdcSourcePanel( UpfSourcePanel ):
  """Statement panel for SDC: the second tab lists the paths of the selected statement."""

  pathActivated = Signal(object)

  def __init__( self, parent=None ):
    super().__init__(parent)
    self.only_cand.setVisible(False)
    self.ports.setColumnCount(6)
    self.ports.setHorizontalHeaderLabels(['始点', '終点', '送り → 受け (クロック)', '検査', '状態', 'この記述との関係'])
    self.ports.cellDoubleClicked.disconnect()
    self.ports.cellClicked.connect(self._path_clicked)
    self.tabs.setTabText(1, 'パス')
    self.follow.setVisible(False)
    self._prow = []
    self.btn_guide = QToolButton()
    self.btn_guide.setText('値の決め方')
    self.btn_guide.setToolTip('選んでいる記述の種類の、SDC の設定値の決め方をヘルプで開きます (F1)')
    self.btn_guide.clicked.connect(lambda: self.guideRequested.emit(self.topic_key()))
    self.layout().itemAt(0).layout().addWidget(self.btn_guide)

  def topic_key( self ):
    """Help topic of the selected statement ('guide' when there is none)."""
    if( self.rep is None or self.sel_sid is None ):
      return 'guide'
    t = sdc_guide.topic_for(self.rep.stmt(self.sel_sid).name)
    return t.key if t is not None else 'guide'

  def _hint( self ):
    from ..ja.help import status_table
    return ('<div style="font-size:9pt"><b>記述をクリック</b>すると、効いている・効いていない理由と、<b>値の決め方</b> '
            '(その記述の数値を当てはめた計算) を表示します。<b>ダブルクリック</b>するとブロック図で表示します。'
            '<b>マウスを合わせる</b>と、記述の意味と状態の理由を日本語で表示します。<br>'
            'パスのタブには、選んだ記述が決めている・負けているタイミングパスを表示します。'
            'タイムチャートのクロックの行をクリックすると、そのクロックの記述を選んで強調表示します。'
            'F1 (または「値の決め方」) で SDC の設定値の決め方のヘルプを開きます。'
            '<div style="margin-top:4px">%s</div></div>' % status_table('sdc'))

  def _extra_details( self, sid ):
    return sdc_guide.context_html(self.rep, sid)

  def _make_tip( self, sid ):
    from ..ja.statements import statement_tip
    return statement_tip(self.rep, sid, extra=sdc_guide.tooltip_lines(self.rep.stmt(sid).name))

  def _fill_ports( self ):
    self.ports.setRowCount(0)
    rep = self.rep
    if( rep is None or self.sel_sid is None ):
      self.tabs.setTabText(1, 'パス')
      return
    rows = rep.path_rows(self.sel_sid)
    self._prow = rows
    self.ports.setRowCount(len(rows))
    for i, r in enumerate(rows):
      vals = [r['start'], r['end'], r['clocks'].replace(' -> ', ' → '), CHECK.get(r['check'], r['check']),
              decision_text(r['status'], r['detail']), ROLE.get(r['role'], r['role'])]
      for j, v in enumerate(vals):
        it = QTableWidgetItem(v)
        it.setToolTip(v)
        if( j==4 ):
          it.setBackground(QBrush(QColor(STATUS_BG.get(r['status'], '#FFFFFF'))))
        if( j==5 and r['role']=='overridden' ):
          it.setForeground(QBrush(QColor('#A0522D')))
        self.ports.setItem(i, j, it)
    self.ports.resizeColumnsToContents()
    self.tabs.setTabText(1, 'パス (%d)' % len(rows))

  def _show_details( self, sid ):
    super()._show_details(sid)
    self._fill_ports()

  def _path_clicked( self, row, col ):
    if( 0<=row<len(self._prow) ):
      self.pathActivated.emit(self._prow[row]['timing'])

  def show_object( self, kind, key ):
    rep = self.rep
    if( rep is None ):
      return False
    for e in rep.effects:
      defines = bool(e.nav) and e.nav[0]==kind and str(e.nav[1])==str(key)
      if( defines ):
        self.select(e.sid)
        return True
    return False


class SdcTree( QTreeWidget ):
  objectActivated = Signal(str, str)

  def __init__( self, parent=None ):
    super().__init__(parent)
    self.setHeaderLabels(['オブジェクト', '情報'])
    self.setColumnWidth(0, 190)
    self.itemActivated.connect(self._activated)
    self.itemDoubleClicked.connect(self._activated)

  def set_session( self, s ):
    self.clear()
    an = s.analysis
    si = s.si

    def add( parent, text, info='', kind='', key='', color=None, tip='' ):
      it = QTreeWidgetItem([text, info])
      it.setData(0, Qt.UserRole, (kind, key))
      it.setToolTip(0, tip or text)
      it.setToolTip(1, tip or info)
      if( color ):
        it.setForeground(0, QBrush(QColor(color)))
      if( parent is None ):
        self.addTopLevelItem(it)
      else:
        parent.addChild(it)
      return it

    dbl = '\nダブルクリック: 記述とブロック図で表示'
    top = add(None, 'クロック (%d)' % len(si.live_clocks()), tip='create_clock / create_generated_clock で定義したクロック')
    for r in clock_rows(s):
      kind = clock_kind_ja(r['kind'])
      it = add(top, r['name'], '%s, %s' % (fmt_ns(r['period']), kind), 'clock', r['name'],
               s.colors.get(r['name'], ('#000', ''))[0],
               '%s %s: 周期 %s%s、レジスタ %d 個 (%s)%s' % (kind, r['name'], fmt_ns(r['period']),
                                                     ' (%.1f MHz)' % (1000.0 / r['period']) if r['period'] else '',
                                                     r['registers'], r['where'], dbl))
      add(it, 'ソース', r['sources'], 'clock', r['name'], tip='クロックを定義した点 (ポート / ピン)。- は仮想クロック')
      add(it, 'レジスタ', str(r['registers']), 'clock', r['name'], tip='このクロックが届くレジスタの数')
      if( r['uncertainty'] ):
        add(it, '不確かさ', ', '.join('%s %s' % (k, fmt_ns(v)) for k, v in r['uncertainty'].items()), 'clock', r['name'],
            tip='set_clock_uncertainty (ジッタ・スキューの見込み・余裕)')
      if( r['latency'] ):
        add(it, 'レイテンシ', ', '.join('%s %s' % (k, fmt_ns(v)) for k, v in r['latency'].items()), 'clock', r['name'],
            tip='set_clock_latency (このビューアは理想クロックで関係を計算し、レイテンシは表示だけ)')
      if( r['transition'] is not None ):
        add(it, '遷移時間', fmt_ns(r['transition']), 'clock', r['name'], tip='set_clock_transition')
      if( r['measured'] ):
        add(it, '波形', measured_ja(r['measured']), 'clock', r['name'], tip='波形で測った周期 / デューティ')
    top.setExpanded(True)
    top = add(None, 'クロックグループ (%d)' % len(si.groups), tip='set_clock_groups: 間のパスをタイミング解析しないクロックの組')
    for i, g in enumerate(si.groups):
      add(top, g.name, '%s: %s' % (GROUP_KIND.get(g.kind, g.kind), ' | '.join(' '.join(x) for x in g.groups)), 'group', str(i),
          tip='set_clock_groups -%s (%s)%s' % (g.kind, an.where(g.idx), dbl))
    top = add(None, '例外 (%d)' % len(si.exceptions), tip='set_false_path / set_multicycle_path / set_max_delay / set_min_delay')
    for i, ex in enumerate(si.exceptions):
      eff = an.exc_effect[i]
      add(top, ex.label(), '%s; 決めている %d、負けている %d' % (an.where(ex.idx), len(eff['won']), len(eff['lost'])),
          'exception', str(i), '#A0522D' if not eff['won'] else None,
          '%s (%s)\nこの記述が決めているパスの検査 %d、ほかの記述に負けている検査 %d%s'
          % (ex.label(), an.where(ex.idx), len(eff['won']), len(eff['lost']), dbl))
    top.setExpanded(True)
    top = add(None, 'case analysis (%d)' % len(si.cases), tip='set_case_analysis: モードで固定される信号')
    for i, ca in enumerate(si.cases):
      add(top, '%s = %s' % (', '.join(o.split(':', 1)[-1] for o in ca.objects), ca.value), an.where(ca.idx), 'case',
          str(i))
    top = add(None, 'ポート (%d)' % len(an.io_rows), tip='入出力ポートと、その入出力ディレイ')
    for r in port_rows(s):
      color = {'unconstrained': '#C0392B', 'cut': '#7F8C8D'}.get(r['state'])
      add(top, r['port'], '%s %s %s' % (DIR.get(r['dir'], r['dir']), PORT_STATE.get(r['state'], r['state']), r['delays']),
          'io', r['port'], color)

  def _activated( self, item, col ):
    data = item.data(0, Qt.UserRole)
    if( data and data[0] ):
      self.objectActivated.emit(data[0], data[1])


def stmt_at( rep, file, line ):
  """sid of the innermost statement that holds file:line (None if there is none)."""
  if( not file or line<=0 ):
    return None
  path = os.path.normpath(os.path.abspath(file))
  best = None
  for st in rep.stmts:
    if( os.path.normpath(os.path.abspath(st.file))!=path or not st.line<=line<=st.end_line ):
      continue
    if( best is None or st.depth>=best.depth ):
      best = st
  return best.sid if best is not None else None


class SdcMainWindow( QMainWindow ):

  def __init__( self ):
    super().__init__()
    self.setWindowTitle('SDC Viewer %s' % __version__)
    self.resize(1560, 1000)
    self.session = None
    self.cfg = SdcConfig()
    self.config_path = None
    self.view_path = ''
    self._thread = None
    self.schematic_pane = SchematicPane()
    self.schematic = self.schematic_pane.view
    self.schematic_pane.expansionChanged.connect(self._expansion_changed)
    self.schematic_pane.limitReached.connect(lambda msg: self.status.setText(msg))
    self.schematic_pane.guard = lambda scope, exp: depth_guard(self.session, scope, exp) if self.session else None
    self.schematic_pane.paths_below = self._paths_below
    self.timeline = TimelineView()
    split = QSplitter(Qt.Vertical)
    split.addWidget(self.schematic_pane)
    split.addWidget(self.timeline)
    split.setHandleWidth(7)
    split.setChildrenCollapsible(False)
    split.setSizes([560, 330])
    self.split = split
    self.setCentralWidget(split)
    self.tree = SdcTree()
    dock = QDockWidget('SDC オブジェクト', self)
    dock.setWidget(self.tree)
    dock.setObjectName('sdctree')
    self.addDockWidget(Qt.LeftDockWidgetArea, dock)
    self.tree_dock = dock
    self.src = SdcSourcePanel()
    dock3 = QDockWidget('SDC の記述 (有効 / 上書き / 効果なし / 未実行)', self)
    dock3.setWidget(self.src)
    dock3.setObjectName('sdcsource')
    self.addDockWidget(Qt.RightDockWidgetArea, dock3)
    self.src_dock = dock3
    self.findings = FindingsTable()
    self.matrix = QTableWidget(0, 0)
    self.matrix.setEditTriggers(QTableWidget.NoEditTriggers)
    self.matrix.cellClicked.connect(self._matrix_clicked)
    self.paths = QTableWidget(0, 7)
    self.paths.setHorizontalHeaderLabels(['始点', '終点', '送り → 受け (クロック)', 'setup', 'hold', '決めた記述', '検査'])
    self.paths.setEditTriggers(QTableWidget.NoEditTriggers)
    self.paths.setSelectionBehavior(QTableWidget.SelectRows)
    self.paths.verticalHeader().setVisible(False)
    self.paths.cellClicked.connect(self._path_clicked)
    self.paths.cellDoubleClicked.connect(self._path_double)
    self.path_filter = QComboBox()
    self.path_filter.currentIndexChanged.connect(self._fill_paths)
    pw = QWidget()
    pl = QVBoxLayout(pw)
    pl.setContentsMargins(0, 0, 0, 0)
    hl = QHBoxLayout()
    hl.addWidget(QLabel('表示:'))
    hl.addWidget(self.path_filter)
    hl.addWidget(QLabel('クリック: タイムチャートに setup / hold の矢印、ダブルクリック: そのパスを決めた記述'))
    hl.addStretch(1)
    pl.addLayout(hl)
    pl.addWidget(self.paths)
    self.ports_tab = QTableWidget(0, 7)
    self.ports_tab.setHorizontalHeaderLabels(['ポート', '向き', 'ビット', '状態', 'ディレイ @クロック', 'パス', 'そのほか'])
    self.ports_tab.setEditTriggers(QTableWidget.NoEditTriggers)
    self.ports_tab.verticalHeader().setVisible(False)
    self.ports_tab.cellDoubleClicked.connect(self._port_double)
    self.log = QPlainTextEdit()
    self.log.setReadOnly(True)
    tabs = QTabWidget()
    tabs.addTab(self.findings, 'チェック結果')
    tabs.addTab(self.matrix, 'クロック')
    tabs.addTab(pw, 'パス')
    tabs.addTab(self.ports_tab, 'ポート')
    tabs.addTab(self.log, 'ログ')
    self.tabs = tabs
    dock2 = QDockWidget('チェック結果 / クロック / パス / ポート', self)
    dock2.setWidget(tabs)
    dock2.setObjectName('findings')
    self.addDockWidget(Qt.BottomDockWidgetArea, dock2)
    self.resizeDocks([dock, dock3], [270, 500], Qt.Horizontal)
    self.resizeDocks([dock2], [240], Qt.Vertical)
    self._build_actions()
    self.status = QLabel('セッション (Ctrl+O) または SDC ファイル (Ctrl+L) を開いてください')
    self.statusBar().addWidget(self.status, 1)
    self.time_label = QLabel('')
    self.statusBar().addPermanentWidget(self.time_label)
    self.timeline.timeChanged.connect(self.set_time)
    self.timeline.trackClicked.connect(self._track_clicked)
    self.src.stmtSelected.connect(self._stmt_selected)
    self._hl_busy = False
    self.findings.timeRequested.connect(self._jump_time)
    self.findings.cellDoubleClicked.connect(self._finding_double)
    self.schematic.openScope.connect(self.show_scope)
    self.schematic.cellActivated.connect(self._show_statement)
    self.tree.objectActivated.connect(self._object_activated)
    self.src.objectRequested.connect(self._object_activated)
    self.src.pathActivated.connect(self.show_path)
    self.src.guideRequested.connect(self.show_guide)
    self.help = None

  # ----- actions ---------------------------------------------------------------------------
  def _act( self, text, slot, shortcut=None ):
    a = QAction(text, self)
    a.triggered.connect(slot)
    if( shortcut ):
      a.setShortcut(QKeySequence(shortcut))
    self.addAction(a)
    return a

  def _build_actions( self ):
    mb = self.menuBar()
    m = mb.addMenu('ファイル(&F)')
    m.addAction(self._act('セッションを開く...', self.open_session, 'Ctrl+O'))
    m.addAction(self._act('SDC ファイルを開く...', self.open_sdc, 'Ctrl+L'))
    m.addAction(self._act('RTL のファイルリスト (.f) を追加...', self.add_filelist))
    m.addAction(self._act('RTL ファイルを追加...', self.add_rtl))
    m.addAction(self._act('波形を開く (VCD / FST / Cadence SHM)...', self.open_wave, 'Ctrl+W'))
    m.addAction(self._act('Cadence の波形フォルダを開く (.shm / .vwdb)...', self.open_wave_folder))
    m.addAction(self._act('再読み込み', self.reload, 'F5'))
    m.addSeparator()
    m.addAction(self._act('セッションを保存...', self.save_session, 'Ctrl+S'))
    exp = m.addMenu('エクスポート')
    exp.addAction(self._act('HTML レポート...', self.export_report, 'Ctrl+E'))
    exp.addAction(self._act('draw.io (全階層)...', self.export_drawio))
    exp.addAction(self._act('表示中の図の SVG...', self.export_svg))
    exp.addAction(self._act('表示中の図の PNG...', self.export_png))
    m.addSeparator()
    m.addAction(self._act('終了', self.close, 'Ctrl+Q'))
    v = mb.addMenu('表示(&V)')
    v.addAction(self._act('トップの階層', lambda: self.show_scope(''), 'Home'))
    v.addAction(self._act('1 つ上の階層', self.scope_up, 'Backspace'))
    pane = self.schematic_pane
    sch = v.addMenu('ブロック図の拡大・縮小')
    for act in (pane.act_fit, pane.act_fit_width, pane.act_zoom_in, pane.act_zoom_out, pane.act_100, pane.act_auto):
      sch.addAction(act)
    dep = v.addMenu('ブロック図の階層 (深さ)')
    for act in (pane.act_depth_more, pane.act_depth_less, pane.act_depth_all, pane.act_depth_one):
      dep.addAction(act)
    v.addAction(self._act('タイムチャート全体を表示', self.timeline.fit_all, 'Ctrl+0'))
    v.addAction(self._act('setup / hold の矢印を消す', lambda: self.timeline.set_overlays([]), 'Esc'))
    v.addSeparator()
    act = self.src_dock.toggleViewAction()
    act.setText('SDC の記述パネル')
    act.setShortcut(QKeySequence('F2'))
    v.addAction(act)
    v.addAction(self._act('次の、完全には効いていない記述', lambda: self.src.step_problem(1), 'Shift+F2'))
    h = mb.addMenu('ヘルプ(&H)')
    h.addAction(self._act('SDC の設定値の決め方...', lambda: self.show_guide(self.src.topic_key()), 'F1'))
    h.addAction(self._act('画面の見方 (凡例と操作)...', lambda: self.show_guide('legend')))
    h.addAction(self._act('ブロック図の階層 (深さ)...', lambda: self.show_guide('depth')))
    h.addAction(self._act('キー操作...', lambda: self.show_guide('keys')))
    tb = QToolBar('ツールバー')
    tb.setObjectName('main')
    self.addToolBar(tb)
    tb.addAction(self._act('セッションを開く', self.open_session))
    tb.addAction(self._act('再読み込み', self.reload))
    tb.addSeparator()
    tb.addWidget(QLabel(' 階層: '))
    self.scope_combo = QComboBox()
    self.scope_combo.setMinimumWidth(240)
    self.scope_combo.setToolTip('ブロック図に表示する階層')
    self.scope_combo.activated.connect(lambda i: self.show_scope(self.scope_combo.itemData(i)))
    tb.addWidget(self.scope_combo)
    tb.addAction(self._act('上へ', self.scope_up))
    tb.addAction(self.schematic_pane.act_fit)
    tb.addSeparator()
    tb.addAction(self._act('HTML レポート', self.export_report))
    tb.addAction(self._act('draw.io', self.export_drawio))
    tb.addSeparator()
    tb.addAction(self._act('値の決め方 (F1)', lambda: self.show_guide(self.src.topic_key())))

  def show_guide( self, key=None ):
    """Help window: how to read the screen and how to decide the values of the SDC constraints."""
    if( self.help is None ):
      from ..ja.help import sdc_sections
      self.help = HelpDialog('SDC Viewer ヘルプ - SDC の設定値の決め方', sdc_sections(), self)
    self.help.show_topic(key)
    return self.help

  # ----- loading ---------------------------------------------------------------------------
  def load_config( self, cfg, path=None, sync=False ):
    self.cfg = cfg
    if( path ):
      self.config_path = path
    self.status.setText('読み込み中: %s ...' % ', '.join(os.path.basename(f) for f in cfg.sdc))
    if( sync ):
      s = SdcSession(cfg)
      try:
        s.load(self._log)
      except Exception:
        self._loaded(None, traceback.format_exc())
        return
      self._loaded(s, '')
      return
    self._thread = QThread(self)
    self._loader = _Loader(cfg)
    self._loader.moveToThread(self._thread)
    self._thread.started.connect(self._loader.run)
    self._loader.progress.connect(self._log)
    self._loader.done.connect(self._loaded)
    self._loader.done.connect(self._thread.quit)
    self._thread.start()

  def _log( self, msg ):
    self.status.setText(progress_ja(msg))
    self.log.appendPlainText(msg)

  def _loaded( self, s, error ):
    if( s is None ):
      self.status.setText('読み込みに失敗しました (ログのタブに詳細)')
      self.log.appendPlainText(error)
      QMessageBox.critical(self, '読み込みエラー', '読み込みに失敗しました。\n\n' + error[-3000:])
      return
    self.session = s
    for e in s.errors:
      self.log.appendPlainText(e)
    self.log.appendPlainText('\n'.join(sdc_session_summary(s)))
    for e in [s.wave_error] + s.wave_notes:
      if( e ):
        self.log.appendPlainText(e)
    self.wave_box = show_wave_failure(self, s)
    self.tree.set_session(s)
    rows = s.all_issues()
    self.findings.set_rows(rows, s.fmt_time)
    self._finding_rows = rows
    self.tabs.setTabText(0, 'チェック結果 (%d)' % len(rows))
    self.timeline.set_analysis(s.analysis, s.fmt_time)
    self._fill_matrix()
    self.path_filter.blockSignals(True)
    self.path_filter.clear()
    self.path_filter.addItem('すべてのパス', '')
    counts = s.analysis.summary_counts()
    for st in STATUS_TEXT:
      if( counts.get(st) ):
        self.path_filter.addItem('%s (%d)' % (path_status(st), counts[st]), st)
    self.path_filter.blockSignals(False)
    self._fill_paths()
    self._fill_ports()
    try:
      self.src.set_report(s.effect(), s.fmt_time)
    except Exception:
      self.log.appendPlainText('SDC の記述パネルを作れませんでした:\n' + traceback.format_exc())
    self.scope_combo.clear()
    if( s.design is not None ):
      for node in s.design.top.walk():
        if( node.children or not node.path ):
          self.scope_combo.addItem(('  ' * node.path.count('/') if node.path else '') + '%s  (%s)' % (
            node.path or '<トップ>', node.module), node.path)
      self.show_scope('')
    self.status.setText('%s  |  クロック %d 個、パス %d 本  |  %s' % (
      ', '.join(os.path.basename(f) for f in s.cfg.sdc), len(s.si.live_clocks()), len(s.analysis.timings),
      ('波形 %s' % wave_label(s, reader=False)) if s.wave is not None else '波形なし (理想クロック)'))
    self.setWindowTitle('SDC Viewer %s - %s' % (__version__, s.design.top.module if s.design is not None else ''))
    viol = [v for v in s.analysis.violations]
    self.set_time(viol[0].start if viol else 0)
    if( any(r['severity']=='error' for r in rows) ):
      self.tabs.setCurrentIndex(0)
    tight = [pt for pt in s.analysis.timings if pt.setup.status in ('timed', 'multicycle') and pt.rel is not None
             and pt.lclk!=pt.cclk]
    if( tight and not viol ):
      self.show_path(min(tight, key=lambda x: x.setup.rel), select=False)

  def _fill_matrix( self ):
    s = self.session
    an = s.analysis
    names = [c.name for c in s.si.live_clocks()]
    mx = an.clock_matrix()
    self._mx = mx
    self._mx_names = names
    self.matrix.clear()
    self.matrix.setRowCount(len(names))
    self.matrix.setColumnCount(len(names))
    self.matrix.setHorizontalHeaderLabels(['受け %s' % n for n in names])
    self.matrix.setVerticalHeaderLabels(['送り %s' % n for n in names])
    for i, a in enumerate(names):
      for j, b in enumerate(names):
        row = mx.get((a, b))
        if( row is None ):
          it = QTableWidgetItem('-')
          it.setForeground(QBrush(QColor('#BBBBBB')))
        else:
          st = ', '.join('%s %d' % (path_status(k), n) for k, n in row['status'].items())
          rel = '\nsetup %s / hold %s' % (fmt_ns(row['setup']), fmt_ns(row['hold'])) if row['setup'] is not None else ''
          it = QTableWidgetItem(st + rel)
          main = max(row['status'].items(), key=lambda x: x[1])[0]
          it.setBackground(QBrush(QColor(STATUS_BG.get(main, '#FFFFFF'))))
          it.setToolTip('%s → %s: パス %d 本\n%s%s\n(setup / hold = 最も厳しい関係: 送りのエッジから受けのエッジまでの時間)\n'
                        'クリック: タイムチャートに setup / hold の矢印' % (a, b, row['paths'], st, rel))
        self.matrix.setItem(i, j, it)
    self.matrix.resizeColumnsToContents()
    self.matrix.resizeRowsToContents()
    # two-line cells: the Japanese text is drawn with a fallback font that has a taller line than the size hint
    two = int(self.matrix.fontMetrics().height() * 2.8)
    for i in range(len(names)):
      multi = any(self.matrix.item(i, j) is not None and '\n' in self.matrix.item(i, j).text() for j in range(len(names)))
      if( multi ):
        self.matrix.setRowHeight(i, max(self.matrix.rowHeight(i), two))
    self.tabs.setTabText(1, 'クロック (%d)' % len(names))

  def _matrix_clicked( self, i, j ):
    if( self.session is None ):
      return
    a, b = self._mx_names[i], self._mx_names[j]
    row = self._mx.get((a, b))
    if( row is None ):
      return
    pts = [pt for pt in row['timings'] if pt.rel is not None and pt.setup.status in ('timed', 'multicycle')]
    if( pts ):
      self.show_path(min(pts, key=lambda x: x.setup.rel), select=False)
    else:
      self.timeline.set_overlays([])
      self.status.setText('%s → %s: %s' % (a, b, ', '.join(sorted(set(detail_ja(pt.setup.detail) for pt in row['timings'])))))

  def _fill_paths( self ):
    s = self.session
    if( s is None ):
      return
    st = self.path_filter.currentData()
    rows = path_rows(s, {st} if st else None)
    self._prows = rows
    self.paths.setRowCount(len(rows))
    for i, r in enumerate(rows):
      vals = [r['start'], r['end'], '%s → %s' % (r['launch'] or '-', r['capture'] or '-'),
              decision_text(r['setup'], r['setup_detail']), decision_text(r['hold'], r['hold_detail']),
              r['setup_by'] or r['hold_by'] or '-',
              CHECK['async'] if r['check']=='async' else CHECK['data']]
      for j, v in enumerate(vals):
        it = QTableWidgetItem(v)
        it.setToolTip(v)
        if( j==3 ):
          it.setBackground(QBrush(QColor(STATUS_BG.get(r['setup'], '#FFFFFF'))))
        if( j==4 ):
          it.setBackground(QBrush(QColor(STATUS_BG.get(r['hold'], '#FFFFFF'))))
        self.paths.setItem(i, j, it)
    self.paths.resizeColumnsToContents()
    self.paths.horizontalHeader().setSectionResizeMode(5, QHeaderView.Stretch)
    self.tabs.setTabText(2, 'パス (%d)' % len(rows))

  def _fill_ports( self ):
    rows = port_rows(self.session)
    self._port_rows = rows
    self.ports_tab.setRowCount(len(rows))
    budgets = {row['port']: sdc_guide.port_budget(self.session, row) for row in self.session.analysis.io_rows}
    for i, r in enumerate(rows):
      other = port_other_ja(r)
      vals = [r['port'], DIR.get(r['dir'], r['dir']), str(r['width']), PORT_STATE.get(r['state'], r['state']), r['delays'],
              str(r['paths']), '; '.join(other)]
      budget = budgets.get(r['port'], '')
      for j, v in enumerate(vals):
        it = QTableWidgetItem(v)
        it.setToolTip(v + ('\n\n' + budget if budget else '') + '\n\nダブルクリック: このポートの入出力ディレイの記述')
        if( j==3 and r['state']=='unconstrained' ):
          it.setBackground(QBrush(QColor('#FDECEA')))
        self.ports_tab.setItem(i, j, it)
    self.ports_tab.resizeColumnsToContents()
    self.ports_tab.horizontalHeader().setSectionResizeMode(6, QHeaderView.Stretch)
    self.tabs.setTabText(3, 'ポート (%d)' % len(rows))

  # ----- navigation -----------------------------------------------------------------------------
  def show_scope( self, path, anchor=None ):
    """Block diagram of scope path at the pane's depth; anchor: keep the box of this instance where it was."""
    s = self.session
    no_scope = s is None or s.design is None or path is None or s.design.find(path) is None
    if( no_scope ):
      return
    node = s.design.find(path)
    if( path and not node.children ):
      path = path.rsplit('/', 1)[0] if '/' in path else ''
    pane = self.schematic_pane
    exp = pane.expansion
    if( depth_guard(s, path, exp) ):
      self.status.setText(depth_guard(s, path, exp))
      pane.expansion = type(exp)(1)
      exp = pane.expansion
    keep = self.schematic.remember(anchor) if anchor else None
    geo = s.scope_geometry(path, exp)
    self.schematic.show_geometry(geo, s.colors, keep_view=True)
    if( keep is not None ):
      self.schematic.keep_in_place(keep)
      pane.content_changed()
    else:
      pane.fit()
    pane.set_scope(path, s.max_depth(path))
    self.view_path = path
    idx = self.scope_combo.findData(path)
    if( idx>=0 ):
      self.scope_combo.setCurrentIndex(idx)

  def _expansion_changed( self, toggled ):
    """The pane's depth or a box's + / - changed: redraw the scope (a toggled box stays where it was)."""
    if( self.session is not None ):
      self.show_scope(self.view_path, anchor=toggled or None)

  def _paths_below( self, path ):
    s = self.session
    node = s.design.find(path) if (s is not None and s.design is not None) else None
    return open_paths(node) if node is not None else [path]

  def scope_up( self ):
    if( self.view_path ):
      p = self.view_path
      self.show_scope(p.rsplit('/', 1)[0] if '/' in p else '')

  def show_path( self, pt, select=True ):
    s = self.session
    if( s is None or pt is None ):
      return
    arrows = s.analysis.arrows(pt, int(self.timeline.t0 + (self.timeline.t1 - self.timeline.t0) * 0.1))
    self.timeline.set_overlays(arrows)
    if( arrows ):
      lo = min(min(a['t0'], a['t1']) for a in arrows)
      hi = max(max(a['t0'], a['t1']) for a in arrows)
      periods = [c.period for c in (s.si.clock(pt.lclk), s.si.clock(pt.cclk)) if c is not None and c.period]
      span = max(hi - lo, s.analysis.ns2t(max(periods) if periods else 1))
      self.timeline.set_view(lo - span * 0.9, hi + span * 0.9)
    an = s.analysis
    self.status.setText('%s → %s  (%s → %s): %s | %s' % (an.describe_point(pt.path.start), an.describe_point(pt.path.end),
                                                         pt.lclk, pt.cclk, detail_ja(pt.setup.detail), detail_ja(pt.hold.detail)))
    if( select ):
      d = pt.setup if pt.setup.by else pt.hold
      if( d.by ):
        self.src.show_object('group' if d.by[0]=='group' else 'exception', str(d.by[1]))

  def _path_clicked( self, row, col ):
    if( 0<=row<len(self._prows) ):
      self.show_path(self._prows[row]['timing'], select=False)

  def _path_double( self, row, col ):
    if( 0<=row<len(self._prows) ):
      self.src_dock.show()
      self.show_path(self._prows[row]['timing'], select=True)

  def _port_double( self, row, col ):
    if( 0<=row<len(self._port_rows) ):
      self._object_activated('io', self._port_rows[row]['port'])

  def _finding_double( self, row, col ):
    rows = getattr(self, '_finding_rows', [])
    if( not 0<=row<len(rows) or self.session is None ):
      return
    r = rows[row]
    rep = self.session.effect()
    if( r.get('idx', -1)>=0 ):
      for e in rep.effects:
        if( r['idx'] in e.traces ):
          self.src_dock.show()
          self.src.select(e.sid)
          return
    sid = stmt_at(rep, r.get('file', ''), r.get('line', 0))
    if( sid is not None ):
      self.src_dock.show()
      self.src.select(sid)

  def _object_activated( self, kind, key ):
    s = self.session
    if( s is None ):
      return
    self.src_dock.show()
    self.src.show_object(kind, key)
    an = s.analysis
    target = None
    if( kind=='clock' ):
      self.highlight_clock(key, select=False)
      ck = s.si.clock(key)
      if( ck is not None and ck.sources ):
        n = ck.sources[0].split(':', 1)[-1]
        target = n.rsplit('/', 1)[0] if '/' in n else ''
      regs = an.clock_regs.get(key, [])
      if( target is None and regs ):
        target = an.graph.regs[regs[0]].inst
    elif( kind=='exception' ):
      ex = s.si.exceptions[int(key)]
      eff = an.exc_effect[int(key)]
      items = eff['won'] or [(pt, c) for pt, c, _ in eff['lost']]
      if( items ):
        self.show_path(items[0][0], select=False)
        end = items[0][0].path.end
        target = an.graph.regs[end].inst if end in an.graph.regs else ''
      self.schematic.highlight_strategy(key)
      del ex
    elif( kind=='group' ):
      eff = an.group_effect[int(key)]
      if( eff ):
        self.show_path(eff[0][0], select=False)
    elif( kind in ('io', 'case') ):
      target = ''
    if( target is not None and s.design is not None ):
      parent = target.rsplit('/', 1)[0] if '/' in target else ''
      node = s.design.find(target)
      is_parent = node is not None and bool(node.children) and bool(target)
      if( is_parent ):
        self.show_scope(parent)
        self.schematic.center_on_path(target)
      else:
        self.show_scope(parent if target else '')
        if( target ):
          self.schematic.center_on_path(target)
    self.schematic.highlight_strategy(str(key))

  # ----- clock highlight (timeline <-> SDC statement <-> objects <-> schematic) -------------------------
  def _track_clicked( self, key ):
    s = self.session
    if( s is None ):
      return
    kind, _, name = key.partition(':')
    if( kind in ('sdc', 'wave') ):
      self.highlight_clock(name)
    elif( kind=='case' ):
      for i, ca in enumerate(s.si.cases):
        if( any(s.analysis.obj_node(o)==name for o in ca.objects) ):
          self.src_dock.show()
          self.src.show_object('case', str(i))
          self.timeline.set_highlight([key])
          self.status.setText('%s の set_case_analysis (%s) を表示' % (name, s.analysis.where(ca.idx)))
          break
    elif( kind=='in' ):
      self.src_dock.show()
      if( self.src.show_object('io', name) ):
        self.status.setText('入力ポート %s の入出力遅延の記述を表示' % name)
      self.timeline.set_highlight([key])

  def _clock_statement( self, name ):
    """sid of the statement that defines the live clock (the last definition when it was redefined)."""
    s = self.session
    rep = self.src.rep
    ck = s.si.clock(name) if s is not None else None
    if( rep is None or ck is None ):
      return None
    for e in rep.effects:
      if( ck.idx in e.traces ):
        return e.sid
    for e in rep.effects:
      defines = bool(e.nav) and e.nav[0]=='clock' and str(e.nav[1])==name
      if( defines ):
        return e.sid
    return None

  def highlight_clock( self, name, select=True ):
    """Show one SDC clock everywhere: its create_clock statement, the objects tree, its wires and timeline rows."""
    s = self.session
    no_clock = s is None or s.si.clock(name) is None or self._hl_busy
    if( no_clock ):
      return False
    self._hl_busy = True
    try:
      color = s.colors.get(name, ('#E69138', ''))[0]
      if( select ):
        sid = self._clock_statement(name)
        if( sid is not None ):
          self.src_dock.show()
          self.src_dock.raise_()
          self.src.select(sid)
      for i in range(self.tree.topLevelItemCount()):
        top = self.tree.topLevelItem(i)
        for j in range(top.childCount()):
          it = top.child(j)
          if( it.data(0, Qt.UserRole)==('clock', name) ):
            self.tree.setCurrentItem(it)
            self.tree.scrollToItem(it)
      shown = self.schematic.highlight_clock(name, color)
      self.timeline.set_highlight(['sdc:' + name, 'wave:' + name])
      ck = s.si.clock(name)
      regs = len(s.analysis.clock_regs.get(name, []))
      if( shown ):
        note = ''
      elif( ck.virtual ):
        note = ' - 仮想クロック (回路のピンに定義されないクロック) のため、図には配線がありません'
      else:
        note = ' - この階層の図にはこのクロックの配線がありません (使われている階層を開くと強調表示されます)'
      self.status.setText('クロック %s を強調表示 (周期 %g ns, %d レジスタ)%s' % (name, ck.period, regs, note))
      return True
    finally:
      self._hl_busy = False

  def _stmt_selected( self, sid ):
    if( self._hl_busy or self.src.rep is None ):
      return
    e = self.src.rep.effects[sid]
    if( e.nav and e.nav[0]=='clock' ):
      self.highlight_clock(str(e.nav[1]), select=False)
    else:
      self.schematic.highlight_clock(None)
      self.timeline.set_highlight([])

  def _show_statement( self, kind, key ):
    self.src_dock.show()
    self.src_dock.raise_()
    self.src.show_object(kind, key)
    self.schematic.highlight_strategy(key)
    if( kind=='exception' ):
      eff = self.session.analysis.exc_effect[int(key)]
      items = eff['won'] or [(pt, c) for pt, c, _ in eff['lost']]
      if( items ):
        self.show_path(items[0][0], select=False)

  # ----- time -----------------------------------------------------------------------------------
  def set_time( self, t ):
    s = self.session
    if( s is None ):
      return
    t = max(0, min(int(t), s.end_time()))
    self.timeline.set_cursor(t)
    st = s.analysis.state_at(t)
    clocks = '  '.join('%s=%s' % (k.split(':', 1)[1], v) for k, v in st.items() if k.startswith('wave:'))
    self.time_label.setText('時刻 %s   %s' % (s.fmt_time(t), clocks))

  def _jump_time( self, t ):
    self.set_time(t)
    span = self.timeline.t1 - self.timeline.t0
    self.timeline.set_view(t - span / 2.0, t + span / 2.0)

  # ----- files ------------------------------------------------------------------------------------
  def reload( self ):
    if( self.cfg.sdc ):
      self.load_config(self.cfg)

  def open_session( self ):
    path, _ = QFileDialog.getOpenFileName(self, 'セッションを開く', '', 'セッション (*.json);;すべて (*)')
    if( path ):
      self.load_config(SdcConfig.load(path), path)

  def open_sdc( self ):
    paths, _ = QFileDialog.getOpenFileNames(self, 'SDC ファイルを開く (読む順に選択)', '', 'SDC (*.sdc *.tcl *.xdc);;すべて (*)')
    if( paths ):
      self.cfg.sdc = [os.path.abspath(p) for p in paths]
      self.load_config(self.cfg)

  def add_filelist( self ):
    path, _ = QFileDialog.getOpenFileName(self, 'ファイルリストを追加', '', 'ファイルリスト (*.f);;すべて (*)')
    if( path ):
      self.cfg.filelist = list(self.cfg.filelist) + [os.path.abspath(path)]
      if( self.cfg.sdc ):
        self.load_config(self.cfg)

  def add_rtl( self ):
    paths, _ = QFileDialog.getOpenFileNames(self, 'RTL ファイルを追加', '', 'HDL (*.v *.sv *.vh *.svh);;すべて (*)')
    if( paths ):
      self.cfg.rtl = list(self.cfg.rtl) + [os.path.abspath(p) for p in paths]
      if( self.cfg.sdc ):
        self.load_config(self.cfg)

  def open_wave( self ):
    self._use_wave(ask_wave_file(self))

  def open_wave_folder( self ):
    self._use_wave(ask_cadence_folder(self))

  def _use_wave( self, path ):
    if( path ):
      self.cfg.wave = path
      if( self.cfg.sdc ):
        self.load_config(self.cfg)

  def save_session( self ):
    path, _ = QFileDialog.getSaveFileName(self, 'セッションを保存', self.config_path or 'sdcview_session.json', 'JSON (*.json)')
    if( path ):
      self.cfg.save(path)
      self.config_path = path
      self.status.setText('セッションを保存しました: %s' % path)

  def export_report( self ):
    if( self.session is None ):
      return
    path, _ = QFileDialog.getSaveFileName(self, 'HTML レポート', 'sdcview_report.html', 'HTML (*.html)')
    if( path ):
      from ..report.sdc_html import write_sdc_report
      write_sdc_report(self.session, path, depth=self.schematic_pane.expansion.depth)
      self.status.setText('HTML レポートを書き出しました: %s' % path)

  def export_drawio( self ):
    s = self.session
    if( s is None or s.design is None ):
      return
    path, _ = QFileDialog.getSaveFileName(self, 'draw.io', 'sdcview_schematic.drawio', 'draw.io (*.drawio)')
    if( path ):
      from ..render.drawio import export_drawio
      exp = self.schematic_pane.expansion
      pages = [('%s%s' % (s.design.find(p).module, ' [%s]' % p if p else ''),
                s.scope_geometry(p, exp if not depth_guard(s, p, exp) else None)) for p in s.scope_paths()]
      export_drawio(pages, s.colors, path, agent='SDC Viewer')
      self.status.setText('draw.io を書き出しました: %s' % path)

  def export_svg( self ):
    if( self.session is None or self.schematic.geo is None ):
      return
    path, _ = QFileDialog.getSaveFileName(self, 'SVG', 'schematic.svg', 'SVG (*.svg)')
    if( path ):
      from ..render.svg import render_schematic_svg
      with open(path, 'w', encoding='utf-8') as fh:
        fh.write(render_schematic_svg(self.schematic.geo, self.session.colors))
      self.status.setText('SVG を書き出しました: %s' % path)

  def export_png( self ):
    if( self.schematic.geo is None ):
      return
    path, _ = QFileDialog.getSaveFileName(self, 'PNG', 'schematic.png', 'PNG (*.png)')
    if( path ):
      self.schematic.render_png(path)
      self.status.setText('PNG を書き出しました: %s' % path)


def run_sdc_gui( cfg=None, config_path=None ):
  app = QApplication.instance() or QApplication(sys.argv[:1])
  app.setApplicationName('SDC Viewer')
  app.setOrganizationName('Design Intent Viewer')
  win = SdcMainWindow()
  win.show()
  if( cfg is not None ):
    win.load_config(cfg, config_path)
  return app.exec()
