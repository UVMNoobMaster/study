"""Japanese GUI of both viewers (menus, panels, statement details, findings, port decisions) and the SDC guide to
the values of the constraints (help dialog, details pane, tooltips, Ports tab, HTML report)."""

import os
import re

import pytest

from conftest import DEMO, ROOT

SDC_DEMO = os.path.join(ROOT, 'examples', 'sdc_demo')
JA = re.compile('[ぁ-んァ-ン一-龥]')
# texts that may stay as they are (symbols, product names, SDC / UPF words)
ALLOW = {'', 'draw.io', '100%', '\u2212', '+', '|<', '\u25c0', '\u25b6', 'auto', 'setup', 'hold', 'isolation', 'PST'}


def english_sentence( text ):
  """True when a run of three plain English words is left (identifiers / paths / numbers are ignored)."""
  plain = re.sub(r'\S*[/:_.\[\]{}<>=@$-]\S*', '', text)
  return re.search(r'\b[A-Za-z]{3,} [a-z]{3,} [a-z]{3,}\b', plain) is not None


def _in_dir( path, fn ):
  cwd = os.getcwd()
  os.chdir(path)
  try:
    return fn()
  finally:
    os.chdir(cwd)


@pytest.fixture(scope='module')
def sdc_session():
  from intentview.sdc.session import SdcConfig, SdcSession
  return _in_dir(SDC_DEMO, lambda: SdcSession(SdcConfig.load('sdcview.json')).load())


def _stmt( rep, base, line ):
  for st in rep.sm.stmts:
    if( os.path.basename(st.file)==base and st.line==line ):
      return st.sid
  raise AssertionError('%s:%d not found' % (base, line))


def _plain( html ):
  t = re.sub(r'<(br|/p|/li|hr|/tr)>', '\n', html)
  t = re.sub(r'<[^>]+>', ' ', t)
  return ' '.join(t.replace('&nbsp;', ' ').replace('&gt;', '>').split())


# ----- findings / small texts ----------------------------------------------------------------------------------
def test_findings_of_the_samples_are_japanese():
  from intentview.ja.findings import action_ja, finding_tip, message_ja
  from intentview.sdc.session import SdcConfig, SdcSession
  from intentview.session import Session, SessionConfig
  rows = []

  def upf( cfgname, **over ):
    cfg = SessionConfig.load(cfgname)
    for k, v in over.items():
      setattr(cfg, k, v)
    s = Session(cfg)
    s.load()
    rows.extend(s.all_issues())
    return s
  s = _in_dir(DEMO, lambda: upf('upfview_lp_demo.json'))
  sp = _in_dir(DEMO, lambda: upf('upfview_lp_demo_pseudo.json', scenario='pseudo/lp_demo_bug.pseq'))

  def sdc( wave ):
    cfg = SdcConfig.load('sdcview.json')
    cfg.wave = wave
    rows.extend(SdcSession(cfg).load().all_issues())
  _in_dir(SDC_DEMO, lambda: sdc('wave/sdc_demo_bug.vcd'))
  assert len(rows)>=8 and {'PST_ILLEGAL'} & {r['code'] for r in rows}
  for r in rows:
    ja = message_ja(r['code'], r['message'])
    assert JA.search(ja) and not english_sentence(ja), (r['code'], r['message'], ja)
    tip = finding_tip(r['code'], r['message'], r['severity'])
    assert '原文' in tip and r['code'] in tip
  for st in sp.pseudo.steps:
    assert not english_sentence(action_ja(st.text)), st.text
  del s


def test_port_decision_path_and_clause_texts():
  from intentview.ja import gui
  assert gui.candidate_ja('highest precedence (port + -source and -sink)')=='優先度が最も高い (ポート指定 + -source と -sink)'
  assert gui.candidate_ja('ISO_A wins: port beats domain')=='ISO_A が優先 (ポート指定 > ドメイン指定)'
  assert gui.candidate_ja('-applies_to outputs (the port is an input)')=='-applies_to outputs (このポートは入力)'
  assert 'あとに書いた記述' in gui.candidate_ja('same precedence as A, B (port); the last one is used')
  assert gui.candidate_ja('-rule low_to_high: no such voltage step (0.90V -> 0.90V)').startswith('-rule low_to_high: その向き')
  assert gui.note_ja('-no_isolation: no isolation cell')=='-no_isolation: isolation セルを入れない'
  assert gui.detail_ja('false path (input din has no set_input_delay)')=='フォルスパス (入力 din に set_input_delay がない)'
  assert gui.detail_ja('asynchronous clocks (set_clock_groups G)')=='非同期のクロック (set_clock_groups G)'
  assert gui.decision_text('multicycle', 'multicycle 2 -start: setup 10 ns')=='マルチサイクル 2 -start: setup 10 ns'
  assert gui.decision_text('false_path', 'false path')=='フォルスパス'
  assert gui.decision_text('timed', 'setup 5 ns')=='タイミング検証  setup 5 ns'
  assert gui.clause_ja('on state sw_on')=='ON 状態 sw_on' and gui.clause_ja('PD_CPU state RUN')=='PD_CPU の状態 RUN'
  assert gui.clause_ja('isolation enable').startswith('isolation の有効化')
  assert gui.clock_kind_ja('generated from CLK_SYS / 2')=='生成クロック (CLK_SYS ÷2)'
  assert gui.usage_short_ja('switch SW_CPU control sw_en')=='スイッチ SW_CPU の制御信号 sw_en'
  assert gui.live_ja('holding (PD_CPU OFF)')=='保持中 (PD_CPU OFF)' and gui.live_ja('switch ON')=='スイッチ ON'
  assert gui.group_label('SDC clocks (ideal)')=='SDC クロック (理想波形)'


