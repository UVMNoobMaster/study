"""UPF Power Viewer main window (PySide6)."""

import os
import sys
import traceback

from PySide6.QtCore import QObject, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (QApplication, QComboBox, QDockWidget, QFileDialog, QInputDialog, QLabel,
                               QMainWindow, QMessageBox, QPlainTextEdit, QSplitter, QTabWidget, QToolBar)

from .. import __version__
from ..ja.gui import progress_ja, scenario_name_ja, upf_session_summary
from ..schematic.build import depth_guard, open_paths
from ..session import Session, SessionConfig, parse_time
from .help import HelpDialog
from .panels import CoveragePanel, FindingsTable, ScenarioEditor, ScenarioTable, SignalMapPanel, UpfTree
from .schematic_view import SchematicPane
from .timeline import TimelineView
from .upf_source import UpfSourcePanel
from .wavefile import ask_cadence_folder, ask_wave_file, show_wave_failure, wave_label

class _Loader( QObject ):
  progress = Signal(str)
  done = Signal(object, str)

  def __init__( self, cfg ):
    super().__init__()
    self.cfg = cfg

  def run( self ):
    s = Session(self.cfg)
    try:
      s.load(self.progress.emit)
      self.done.emit(s, '')
    except Exception:
      self.done.emit(None, traceback.format_exc())


