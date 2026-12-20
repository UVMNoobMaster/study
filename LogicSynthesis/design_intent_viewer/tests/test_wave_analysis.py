import pytest

from conftest import WAVE_BUG, WAVE_FST, WAVE_OK, WAVE_VL
from intentview.power.analyzer import PowerAnalysis
from intentview.power.expr import compile_expr
from intentview.wave import open_wave, wellen
from intentview.wave.vcd import VcdDB

VCD_TEXT = '''$timescale 10 ns $end
$scope module top $end
$var wire 1 ! a $end
$var wire 4 " bus [3:0] $end
$var wire 1 ! a_alias $end
$scope module sub $end
$var reg 8 # data[7:0] $end
$upscope $end
$upscope $end
$enddefinitions $end
#0
$dumpvars 0! b0101 " bxxxx0000 # $end
#5 1!
b1111
"
#7 $dumpoff
$end
#9 $dumpon 0! b0001 " $end
'''


def test_vcd_parser( tmp_path ):
  f = tmp_path / 't.vcd'
  f.write_text(VCD_TEXT)
  db = VcdDB(str(f))
  assert db.fs_per_tick==10 ** 7
  assert set(db.vars)=={'top.a', 'top.bus', 'top.a_alias', 'top.sub.data'}
  assert db.vars['top.sub.data'].width==8 and db.vars['top.bus'].msb==3
  tr = db.load(['top.a', 'top.bus', 'top.sub.data', 'top.a_alias'])
  assert list(zip(tr['top.a'].times, tr['top.a'].values))==[(0, 0), (5, 1), (7, None), (9, 0)]
  assert list(zip(tr['top.bus'].times, tr['top.bus'].values))==[(0, 5), (5, 15), (7, None), (9, 1)]
  assert tr['top.sub.data'].values[0] is None
  assert tr['top.a_alias'].values==tr['top.a'].values


@pytest.mark.skipif(not wellen.available(), reason='pywellen not installed')
def test_python_reader_matches_pywellen():
  names = ['tb_lp_demo.u_lp_demo.u_pmu.cpu_sw_en', 'tb_lp_demo.u_lp_demo.u_cpu_core.cpu_data']
  a = VcdDB(WAVE_OK).load(names)
  b = open_wave(WAVE_OK).load(names)
  c = open_wave(WAVE_FST).load(names)
  for n in names:
    assert a[n].times==b[n].times==c[n].times
    assert a[n].values==b[n].values==c[n].values


def test_expressions():
  env = {'a': ('logic', 1), 'b': ('logic', 0), 'x': ('logic', None), 'SS': ('state', frozenset({'ON'})),
         'power': ('supply', 'FULL_ON')}

  def r( ident ):
    return env.get(ident, ('name', ident))

  assert compile_expr('a && !b').truth(r) is True
  assert compile_expr('a & x').truth(r) is None
  assert compile_expr('b && x').truth(r) is False
  assert compile_expr("a == 1'b1").truth(r) is True
  assert compile_expr('SS == ON && power == {FULL_ON 0.8}').truth(r) is True
  assert compile_expr('power == OFF || SS != ON').truth(r) is False


def _run( pi, network, wave, **kw ):
  return PowerAnalysis(pi, network, open_wave(wave), **kw).run()


def test_clean_run_has_no_violations( pi, network ):
  an = _run(pi, network, WAVE_OK)
  assert an.resolver.top=='tb_lp_demo.u_lp_demo' and not an.unresolved
  assert an.violations==[]
  pst = an.tracks['pst:PST_LP_DEMO']
  assert pst.values==['RUN', 'CPU_ONLY', 'SLEEP', 'CPU_ONLY', 'RUN']
  dom = an.tracks['domain:PD_CPU']
  assert dom.values==['ON', 'RAMP_DOWN', 'OFF', 'RAMP_UP', 'ON']
  assert an.tracks['pstate:PD_CPU'].values==['RUN', 'ISOLATED', 'SHUTDOWN', 'ISOLATED', 'RUN']


def test_bug_run_violations( pi, network ):
  an = _run(pi, network, WAVE_BUG)
  got = [(v.code, v.start, v.end) for v in an.violations]
  assert ('PST_ILLEGAL', 1125000, 1485000) in got
  assert ('ISO_NOT_ENABLED', 1145000, 1175000) in got
  assert len(got)==2


def test_verilator_fst_scope_and_ignore_before( pi, network ):
  an = _run(pi, network, WAVE_VL)
  assert an.resolver.top=='TOP.tb_lp_demo.u_lp_demo'
  assert all(v.end<=5000 for v in an.violations)
  an2 = _run(pi, network, WAVE_VL, ignore_before=10000)
  assert an2.violations==[]


def test_signal_override_and_supply_map( pi, network ):
  an = _run(pi, network, WAVE_OK, overrides={'u_pmu/isolate_CPU_CORE': 'tb_lp_demo.u_lp_demo.u_pmu.cpu_save'})
  assert any(v.code=='ISO_NOT_ENABLED' for v in an.violations)
  an2 = _run(pi, network, WAVE_OK, supply_map={'VDD_AON': 'tb_lp_demo.u_lp_demo.u_pmu.cpu_sw_en'})
  assert 'OFF' in an2.tracks['domain:PD_AON'].values
