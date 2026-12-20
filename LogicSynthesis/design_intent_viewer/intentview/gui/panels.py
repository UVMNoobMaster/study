"""Side panels: UPF object tree, findings table, signal mapping, pseudo scenario, coverage."""

from html import escape

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QBrush, QColor
from PySide6.QtGui import QFont
from PySide6.QtWidgets import (QComboBox, QCompleter, QDialog, QHBoxLayout, QHeaderView, QLabel, QPlainTextEdit,
                               QPushButton, QSplitter, QTableWidget, QTableWidgetItem, QTextBrowser, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout, QWidget)

from ..ja.commands import lookup
from ..ja.findings import SEVERITY_JA, SOURCE_JA, action_ja, finding_tip, message_ja
from ..ja.gui import upf_session_summary, usage_short_ja
from ..ja.schematic import usage_ja

# labels of the details pane (UPF object tree)
KEY_JA = {
  'scope': 'スコープ', 'elements': '要素 (-elements)', 'supply handles': '電源ハンドル', 'primary power / ground': '主電源 / グラウンド',
  'voltage': '電圧 (V)', 'switch': '電源スイッチ', 'isolation': 'isolation', 'retention': 'リテンション',
  'level shifters': 'レベルシフタ', 'defined at': '定義した場所', 'domain': 'ドメイン', 'input': '入力', 'output': '出力',
  'control': '制御', 'ack': 'ack (応答)', 'on states': 'ON の条件', 'off states': 'OFF の条件', 'lib cells': 'ライブラリセル',
  'applies_to': 'applies_to (対象の向き)', 'clamp': 'クランプ値', 'signal': '有効化信号 (極性)', 'location': '配置 (-location)',
  'supply': '電源', 'source / sink': 'source / sink', 'diff_supply_only': 'diff_supply_only', 'no_isolation': 'no_isolation',
  'inferred on': '挿入されるポート', 'save': 'save (保存)', 'restore': 'restore (復元)', 'rule': 'rule (電圧の向き)',
  'threshold': 'しきい値 (V)', 'nets': 'ネット', 'ports': 'ポート', 'driver switch': '駆動する電源スイッチ', 'sources': 'ソース',
  'port states': 'ポートの状態', 'nominal': '公称電圧', 'summary': '概要',
}
_PURPOSE = {'domain': 'create_power_domain', 'switch': 'create_power_switch', 'iso': 'set_isolation', 'ret': 'set_retention',
            'ls': 'set_level_shifter', 'pst': 'create_pst', 'pstate': 'add_power_state', 'supply': 'create_supply_net'}


def _purpose( kind ):
  cmd = lookup(_PURPOSE.get(kind, ''), 'upf')
  return '<p style="color:#444;margin:0 0 6px">%s</p>' % escape(cmd.purpose) if cmd is not None else ''


def _kv_html( title, rows ):
  out = ['<h3 style="margin:2px 0 6px">%s</h3><table cellspacing="0" cellpadding="2">' % escape(title)]
  for k, v in rows:
    if( v in (None, '', [], {}) ):
      continue
    if( isinstance(v, (list, tuple)) ):
      v = ', '.join(str(x) for x in v)
    elif( isinstance(v, dict) ):
      v = ', '.join('%s=%s' % kv for kv in v.items())
    out.append('<tr><td style="color:#555;padding-right:10px"><b>%s</b></td><td><code>%s</code></td></tr>'
               % (escape(KEY_JA.get(str(k), str(k))), escape(str(v))))
  out.append('</table>')
  return ''.join(out)


