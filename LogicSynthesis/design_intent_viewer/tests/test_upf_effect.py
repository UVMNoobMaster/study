"""Which UPF statements are in effect: source map, precedence, status, live state, CLI / report / GUI."""

import json
import os
import shutil
import subprocess
import sys

import pytest

from conftest import DEMO, FILELIST, ROOT, TOP_UPF, WAVE_BUG

BACKENDS = ['mini'] + (['tclsh'] if shutil.which('tclsh') else [])

RTL = """
module A (
  input  logic i1
 ,output logic o1
 ,output logic o2
 ,output logic o3
 ,output logic o4
);
  logic r_q;
  assign o1 = i1;
  assign o2 = i1;
  assign o3 = i1;
  assign o4 = r_q;
endmodule

module T (
  input  logic x
 ,input  logic en_a
 ,input  logic iso_a
 ,output logic y1
 ,output logic y2
 ,output logic y3
 ,output logic y4
);
  A u_a (
    .i1 ( x  )
   ,.o1 ( y1 )
   ,.o2 ( y2 )
   ,.o3 ( y3 )
   ,.o4 ( y4 )
  );
endmodule
"""

UPF_HEAD = """upf_version 2.1
create_supply_port VDD
create_supply_port VSS
create_supply_net VDD
create_supply_net VSS
create_supply_net VDD_A
connect_supply_net VDD -ports VDD
connect_supply_net VSS -ports VSS
create_supply_set SS_TOP -function {power VDD} -function {ground VSS}
create_supply_set SS_A -function {power VDD_A} -function {ground VSS}
create_power_domain PD_TOP -include_scope -supply {primary SS_TOP}
create_power_domain PD_A -elements {u_a} -supply {primary SS_A}
create_power_switch SW_A -domain PD_A -input_supply_port {vin VDD} -output_supply_port {vout VDD_A} \\
  -control_port {en en_a} -on_state {ON vin {en}} -off_state {OFF {!en}}
"""


L0 = UPF_HEAD.count('\n') + 1      # first line after UPF_HEAD


def _session( tmp_path, upf_text, backend='mini', variables=None ):
  from intentview.session import Session, SessionConfig
  (tmp_path / 't.sv').write_text(RTL)
  (tmp_path / 't.upf').write_text(upf_text)
  cfg = SessionConfig(upf=str(tmp_path / 't.upf'), rtl=[str(tmp_path / 't.sv')], top='T', upf_backend=backend,
                      rtl_backend='builtin', pseudo=False, upf_vars=variables or {})
  return Session(cfg).load()


def _by_line( rep, line, path=None ):
  for st in rep.stmts:
    if( st.line==line and (path is None or st.file.endswith(path)) and st.kind!='control' ):
      return rep.effects[st.sid]
  raise KeyError(line)


#------------------------------------------------------------------------------
# static Tcl split
#------------------------------------------------------------------------------
def test_source_split_nested():
  from intentview.upf.source import SourceMap
  text = ('# comment ; not a command\n'
          'set A {x;y} ;# trailing comment\n'
          'create_supply_net N1; create_supply_net N2\n'
          'proc mk {n} {\n'
          '  create_supply_port $n \\\n'
          '    -direction in\n'
          '}\n'
          'if {$A eq "z"} then {\n'
          '  set_isolation I1 -domain PD\n'
          '} elseif {[string length "]"]} {\n'
          '  set_isolation I2 -domain PD\n'
          '} else {\n'
          '  foreach x {1 2} { set_retention R$x -domain PD }\n'
          '}\n'
          'switch -- $A {\n'
          '  a { create_pst P1 }\n'
          '  default { create_pst P2 }\n'
          '}\n')
  sm = SourceMap()
  sf = sm.add_file('/virtual/x.upf', text)
  got = [(sm.stmts[s].name, sm.stmts[s].line, sm.stmts[s].end_line, sm.stmts[s].depth, sm.stmts[s].kind) for s in sf.sids]
  assert got==[('set', 2, 2, 0, 'tcl'), ('create_supply_net', 3, 3, 0, 'upf'), ('create_supply_net', 3, 3, 0, 'upf'),
               ('proc', 4, 7, 0, 'control'), ('create_supply_port', 5, 6, 1, 'upf'),
               ('if', 8, 14, 0, 'control'), ('set_isolation', 9, 9, 1, 'upf'), ('set_isolation', 11, 11, 1, 'upf'),
               ('foreach', 13, 13, 1, 'control'), ('set_retention', 13, 13, 2, 'upf'),
               ('switch', 15, 18, 0, 'control'), ('create_pst', 16, 16, 1, 'upf'), ('create_pst', 17, 17, 1, 'upf')]
  ifs = [sm.stmts[s] for s in sf.sids if sm.stmts[s].name=='if'][0]
  assert [(b.label, b.cond) for b in ifs.blocks]==[('if', '{$A eq "z"}'), ('elseif', '{[string length "]"]}'),
                                                   ('else', '')]
  first, second = sm.at_line('/virtual/x.upf', 3)
  assert sm.match('/virtual/x.upf', 3, 'create_supply_net') is first
  assert sm.match('/virtual/x.upf', 3, 'create_supply_net') is second


