"""SDC viewer: RTL scan, Tcl queries (tclsh vs MiniTcl), clock math, precedence, statements, CLI, report, GUI."""

import json
import os
import subprocess
import sys

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from intentview.design import load_design  # noqa: E402
from intentview.sdc.clocks import derive, relationship  # noqa: E402
from intentview.sdc.model import Clock  # noqa: E402
from intentview.sdc.objects import ObjectDB  # noqa: E402
from intentview.sdc.rtlgraph import TimingGraph, scan_modules  # noqa: E402
from intentview.sdc.session import SdcConfig, SdcSession  # noqa: E402
from intentview.sdc.tcleval import evaluate_sdc, find_tclsh  # noqa: E402

DEMO = os.path.join(ROOT, 'examples', 'sdc_demo')
SDC_DIR = os.path.join(DEMO, 'design', 'ip', 'SDC_DEMO', 'sdc')
SDC = [os.path.join(SDC_DIR, f) for f in ('clocks.sdc', 'io.sdc', 'exceptions.sdc')]
FILELIST = os.path.join(DEMO, 'sim', 'design_rtl.f')
WAVE = os.path.join(DEMO, 'wave', 'sdc_demo.vcd')
WAVE_BUG = os.path.join(DEMO, 'wave', 'sdc_demo_bug.vcd')


@pytest.fixture(scope='module')
def design():
  d = load_design(filelists=[FILELIST], top='SDC_DEMO')
  mods, _ = scan_modules(d.files)
  g = TimingGraph(d, mods)
  return d, mods, g, ObjectDB(d, g)


def session( sdc=None, wave='', backend='auto', variables=None, rtl=True ):
  cfg = SdcConfig(sdc=sdc or SDC, filelist=[FILELIST] if rtl else [], top='SDC_DEMO', wave=wave,
                  sdc_backend=backend, sdc_vars=variables or {})
  return SdcSession(cfg).load()


def write( tmp_path, name, text ):
  p = tmp_path / name
  p.write_text(text)
  return str(p)


def status_by_line( s ):
  rep = s.effect()
  out = {}
  for sf in rep.files():
    for sid in sf.sids:
      st = rep.stmt(sid)
      if( st.kind=='upf' ):
        out[(os.path.basename(sf.path), st.line)] = rep.effects[sid].status
  return out


# ----- RTL scan ----------------------------------------------------------------------------------
def test_rtl_registers_and_case_pruning( design ):
  d, mods, g, db = design
  core = mods['CORE']
  assert set(core.regs)=={'mac_en', 'tgl_q', 'rx_q', 'dout_q', 'vld_q'}
  rx = core.regs['rx_q']
  assert rx.clock=='clk' and rx.edge=='rise' and rx.asyncs==['rst_n']
  assert rx.data_deps({})=={'rx_data', 'sync_tgl', 'tgl_q'}
  assert 'din' in core.regs['dout_q'].data_deps({})
  assert 'din' not in core.regs['dout_q'].data_deps({'test_mode': 0})
  assert 'mac_acc' not in core.regs['dout_q'].data_deps({'test_mode': 1})
  assert mods['CLKDIV'].comb['clk_out'][0].rhs==('id', 'clk_q')
  assert len(g.regs)==14
  assert db.exists('cell', 'u_core/u_mac/acc_reg') and db.exists('pin', 'u_core/rx_q_reg/CK')
  vals = g.propagate_consts({'test_mode': 0})
  assert vals['u_core/test_mode'][0]==0