class UpfTree( QWidget ):
  """Tree of UPF objects with a details pane."""

  objectActivated = Signal(str, str)   # kind, name

  def __init__( self, parent=None ):
    super().__init__(parent)
    lay = QVBoxLayout(self)
    lay.setContentsMargins(0, 0, 0, 0)
    split = QSplitter(Qt.Vertical)
    self.tree = QTreeWidget()
    self.tree.setHeaderLabels(['UPF のオブジェクト', '情報'])
    self.tree.header().setSectionResizeMode(0, QHeaderView.ResizeToContents)
    self.details = QTextBrowser()
    self.details.setOpenExternalLinks(False)
    split.addWidget(self.tree)
    split.addWidget(self.details)
    split.setSizes([420, 260])
    lay.addWidget(split)
    self.tree.currentItemChanged.connect(self._selected)
    self.tree.itemDoubleClicked.connect(self._activated)
    self.session = None

  def set_session( self, s ):
    self.session = s
    self.tree.clear()
    pi = s.pi
    net = s.network

    dbl = '\nダブルクリック: ブロック図と記述で表示'

    def add( parent, text, info='', kind='', name='', tip='' ):
      it = QTreeWidgetItem(parent, [text, info])
      it.setData(0, Qt.UserRole, (kind, name))
      if( tip ):
        it.setToolTip(0, tip)
        it.setToolTip(1, tip)
      return it

    root = add(self.tree, '電源ドメイン', str(len(pi.domains)), tip='create_power_domain で定義した電源ドメイン')
    for d in pi.domains.values():
      v = net.domain_voltage(d)
      sw = net.domain_switchable(d)
      it = add(root, d.name, '%s%s' % ('%.2fV ' % v if v is not None else '', 'スイッチで切れる' if sw else '常時オン'),
               'domain', d.name, '電源ドメイン %s (%s)%s' % (d.name, '電源スイッチで切れる' if sw else '常時オン', dbl))
      color = s.colors.get(d.name, ('#000000', ''))[0]
      it.setForeground(0, QBrush(QColor(color)))
      for r in d.roots():
        add(it, '要素 %s' % (r or '<トップ>'), '', 'element', r, 'このドメインに入るインスタンス (-elements)')
    root = add(self.tree, '電源ネット', str(len(net.groups)), tip='create_supply_net / create_supply_port でつないだ電源')
    for g in net.groups.values():
      add(root, g.gid, 'スイッチ %s' % g.driver_switch if g.driver_switch else ('ソース' if g.sources else ''), 'supply', g.gid)
    root = add(self.tree, '電源スイッチ', str(len(pi.switches)), tip='create_power_switch で定義した電源スイッチ')
    for sw in pi.switches.values():
      add(root, sw.name, sw.domain, 'switch', sw.name, '電源スイッチ %s (ドメイン %s)%s' % (sw.name, sw.domain, dbl))
    root = add(self.tree, 'isolation', str(len(pi.isolations)), tip='set_isolation: 電源が切れたドメインの出力を固定するセル')
    for iso in pi.isolations.values():
      add(root, iso.name, '%s クランプ %s %s' % (iso.domain, iso.clamp_value or '-', iso.location), 'iso', iso.key,
          'isolation %s: ドメイン %s、クランプ値 %s、配置 %s%s' % (iso.name, iso.domain, iso.clamp_value or '-', iso.location, dbl))
    root = add(self.tree, 'リテンション', str(len(pi.retentions)), tip='set_retention: 電源断の間もレジスタの値を保つ')
    for ret in pi.retentions.values():
      add(root, ret.name, ret.domain, 'ret', ret.key, 'リテンション %s (ドメイン %s)%s' % (ret.name, ret.domain, dbl))
    root = add(self.tree, 'レベルシフタ', str(len(pi.level_shifters)), tip='set_level_shifter: 電圧の違うドメインの間の信号を変換')
    for ls in pi.level_shifters.values():
      add(root, ls.name, '%s %s %s' % (ls.domain, ls.rule, ls.location), 'ls', ls.key,
          'レベルシフタ %s: ドメイン %s、rule %s、配置 %s%s' % (ls.name, ls.domain, ls.rule, ls.location, dbl))
    root = add(self.tree, 'PST / パワーステート', str(len(pi.psts) + len(pi.power_states)),
               tip='create_pst / add_pst_state、add_power_state で定義した電源の状態')
    for pst in pi.psts.values():
      add(root, pst.name, '%d 状態' % len(pst.states), 'pst', pst.name)
    objs = []
    for ps in pi.power_states:
      if( ps.obj not in objs ):
        objs.append(ps.obj)
    for o in objs:
      add(root, o, 'add_power_state', 'pstate', o)
    root = add(self.tree, 'UPF ファイル', str(len(pi.files)))
    for f in pi.files:
      add(root, f.split('/')[-1], f, 'file', f, f)
    msgs = [m for m in pi.messages if m.severity!='info']
    if( msgs ):
      root = add(self.tree, 'UPF のメッセージ', str(len(msgs)), tip='UPF を読んだときのエラー・警告 (チェック結果のタブにも日本語で出ます)')
      for m in msgs:
        add(root, m.text[:60], m.loc.short(), 'msg', m.text, m.text)
    self.tree.expandToDepth(0)
    self.details.setHtml('<h3 style="margin:2px 0 6px">セッション</h3><p>%s</p>'
                         '<p style="color:#555">項目を選ぶと詳細、ダブルクリックするとブロック図と UPF の記述で表示します。</p>'
                         % '<br>'.join(escape(x) for x in upf_session_summary(s)))

  def _selected( self, cur, prev ):
    if( cur is None or self.session is None ):
      return
    kind, name = cur.data(0, Qt.UserRole) or ('', '')
    s = self.session
    pi = s.pi
    html = ''
    if( kind=='domain' ):
      d = pi.domains[name]
      p, g = s.network.domain_nets(d)
      isos, rets, lss = pi.strategies_of(name)
      html = _purpose(kind) + _kv_html('電源ドメイン ' + name, [
        ('scope', d.scope or '<トップ>'), ('elements', [r or '<トップ>' for r in d.roots()]),
        ('supply handles', dict(d.supply)), ('primary power / ground', '%s / %s' % (p, g)),
        ('voltage', s.network.domain_voltage(d)), ('switch', s.network.domain_switch(d)),
        ('isolation', [i.name for i in isos]), ('retention', [r.name for r in rets]),
        ('level shifters', [x.name for x in lss]), ('defined at', d.loc.short())])
    elif( kind=='switch' ):
      sw = pi.switches[name]
      html = _purpose(kind) + _kv_html('電源スイッチ ' + name, [
        ('domain', sw.domain), ('input', dict(sw.input_ports)), ('output', '%s -> %s' % (sw.output_port, sw.output_net)),
        ('control', dict(sw.control_ports)), ('ack', ['%s=%s %s' % a for a in sw.ack_ports]),
        ('on states', ['%s: %s (%s)' % (x.name, x.expr, x.port) for x in sw.on_states]),
        ('off states', ['%s: %s' % (x.name, x.expr) for x in sw.off_states]), ('lib cells', sw.lib_cells),
        ('defined at', sw.loc.short())])
    elif( kind=='iso' ):
      iso = pi.isolations[name]
      cells = [k for k, v in s.plan.port_cells.items() if any(c.strategy==name for c in v)]
      html = _purpose(kind) + _kv_html('isolation ' + iso.name, [
        ('domain', iso.domain), ('applies_to', iso.applies_to), ('elements', iso.elements),
        ('clamp', iso.clamp_value), ('signal', ['%s (%s)' % x for x in zip(iso.signals, iso.senses or ['high'])]),
        ('location', iso.location), ('supply', iso.supply_set or iso.power_net), ('source / sink', '%s / %s' % (iso.source, iso.sink)),
        ('diff_supply_only', iso.diff_supply_only), ('no_isolation', iso.no_isolation), ('lib cells', iso.lib_cells),
        ('inferred on', ['%s/%s' % k for k in cells]), ('defined at', iso.loc.short())])
    elif( kind=='ret' ):
      ret = pi.retentions[name]
      html = _purpose(kind) + _kv_html('リテンション ' + ret.name, [
        ('domain', ret.domain), ('elements', ret.elements), ('save', '%s (%s)' % (ret.save_signal, ret.save_sense)),
        ('restore', '%s (%s)' % (ret.restore_signal, ret.restore_sense)), ('supply', ret.supply_set or ret.power_net),
        ('lib cells', ret.lib_cells), ('defined at', ret.loc.short())])
    elif( kind=='ls' ):
      ls = pi.level_shifters[name]
      cells = [k for k, v in s.plan.port_cells.items() if any(c.strategy==name for c in v)]
      html = _purpose(kind) + _kv_html('レベルシフタ ' + ls.name, [
        ('domain', ls.domain), ('applies_to', ls.applies_to), ('rule', ls.rule), ('location', ls.location),
        ('threshold', ls.threshold), ('lib cells', ls.lib_cells), ('inferred on', ['%s/%s' % k for k in cells]),
        ('defined at', ls.loc.short())])
    elif( kind=='supply' ):
      g = s.network.groups[name]
      html = _purpose(kind) + _kv_html('電源ネット ' + name, [('nets', g.nets), ('ports', g.ports), ('driver switch', g.driver_switch),
                                         ('sources', g.sources), ('port states', g.states), ('nominal', g.nominal)])
    elif( kind=='pst' ):
      pst = pi.psts[name]
      rows = '<tr><th>状態</th>%s</tr>' % ''.join('<th>%s</th>' % escape(x) for x in pst.supplies)
      for st, vals in pst.states.items():
        rows += '<tr><td><b>%s</b></td>%s</tr>' % (escape(st), ''.join('<td>%s</td>' % escape(v) for v in vals))
      html = _purpose(kind) + '<h3>PST %s</h3><table border="1" cellspacing="0" cellpadding="3">%s</table>' % (escape(name), rows)
    elif( kind=='pstate' ):
      rows = [('%s' % ps.name, '電源: %s | 論理: %s | simstate: %s' % (ps.supply_expr or '-', ps.logic_expr or '-',
                                                                     ps.simstate or '-'))
              for ps in pi.power_states if ps.obj==name]
      html = _purpose(kind) + _kv_html('%s のパワーステート' % name, rows)
    elif( kind=='file' ):
      try:
        with open(name, 'r', encoding='utf-8', errors='replace') as fh:
          text = fh.read()
      except OSError as exc:
        text = str(exc)
      html = '<h3>%s</h3><pre style="font-size:9pt">%s</pre>' % (escape(name), escape(text))
    if( html ):
      self.details.setHtml(html)

  def _activated( self, item, col ):
    kind, name = item.data(0, Qt.UserRole) or ('', '')
    if( kind ):
      self.objectActivated.emit(kind, name)