# ----- SDC: how to decide the values ----------------------------------------------------------------------------
def test_guide_topics_have_formulas_examples_and_references():
  from intentview.ja import sdc_guide as g
  cmds = set()
  for t in g.TOPICS:
    assert t.decide and t.how and t.example and t.check and t.summary, t.key
    assert t.refs and all(k in g.REF and g.REF[k][1].startswith('https://') for k in t.refs), t.key
    cmds.update(t.cmds)
  for c in ('create_clock', 'create_generated_clock', 'set_clock_uncertainty', 'set_clock_latency', 'set_clock_transition',
            'set_propagated_clock', 'set_input_delay', 'set_output_delay', 'set_clock_groups', 'set_false_path',
            'set_multicycle_path', 'set_max_delay', 'set_min_delay', 'set_case_analysis'):
    assert c in cmds and g.topic_for(c) is not None
  html = g.guide_html()
  for t in g.TOPICS:
    assert '<a name="%s">' % t.key in html and t.title in html
  assert 'Tco(max)' in html and 'Tsu' in html and 'N−1' in html and 'sdcview.json' in html


def test_guide_works_out_the_numbers_of_each_statement( sdc_session ):
  from intentview.ja.sdc_guide import context_html, port_budget, tooltip_lines
  rep = sdc_session.effect()

  def ctx( base, line ):
    return _plain(context_html(rep, _stmt(rep, base, line)))
  assert '200.0 MHz' in ctx('clocks.sdc', 12)
  assert 'マスタ CLK_SYS の 5 ns ÷ 2' in ctx('clocks.sdc', 16)
  assert 'setup uncertainty 0.2 ns = 周期 5 ns の 4.0 %' in ctx('clocks.sdc', 22)
  text = ctx('io.sdc', 8)
  assert 'din, din_vld (入力 @CLK_SYS)' in text and '周期 5 ns − 入力ディレイ max 1.5 ns − uncertainty 0.2 ns = 3.3 ns' in text
  assert 'ext_din, ext_vld (入力 @CLK_SYS)' in text and '置き換えられています: io.sdc:11' in text
  assert '23.7 ns' in ctx('io.sdc', 11)                                    # 30 - 6 - 0.3
  assert '周期 5 ns − 出力ディレイ max 1 ns − uncertainty 0.2 ns = 3.8 ns' in ctx('io.sdc', 14)
  assert 'setup 10 ns / hold 0 ns' in ctx('exceptions.sdc', 13)
  mcp = ctx('exceptions.sdc', 17)
  assert 'setup 10 ns / hold 5 ns' in mcp and 'set_multicycle_path 1 -hold -start を追加' in mcp
  assert 'パス 2 本' in ctx('exceptions.sdc', 5)
  assert 'setup / hold を切っています' in ctx('exceptions.sdc', 9)
  assert 'ヘルプで詳しく (F1)' in context_html(rep, _stmt(rep, 'io.sdc', 8))
  tcl = next(st.sid for st in rep.sm.stmts if st.name=='set')
  assert context_html(rep, tcl)==''
  row = next(r for r in sdc_session.analysis.io_rows if r['port']=='din')
  assert '3.3 ns' in port_budget(sdc_session, row)
  assert '値の決め方' in tooltip_lines('set_input_delay') and tooltip_lines('puts')==''