def test_object_matching( design ):
  d, mods, g, db = design
  assert db.match('cell', '*')==['u_clkdiv', 'u_core', 'u_slow_ctrl', 'u_rx_if', 'u_sync2']
  assert 'u_core/u_mac/clk' in db.match('pin', '*/clk', hier=True)
  assert 'u_core/u_mac/clk' not in db.match('pin', '*/clk')
  assert db.match('port', 'din[2]')==['din[2]']
  assert db.match('port', 'din[*]')==['din']
  assert db.match('port', 'din[1:0]')==['din[0]', 'din[1]']
  assert db.match('port', 'DIN', nocase=True)==['din']
  assert db.match('cell', r'u_rx_if/rx_.*_reg', regexp=True)==['u_rx_if/rx_data_reg', 'u_rx_if/rx_tgl_reg']
  items, unmatched = db.query('port', ['nope', 'dout*'])
  assert items==['port:dout', 'port:dout_vld'] and unmatched==['nope']
  items, _ = db.query('cell', ['*'], hier=True, filter_expr='ref_name==REG && full_name=~u_core/*')
  assert 'cell:u_core/u_mac/acc_reg' in items and 'cell:u_rx_if/rx_data_reg' not in items
  assert db.of_objects('net', ['pin:u_core/rx_data'])==['rx_data']


FEATURE_SDC = '''
create_clock -name CLK_SYS -period 5 [get_ports clk_sys]
create_clock -name CLK_EXT -period 30 [get_ports clk_ext]
source helper.sdc
set regs [all_registers -clock CLK_EXT]
set names [port_list din*]
set bits [get_ports {din[3:0]}]
set hier_clk [get_pins -hierarchical */clk]
set flt [get_cells -hierarchical * -filter "ref_name==REG && full_name=~u_core/*"]
set outs [get_ports * -filter "direction==out"]
set pins_of [get_pins -of_objects [get_cells u_sync2]]
set dir [get_attribute [get_ports din] direction]
current_instance u_core
set rel_cells [get_cells *_reg]
current_instance
set n [sizeof_collection [remove_from_collection [all_inputs] [get_ports clk*]]]
foreach_in_collection c [get_clocks *] {
  set_clock_uncertainty 0.1 $c
}
set_input_delay 1.0 -clock CLK_SYS $bits
set_false_path -to [get_ports no_such_port]
'''
HELPER_SDC = '''
proc port_list {pat} {
  set out {}
  foreach_in_collection p [get_ports $pat] {
    lappend out [get_object_name $p]
  }
  return $out
}
'''


@pytest.mark.skipif(find_tclsh() is None, reason='tclsh not available')
def test_tclsh_and_minitcl_give_the_same_records( design, tmp_path ):
  d, mods, g, db = design
  main = write(tmp_path, 'main.sdc', FEATURE_SDC)
  write(tmp_path, 'helper.sdc', HELPER_SDC)
  res = {}
  for be in ('tclsh', 'mini'):
    recs, name = evaluate_sdc([main], db, be)
    assert name==be
    res[be] = recs
  a = [(r.kind, r.name, r.file, r.line, r.scope, r.args) for r in res['tclsh'] if r.kind!='VARS']
  b = [(r.kind, r.name, r.file, r.line, r.scope, r.args) for r in res['mini'] if r.kind!='VARS']
  assert a==b
  va = [r for r in res['tclsh'] if r.kind=='VARS'][0].args
  vb = [r for r in res['mini'] if r.kind=='VARS'][0].args
  da = dict(zip(va[::2], va[1::2]))
  dm = dict(zip(vb[::2], vb[1::2]))
  for k in ('regs', 'names', 'bits', 'hier_clk', 'flt', 'outs', 'pins_of', 'dir', 'rel_cells', 'n'):
    assert da[k]==dm[k], k
  assert da['names']=='din din_vld'
  assert da['n']=='7'
  assert da['regs']=='cell:u_rx_if/rx_data_reg cell:u_rx_if/rx_tgl_reg cell:u_rx_if/ext_ack_reg'
  assert da['rel_cells'].startswith('cell:u_core/mac_en_reg')
  # the query inside the proc is reported at its own file
  q = [r for r in res['mini'] if r.kind=='QUERY' and r.args[1]=='din*'][0]
  assert q.file.endswith('helper.sdc')


