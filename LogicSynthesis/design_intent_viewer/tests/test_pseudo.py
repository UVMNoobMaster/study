"""Pseudo waveform mode: UPF (+ RTL) -> control sequence -> analysis, without simulation."""

import os
import subprocess
import sys

import pytest

from conftest import DEMO, FILELIST, ROOT, TOP_UPF, WAVE_OK
from intentview.power.analyzer import PowerAnalysis
from intentview.power.cells import plan_cells
from intentview.power.coverage import power_state_coverage
from intentview.power.supply import SupplyNetwork
from intentview.pseudo import PseudoOptions, execute, parse_scenario, run_pseudo, write_vcd
from intentview.upf.builder import load_upf
from intentview.wave.vcd import VcdDB

BUG_SCENARIO = os.path.join(DEMO, 'pseudo', 'lp_demo_bug.pseq')

SYN_UPF = r'''
upf_version 2.1
create_supply_port VDD_MAIN -direction in
create_supply_port VDD_EXT -direction in
create_supply_port VSS -direction in
foreach n {VDD_MAIN VDD_EXT VSS VDD_A_SW VDD_B_SW} { create_supply_net $n }
connect_supply_net VDD_MAIN -ports VDD_MAIN
connect_supply_net VDD_EXT -ports VDD_EXT
connect_supply_net VSS -ports VSS
create_supply_set SS_TOP -function {power VDD_MAIN} -function {ground VSS}
create_supply_set SS_A -function {power VDD_A_SW} -function {ground VSS}
create_supply_set SS_B -function {power VDD_B_SW} -function {ground VSS}
create_supply_set SS_E -function {power VDD_EXT} -function {ground VSS}
create_power_domain PD_TOP -include_scope -supply {primary SS_TOP}
create_power_domain PD_A -elements {u_a} -supply {primary SS_A}
create_power_domain PD_B -elements {u_b} -supply {primary SS_B}
create_power_domain PD_E -elements {u_e} -supply {primary SS_E}
create_power_switch SW_A -domain PD_A -input_supply_port {vin VDD_MAIN} -output_supply_port {vout VDD_A_SW} \
  -control_port {t a_trickle} -control_port {m a_main} \
  -on_state {FULL vin {t && m}} -on_partial_state {TRICKLE vin {t && !m}} -off_state {OFF {!t && !m}}
create_power_switch SW_B -domain PD_B -input_supply_port {vin VDD_A_SW} -output_supply_port {vout VDD_B_SW} \
  -control_port {en_n b_en_n} -ack_port {ack b_ack {!en_n}} -ack_delay {ack 30ns} \
  -on_state {ON vin {!en_n}} -off_state {OFF {en_n}}
add_port_state VDD_MAIN -state {ON 1.0}
add_port_state VDD_EXT -state {HV 1.0} -state {LV 0.8} -state {OFF off}
set_isolation ISO_A -domain PD_A -applies_to outputs -clamp_value 0 -isolation_signal iso_a -isolation_sense low -location parent
set_isolation ISO_B_IN -domain PD_B -applies_to inputs -clamp_value 0 -isolation_signal iso_b_in -isolation_sense high
set_isolation ISO_E -domain PD_E -applies_to outputs -clamp_value 1 -isolation_signal iso_e -location parent
set_retention RET_A -domain PD_A -save_signal {ret_a posedge} -restore_signal {ret_a negedge}
add_power_state SS_A -supply -state {ON -supply_expr {power == FULL_ON}} -state {OFF -supply_expr {power == OFF}}
add_power_state PD_A -domain -state {RUN -logic_expr {SS_A == ON}} -state {DOWN -logic_expr {SS_A == OFF}} \
  -state {HALF -logic_expr {a_trickle == 1 && a_main == 0}}
add_power_state PD_E -domain -state {HIGH -supply_expr {power == FULL_ON}} -state {DOWN -supply_expr {power == OFF}}
describe_state_transition t1 -object PD_A -from {RUN} -to {DOWN} -legal
describe_state_transition t2 -object PD_A -from {DOWN} -to {HALF} -illegal
'''