def test_guide_without_rtl_and_with_odd_constraints( tmp_path ):
  from intentview.ja.sdc_guide import context_html
  from intentview.sdc.session import SdcConfig, SdcSession
  sdc = tmp_path / 'odd.sdc'
  sdc.write_text('create_clock -name C1 -period 4 -waveform {0 1} [get_ports clk]\n'
                 'create_clock -name V1 -period 8\n'
                 'set_clock_uncertainty 0.3 [get_clocks C1]\n'
                 'set_input_delay -clock C1 -max 3.9 [get_ports a]\n'
                 'set_input_delay -clock C1 -clock_fall 1.0 [get_ports b]\n'
                 'set_max_delay -datapath_only 4 -from [get_clocks C1] -to [get_clocks V1]\n'
                 'set_multicycle_path 3 -setup -from [get_clocks C1] -to [get_clocks C1]\n'
                 'set_clock_groups -physically_exclusive -group C1 -group V1\n')
  rep = SdcSession(SdcConfig(sdc=[str(sdc)])).load().effect()
  texts = {rep.stmt(e.sid).line: _plain(context_html(rep, e.sid)) for e in rep.effects}
  assert 'デューティ 25 %' in texts[1] and '仮想クロック V1' in texts[2]
  assert '= -0.2 ns' in texts[4] and '0 以下' in texts[4]
  assert '半周期 2 ns (立ち下がり基準)' in texts[5]
  assert 'RTL を読み込んでいない' in texts[6] and '値 4 ns (C1 の周期 4 ns、V1 の周期 8 ns)' in texts[6]
  assert 'C1 の周期 4 ns × 3 = 12 ns' in texts[7]
  assert '物理的に排他' in texts[8]


def test_sdc_html_report_has_the_guide( sdc_session ):
  import json
  from intentview.report.sdc_html import build_sdc_report
  html = build_sdc_report(sdc_session)
  assert 'id="sdcguide"' in html and 'SDC の設定値の決め方' in html and 'name="multicycle"' in html
  assert 'docs.amd.com' in html
  # the statement tooltips (JSON, non-ASCII escaped) point to the guide of the report
  assert json.dumps('このレポートの「SDC の設定値の決め方」')[1:-1] in html


# ----- GUI ---------------------------------------------------------------------------------------------------------
@pytest.fixture(scope='module')
def qapp():
  pytest.importorskip('PySide6')
  os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
  from PySide6.QtWidgets import QApplication
  return QApplication.instance() or QApplication([])


def _english_ui( w ):
  """Visible texts of a window (menus, actions, docks, tabs, headers, labels, buttons) that have no Japanese."""
  from PySide6.QtGui import QAction
  from PySide6.QtWidgets import QAbstractButton, QDockWidget, QLabel, QMenu, QTableWidget, QTabWidget, QTreeWidget
  bad = set()

  def chk( text ):
    t = (text or '').strip()
    allowed = not t or t in ALLOW or bool(JA.search(t))
    if( allowed ):
      return
    if( re.fullmatch(r'[^A-Za-z]*\d*', t) ):          # symbols and counts (status chips)
      return
    bad.add(t)
  for a in w.findChildren(QAction):
    if( not a.isSeparator() ):
      chk(a.text().replace('&', ''))
      chk(a.toolTip())
  for m in w.findChildren(QMenu):
    chk(m.title().replace('&', ''))
  for d in w.findChildren(QDockWidget):
    chk(d.windowTitle())
  for t in w.findChildren(QTabWidget):
    for i in range(t.count()):
      chk(re.sub(r'\s*\(\d+(/\d+)?\)$', '', t.tabText(i)))
  for tb in w.findChildren(QTableWidget):
    for j in range(tb.columnCount()):
      if( tb.horizontalHeaderItem(j) is not None ):
        chk(tb.horizontalHeaderItem(j).text())
  for tr in w.findChildren(QTreeWidget):
    for j in range(tr.headerItem().columnCount()):
      chk(tr.headerItem().text(j))
  for lab in w.findChildren(QLabel):
    chk(lab.text())
    chk(lab.toolTip())
  for b in w.findChildren(QAbstractButton):
    chk(b.text())
    chk(b.toolTip())
  return sorted(bad)


@pytest.fixture(scope='module')
def upf_window( qapp ):
  from intentview.gui.app import MainWindow
  from intentview.session import SessionConfig

  def make():
    w = MainWindow()
    w.resize(1500, 980)
    w.show()
    w.load_config(SessionConfig.load('upfview_lp_demo.json'), sync=True)
    qapp.processEvents()
    return w
  w = _in_dir(DEMO, make)
  yield w
  w.close()


@pytest.fixture(scope='module')
def sdc_window( qapp ):
  from intentview.gui.sdc_app import SdcMainWindow
  from intentview.sdc.session import SdcConfig

  def make():
    w = SdcMainWindow()
    w.resize(1500, 980)
    w.show()
    w.load_config(SdcConfig.load('sdcview.json'), sync=True)
    qapp.processEvents()
    return w
  w = _in_dir(SDC_DEMO, make)
  yield w
  w.close()