# ----- clocks ------------------------------------------------------------------------------------
def test_clock_relationships():
  sys_ = Clock('CLK_SYS', 5.0, [0.0, 2.5])
  div = Clock('CLK_DIV2', generated=True, divide_by=2)
  derive(div, sys_)
  assert (div.period, div.waveform)==(10.0, [0.0, 5.0])
  r = relationship(sys_, 'rise', sys_, 'rise')
  assert (r['setup'], r['hold'])==(5.0, 0.0)
  r = relationship(sys_, 'rise', sys_, 'rise', 2, False, 1, False)
  assert (r['setup'], r['hold'])==(10.0, 0.0)
  r = relationship(sys_, 'rise', sys_, 'rise', 2)
  assert r['hold']==5.0
  r = relationship(sys_, 'rise', div, 'rise')
  assert (r['setup'], r['hold'], r['launch'], r['capture'])==(5.0, 0.0, 5.0, 10.0)
  r = relationship(sys_, 'rise', div, 'rise', 2, True, 0)
  assert (r['setup'], r['hold'])==(10.0, 5.0)
  r = relationship(sys_, 'rise', div, 'rise', 2, True, 1)
  assert (r['setup'], r['hold'])==(10.0, 0.0)
  r = relationship(sys_, 'rise', sys_, 'fall')
  assert (r['setup'], r['hold'])==(2.5, -2.5)
  a = Clock('A', 3.3, [0.0, 1.65])
  assert relationship(a, 'rise', sys_, 'rise')['setup']==pytest.approx(0.1)
  for kw, period, wf in ((dict(divide_by=3), 15.0, [0.0, 7.5]), (dict(multiply_by=2), 2.5, [0.0, 1.25]),
                         (dict(edges=[1, 3, 5]), 10.0, [0.0, 5.0]), (dict(divide_by=1, invert=True), 5.0, [2.5, 5.0])):
    g = Clock('G', generated=True, **kw)
    derive(g, sys_)
    assert (g.period, g.waveform)==(period, wf), kw


# ----- semantics -----------------------------------------------------------------------------------
def test_io_delay_replacement( tmp_path ):
  sdc = write(tmp_path, 'io.sdc', '''
create_clock -name A -period 10 [get_ports clk_sys]
create_clock -name B -period 30 [get_ports clk_ext]
set_input_delay -max 2 -clock A [get_ports din]
set_input_delay -min 1 -clock A [get_ports din]
set_input_delay -max 3 -clock B [get_ports din_vld]
set_input_delay -max 4 -clock A [get_ports din_vld]
set_input_delay 5 -clock B -add_delay [get_ports din]
''')
  s = session([sdc])
  din = s.si.io_entries('din', 'input')
  assert sorted(e.text() for e in din)==['2/1 @A', '5 @B']
  vld = s.si.io_entries('din_vld', 'input')
  assert [e.text() for e in vld]==['4 @A']
  st = status_by_line(s)
  assert st[('io.sdc', 6)]=='overridden'
  assert st[('io.sdc', 4)]=='applied' and st[('io.sdc', 5)]=='applied' and st[('io.sdc', 8)]=='applied'


@pytest.mark.parametrize('backend', ['mini', 'tclsh'])
def test_unbraced_bus_index( tmp_path, backend ):
  """din[3] written without braces: read as a bus bit (natural bus naming), with an info finding."""
  if( backend=='tclsh' and find_tclsh() is None ):
    pytest.skip('tclsh not available')
  sdc = write(tmp_path, 'bus.sdc', '''
create_clock -name A -period 10 [get_ports clk_sys]
set_input_delay 1 -clock A [get_ports din[3]]
set_input_delay 2 -clock A [get_ports din[7:6]]
set all [get_object_name [get_ports din[*]]]
set_input_delay 3 -clock A [get_ports {din[0]}]
''')
  s = session([sdc], backend=backend)
  assert s.si.backend==backend
  bits = sorted((p, e.text()) for p in s.si.io for e in s.si.io_entries(p, 'input'))
  assert bits==[('din[0]', '3 @A'), ('din[3]', '1 @A'), ('din[6]', '2 @A'), ('din[7]', '2 @A')]
  assert s.si.tcl_vars.get('all')=='din'
  notes = [f for f in s.analysis.findings if f.code=='SDC_BUS_INDEX_UNBRACED']
  assert len(notes)==3 and all(f.severity=='info' for f in notes)
  assert sorted(r['line'] for r in s.all_issues() if r['code']=='SDC_BUS_INDEX_UNBRACED')==[3, 4, 5]
  assert not any(f.code=='SDC_UNKNOWN_COMMAND' for f in s.analysis.findings)
  st = status_by_line(s)
  assert st[('bus.sdc', 3)]=='applied' and st[('bus.sdc', 4)]=='applied'