class MainWindow( QMainWindow ):

  def __init__( self ):
    super().__init__()
    self.setWindowTitle('UPF Power Viewer %s' % __version__)
    self.resize(1500, 980)
    self.session = None
    self.cfg = SessionConfig()
    self.config_path = None
    self.view = ('none', None)
    self.cur_time = 0
    self._thread = None
    self.schematic_pane = SchematicPane()
    self.schematic = self.schematic_pane.view
    self.timeline = TimelineView()
    split = QSplitter(Qt.Vertical)
    split.addWidget(self.schematic_pane)
    split.addWidget(self.timeline)
    split.setHandleWidth(7)
    split.setChildrenCollapsible(False)
    split.setStretchFactor(0, 0)
    split.setStretchFactor(1, 1)
    split.setSizes([420, 560])
    self.split = split
    self.sch_max = None          # largest schematic pane height (follows the user's drags of the splitter)
    self._sizing = False
    split.splitterMoved.connect(self._splitter_moved)
    self.schematic_pane.heightRequest.connect(self._pane_height_request)
    self.schematic_pane.expandRequest.connect(self._expand_pane)
    self.schematic_pane.expansionChanged.connect(self._expansion_changed)
    self.schematic_pane.limitReached.connect(lambda msg: self.status.setText(msg))
    self.schematic_pane.guard = lambda scope, exp: depth_guard(self.session, scope, exp) if self.session else None
    self.schematic_pane.paths_below = self._paths_below
    self.setCentralWidget(split)
    self.tree = UpfTree()
    dock = QDockWidget('電源の設計意図 (UPF)', self)
    dock.setWidget(self.tree)
    dock.setObjectName('upf')
    self.addDockWidget(Qt.LeftDockWidgetArea, dock)
    self.findings = FindingsTable()
    self.sigmap = SignalMapPanel()
    self.log = QPlainTextEdit()
    self.log.setReadOnly(True)
    tabs = QTabWidget()
    self.scenario_tab = ScenarioTable()
    self.coverage_tab = CoveragePanel()
    self.editor = None
    tabs.addTab(self.findings, 'チェック結果')
    tabs.addTab(self.scenario_tab, 'シナリオ')
    tabs.addTab(self.coverage_tab, 'カバレッジ')
    tabs.addTab(self.sigmap, '信号の対応')
    tabs.addTab(self.log, 'ログ')
    self.tabs = tabs
    dock2 = QDockWidget('チェック結果 / 信号', self)
    dock2.setWidget(tabs)
    dock2.setObjectName('findings')
    self.addDockWidget(Qt.BottomDockWidgetArea, dock2)
    self.upf_src = UpfSourcePanel()
    dock3 = QDockWidget('UPF の記述 (有効 / 上書き / 未実行)', self)
    dock3.setWidget(self.upf_src)
    dock3.setObjectName('upfsource')
    self.addDockWidget(Qt.RightDockWidgetArea, dock3)
    self.upf_dock = dock3
    self.resizeDocks([dock, dock3], [300, 470], Qt.Horizontal)
    self.resizeDocks([dock2], [210], Qt.Vertical)
    self._build_actions()
    self.status = QLabel('')
    self.statusBar().addWidget(self.status, 1)
    self.status.setText('セッション (Ctrl+O) または UPF ファイル (Ctrl+U) を開いてください。波形が無いときは疑似波形を生成します')
    self.time_label = QLabel('')
    self.statusBar().addPermanentWidget(self.time_label)
    self.play_timer = QTimer(self)
    self.play_timer.setInterval(700)
    self.play_timer.timeout.connect(self._play_step)
    self.timeline.timeChanged.connect(self.set_time)
    self.findings.timeRequested.connect(self._jump_time)
    self.scenario_tab.timeRequested.connect(self._jump_time)
    self.coverage_tab.timeRequested.connect(self._jump_time)
    self.schematic.openScope.connect(self.show_scope)
    self.tree.objectActivated.connect(self._object_activated)
    self.tree.objectActivated.connect(lambda kind, name: self.upf_src.show_object(kind, name))
    self.sigmap.applyRequested.connect(self._apply_mapping)
    self.upf_src.objectRequested.connect(self._upf_object)
    self.upf_src.timeRequested.connect(self._jump_time)
    self.schematic.cellActivated.connect(self._show_statement)
    self.help = None

  # ----- actions -----------------------------------------------------------------
  def _act( self, text, slot, shortcut=None, tip=None ):
    a = QAction(text, self)
    a.triggered.connect(slot)
    if( shortcut ):
      a.setShortcut(QKeySequence(shortcut))
    if( tip ):
      a.setToolTip(tip)
    self.addAction(a)
    return a

  def _build_actions( self ):
    mb = self.menuBar()
    m = mb.addMenu('ファイル(&F)')
    m.addAction(self._act('セッションを開く...', self.open_session, 'Ctrl+O'))
    m.addAction(self._act('UPF を開く...', self.open_upf, 'Ctrl+U'))
    m.addAction(self._act('波形を開く (VCD / FST / Cadence SHM)...', self.open_wave, 'Ctrl+W'))
    m.addAction(self._act('Cadence の波形フォルダを開く (.shm / .vwdb)...', self.open_wave_folder))
    m.addAction(self._act('RTL ファイルを追加...', self.add_rtl))
    m.addAction(self._act('ファイルリスト (.f) を追加...', self.add_filelist))
    m.addAction(self._act('再読み込み', self.reload, 'F5'))
    m.addSeparator()
    m.addAction(self._act('セッションを保存...', self.save_session, 'Ctrl+S'))
    m.addSeparator()
    exp = m.addMenu('エクスポート')
    exp.addAction(self._act('HTML レポート...', self.export_report, 'Ctrl+E'))
    exp.addAction(self._act('draw.io (全ページ)...', self.export_drawio))
    exp.addAction(self._act('表示中の図の SVG...', self.export_svg))
    exp.addAction(self._act('表示中の図の PNG...', self.export_png))
    exp.addAction(self._act('表示中の時間範囲の WaveDrom...', self.export_wavedrom))
    m.addSeparator()
    m.addAction(self._act('終了', self.close, 'Ctrl+Q'))
    v = mb.addMenu('表示(&V)')
    v.addAction(self._act('トップの階層', lambda: self.show_scope(''), 'Home'))
    v.addAction(self._act('1 つ上の階層', self.scope_up, 'Backspace'))
    v.addAction(self._act('電源ネットワーク', self.show_power_network, 'Ctrl+P'))
    v.addSeparator()
    pane = self.schematic_pane
    sch = v.addMenu('ブロック図の拡大・縮小')
    for act in (pane.act_fit, pane.act_fit_width, pane.act_zoom_in, pane.act_zoom_out, pane.act_100, pane.act_auto):
      sch.addAction(act)
    dep = v.addMenu('ブロック図の階層 (深さ)')
    for act in (pane.act_depth_more, pane.act_depth_less, pane.act_depth_all, pane.act_depth_one):
      dep.addAction(act)
    v.addSeparator()
    v.addAction(self._act('タイムチャート全体を表示', self.timeline.fit_all, 'Ctrl+0'))
    v.addSeparator()
    act = self.upf_dock.toggleViewAction()
    act.setText('UPF の記述パネル')
    act.setShortcut(QKeySequence('F2'))
    v.addAction(act)
    v.addAction(self._act('次の、完全には効いていない記述', lambda: self._upf_step(1), 'Shift+F2'))
    t = mb.addMenu('時刻(&T)')
    t.addAction(self._act('次の電源イベント', lambda: self.step_event(1), 'Right'))
    t.addAction(self._act('前の電源イベント', lambda: self.step_event(-1), 'Left'))
    t.addAction(self._act('次の違反', lambda: self.step_violation(1), 'Ctrl+Right'))
    t.addAction(self._act('前の違反', lambda: self.step_violation(-1), 'Ctrl+Left'))
    t.addAction(self._act('再生 / 一時停止', self.toggle_play, 'Space'))
    t.addAction(self._act('時刻へ移動...', self.goto_time, 'Ctrl+G'))
    ps = mb.addMenu('疑似波形(&P)')
    self.pseudo_act = self._act('疑似波形を使う (UPF + RTL から生成、シミュレーションなし)', self._toggle_pseudo)
    self.pseudo_act.setCheckable(True)
    ps.addAction(self.pseudo_act)
    ps.addSeparator()
    ps.addAction(self._act('自動シナリオ (PST のすべての状態)', self.pseudo_auto))
    ps.addAction(self._act('シナリオを開く (.pseq)...', self.open_scenario))
    ps.addAction(self._act('シナリオの編集・実行...', self.edit_scenario, 'Ctrl+R'))
    ps.addSeparator()
    ps.addAction(self._act('シナリオを保存...', self.save_scenario))
    ps.addAction(self._act('展開したシナリオを保存 (信号の変化ごとに 1 行)...', self.save_expanded))
    ps.addAction(self._act('疑似波形を書き出す (VCD)...', self.export_pseudo_vcd))
    h = mb.addMenu('ヘルプ(&H)')
    h.addAction(self._act('画面の見方 (凡例と操作)...', self.show_legend, 'F1'))
    h.addAction(self._act('UPF の記述パネルの見方...', lambda: self.show_legend('statements')))
    h.addAction(self._act('ブロック図の階層 (深さ)...', lambda: self.show_legend('depth')))
    h.addAction(self._act('疑似波形...', lambda: self.show_legend('pseudo')))
    h.addAction(self._act('キー操作...', lambda: self.show_legend('keys')))
    tb = QToolBar('ツールバー')
    tb.setObjectName('main')
    self.addToolBar(tb)
    tb.addAction(self._act('セッションを開く', self.open_session))
    tb.addAction(self._act('再読み込み', self.reload))
    tb.addSeparator()
    tb.addWidget(QLabel(' 階層: '))
    self.scope_combo = QComboBox()
    self.scope_combo.setMinimumWidth(260)
    self.scope_combo.setToolTip('ブロック図に表示する階層 ([電源ネットワーク] = 電源スイッチと電源ネットの図)')
    self.scope_combo.activated.connect(self._combo_scope)
    tb.addWidget(self.scope_combo)
    tb.addAction(self._act('上へ', self.scope_up, tip='1 つ上の階層 (Backspace)'))
    tb.addAction(self._act('電源ネットワーク', self.show_power_network, tip='電源スイッチと電源ネットの図 (Ctrl+P)'))
    tb.addAction(self.schematic_pane.act_fit)
    tb.addSeparator()
    tb.addAction(self._act('|<', lambda: self.set_time(0, True), tip='時刻 0 へ'))
    tb.addAction(self._act('< イベント', lambda: self.step_event(-1), tip='前の電源イベント (←)'))
    self.play_act = self._act('再生', self.toggle_play, tip='電源イベントを順に再生 (Space)')
    tb.addAction(self.play_act)
    tb.addAction(self._act('イベント >', lambda: self.step_event(1), tip='次の電源イベント (→)'))
    tb.addAction(self._act('次の違反', lambda: self.step_violation(1), tip='次の違反の時刻へ (Ctrl+→)'))
    tb.addSeparator()
    tb.addAction(self._act('HTML レポート', self.export_report))
    tb.addAction(self._act('draw.io', self.export_drawio))

  # ----- loading -----------------------------------------------------------------
  def load_config( self, cfg, path=None, sync=False ):
    self.cfg = cfg
    if( path ):
      self.config_path = path
    self.status.setText('読み込み中: %s ...' % os.path.basename(cfg.upf))
    if( sync ):
      s = Session(cfg)
      s.load(self._log)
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

  def _loaded( self, session, error ):
    if( session is None ):
      self.status.setText('読み込みに失敗しました (ログのタブに詳細)')
      self.log.appendPlainText(error)
      QMessageBox.critical(self, '読み込みエラー', '読み込みに失敗しました。\n\n' + error[-3000:])
      return
    self.session = session
    for e in session.errors:
      self.log.appendPlainText(e)
    self.log.appendPlainText('\n'.join(upf_session_summary(session)))
    for e in [session.wave_error] + session.wave_notes:
      if( e ):
        self.log.appendPlainText(e)
    self.wave_box = show_wave_failure(self, session)
    self.tree.set_session(session)
    self._update_analysis_views()
    self.scope_combo.clear()
    if( session.design is not None ):
      for node in session.design.top.walk():
        label = '%s  (%s)' % (node.path or '<トップ>', node.module)
        self.scope_combo.addItem(('  ' * node.path.count('/') if node.path else '') + label, node.path)
    self.scope_combo.addItem('[電源ネットワーク]', '__pnet__')
    short = '%s  |  電源ドメイン %d 個' % (os.path.basename(session.pi.top_file), len(session.pi.domains))
    if( session.design is not None ):
      short += '  |  RTL %s (%s)' % (session.design.top.module, session.design.backend)
    if( session.pseudo is not None ):
      short += '  |  疑似波形 (シナリオ %s)' % scenario_name_ja(session.pseudo.scenario_name)
    elif( session.wave is not None ):
      short += '  |  %s' % wave_label(session)
    self.status.setText(short)
    self.setWindowTitle('UPF Power Viewer %s%s' % (__version__, '  [疑似波形]' if session.pseudo is not None else ''))
    if( session.design is not None ):
      self.show_scope('')
    else:
      self.show_power_network()
    start = 0
    if( session.analysis is not None ):
      viol = [v for v in session.analysis.violations if v.code!='SIGNAL_NOT_FOUND']
      start = viol[0].start if viol else 0
    self.set_time(start, True)
    nerr = sum(1 for r in session.all_issues() if r['severity']=='error')
    if( nerr ):
      self.tabs.setCurrentIndex(0)
    elif( session.pseudo is not None ):
      self.tabs.setCurrentIndex(1)

  def _update_analysis_views( self ):
    s = self.session
    rows = s.all_issues()
    self.findings.set_rows(rows, s.fmt_time)
    self.sigmap.set_session(s)
    self.timeline.set_analysis(s.analysis, s.fmt_time)
    self.scenario_tab.set_result(s.pseudo, s.fmt_time)
    self.coverage_tab.set_coverage(s.coverage, s.fmt_time)
    try:
      self.upf_src.set_report(s.effect(), s.fmt_time)
    except Exception:
      self.log.appendPlainText('UPF の記述パネルを作れませんでした:\n' + traceback.format_exc())
    self.tabs.setTabText(0, 'チェック結果 (%d)' % len(rows))
    self.tabs.setTabText(1, 'シナリオ (%d)' % (len(s.pseudo.steps) if s.pseudo is not None else 0))
    states, _ = s.coverage
    tot = sum(1 for x in states if x.defined)
    self.tabs.setTabText(2, 'カバレッジ (%d/%d)' % (sum(1 for x in states if x.defined and x.hits), tot))
    self.pseudo_act.setChecked(s.pseudo is not None)

  # ----- pseudo waveform ----------------------------------------------------------------
  def _rerun_pseudo( self, text=None, name=None ):
    s = self.session
    if( s is None ):
      return
    s.cfg = self.cfg
    if( text is None ):
      s.generate_pseudo()
    else:
      s.generate_pseudo(text, name or '編集したシナリオ')
    s.analyze()
    self._update_analysis_views()
    self.status.setText('疑似波形: シナリオ %s、終了 %s' % (scenario_name_ja(s.pseudo.scenario_name), s.fmt_time(s.end_time())))
    self.setWindowTitle('UPF Power Viewer %s  [疑似波形]' % __version__)
    viol = [v for v in s.analysis.violations if v.code!='SIGNAL_NOT_FOUND']
    self.set_time(viol[0].start if viol else min(self.cur_time, s.end_time()), True)
    if( any(r['severity']=='error' for r in s.all_issues()) ):
      self.tabs.setCurrentIndex(0)
    if( self.editor is not None ):
      rows = s.all_issues()
      self.editor.set_status('エラー %d 件、警告 %d 件、手順 %d、終了 %s'
                             % (sum(1 for r in rows if r['severity']=='error'),
                                sum(1 for r in rows if r['severity']=='warning'), len(s.pseudo.steps),
                                s.fmt_time(s.end_time())))

  def _toggle_pseudo( self ):
    on = self.pseudo_act.isChecked()
    if( self.session is None ):
      return
    if( (not on) and not self.cfg.wave ):
      QMessageBox.information(self, '疑似波形', '波形を読み込んでいないため、疑似波形のままにします。\n'
                              'ファイル > 波形を開く で VCD / FST を開いてください。')
      self.pseudo_act.setChecked(True)
      return
    self.cfg.pseudo = True if on else 'auto'
    if( on ):
      self._rerun_pseudo()
    else:
      self.load_config(self.cfg)

  def pseudo_auto( self ):
    if( self.session is None ):
      return
    self.cfg.scenario = ''
    self.cfg.pseudo = True if self.cfg.wave else 'auto'
    self._rerun_pseudo()

  def open_scenario( self ):
    if( self.session is None ):
      return
    path, _ = QFileDialog.getOpenFileName(self, '疑似波形のシナリオを開く', '', '疑似波形のシナリオ (*.pseq *.txt);;すべて (*)')
    if( path ):
      self.cfg.scenario = os.path.abspath(path)
      self.cfg.pseudo = True if self.cfg.wave else 'auto'
      self._rerun_pseudo()
      if( self.editor is not None and self.session.pseudo is not None ):
        self.editor.set_text(self.session.pseudo.scenario_text)

  def edit_scenario( self ):
    s = self.session
    if( s is None ):
      return
    if( self.editor is None ):
      self.editor = ScenarioEditor(self)
      self.editor.runRequested.connect(lambda text: self._rerun_pseudo(text, '編集したシナリオ'))
      self.editor.saveRequested.connect(self._save_scenario_text)
    if( s.pseudo is not None ):
      self.editor.set_text(s.pseudo.scenario_text)
    else:
      from ..pseudo import PseudoPlanner, auto_scenario
      self.editor.set_text(auto_scenario(PseudoPlanner(s.pi, s.network, s.plan, s.design)))
    self.editor.show()
    self.editor.raise_()

  def _save_scenario_text( self, text ):
    path, _ = QFileDialog.getSaveFileName(self, '疑似波形のシナリオを保存', 'scenario.pseq', '疑似波形のシナリオ (*.pseq)')
    if( path ):
      with open(path, 'w', encoding='utf-8') as fh:
        fh.write(text)
      self.cfg.scenario = os.path.abspath(path)
      self.status.setText('シナリオを保存しました: %s (セッションの保存でも使います)' % path)

  def save_scenario( self ):
    s = self.session
    if( s is None or s.pseudo is None ):
      return
    self._save_scenario_text(s.pseudo.scenario_text)

  def save_expanded( self ):
    s = self.session
    if( s is None or s.pseudo is None ):
      return
    path, _ = QFileDialog.getSaveFileName(self, '展開したシナリオを保存', 'expanded.pseq', '疑似波形のシナリオ (*.pseq)')
    if( path ):
      with open(path, 'w', encoding='utf-8') as fh:
        fh.write(s.pseudo.expanded_text())
      self.status.setText('展開したシナリオを書き出しました: %s' % path)

  def export_pseudo_vcd( self ):
    s = self.session
    if( s is None or s.pseudo is None ):
      return
    path, _ = QFileDialog.getSaveFileName(self, '疑似波形を書き出す', 'pseudo.vcd', 'VCD (*.vcd)')
    if( path ):
      from ..pseudo import write_vcd
      write_vcd(s.pseudo.wave, path, 'pseudo waveform generated by upfview (scenario %s)' % (s.pseudo.scenario_name or 'auto'))
      self.status.setText('疑似波形を書き出しました: %s' % path)

  def reload( self ):
    if( self.cfg.upf ):
      self.load_config(self.cfg)

  def open_session( self ):
    path, _ = QFileDialog.getOpenFileName(self, 'セッションを開く', '', 'セッション (*.json);;すべて (*)')
    if( path ):
      self.load_config(SessionConfig.load(path), path)

  def open_upf( self ):
    path, _ = QFileDialog.getOpenFileName(self, 'UPF を開く', '', 'UPF (*.upf *.tcl);;すべて (*)')
    if( path ):
      self.cfg = SessionConfig(upf=os.path.abspath(path))
      self.load_config(self.cfg)

  def open_wave( self ):
    self._use_wave(ask_wave_file(self))

  def open_wave_folder( self ):
    self._use_wave(ask_cadence_folder(self))

  def _use_wave( self, path ):
    if( path and self.cfg.upf ):
      self.cfg.wave = path
      self.load_config(self.cfg)

  def add_rtl( self ):
    paths, _ = QFileDialog.getOpenFileNames(self, 'RTL ファイルを追加', '', 'HDL (*.v *.sv *.vh *.svh);;すべて (*)')
    if( paths and self.cfg.upf ):
      self.cfg.rtl = list(self.cfg.rtl) + [os.path.abspath(p) for p in paths]
      self.load_config(self.cfg)

  def add_filelist( self ):
    path, _ = QFileDialog.getOpenFileName(self, 'ファイルリストを追加', '', 'ファイルリスト (*.f);;すべて (*)')
    if( path and self.cfg.upf ):
      self.cfg.filelist = list(self.cfg.filelist) + [os.path.abspath(path)]
      self.load_config(self.cfg)

  def save_session( self ):
    path, _ = QFileDialog.getSaveFileName(self, 'セッションを保存', self.config_path or 'upfview_session.json', 'JSON (*.json)')
    if( path ):
      self.cfg.save(path)
      self.config_path = path
      self.status.setText('セッションを保存しました: %s' % path)

  # ----- schematic pane height --------------------------------------------------------
  MIN_TIMELINE = 120

  def _sch_limit( self ):
    sizes = self.split.sizes()
    total = sum(sizes)
    if( total<=0 ):
      return None, sizes, total
    if( self.sch_max is None ):
      self.sch_max = int(total * 0.5)
    hi = max(self.schematic_pane.chrome_height() + 60, min(self.sch_max, total - self.MIN_TIMELINE))
    return hi, sizes, total

  def _set_pane_height( self, h ):
    sizes = self.split.sizes()
    total = sum(sizes)
    if( total<=0 or abs(h - sizes[0])<=1 ):
      return
    self._sizing = True
    try:
      self.split.setSizes([h, total - h])
    finally:
      self._sizing = False

  def _pane_height_request( self, h ):
    """Auto height: the schematic pane follows the zoomed diagram, up to sch_max."""
    if( not self.schematic_pane.auto_height ):
      return
    hi, sizes, total = self._sch_limit()
    if( hi is None ):
      return
    lo = self.schematic_pane.chrome_height() + 60
    self._set_pane_height(max(lo, min(int(h), hi)))

  def _expand_pane( self ):
    """Before fitting: give the pane its largest allowed height."""
    hi, sizes, total = self._sch_limit()
    if( hi is None ):
      return
    self._set_pane_height(hi)
    self.schematic_pane.max_view_height = hi - self.schematic_pane.chrome_height()

  def _splitter_moved( self, pos, index ):
    if( not self._sizing ):
      self.sch_max = max(self.split.sizes()[0], self.schematic_pane.chrome_height() + 60)

  # ----- views -----------------------------------------------------------------------
  def show_scope( self, path, anchor=None ):
    """Block diagram of scope path at the pane's depth; anchor: keep the box of this instance where it was."""
    s = self.session
    no_scope = s is None or s.design is None or s.design.find(path) is None
    if( no_scope ):
      return
    pane = self.schematic_pane
    exp = pane.expansion
    if( depth_guard(s, path, exp) ):
      pane.expansion = type(exp)(1)
      self.status.setText(depth_guard(s, path, exp))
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
    self.view = ('scope', path)
    idx = self.scope_combo.findData(path)
    if( idx>=0 ):
      self.scope_combo.setCurrentIndex(idx)
    self.schematic.apply_state(s.state_at(self.cur_time) if s.analysis is not None else {})

  def show_power_network( self ):
    s = self.session
    if( s is None ):
      return
    self.schematic.show_geometry(s.power_network_geometry(), s.colors, keep_view=True)
    self.schematic_pane.fit()
    self.schematic_pane.set_scope(None)
    self.view = ('pnet', None)
    idx = self.scope_combo.findData('__pnet__')
    if( idx>=0 ):
      self.scope_combo.setCurrentIndex(idx)
    self.schematic.apply_state(s.state_at(self.cur_time) if s.analysis is not None else {})

  def _expansion_changed( self, toggled ):
    """The pane's depth or a box's + / - changed: redraw the scope (a toggled box stays where it was)."""
    if( self.view[0]=='scope' ):
      self.show_scope(self.view[1], anchor=toggled or None)

  def _paths_below( self, path ):
    s = self.session
    node = s.design.find(path) if (s is not None and s.design is not None) else None
    return open_paths(node) if node is not None else [path]

  def _combo_scope( self, idx ):
    data = self.scope_combo.itemData(idx)
    if( data=='__pnet__' ):
      self.show_power_network()
    elif( data is not None ):
      self.show_scope(data)

  def scope_up( self ):
    if( self.view[0]=='scope' and self.view[1] ):
      p = self.view[1]
      self.show_scope(p.rsplit('/', 1)[0] if '/' in p else '')

  def _object_activated( self, kind, name ):
    s = self.session
    if( s is None ):
      return
    target = None
    if( kind=='domain' ):
      roots = s.pi.domains[name].roots()
      target = roots[0] if roots else None
    elif( kind=='element' ):
      target = name
    elif( kind in ('iso', 'ls') ):
      for (path, port), cells in s.plan.port_cells.items():
        if( any(c.strategy==name for c in cells) ):
          target = path
          break
    elif( kind in ('switch', 'supply') ):
      self.show_power_network()
      return
    if( target is None or s.design is None ):
      return
    parent = target.rsplit('/', 1)[0] if '/' in target else ''
    self.show_scope(parent if target else '')
    self.schematic.center_on_path(target)

  def _upf_object( self, kind, key ):
    """A UPF statement asks to be shown in the schematic."""
    s = self.session
    if( s is None ):
      return
    if( kind in ('switch', 'supply', 'pnet') ):
      self.show_power_network()
      self.schematic.highlight_strategy(key if kind=='switch' else '')
      return
    if( kind=='ret' ):
      ret = s.pi.retentions.get(key)
      entries = [e.element for e in s.plan.ret_entries.get(key, []) if e.status in ('applied', 'partial')]
      target = entries[0] if entries else (ret.elements[0] if ret is not None and ret.elements else None)
      if( target is not None and s.design is not None ):
        node = s.design.find(target)
        while( node is None and '/' in target ):
          target = target.rsplit('/', 1)[0]
          node = s.design.find(target)
        parent = target.rsplit('/', 1)[0] if '/' in target else ''
        self.show_scope(parent)
        self.schematic.center_on_path(target)
      self.schematic.highlight_strategy(key)
      return
    self._object_activated(kind, key)
    if( kind in ('iso', 'ls') ):
      self.schematic.highlight_strategy(key)

  def _show_statement( self, kind, key ):
    """Double-click on a UPF cell / badge in the schematic: open its statement."""
    self.upf_dock.show()
    self.upf_dock.raise_()
    self.upf_src.show_object(kind, key)
    self.schematic.highlight_strategy(key)

  def _upf_step( self, direction ):
    self.upf_dock.show()
    self.upf_src.step_problem(direction)

  # ----- time ----------------------------------------------------------------------------
  def set_time( self, t, move_view=False ):
    s = self.session
    if( s is None or s.analysis is None ):
      return
    t = max(0, min(int(t), s.end_time()))
    self.cur_time = t
    self.timeline.set_cursor(t)
    self.schematic.apply_state(s.state_at(t))
    self.upf_src.set_time(t)
    st = s.analysis.state_at(t)
    doms = '  '.join('%s:%s' % (k.split(':', 1)[1].split('/')[-1], v) for k, v in st.items() if k.startswith('domain:'))
    psts = '  '.join('%s' % v for k, v in st.items() if k.startswith('pst:'))
    self.time_label.setText('時刻 %s   %s   %s' % (s.fmt_time(t), doms, psts))

  def _jump_time( self, t ):
    self.set_time(t)
    span = self.timeline.t1 - self.timeline.t0
    self.timeline.set_view(t - span / 2.0, t + span / 2.0)

  def step_event( self, direction ):
    s = self.session
    if( s is None or s.analysis is None ):
      return
    ev = s.analysis.event_times()
    if( direction>0 ):
      nxt = [x for x in ev if x>self.cur_time]
      if( nxt ):
        self.set_time(nxt[0])
        return False
      return True
    prv = [x for x in ev if x<self.cur_time]
    if( prv ):
      self.set_time(prv[-1])
    return False

  def step_violation( self, direction ):
    s = self.session
    if( s is None or s.analysis is None ):
      return
    ts = sorted(set(v.start for v in s.analysis.violations if v.code!='SIGNAL_NOT_FOUND'))
    cand = [x for x in ts if x>self.cur_time] if direction>0 else [x for x in ts if x<self.cur_time][-1:]
    if( cand ):
      self._jump_time(cand[0])

  def toggle_play( self ):
    if( self.play_timer.isActive() ):
      self.play_timer.stop()
      self.play_act.setText('再生')
    else:
      self.play_timer.start()
      self.play_act.setText('一時停止')

  def _play_step( self ):
    if( self.step_event(1) ):
      self.toggle_play()

  def goto_time( self ):
    if( self.session is None or self.session.wave is None ):
      return
    text, ok = QInputDialog.getText(self, '時刻へ移動', '時刻 (例: 1.2us、850ns、または単位なしのティック数):')
    if( ok and text ):
      try:
        self._jump_time(parse_time(text, self.session.fs_per_tick))
      except ValueError as exc:
        QMessageBox.warning(self, '時刻へ移動', '時刻を読めません: %s' % exc)

  def _apply_mapping( self, scope, mapping ):
    if( self.session is None ):
      return
    if( self.session.pseudo is not None ):
      QMessageBox.information(self, '信号の対応', '疑似波形は UPF の名前で生成するため、信号の対応はシミュレーションの'
                              '波形にだけ使います。')
      return
    self.cfg.wave_scope = scope
    self.cfg.signal_map = mapping
    self.session.cfg = self.cfg
    self.session.analyze(self._log)
    self._update_analysis_views()
    self.set_time(self.cur_time)

  # ----- exports ---------------------------------------------------------------------------
  def _pages( self ):
    s = self.session
    pages = []
    if( s.design is not None ):
      exp = self.schematic_pane.expansion
      for path in s.scope_paths():
        node = s.design.find(path)
        use = exp if not depth_guard(s, path, exp) else None
        pages.append(('%s%s' % (node.module, ' [%s]' % path if path else ''), s.scope_geometry(path, use)))
    pages.append(('電源ネットワーク', s.power_network_geometry()))
    return pages

  def export_report( self ):
    if( self.session is None ):
      return
    path, _ = QFileDialog.getSaveFileName(self, 'HTML レポート', 'upfview_report.html', 'HTML (*.html)')
    if( path ):
      from ..report.html import write_report
      write_report(self.session, path, depth=self.schematic_pane.expansion.depth)
      self.status.setText('HTML レポートを書き出しました: %s' % path)

  def export_drawio( self ):
    if( self.session is None ):
      return
    path, _ = QFileDialog.getSaveFileName(self, 'draw.io', 'upfview_schematic.drawio', 'draw.io (*.drawio)')
    if( path ):
      from ..render.drawio import export_drawio
      export_drawio(self._pages(), self.session.colors, path)
      self.status.setText('draw.io を書き出しました: %s' % path)

  def export_svg( self ):
    if( self.session is None or self.schematic.geo is None ):
      return
    path, _ = QFileDialog.getSaveFileName(self, 'SVG', 'schematic.svg', 'SVG (*.svg)')
    if( path ):
      from ..render.svg import render_schematic_svg
      with open(path, 'w', encoding='utf-8') as fh:
        fh.write(render_schematic_svg(self.schematic.geo, self.session.colors, self.session.state_at(self.cur_time)))
      self.status.setText('SVG を書き出しました: %s' % path)

  def export_png( self ):
    if( self.schematic.geo is None ):
      return
    path, _ = QFileDialog.getSaveFileName(self, 'PNG', 'schematic.png', 'PNG (*.png)')
    if( path ):
      self.schematic.render_png(path)
      self.status.setText('PNG を書き出しました: %s' % path)

  def export_wavedrom( self ):
    s = self.session
    if( s is None or s.analysis is None ):
      return
    path, _ = QFileDialog.getSaveFileName(self, 'WaveDrom JSON', 'power_sequence.json', 'JSON (*.json)')
    if( path ):
      from ..report.wavedrom import build_wavejson, write_wavedrom
      wj = build_wavejson(s.analysis, s.fmt_time, int(self.timeline.t0), int(self.timeline.t1) + 1)
      ok = write_wavedrom(wj, path, os.path.splitext(path)[0] + '.svg')
      self.status.setText('WaveDrom を書き出しました: %s%s' % (path, ' (+ SVG)' if ok else ''))

  def show_legend( self, key=None ):
    """Help window (Japanese): how to read the screen, the statement panel, the pseudo waveform and the keys."""
    if( self.help is None ):
      from ..ja.help import upf_sections
      self.help = HelpDialog('UPF Power Viewer ヘルプ - 画面の見方', upf_sections(), self)
    self.help.show_topic(key if isinstance(key, str) else None)
    return self.help



def run_gui( cfg=None, config_path=None ):
  app = QApplication.instance() or QApplication(sys.argv[:1])
  app.setApplicationName('UPF Power Viewer')
  app.setOrganizationName('Design Intent Viewer')
  win = MainWindow()
  win.show()
  if( cfg is not None ):
    win.load_config(cfg, config_path)
  return app.exec()