def test_upf_gui_texts_are_japanese( qapp, upf_window ):
  w = upf_window
  w.edit_scenario()
  qapp.processEvents()
  assert _english_ui(w)==[]
  assert [w.menuBar().actions()[i].text() for i in range(5)]==['ファイル(&F)', '表示(&V)', '時刻(&T)', '疑似波形(&P)', 'ヘルプ(&H)']
  assert w.tabs.tabText(0).startswith('チェック結果') and w.time_label.text().startswith('時刻 ')
  # findings: Japanese severity, source and message; the tooltip keeps the original text
  assert w.findings.rowCount()>0
  assert w.findings.item(0, 1).text() in ('エラー', '警告', '情報') and JA.search(w.findings.item(0, 4).text())
  assert '原文' in w.findings.item(0, 4).toolTip()
  # statement details of the partly overridden set_isolation
  src = w.upf_src
  sid = next(e.sid for e in src.rep.effects if e.status=='partial')
  src.select(sid)
  text = ' '.join(src.details.toPlainText().split())
  for word in ('一部上書き', '理由', '上書きされたポート', 'ISO_CPU_IRQ が優先 (ポート指定 > ドメイン指定)', '対象外のポート',
               '動作している区間', 'ブロック図で表示'):
    assert word in text, word
  assert not english_sentence(text), text
  assert '70 行目' in text                      # related statement in the same file
  # the code view tags and the summary
  assert any(JA.search(v) for v in src.code.live.values())
  assert src.summary.text().startswith('UPF の記述')
  # ports tab: Japanese reasons
  src.tabs.setCurrentIndex(1)
  cells = {src.ports.item(i, j).text() for i in range(src.ports.rowCount()) for j in range(src.ports.columnCount())}
  assert 'ポート指定' in cells and any('このポートは' in c for c in cells) and src.tabs.tabText(1).startswith('ポート')
  # help window
  h = w.show_legend('pseudo')
  assert h.current_key()=='pseudo' and '疑似波形' in h.browser.toPlainText()
  h.close()


def test_sdc_gui_texts_are_japanese( qapp, sdc_window ):
  w = sdc_window
  assert _english_ui(w)==[]
  assert w.menuBar().actions()[-1].text()=='ヘルプ(&H)'
  tops = [w.tree.topLevelItem(i).text(0) for i in range(w.tree.topLevelItemCount())]
  assert tops==['クロック (4)', 'クロックグループ (1)', '例外 (7)', 'case analysis (1)', 'ポート (15)']
  paths = {w.paths.item(i, j).text() for i in range(w.paths.rowCount()) for j in (3, 4)}
  assert 'マルチサイクル 2 -start: setup 10 ns' in paths and not any(english_sentence(p) for p in paths)
  assert {w.path_filter.itemText(i) for i in range(w.path_filter.count())} >= {'すべてのパス', 'タイミング検証 (23)'}
  st = {w.ports_tab.item(i, 3).text() for i in range(w.ports_tab.rowCount())}
  assert st >= {'制約あり', '制約なし', 'クロック入力'}


def test_sdc_value_guide_in_the_gui( qapp, sdc_window ):
  from PySide6.QtCore import QUrl
  w = sdc_window
  src = w.src
  rep = src.rep
  sid = _stmt(rep, 'io.sdc', 8)
  src.select(sid)
  text = ' '.join(src.details.toPlainText().split())
  assert '値の決め方 — 入力ディレイ (set_input_delay)' in text and '= 3.3 ns' in text
  assert src.topic_key()=='input'
  # F1 opens the help at the topic of the selected statement
  f1 = next(a for a in w.findChildren(type(w.menuBar().actions()[0])) if a.shortcut().toString()=='F1')
  f1.trigger()
  qapp.processEvents()
  h = w.help
  assert h is not None and h.isVisible() and h.current_key()=='input'
  assert 'Tco(max)' in h.browser.toPlainText() and 'docs.amd.com' in h.browser.toHtml()
  # the link in the details pane, the button and other kinds of statements
  src._anchor(QUrl('guide:multicycle'))
  assert h.current_key()=='multicycle'
  src.select(_stmt(rep, 'clocks.sdc', 29))
  src.btn_guide.click()
  assert h.current_key()=='groups'
  w.show_guide('legend')
  assert h.current_key()=='legend'
  h.close()
  # tooltips: the statement tip ends with the short guide, the Ports tab shows the time left inside the chip
  src.select(sid)
  src._tips.clear()
  assert '値の決め方' in src._tip_for_line(rep.stmt(sid).line)
  row = next(i for i in range(w.ports_tab.rowCount()) if w.ports_tab.item(i, 0).text()=='din')
  assert 'チップ内' in w.ports_tab.item(row, 0).toolTip() and '3.3 ns' in w.ports_tab.item(row, 4).toolTip()