def test_exception_precedence( tmp_path ):
  sdc = write(tmp_path, 'x.sdc', '''
create_clock -name CLK_SYS -period 5 [get_ports clk_sys]
create_clock -name CLK_EXT -period 30 [get_ports clk_ext]
create_generated_clock -name CLK_DIV2 -source [get_ports clk_sys] -divide_by 2 [get_pins u_clkdiv/clk_out]
set_multicycle_path 3 -setup -to [get_cells u_core/u_mac/acc_reg]
set_multicycle_path 2 -setup -from [get_cells u_core/rx_q_reg] -to [get_cells u_core/u_mac/acc_reg]
set_multicycle_path 4 -setup -from [get_clocks CLK_SYS]
set_false_path -from [get_cells u_core/mac_en_reg] -to [get_cells u_core/u_mac/acc_reg]
set_max_delay 3 -from [get_cells u_rx_if/rx_data_reg] -to [get_cells u_core/rx_q_reg]
set_multicycle_path 2 -setup -from [get_clocks CLK_EXT] -to [get_clocks CLK_SYS]
set_false_path -through [get_pins u_core/coef_out]
set_clock_groups -asynchronous -group [get_clocks CLK_EXT] -group [get_clocks CLK_SYS]
''')
  s = session([sdc])
  an = s.analysis

  def find( start, end ):
    return [pt for pt in an.timings if an.describe_point(pt.path.start)==start and an.describe_point(pt.path.end)==end
            and pt.path.check=='data'][0]

  pt = find('u_core/rx_q_reg', 'u_core/u_mac/acc_reg')
  assert pt.setup.status=='multicycle' and pt.setup.rel==10.0           # -from obj -to obj beats -to obj, -from clock
  assert s.si.exceptions[pt.setup.by[1]].value==2
  pt = find('u_core/u_mac/acc_reg', 'u_core/u_mac/acc_reg')
  assert pt.setup.rel==15.0                                             # -to object (8) beats -from clock (2)
  pt = find('u_core/u_mac/acc_reg', 'u_core/dout_q_reg')
  assert pt.setup.rel==20.0                                             # only -from clock matches
  pt = find('u_core/mac_en_reg', 'u_core/u_mac/acc_reg')
  assert pt.setup.status=='false_path'                                  # false path beats multicycle
  pt = find('u_rx_if/rx_data_reg', 'u_core/rx_q_reg')
  assert pt.setup.status=='clock_groups'                                # clock groups beat max delay
  pt = find('u_core/u_mac/acc_reg', 'u_slow_ctrl/coef_q_reg')
  assert pt.setup.status=='false_path'                                  # -through a pin
  st = status_by_line(s)
  assert st[('x.sdc', 9)]=='overridden'                                 # max delay: only path is cut by the groups
  assert st[('x.sdc', 10)]=='overridden'                                # MCP CLK_EXT->CLK_SYS: groups
  assert st[('x.sdc', 6)]=='applied'                                    # MCP 2 -from obj -to obj
  assert st[('x.sdc', 5)]=='partial'                                    # MCP 3 -to acc loses to MCP 2 and the FP
  assert st[('x.sdc', 7)]=='partial'                                    # MCP 4 -from CLK_SYS loses some paths