@pytest.mark.parametrize('backend', BACKENDS)
def test_not_executed_branches_proc_and_error( tmp_path, backend ):
  from intentview.power.effect import EffectReport
  from intentview.power.supply import SupplyNetwork
  from intentview.power.cells import plan_cells
  from intentview.upf.builder import load_upf
  (tmp_path / 'x.upf').write_text(
    'set MODE fast\n'                                    # 1
    'proc never {} {\n'                                  # 2
    '  create_supply_net N_NEVER\n'                      # 3
    '}\n'                                                # 4
    'proc used {n} {\n'                                  # 5
    '  create_supply_net $n\n'                           # 6
    '}\n'                                                # 7
    'if {$MODE eq "slow"} {\n'                           # 8
    '  create_supply_net N_SLOW\n'                       # 9
    '} else {\n'                                         # 10
    '  used N_FAST\n'                                    # 11
    '  create_supply_net N_ELSE\n'                       # 12
    '}\n'                                                # 13
    'foreach n {} { create_supply_net $n }\n'            # 14
    'create_supply_net N_OK\n'                           # 15
    'error "stop here"\n'                                # 16
    'create_supply_net N_AFTER\n')                       # 17
  pi = load_upf(str(tmp_path / 'x.upf'), backend=backend)
  net = SupplyNetwork(pi)
  rep = EffectReport(pi, plan_cells(pi, net, None), net)
  st = {line: _by_line(rep, line) for line in (3, 6, 9, 12, 14, 15, 17)}
  assert st[3].status=='not_executed' and 'proc never is never called' in st[3].reasons[0]
  assert st[6].runs==1 and st[6].status!='not_executed'
  assert st[9].status=='not_executed' and 'MODE = fast' in st[9].reasons[0]
  assert st[12].runs==1
  assert st[15].runs==1
  assert st[17].status=='not_executed' and 'Tcl error on line 16' in st[17].reasons[0]
  errs = [rep.effects[s.sid] for s in rep.stmts if s.line==16]
  assert errs and errs[0].status=='error'
  assert pi.tcl_vars['MODE']=='fast'