class FindingsTable( QTableWidget ):
  timeRequested = Signal(int)

  def __init__( self, parent=None ):
    super().__init__(0, 5, parent)
    self.setHorizontalHeaderLabels(['時刻', '重要度', '出所', 'コード', 'メッセージ'])
    self.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)
    self.verticalHeader().setVisible(False)
    self.setEditTriggers(QTableWidget.NoEditTriggers)
    self.setSelectionBehavior(QTableWidget.SelectRows)
    self.cellDoubleClicked.connect(self._jump)
    self.rows = []

  def set_rows( self, rows, fmt ):
    self.rows = rows
    self.setRowCount(len(rows))
    for i, r in enumerate(rows):
      t = r['time']
      vals = [fmt(t) if t is not None else '-', SEVERITY_JA.get(r['severity'], r['severity']),
              SOURCE_JA.get(r['source'], r['source']), r['code'], message_ja(r['code'], r['message'])]
      color = QColor({'error': '#FDECEA', 'warning': '#FFF6E5'}.get(r['severity'], '#EEF5FC'))
      tip = finding_tip(r['code'], r['message'], r['severity'])
      if( t is not None ):
        tip += '<br><span style="color:#888888">ダブルクリック: この時刻へ移動</span>'
      for j, v in enumerate(vals):
        it = QTableWidgetItem(v)
        it.setBackground(QBrush(color))
        it.setToolTip(tip)
        self.setItem(i, j, it)
    self.resizeColumnsToContents()
    self.horizontalHeader().setSectionResizeMode(4, QHeaderView.Stretch)

  def _jump( self, row, col ):
    if( 0<=row<len(self.rows) and self.rows[row]['time'] is not None ):
      self.timeRequested.emit(int(self.rows[row]['time']))