def test_unclocked_register_and_partial_bus( tmp_path ):
  sdc = write(tmp_path, 'u.sdc', '''
create_clock -name CLK_SYS -period 5 [get_ports clk_sys]
set_input_delay 1 -clock CLK_SYS [get_ports {din[3:0]}]
''')
  s = session([sdc])
  codes = {f.code for f in s.analysis.findings}
  assert 'UNCLOCKED_REGISTER' in codes
  msg = [f.message for f in s.analysis.findings if f.code=='UNCLOCKED_REGISTER'][0]
  assert 'u_slow_ctrl' in msg and 'create_generated_clock' in msg
  assert 'PARTIALLY_CONSTRAINED_PORT' in codes
  assert any('7:4' in f.message for f in s.analysis.findings if f.code=='PARTIALLY_CONSTRAINED_PORT')


def test_sdc_without_rtl():
  s = session(rtl=False)
  assert [c.name for c in s.si.live_clocks()]==['CLK_SYS', 'CLK_EXT', 'CLK_DIV2', 'VCLK_SLOW']
  assert s.si.clock('CLK_DIV2').period==10.0
  assert any('no RTL' in e for e in s.errors)
  assert s.analysis.timings==[]
  assert not any(f.code=='SDC_NO_MATCH' for f in s.analysis.findings)


# ----- the sample ------------------------------------------------------------------------------------
def test_sample_statements_and_findings():
  s = session()
  st = status_by_line(s)
  assert st[('clocks.sdc', 12)]=='applied'
  assert st[('io.sdc', 8)]=='partial'                     # ext_* replaced by the CLK_EXT delays (no -add_delay)
  assert st[('io.sdc', 18)]=='no_effect'                  # d_out: typo
  assert st[('exceptions.sdc', 5)]=='applied'             # case analysis
  assert st[('exceptions.sdc', 8)]=='applied'             # FP rst_n (redundant where the groups cut)
  assert st[('exceptions.sdc', 10)]=='overridden'         # FP -to led: FP -from cfg_mode is more specific
  assert st[('exceptions.sdc', 13)]=='applied'
  assert st[('exceptions.sdc', 17)]=='partial'            # MCP CLK_SYS->CLK_DIV2 loses cfg_mode to the FP
  assert st[('exceptions.sdc', 20)]=='overridden'         # clock groups
  assert st[('exceptions.sdc', 23)]=='not_executed' and st[('exceptions.sdc', 24)]=='not_executed'
  codes = [f.code for f in s.analysis.findings]
  assert sorted(codes)==['MCP_HOLD_NOT_ADJUSTED', 'SDC_NO_MATCH', 'UNCONSTRAINED_OUTPUT']
  dis = [(s.analysis.describe_point(p.start), s.analysis.describe_point(p.end)) for p, _ in s.analysis.disabled]
  assert ('din', 'u_core/dout_q_reg') in dis
  scan = session(variables={'SDC_MODE': 'scan'})
  st = status_by_line(scan)
  assert st[('exceptions.sdc', 5)]=='overridden' and st[('exceptions.sdc', 23)]=='applied'
  assert st[('exceptions.sdc', 24)]=='no_effect'          # no combinational din -> dout path


def test_sample_waveform_checks():
  ok = session(wave=WAVE)
  codes = {f.code for f in ok.analysis.findings}
  assert not codes & {'CLOCK_PERIOD_MISMATCH', 'CASE_ANALYSIS_VIOLATED', 'INPUT_DELAY_EXCEEDED',
                      'GENERATED_CLOCK_EDGE_MISMATCH'}
  assert ok.analysis.measured['CLK_DIV2']['period']==pytest.approx(10.0)
  bug = session(wave=WAVE_BUG)
  f = {x.code: x for x in bug.analysis.findings}
  assert f['CLOCK_PERIOD_MISMATCH'].severity=='error' and '25 ns' in f['CLOCK_PERIOD_MISMATCH'].message
  assert f['CASE_ANALYSIS_VIOLATED'].start==bug.analysis.ns2t(952)
  assert '3.2 ns' in f['INPUT_DELAY_EXCEEDED'].message
  assert 'sdc:CLK_SYS' in bug.analysis.tracks and 'wave:CLK_EXT' in bug.analysis.tracks


# ----- CLI / report / GUI ----------------------------------------------------------------------------------
def _cli( *args ):
  return subprocess.run([sys.executable, '-m', 'intentview.sdc'] + list(args), cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding='utf-8', errors='replace',
                        timeout=300)