#------------------------------------------------------------------------------
# precedence (IEEE 1801-2018 5.7.4) and statuses
#------------------------------------------------------------------------------
def test_isolation_precedence_and_status( tmp_path ):
  upf = UPF_HEAD + (
    'set_isolation ISO_DOM  -domain PD_A -applies_to outputs -clamp_value 0 -isolation_signal iso_a\n'          # L0
    'set_isolation ISO_INST -domain PD_A -elements {u_a} -applies_to outputs -clamp_value 0 -isolation_signal iso_a\n'
    'set_isolation ISO_PORT -domain PD_A -elements {u_a/o2} -clamp_value 1 -isolation_signal iso_a\n'          # 18
    'set_isolation ISO_NO   -domain PD_A -elements {u_a/o3} -no_isolation\n'                                    # 19
    'set_isolation ISO_SINK -domain PD_A -elements {u_a} -sink SS_TOP -clamp_value 0 -isolation_signal iso_a\n'  # 20
    'set_isolation ISO_TIE1 -domain PD_A -elements {u_a/o4} -clamp_value 0 -isolation_signal iso_a\n'          # 21
    'set_isolation ISO_TIE2 -domain PD_A -elements {u_a/o4} -clamp_value 1 -isolation_signal iso_a\n'          # 22
    'set_isolation ISO_NONE -domain PD_A -applies_to inputs -source SS_A -clamp_value 0 -isolation_signal iso_a\n'
    'set_isolation ISO_DOM  -domain PD_A -update -exclude_elements {u_a/o1}\n'                                  # 24
    'map_isolation_cell ISO_DOM -domain PD_A -lib_cells {ISO_A}\n'                                              # 25
    'map_isolation_cell ISO_DOM -domain PD_A -lib_cells {ISO_B}\n'                                              # 26
    'create_supply_set SS_UNUSED -function {power VDD} -function {ground VSS}\n'                                # 27
    'set_isolaton ISO_TYPO -domain PD_A\n')                                                                    # 28
  s = _session(tmp_path, upf)
  dec = {(d.port, d.kind): d for d in s.plan.decisions}
  won = {p: dec[(p, 'ISO')].winner.split(':')[-1] for p in ('o1', 'o2', 'o3', 'o4', 'i1')}
  assert won=={'o1': 'ISO_SINK', 'o2': 'ISO_PORT', 'o3': 'ISO_NO', 'o4': 'ISO_TIE2', 'i1': ''}
  assert not dec[('o3', 'ISO')].cell and dec[('o3', 'ISO')].note.startswith('-no_isolation')
  assert dec[('o4', 'ISO')].ambiguous
  assert any(i.code=='STRATEGY_AMBIGUOUS' for i in s.plan.issues)
  cells = {k[1]: [c.name for c in v] for k, v in s.plan.port_cells.items()}
  assert cells['o1']==['ISO_SINK'] and cells['o2']==['ISO_PORT'] and 'o3' not in cells
  o1 = {c.name: (c.status, c.reason) for c in dec[('o1', 'ISO')].candidates}
  assert o1['ISO_DOM'][0]=='filtered' and 'exclude' in o1['ISO_DOM'][1]
  assert o1['ISO_INST'][0]=='lost' and 'instance + -sink beats instance' in o1['ISO_INST'][1]
  rep = s.effect()
  st = [_by_line(rep, L0 + i).status for i in range(13)]
  assert st[0]=='overridden'        # ISO_DOM: every port it still covers is taken by a more specific strategy
  assert st[1]=='overridden'        # ISO_INST
  assert st[2]=='applied' and st[3]=='applied'        # ISO_PORT, ISO_NO
  assert st[4]=='partial'           # ISO_SINK
  assert st[5]=='error' and st[6]=='error'            # equal precedence on u_a/o4
  assert st[7]=='no_effect'         # ISO_NONE: -source does not match
  assert st[8]=='overridden'        # the -update statement shares ISO_DOM
  assert st[9]=='overridden' and st[10]=='no_effect'  # first mapping replaced; second maps an ineffective strategy
  assert st[11]=='no_effect'        # SS_UNUSED
  assert st[12]=='error'            # typo: unknown command
  e_sink = _by_line(rep, L0 + 4)
  assert any(rel=='overridden by' and rep.stmt(sid).line==L0 + 2 for rel, sid in e_sink.related)
  assert s.pi.isolations['PD_A:ISO_DOM'].exclude_elements==['u_a/o1']


def test_update_adds_elements( tmp_path ):
  upf = UPF_HEAD + ('set_isolation ISO_X -domain PD_A -elements {u_a/o1} -clamp_value 0 -isolation_signal iso_a\n'
                    'set_isolation ISO_X -domain PD_A -update -elements {u_a/o2}\n')
  s = _session(tmp_path, upf)
  assert s.pi.isolations['PD_A:ISO_X'].elements==['u_a/o1', 'u_a/o2']
  assert sorted(k[1] for k in s.plan.port_cells)==['o1', 'o2']
  rep = s.effect()
  assert _by_line(rep, L0).status=='applied' and _by_line(rep, L0 + 1).status=='applied'