SYN_RTL = r'''
module t_top( input logic clk, input logic a_trickle, input logic a_main, input logic b_en_n, input logic iso_a,
              input logic iso_b_in, input logic iso_e, input logic ret_a, output logic b_ack,
              output logic [3:0] y, output logic [3:0] z );
  logic [3:0] a2b;
  blk_a u_a( .clk(clk), .dout(a2b) );
  blk_b u_b( .clk(clk), .din(a2b), .dout(y) );
  blk_e u_e( .clk(clk), .dout(z) );
endmodule
module blk_a( input logic clk, output logic [3:0] dout );
  assign dout = 4'h1;
endmodule
module blk_b( input logic clk, input logic [3:0] din, output logic [3:0] dout );
  assign dout = din;
endmodule
module blk_e( input logic clk, output logic [3:0] dout );
  assign dout = 4'h2;
endmodule
'''


def _analyze( pi, net ):
  def run( res ):
    an = PowerAnalysis(pi, net, res.wave, res.top, None, res.supply_map).run()
    res.add_tracks(an)
    return an
  return run


@pytest.fixture(scope='module')
def demo( pi, network, design ):
  plan = plan_cells(pi, network, design)
  return pi, network, plan, design


def _run( demo, text='', name='' ):
  pi, net, plan, design = demo
  ana = _analyze(pi, net)
  res = run_pseudo(pi, net, plan, design, text, name, analyze=ana)
  return res, ana(res)


def _changes( res, path ):
  return [(t, v) for t, p, v, _ in res.events if p==path]


def test_auto_tour_is_clean_and_ordered( demo ):
  res, an = _run(demo)
  assert [v.code for v in an.violations]==[]
  assert res.issues==[]
  pst = an.tracks['pst:PST_LP_DEMO']
  assert pst.values==['RUN', 'CPU_ONLY', 'SLEEP', 'CPU_ONLY', 'RUN']   # legal route back via CPU_ONLY
  # power-down of PD_DSP: isolation -> save -> switch off -> ack
  iso = _changes(res, 'u_dsp_core/isolate_DSP_CORE')
  save = _changes(res, 'u_dsp_core/ret_save')
  sw = _changes(res, 'u_pmu/dsp_sw_en')
  ack = _changes(res, 'dsp_pwr_ack')
  assert iso[1][1]==1 and save[1][1]==1 and sw[1][1]==0 and ack[1][1]==0
  assert iso[1][0]<save[1][0]<sw[1][0]<ack[1][0]
  assert ack[1][0] - sw[1][0]==PseudoOptions().ack_delay
  # power-up: switch on -> ack -> restore -> isolation off
  restore = _changes(res, 'u_dsp_core/ret_restore')
  assert sw[2][1]==1 and ack[2][1]==1 and restore[1][1]==1 and iso[2][1]==0
  assert sw[2][0]<ack[2][0]<restore[1][0]<iso[2][0]
  # CPU is woken before DSP (DSP_ONLY is not a PST state)
  assert _changes(res, 'u_pmu/cpu_sw_en')[2][0]<sw[2][0]
  states, trans = power_state_coverage(demo[0], an)
  assert all(s.hits for s in states if s.defined)


def test_expanded_scenario_replays_identically( demo ):
  a, _ = _run(demo)
  b, an = _run(demo, a.expanded_text(), 'expanded')
  assert b.issues==[] and an.violations==[]
  for name in a.wave.vars:
    ta = a.wave.load([name])[name]
    tb = b.wave.load([name])[name]
    assert (ta.times, ta.values)==(tb.times, tb.values)