class SignalMapPanel( QWidget ):
  """UPF signal -> waveform variable mapping (editable) and wave scope."""

  applyRequested = Signal(str, dict)

  def __init__( self, parent=None ):
    super().__init__(parent)
    lay = QVBoxLayout(self)
    lay.setContentsMargins(2, 2, 2, 2)
    top = QHBoxLayout()
    top.addWidget(QLabel('UPF のトップに当たる波形のスコープ:'))
    self.scope = QComboBox()
    self.scope.setEditable(True)
    self.scope.setMinimumWidth(320)
    top.addWidget(self.scope, 1)
    self.apply_btn = QPushButton('対応を適用')
    self.apply_btn.setToolTip('編集した対応と波形のスコープで、波形を読み直してチェックします')
    top.addWidget(self.apply_btn)
    lay.addLayout(top)
    self.table = QTableWidget(0, 4)
    self.table.setHorizontalHeaderLabels(['UPF の参照', '使い道', '波形の変数 (編集できます)', '状態'])
    self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
    self.table.verticalHeader().setVisible(False)
    lay.addWidget(self.table)
    self.apply_btn.clicked.connect(self._apply)
    self.analysis = None

  def set_session( self, s ):
    an = s.analysis
    self.analysis = an
    self.table.setRowCount(0)
    self.scope.clear()
    if( an is None ):
      return
    r = an.resolver
    self.scope.addItem('auto')
    self.scope.setToolTip('auto = 自動で探す。UPF のトップのインスタンスに当たる、波形の中の階層を選びます')
    for scope, score in r.candidates()[:30]:
      self.scope.addItem(scope)
    self.scope.setCurrentText(s.cfg.wave_scope or 'auto')
    names = sorted(s.wave.vars.keys()) if s.wave is not None else []
    comp = QCompleter(names)
    comp.setCaseSensitivity(Qt.CaseInsensitive)
    comp.setFilterMode(Qt.MatchContains)
    refs = list(an.logic_refs.items())
    self.table.setRowCount(len(refs))
    for i, (path, usage) in enumerate(refs):
      res = an.resolved.get(path)
      it0 = QTableWidgetItem(path)
      it0.setFlags(it0.flags() & ~Qt.ItemIsEditable)
      it1 = QTableWidgetItem('; '.join(usage_short_ja(u) for u in usage))
      it1.setToolTip('\n'.join(usage_ja(u) for u in usage))
      it1.setFlags(it1.flags() & ~Qt.ItemIsEditable)
      wave_name = res[0] + ('[%d]' % res[1] if res and res[1] is not None else '') if res else ''
      it2 = QTableWidgetItem(s.cfg.signal_map.get(path, wave_name))
      it3 = QTableWidgetItem('見つかった' if res else '見つからない')
      it3.setToolTip('波形の中にこの信号が見つかりました' if res else
                     '波形の中に見つかりません。波形の変数の欄に正しい名前を入れて「対応を適用」を押してください')
      it3.setFlags(it3.flags() & ~Qt.ItemIsEditable)
      it3.setForeground(QBrush(QColor('#1E8E3E' if res else '#CC0000')))
      for j, it in enumerate((it0, it1, it2, it3)):
        self.table.setItem(i, j, it)
    self.table.resizeColumnsToContents()
    self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
    self._completer = comp

  def _apply( self ):
    if( self.analysis is None ):
      return
    mapping = {}
    for i in range(self.table.rowCount()):
      path = self.table.item(i, 0).text()
      val = self.table.item(i, 2).text().strip()
      res = self.analysis.resolved.get(path)
      auto = res[0] + ('[%d]' % res[1] if res[1] is not None else '') if res else ''
      if( val and val!=auto ):
        mapping[path] = val
    self.applyRequested.emit(self.scope.currentText().strip() or 'auto', mapping)