def test_retention_precedence( tmp_path ):
  upf = UPF_HEAD + ('set_retention RET_ALL -domain PD_A -save_signal {en_a high} -restore_signal {en_a low}\n'   # 16
                    'set_retention RET_REG -domain PD_A -elements {u_a/r_q} -save_signal {en_a high}\n'         # 17
                    'set_retention RET_GONE -domain PD_A -elements {u_a/nothing}\n')                           # 18
  s = _session(tmp_path, upf)
  ent = {k.split(':')[-1]: [(e.element, e.granularity, e.status) for e in v] for k, v in s.plan.ret_entries.items()}
  assert ent['RET_ALL']==[('u_a', 1, 'partial')]
  assert ent['RET_REG']==[('u_a/r_q', 3, 'applied')]
  assert ent['RET_GONE']==[('u_a/nothing', 2, 'missing')]
  rep = s.effect()
  assert [_by_line(rep, ln).status for ln in (L0, L0 + 1, L0 + 2)]==['partial', 'applied', 'no_effect']


#------------------------------------------------------------------------------
# the sample design
#------------------------------------------------------------------------------
@pytest.fixture(scope='module')
def demo():
  from intentview.session import Session, SessionConfig
  cfg = SessionConfig(upf=TOP_UPF, filelist=[FILELIST], top='LP_DEMO', wave=WAVE_BUG, upf_backend='mini',
                      rtl_backend='builtin', pseudo=False)
  return Session(cfg).load()


def test_lp_demo_static( demo ):
  rep = demo.effect()
  assert dict(rep.counts())=={'applied': 56, 'partial': 1, 'no_effect': 1, 'not_executed': 1}
  ss_lv = _by_line(rep, 26, 'LP_DEMO/upf/design_rtl.upf')
  assert ss_lv.status=='no_effect' and 'SS_LV' in ss_lv.reasons[0]
  iso = _by_line(rep, 63, 'LP_DEMO/upf/design_rtl.upf')
  assert iso.status=='partial' and iso.ports['PD_CPU:ISO_CPU']['overridden'][0][0]=='u_cpu_core/cpu_irq_n'
  assert [rep.stmt(sid).line for rel, sid in iso.related]==[70]
  branch = _by_line(rep, 40, 'DSP_CORE/upf/design_rtl.upf')
  assert branch.status=='not_executed' and 'DSP_RET_STYLE = full' in branch.reasons[0]
  assert _by_line(rep, 45, 'DSP_CORE/upf/design_rtl.upf').status=='applied'
  loop = _by_line(rep, 19, 'LP_DEMO/upf/design_rtl.upf')
  assert loop.runs==5 and loop.status=='applied'


def test_lp_demo_live_state( demo ):
  rep = demo.effect()
  t = 1150000
  act = {rep.clauses[c].label for c in rep.active_at(t)}
  assert {'off state OFF', 'on state ON', 'isolation enable', 'PD_CPU state SHUTDOWN'}<=act
  assert not any(x.startswith('PST state') for x in act)        # 1.15 us is the illegal DSP_ONLY combination
  pst = [st for st in rep.stmts if st.name=='create_pst'][0]
  assert rep.live_text(pst.sid, t)=='PST ILLEGAL'
  ret = _by_line(rep, 79, 'LP_DEMO/upf/design_rtl.upf')
  assert rep.live_text(ret.sid, t)=='holding (PD_CPU OFF)'
  save = [rep.clauses[c] for c in ret.clauses if rep.clauses[c].label=='save'][0]
  assert save.intervals==[[825000, 835000]]
  ch = rep.live_changes(ret.sid)
  assert ch[0]==(0, '') and (825000, 'saving') in ch