def test_cli( tmp_path ):
  cfg = os.path.join(DEMO, 'sdcview.json')
  r = _cli('check', '-c', cfg, '--quiet')
  assert r.returncode==0, r.stderr
  assert 'MCP_HOLD_NOT_ADJUSTED' in r.stdout
  r = _cli('check', '-c', cfg, '--quiet', '--wave', WAVE_BUG)
  assert r.returncode==1 and 'CLOCK_PERIOD_MISMATCH' in r.stdout
  r = _cli('check', '-c', cfg, '--quiet', '--fail-on', 'warning')
  assert r.returncode==1
  r = _cli('sdc', '-c', cfg, '--quiet', '--only', 'problems')
  assert r.returncode==0 and 'set_multicycle_path 3' in r.stdout and 'create_clock' not in r.stdout
  r = _cli('sdc', '-c', cfg, '--quiet', '--fail-on', 'problems')
  assert r.returncode==1
  r = _cli('sdc', '-c', cfg, '--quiet', '--format', 'json')
  data = json.loads(r.stdout)
  assert data['counts']['not_executed']==2
  r = _cli('sdc', '-c', cfg, '--quiet', '--format', 'md', '--lang', 'ja')
  assert '| 行 |' in r.stdout
  r = _cli('paths', '-c', cfg, '--quiet', '--status', 'clock_groups', '--format', 'json')
  rows = json.loads(r.stdout)
  assert rows and all('clock_groups' in (x['setup'], x['hold']) for x in rows)
  r = _cli('clocks', '-c', cfg, '--quiet', '--format', 'json')
  assert [c['name'] for c in json.loads(r.stdout)['clocks']]==['CLK_SYS', 'CLK_EXT', 'CLK_DIV2', 'VCLK_SLOW']
  r = _cli('ports', '-c', cfg, '--quiet')
  assert 'dbg_out' in r.stdout and 'unconstrained' in r.stdout
  out = tmp_path / 'r.html'
  r = _cli('report', '-c', cfg, '--quiet', '-o', str(out), '--drawio', str(tmp_path / 's.drawio'),
           '--svg-dir', str(tmp_path / 'svg'), '--json', str(tmp_path / 's.json'))
  assert r.returncode==0, r.stderr
  html = out.read_text()
  assert 'id="sdcsec"' in html and 'table class="mx"' in html and "data-nav='clock|CLK_SYS'" in html
  assert (tmp_path / 'svg' / 'top.svg').exists() and (tmp_path / 's.drawio').exists()
  r = _cli('init', '/x.sdc', '-f', FILELIST, '-o', str(tmp_path / 'sess.json'))
  assert r.returncode==0
  saved = json.loads((tmp_path / 'sess.json').read_text())
  assert len(saved['sdc'])==1 and saved['sdc'][0].endswith('x.sdc') and saved['filelist'][0].endswith('design_rtl.f')


def test_gui_offscreen():
  pytest.importorskip('PySide6')
  os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
  from PySide6.QtWidgets import QApplication
  from intentview.gui.sdc_app import SdcMainWindow
  app = QApplication.instance() or QApplication([])
  w = SdcMainWindow()
  cfg = SdcConfig.load(os.path.join(DEMO, 'sdcview.json'))
  cfg.wave = WAVE_BUG
  w.load_config(cfg, sync=True)
  app.processEvents()
  s = w.session
  assert s is not None and w.findings.rowCount()==len(s.all_issues())
  pt = [p for p in s.analysis.timings if p.setup.status=='multicycle' and p.lclk!=p.cclk][0]
  w.show_path(pt)
  assert len(w.timeline.overlays)==2
  assert w.src.sel_sid is not None and 'set_multicycle_path' in w.src.rep.headline(w.src.sel_sid)
  w._show_statement('clock', 'CLK_DIV2')
  assert w.src.rep.stmt(w.src.sel_sid).name=='create_generated_clock'
  w._matrix_clicked(0, 0)
  w.show_scope('u_core')
  assert w.view_path=='u_core'
  w.close()