class ScenarioTable( QTableWidget ):
  """Pseudo scenario: scenario commands and the actions generated from the UPF."""

  timeRequested = Signal(int)

  def __init__( self, parent=None ):
    super().__init__(0, 5, parent)
    self.setHorizontalHeaderLabels(['時刻', 'シナリオのコマンド', '生成された動作', '信号 = 値', '行'])
    self.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
    self.verticalHeader().setVisible(False)
    self.setEditTriggers(QTableWidget.NoEditTriggers)
    self.setSelectionBehavior(QTableWidget.SelectRows)
    self.cellDoubleClicked.connect(self._jump)
    self.rows = []

  def set_result( self, result, fmt ):
    self.rows = result.step_rows() if result is not None else []
    self.setRowCount(len(self.rows))
    bold = QFont()
    bold.setBold(True)
    for i, (t, cmd, act, sv, line) in enumerate(self.rows):
      vals = [fmt(t), cmd, action_ja(act) if act else '', sv, str(line or '')]
      for j, v in enumerate(vals):
        it = QTableWidgetItem(v)
        if( j==2 and act ):
          it.setToolTip('%s\n(原文: %s)' % (vals[2], act))
        if( cmd ):
          it.setBackground(QBrush(QColor('#EEF3F8')))
          it.setFont(bold)
        self.setItem(i, j, it)
    self.resizeColumnsToContents()
    self.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)

  def _jump( self, row, col ):
    if( 0<=row<len(self.rows) ):
      self.timeRequested.emit(int(self.rows[row][0]))