def test_lp_demo_partial_style( tmp_path ):
  from intentview.session import Session, SessionConfig
  cfg = SessionConfig(upf=TOP_UPF, filelist=[FILELIST], top='LP_DEMO', upf_backend='mini', rtl_backend='builtin',
                      pseudo=False, upf_vars={'DSP_RET_STYLE': 'partial'})
  s = Session(cfg).load()
  rep = s.effect()
  assert _by_line(rep, 40, 'DSP_CORE/upf/design_rtl.upf').status=='applied'
  other = _by_line(rep, 45, 'DSP_CORE/upf/design_rtl.upf')
  assert other.status=='not_executed' and 'DSP_RET_STYLE = partial (--upf-var)' in other.reasons[0]
  ent = s.plan.ret_entries['u_dsp_core/PD_DSP:RET_DSP']
  assert [(e.element, e.granularity) for e in ent]==[('u_dsp_core/x_d1', 3)]


#------------------------------------------------------------------------------
# CLI / report / GUI
#------------------------------------------------------------------------------
def _cli( *args ):
  env = dict(os.environ, PYTHONPATH=ROOT)
  base = [sys.executable, '-m', 'intentview.upf', 'upf', '--upf', TOP_UPF, '-f', FILELIST, '--top', 'LP_DEMO',
          '--upf-backend', 'mini', '--rtl-backend', 'builtin', '--quiet']
  return subprocess.run(base + list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding='utf-8', errors='replace', env=env, cwd=DEMO, timeout=300)


def test_cli_upf():
  r = _cli('--only', 'problems')
  assert r.returncode==0, r.stderr
  assert '26 \u2205' in r.stdout and '63 \u25d0' in r.stdout and '40 \u2298' in r.stdout
  assert 'overridden by line 70' in r.stdout and ' 7 \u2713' not in r.stdout
  r = _cli('--fail-on', 'problems', '--format', 'json', '--at', '1.15us', '--wave', WAVE_BUG)
  assert r.returncode==1
  data = json.loads(r.stdout)
  assert data['counts']['no_effect']==1 and data['time']==1150000
  sts = {(f['path'].split('/')[-3], s['line']): s for f in data['files'] for s in f['statements']}
  assert sts[('LP_DEMO', 111)]['now']=='PST ILLEGAL'
  r = _cli('--ports')
  assert 'u_cpu_core/cpu_irq_n' in r.stdout and 'ISO_CPU_IRQ wins: port beats domain' in r.stdout
  r = _cli('--format', 'md', '--lang', 'ja')
  assert '## design/ip/LP_DEMO/upf/design_rtl.upf' in r.stdout and '\u2205 \u52b9\u679c\u306a\u3057' in r.stdout


def test_report_upf_section( demo, tmp_path ):
  from intentview.report.html import build_report
  html = build_report(demo)
  assert 'id="upfsec"' in html and 'id="upfeff"' in html and 'class="ptab"' in html
  data = json.loads(html.split('id="upfeff">', 1)[1].split('</script>', 1)[0])
  assert data['wave'] and len(data['order'])==59 and data['c']
  node = shutil.which('node')
  if( node is None ):
    pytest.skip('node not installed')
  js = html.rsplit('<script>', 1)[1].split('</script>', 1)[0]
  (tmp_path / 'r.js').write_text(js)
  assert subprocess.run([node, '--check', str(tmp_path / 'r.js')]).returncode==0


def test_gui_upf_panel( demo ):
  pytest.importorskip('PySide6')
  os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
  from PySide6.QtWidgets import QApplication
  from intentview.gui.upf_source import UpfSourcePanel
  app = QApplication.instance() or QApplication([])
  p = UpfSourcePanel()
  p.resize(600, 800)
  p.set_report(demo.effect(), demo.fmt_time)
  assert p.file_combo.count()==2 and p.chips['no_effect'].text()=='\u2205 1'
  p.set_time(1150000)
  assert {50, 66, 73}<=p.code.active_lines and p.code.live[111]=='PST ILLEGAL'
  assert p.show_object('iso', 'PD_CPU:ISO_CPU_IRQ')
  assert demo.effect().stmt(p.sel_sid).line==70
  p.step_problem(1)
  assert demo.effect().effects[p.sel_sid].status in ('partial', 'not_executed', 'no_effect')
  assert p.ports.rowCount()==14
  app.processEvents()