def test_edited_expanded_scenario_finds_early_isolation_release( demo ):
  a, _ = _run(demo)
  lines = a.expanded_text().splitlines()
  rel = [i for i, l in enumerate(lines) if 'set u_dsp_core/isolate_DSP_CORE 0' in l][0]
  t_rel = lines[rel].split()[1]
  ack = [l for l in lines if 'set dsp_pwr_ack 1' in l][0].split()[1]
  lines[rel] = lines[rel].replace('at %s' % t_rel, 'at 880ns')   # before the ack
  _, an = _run(demo, '\n'.join(lines), 'edited')
  v = [x for x in an.violations if x.code=='ISO_NOT_ENABLED']
  assert len(v)==1 and v[0].start==880000 and '%dns' % (v[0].end // 1000)==ack


def test_bug_scenario_reproduces_both_errors( demo ):
  with open(BUG_SCENARIO, encoding='utf-8') as fh:
    text = fh.read()
  res, an = _run(demo, text, BUG_SCENARIO)
  assert sorted(v.code for v in an.violations)==['ISO_NOT_ENABLED', 'PST_ILLEGAL']
  assert res.issues==[]


def test_vcd_export_round_trip( demo, tmp_path ):
  pi, net, _, _ = demo
  res, an = _run(demo)
  path = str(tmp_path / 'p.vcd')
  write_vcd(res.wave, path)
  an2 = PowerAnalysis(pi, net, VcdDB(path)).run()
  assert an2.resolver.top==res.top and not an2.unresolved and an2.violations==[]
  for key in ('domain:PD_CPU', 'domain:u_dsp_core/PD_DSP', 'pst:PST_LP_DEMO', 'iso:PD_CPU:ISO_CPU'):
    assert an2.tracks[key].times==an.tracks[key].times
    assert an2.tracks[key].values==an.tracks[key].values


def test_scenario_errors_are_reported( demo ):
  text = 'init RUN\ngoto NOPE\nbogus 1\ndomain PD_AON off\nsupply VDD_CPU_SW off\noption step 10xs\nset a\n'
  res, _ = _run(demo, text, 'bad')
  codes = [(i.code, i.line) for i in res.issues]
  assert ('PSEUDO_UNKNOWN_TARGET', 2) in codes
  assert ('PSEUDO_SCENARIO_ERROR', 3) in codes
  assert ('PSEUDO_UNCONTROLLABLE', 4) in codes and ('PSEUDO_UNCONTROLLABLE', 5) in codes
  assert ('PSEUDO_SCENARIO_ERROR', 6) in codes and ('PSEUDO_SCENARIO_ERROR', 7) in codes
  cmds, errors = parse_scenario('at 10ns set x 1\nat x set y\nfoo\n# c\n')
  assert [c.name for c in cmds]==['set'] and cmds[0].at==10000 and [e[0] for e in errors]==[2, 3]


def test_direct_domain_command_hits_illegal_pst( demo ):
  _, an = _run(demo, 'init RUN\ndomain PD_CPU off\n', 'direct')
  assert [v.code for v in an.violations]==['PST_ILLEGAL']


def test_goto_power_state( demo ):
  res, an = _run(demo, 'init RUN\ngoto PD_CPU.ISOLATED\ngoto SHUTDOWN\ngoto all_on\n', 'ps')
  assert an.violations==[] and res.issues==[]
  assert an.tracks['pstate:PD_CPU'].values[:3]==['RUN', 'ISOLATED', 'SHUTDOWN']
  assert an.tracks['pst:PST_LP_DEMO'].values==['RUN', 'CPU_ONLY', 'SLEEP', 'CPU_ONLY', 'RUN']


def test_illegal_pst_transition_rule( tmp_path ):
  upf = tmp_path / 't.upf'
  upf.write_text('source %s\ndescribe_state_transition no_wake -object PST_LP_DEMO -from {SLEEP} -to {CPU_ONLY} -illegal\n'
                 % TOP_UPF.replace('\\', '/'))
  pi = load_upf(str(upf), backend='mini')
  net = SupplyNetwork(pi)
  ana = _analyze(pi, net)
  res = run_pseudo(pi, net, plan_cells(pi, net, None), None, '', '', analyze=ana)
  an = ana(res)
  assert [i.code for i in res.issues]==['PSEUDO_NO_LEGAL_PATH']
  assert [v.code for v in an.violations]==['STATE_TRANSITION_ILLEGAL']
  assert pi.transitions[0].pairs==[('SLEEP', 'CPU_ONLY')] and not pi.transitions[0].legal


@pytest.fixture(scope='module')
def synthetic( tmp_path_factory ):
  from intentview.design import load_design
  d = tmp_path_factory.mktemp('syn')
  (d / 't.upf').write_text(SYN_UPF)
  (d / 't.sv').write_text(SYN_RTL)
  pi = load_upf(str(d / 't.upf'), backend='mini')
  net = SupplyNetwork(pi)
  design = load_design([str(d / 't.sv')], None, 't_top', backend='builtin')
  return pi, net, plan_cells(pi, net, design), design


def test_synthetic_upf_without_pst( synthetic ):
  pi, net, plan, design = synthetic
  ana = _analyze(pi, net)
  res = run_pseudo(pi, net, plan, design, '', '', analyze=ana)
  an = ana(res)
  assert 'domain PD_E off' in res.scenario_text and 'goto PD_A.HALF' in res.scenario_text
  assert [i.code for i in res.issues]==['SWITCH_STATE_GAP']        # a_trickle=0, a_main=1 is undefined
  assert [v.code for v in an.violations]==['STATE_TRANSITION_ILLEGAL']   # DOWN -> HALF declared illegal
  # edge-sensitive retention on one signal: held high while off, no *_WHILE_OFF error
  assert [v for t, p, v, _ in res.events if p=='ret_a']==[0, 1, 0, 1, 0]
  # input isolation of PD_B follows its RTL driver (PD_A), not PD_E
  assert res.wave.load(['t_top.iso_b_in'])['t_top.iso_b_in'].values==[0, 1, 0, 1, 0]
  # supply port with an off state is switched through a pseudo supply signal
  assert res.supply_map=={'VDD_EXT': 'upf_supply/VDD_EXT'}
  assert an.tracks['domain:PD_E'].values==['ON', 'OFF', 'ON']
  # chained switch: PD_B loses power together with PD_A; ack delay from -ack_delay
  b_ack = [(t, v) for t, p, v, _ in res.events if p=='b_ack']
  b_en = [(t, v) for t, p, v, _ in res.events if p=='b_en_n']
  assert b_ack[1][0] - b_en[1][0]==30000
  states, _ = power_state_coverage(pi, an)
  assert all(s.hits for s in states if s.defined)


def test_supply_command_and_options( synthetic ):
  pi, net, plan, design = synthetic
  res = execute(pi, net, 'option hold 50ns\noption step 5ns\ninit all_on\nsupply VDD_EXT LV\nsupply VDD_EXT off\n'
                'supply VDD_EXT HV\n', 's', plan, design)
  assert [v for t, p, v, _ in res.events if p=='upf_supply/VDD_EXT']==[1.0, 0.8, 0.0, 1.0]
  assert res.options.hold==50000 and res.options.step==5000


def test_session_and_cli( tmp_path ):
  from intentview.session import Session, SessionConfig
  cfg = SessionConfig(upf=TOP_UPF, filelist=[FILELIST], top='LP_DEMO', wave=WAVE_OK, pseudo=True,
                      scenario=BUG_SCENARIO)
  s = Session(cfg).load()
  assert s.pseudo is not None and s.wave is s.pseudo.wave
  codes = sorted(r['code'] for r in s.all_issues())
  assert codes==['ISO_NOT_ENABLED', 'PST_ILLEGAL']
  cfg.save(str(tmp_path / 's.json'))
  assert SessionConfig.load(str(tmp_path / 's.json')).scenario==BUG_SCENARIO
  env = dict(os.environ, PYTHONPATH=ROOT)
  base = [sys.executable, '-m', 'intentview.upf']
  common = ['--upf', TOP_UPF, '-f', FILELIST, '--top', 'LP_DEMO', '--upf-backend', 'mini', '--rtl-backend', 'builtin']
  r = subprocess.run(base + ['check'] + common, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding='utf-8', errors='replace')
  assert r.returncode==0 and 'PSEUDO' in r.stdout
  r = subprocess.run(base + ['check'] + common + ['--scenario', BUG_SCENARIO], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding='utf-8', errors='replace')
  assert r.returncode==1
  out = tmp_path / 'o'
  out.mkdir()
  r = subprocess.run(base + ['pseudo'] + common + ['--quiet', '--template', str(out / 't.pseq'), '--expand',
                     str(out / 'e.pseq'), '--vcd', str(out / 'p.vcd'), '--steps', str(out / 's.md')],
                     env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding='utf-8', errors='replace')
  assert r.returncode==0, r.stderr
  for f in ('t.pseq', 'e.pseq', 'p.vcd', 's.md'):
    assert (out / f).stat().st_size>0
  assert 'goto SLEEP' in (out / 't.pseq').read_text(encoding='utf-8')