class CoveragePanel( QWidget ):
  """Power state / transition coverage (PST and add_power_state objects)."""

  timeRequested = Signal(int)

  def __init__( self, parent=None ):
    super().__init__(parent)
    lay = QHBoxLayout(self)
    lay.setContentsMargins(2, 2, 2, 2)
    self.states = QTableWidget(0, 6)
    self.states.setHorizontalHeaderLabels(['種類', 'オブジェクト', '状態', '入った回数', '最初の時刻', 'その状態にいた時間'])
    self.trans = QTableWidget(0, 5)
    self.trans.setHorizontalHeaderLabels(['オブジェクト', '遷移', '回数', '最初の時刻', '宣言'])
    for tb in (self.states, self.trans):
      tb.verticalHeader().setVisible(False)
      tb.setEditTriggers(QTableWidget.NoEditTriggers)
      tb.setSelectionBehavior(QTableWidget.SelectRows)
      lay.addWidget(tb)
    self.states.cellDoubleClicked.connect(lambda r, c: self._jump(self._st_times, r))
    self.trans.cellDoubleClicked.connect(lambda r, c: self._jump(self._tr_times, r))
    self._st_times = []
    self._tr_times = []

  def set_coverage( self, coverage, fmt ):
    states, trans = coverage
    self._st_times = [s.first for s in states]
    self._tr_times = [t.first for t in trans]
    self.states.setRowCount(len(states))
    for i, st in enumerate(states):
      vals = [{'power state': 'パワーステート'}.get(st.kind, st.kind), st.obj,
              st.state + ('' if st.defined else ' (宣言されていない)'), str(st.hits),
              fmt(st.first) if st.first is not None else '-', fmt(st.dwell) if st.hits else '-']
      color = QColor('#E6F4EA') if st.hits else QColor('#FDECEA')
      for j, v in enumerate(vals):
        it = QTableWidgetItem(v)
        it.setBackground(QBrush(color))
        self.states.setItem(i, j, it)
    self.trans.setRowCount(len(trans))
    for i, tr in enumerate(trans):
      if( tr.legal is None ):
        decl = '-'
      else:
        decl = ('許可: ' if tr.legal else '禁止: ') + ', '.join(tr.rules)
      vals = [tr.obj, '%s → %s' % (tr.frm, tr.to), str(tr.count), fmt(tr.first) if tr.first is not None else '-', decl]
      bad = (tr.legal is False and tr.count>0) or (tr.legal is True and tr.count==0)
      for j, v in enumerate(vals):
        it = QTableWidgetItem(v)
        if( bad ):
          it.setBackground(QBrush(QColor('#FDECEA' if tr.legal is False else '#FFF6E5')))
        self.trans.setItem(i, j, it)
    for tb in (self.states, self.trans):
      tb.resizeColumnsToContents()
      tb.horizontalHeader().setStretchLastSection(True)

  def _jump( self, times, row ):
    if( 0<=row<len(times) and times[row] is not None ):
      self.timeRequested.emit(int(times[row]))


class ScenarioEditor( QDialog ):
  """Non-modal editor: edit the pseudo scenario text and run it."""

  runRequested = Signal(str)
  saveRequested = Signal(str)

  HELP = ('<b>コマンド</b>: <code>init &lt;状態&gt;</code> 最初の PST の状態 / <code>goto &lt;状態&gt;</code> その PST の状態へ '
          '(電源の切り入れの手順を自動で生成) / <code>domain &lt;ドメイン&gt; on|off</code> / '
          '<code>supply &lt;ポート&gt; on|off|&lt;状態&gt;</code> / <code>set &lt;信号&gt; &lt;値&gt;</code> / '
          '<code>pulse &lt;信号&gt; [幅]</code> / <code>wait &lt;時間&gt;</code> / <code>label &lt;文字&gt;</code> / '
          '<code>at &lt;時刻&gt; &lt;コマンド&gt;</code> / <code>option step|ack_delay|pulse|hold &lt;時間&gt;</code>、'
          '<code>option auto_ack on|off</code>。<br># から行末まではコメント。実行 (Ctrl+Enter) すると疑似波形を作り直してチェックします。')

  def __init__( self, parent=None ):
    super().__init__(parent)
    self.setWindowTitle('疑似波形のシナリオ')
    self.resize(820, 640)
    lay = QVBoxLayout(self)
    hint = QLabel(self.HELP)
    hint.setTextFormat(Qt.RichText)
    hint.setWordWrap(True)
    hint.setStyleSheet('color:#555')
    lay.addWidget(hint)
    self.edit = QPlainTextEdit()
    font = QFont('DejaVu Sans Mono')
    font.setStyleHint(QFont.Monospace)
    font.setPointSize(9)
    self.edit.setFont(font)
    lay.addWidget(self.edit, 1)
    self.status = QLabel('')
    lay.addWidget(self.status)
    row = QHBoxLayout()
    self.run_btn = QPushButton('実行 (Ctrl+Enter)')
    self.save_btn = QPushButton('名前を付けて保存...')
    close_btn = QPushButton('閉じる')
    row.addWidget(self.run_btn)
    row.addWidget(self.save_btn)
    row.addStretch(1)
    row.addWidget(close_btn)
    lay.addLayout(row)
    self.run_btn.clicked.connect(lambda: self.runRequested.emit(self.edit.toPlainText()))
    self.save_btn.clicked.connect(lambda: self.saveRequested.emit(self.edit.toPlainText()))
    close_btn.clicked.connect(self.close)
    self.run_btn.setShortcut('Ctrl+Return')

  def set_text( self, text ):
    self.edit.setPlainText(text)

  def set_status( self, text ):
    self.status.setText(text)
