"""Cadence waveform databases (SHM / VWDB): what is recognised, where the converters are looked for, the conversion
to VCD and its cache, the messages when it does not work, and the use in the sessions, the commands and the GUIs.

The Cadence converters are not available here: cadence_fakes.py writes stand-ins with the same command line
(simvisdbutil DB -vcd -output OUT -overwrite -signal NAME) that export the VCD kept in the fake database."""

import json
import os
import subprocess
import sys

import pytest

import cadence_fakes as fakes
from conftest import DEMO, ROOT, WAVE_BUG

SDC_DEMO = os.path.join(ROOT, 'examples', 'sdc_demo')


@pytest.fixture
def env( tmp_path, monkeypatch ):
  """Stand-in tools on PATH, a private cache folder, no Cadence root variables, the calls logged."""
  tools = fakes.install(str(tmp_path / 'bin'))
  monkeypatch.setenv('PATH', tools + os.pathsep + '/usr/bin' + os.pathsep + '/bin')
  monkeypatch.setenv('INTENTVIEW_CACHE', str(tmp_path / 'cache'))
  monkeypatch.setenv('FAKE_CADENCE_LOG', str(tmp_path / 'calls.log'))
  for var in ('XCELIUM_HOME', 'XLM_ROOT', 'CDS_INST_DIR', 'VERISIUM_DEBUG_ROOT', 'VERISIUM_DEBUG_HOME',
              'INTENTVIEW_SIMVISDBUTIL', 'INTENTVIEW_VWDB2VCD', 'INTENTVIEW_VWDB2VCD_ARGS', 'FAKE_VWDB_FORM'):
    monkeypatch.delenv(var, raising=False)
  return tmp_path


def calls( tmp ):
  path = tmp / 'calls.log'
  return path.read_text().splitlines() if path.exists() else []


def same_values( a, b, names ):
  ta, tb = a.load(names), b.load(names)
  return all(ta[n].times==tb[n].times and ta[n].values==tb[n].values for n in names)


# ----- recognising the databases ------------------------------------------------------------------------------------
def test_detect( tmp_path ):
  from intentview.wave.cadence import SHM, VWDB, detect
  shm = fakes.make_shm(str(tmp_path), WAVE_BUG)
  vwdb = fakes.make_vwdb(str(tmp_path), WAVE_BUG)
  assert detect(shm)==(SHM, shm)
  assert detect(shm + '/waves.trn')==(SHM, shm) and detect(shm + '/waves.dsn')==(SHM, shm)
  assert detect(vwdb)==(VWDB, vwdb) and detect(vwdb + '/header.vwdb')==(VWDB, vwdb)
  assert detect(vwdb + '/no/such/file')==(VWDB, vwdb)
  # an SST2 pair outside a .shm folder (AMS Designer style)
  pair = tmp_path / 'tran'
  pair.mkdir()
  (pair / 'tran.tran.trn').write_bytes(b'x')
  (pair / 'tran.tran.dsn').write_bytes(b'x')
  assert detect(str(pair / 'tran.tran.dsn'))==(SHM, str(pair / 'tran.tran.trn'))
  assert detect(str(pair))==(SHM, str(pair))
  # Verisium writes the VWDB into the .shm folder: only a VWDB inside -> VWDB, with a .trn too -> SHM
  only = tmp_path / 'ida.shm'
  (only / 'waves_ida.vwdb').mkdir(parents=True)
  assert detect(str(only))==(VWDB, str(only / 'waves_ida.vwdb'))
  both = tmp_path / 'both.shm'
  (both / 'waves_ida.vwdb').mkdir(parents=True)
  (both / 'both.trn').write_bytes(b'x')
  assert detect(str(both))==(SHM, str(both))
  # not Cadence
  assert detect(WAVE_BUG)==(None, WAVE_BUG)
  assert detect(str(tmp_path))[0] is None
  assert detect(str(tmp_path / 'later.shm'))==(SHM, str(tmp_path / 'later.shm'))      # not written yet
  assert detect('')==(None, '')


# ----- where the converters are looked for -------------------------------------------------------------------------
def _exe( path ):
  os.makedirs(os.path.dirname(path), exist_ok=True)
  with open(path, 'w') as fh:
    fh.write('#!/bin/sh\nexit 0\n')
  os.chmod(path, 0o755)
  return path


def test_find_tool_order( tmp_path, monkeypatch ):
  from intentview.wave.cadence import SHM, VWDB, find_tool
  monkeypatch.setenv('PATH', '/usr/bin' + os.pathsep + '/bin')
  for var in ('XCELIUM_HOME', 'XLM_ROOT', 'CDS_INST_DIR', 'VERISIUM_DEBUG_ROOT', 'VERISIUM_DEBUG_HOME',
              'INTENTVIEW_SIMVISDBUTIL', 'INTENTVIEW_VWDB2VCD'):
    monkeypatch.delenv(var, raising=False)
  tool, tried = find_tool(SHM)
  assert tool is None and 'PATH' in tried and any('どれも設定されていません' in t for t in tried)
  # next to xrun (<install>/tools/bin/xrun)
  xlm = tmp_path / 'XCELIUM2409'
  _exe(str(xlm / 'tools' / 'bin' / 'xrun'))
  in_xlm = _exe(str(xlm / 'tools' / 'bin' / 'simvisdbutil'))
  monkeypatch.setenv('PATH', str(xlm / 'tools' / 'bin') + os.pathsep + '/usr/bin')
  assert find_tool(SHM)[0]==in_xlm                                       # on PATH
  monkeypatch.setenv('PATH', '/usr/bin' + os.pathsep + str(tmp_path / 'other'))
  monkeypatch.setenv('XCELIUM_HOME', str(xlm))
  assert find_tool(SHM)[0]==in_xlm                                       # $XCELIUM_HOME/tools/bin
  monkeypatch.delenv('XCELIUM_HOME')
  _exe(str(tmp_path / 'xrun_only' / 'xrun'))
  _exe(str(tmp_path / 'tools' / 'bin' / 'vwdb2vcd'))
  monkeypatch.setenv('PATH', str(tmp_path / 'xrun_only') + os.pathsep + '/usr/bin')
  assert find_tool(VWDB)[0]==os.path.normpath(str(tmp_path / 'tools' / 'bin' / 'vwdb2vcd'))   # xrun/../tools/bin
  monkeypatch.setenv('VERISIUM_DEBUG_ROOT', str(tmp_path / 'verisium'))
  in_verisium = _exe(str(tmp_path / 'verisium' / 'tools' / 'bin' / 'vwdb2vcd'))
  assert find_tool(VWDB)[0]==in_verisium                                 # the root comes before xrun
  # the environment variable and the setting come first; a folder means the tool in it
  mine = _exe(str(tmp_path / 'mine' / 'simvisdbutil'))
  monkeypatch.setenv('INTENTVIEW_SIMVISDBUTIL', mine)
  assert find_tool(SHM)[0]==mine
  assert find_tool(SHM, {'simvisdbutil': str(tmp_path / 'mine')})[0]==mine
  tool, tried = find_tool(SHM, {'simvisdbutil': str(tmp_path / 'nothing' / 'simvisdbutil')})
  assert tool is None and '実行できるファイルではありません' in tried[-1]


def test_tool_not_found_message( env, monkeypatch ):
  from intentview.wave import open_wave
  from intentview.wave.cadence import CadenceWaveError
  monkeypatch.setenv('PATH', '/usr/bin' + os.pathsep + '/bin')
  shm = fakes.make_shm(str(env), WAVE_BUG)
  with pytest.raises(CadenceWaveError) as exc:
    open_wave(shm)
  text = str(exc.value)
  for part in ('simvisdbutil (Xcelium に付属) が要ります', 'INTENTVIEW_SIMVISDBUTIL=', '"wave_convert": {"simvisdbutil"',
               '--wave-convert simvisdbutil=', 'XCELIUM_HOME'):
    assert part in text
  with pytest.raises(CadenceWaveError) as exc:
    open_wave(str(env / 'missing.shm'))
  assert 'SHM の波形が見つかりません' in str(exc.value)


# ----- conversion and cache ----------------------------------------------------------------------------------------
@pytest.mark.parametrize('reader', ['auto', 'python'])
def test_shm_reads_like_the_vcd( env, reader ):
  from intentview.wave import open_wave
  shm = fakes.make_shm(str(env), WAVE_BUG)
  w = open_wave(shm + '/waves.trn', reader)
  ref = open_wave(WAVE_BUG, reader)
  assert w.format=='SHM' and w.reader.startswith('simvisdbutil + ') and w.path==shm + '/waves.trn'
  assert sorted(w.vars)==sorted(ref.vars) and w.end_time==ref.end_time and w.fs_per_tick==ref.fs_per_tick
  names = sorted(n for n in w.vars if 'pwr' in n or 'iso' in n)
  assert names and same_values(w, ref, names)
  conv = w.converted
  assert conv.kind=='SHM' and not conv.cached and conv.vcd.startswith(str(env / 'cache' / 'waves'))
  assert conv.command.split()[1:]==[shm, '-vcd', '-output', conv.vcd, '-overwrite']
  assert w.warnings==[]


def test_cache_is_used_until_the_database_changes( env ):
  from intentview.wave import open_wave
  shm = fakes.make_shm(str(env), WAVE_BUG)
  first = open_wave(shm)
  assert len(calls(env))==1
  again = open_wave(shm)
  assert again.converted.cached and again.converted.vcd==first.converted.vcd and len(calls(env))==1
  # the simulation ran again: the files changed
  with open(os.path.join(shm, 'waves.trn'), 'ab') as fh:
    fh.write(b' more')
  changed = open_wave(shm)
  assert not changed.converted.cached and len(calls(env))==2 and changed.converted.vcd!=first.converted.vcd
  # forced
  forced = open_wave(shm, convert={'_no_cache': True})
  assert not forced.converted.cached and len(calls(env))==3


def test_cache_keeps_the_newest( env ):
  from intentview.wave import open_wave
  folder = env / 'cache' / 'waves'
  folder.mkdir(parents=True)
  stale = folder / 'waves-0123456789abcdef.part999.vcd'          # left by a conversion stopped 2 days ago
  stale.write_text('$var')
  os.utime(str(stale), (os.path.getmtime(str(stale)) - 2 * 86400,) * 2)
  for i in range(4):
    open_wave(fakes.make_shm(str(env / ('run%d' % i)), WAVE_BUG), convert={'max_cache': 2})
  kept = sorted(n for n in os.listdir(str(folder)) if n.endswith('.vcd'))
  assert len(kept)==2 and not stale.exists()


def test_exit_code_with_a_written_vcd( env, monkeypatch ):
  """A converter that wrote the VCD but exits with 1: read, with a warning that names the log."""
  from intentview.wave import open_wave
  monkeypatch.setenv('FAKE_EXIT', '1')
  w = open_wave(fakes.make_shm(str(env), WAVE_BUG))
  assert len(w.vars)==119 and len(w.warnings)==1 and '終了コード 1' in w.warnings[0] and '.log' in w.warnings[0]


def test_only_some_signals( env ):
  from intentview.wave import open_wave
  from intentview.wave.cadence import CadenceWaveError
  shm = fakes.make_shm(str(env), WAVE_BUG)
  want = 'tb_lp_demo/u_lp_demo/u_pmu/cpu_pwr_on'          # '/' is turned into '.'
  w = open_wave(shm, convert={'signals': want + ', tb_lp_demo.no_such'})
  assert sorted(w.vars)==['tb_lp_demo.u_lp_demo.u_pmu.cpu_pwr_on']
  assert '-signal tb_lp_demo.u_lp_demo.u_pmu.cpu_pwr_on -signal tb_lp_demo.no_such' in w.converted.command
  assert len(w.warnings)==1 and '*E,SIGNF' in w.warnings[0] and 'no_such' in w.warnings[0]
  assert same_values(w, open_wave(WAVE_BUG), ['tb_lp_demo.u_lp_demo.u_pmu.cpu_pwr_on'])
  with pytest.raises(CadenceWaveError) as exc:                # nothing left: the tool exits 0 but wrote no signal
    open_wave(shm, convert={'signals': ['tb_lp_demo.no_such']})
  text = str(exc.value)
  assert 'VCD に信号がありません' in text and '*E,SIGNF' in text and '"." でつないだフルパス' in text


def test_converter_that_fails( env ):
  from intentview.wave import open_wave
  from intentview.wave.cadence import CadenceWaveError
  bad = env / 'bad.shm'
  bad.mkdir()
  (bad / 'bad.trn').write_bytes(b'x')                         # no data for the stand-in: *F and no VCD
  with pytest.raises(CadenceWaveError) as exc:
    open_wave(str(bad))
  assert '*F,DBOPEN' in str(exc.value) and 'コマンド:' in str(exc.value)
  assert not [n for n in os.listdir(str(env / 'cache' / 'waves')) if n.endswith('.vcd')]   # nothing half written


def test_vwdb_forms_are_tried_and_remembered( env, monkeypatch ):
  from intentview.wave import open_wave
  vwdb = fakes.make_vwdb(str(env), WAVE_BUG)
  w = open_wave(vwdb)
  assert w.format=='VWDB' and w.reader.startswith('vwdb2vcd + ') and w.warnings==[]   # no *E of the forms tried
  assert same_values(w, open_wave(WAVE_BUG), sorted(n for n in w.vars if 'pwr' in n))
  tried = calls(env)
  assert tried[-1].startswith('vwdb2vcd -vwdb %s -vcd ' % vwdb) and len(tried)==3
  with open(str(env / 'cache' / 'waves' / 'vwdb2vcd_args.json')) as fh:
    assert list(json.load(fh).values())==['-vwdb {db} -vcd {vcd}']
  # another database: the remembered form is tried first
  other = fakes.make_vwdb(str(env / 'run2'), WAVE_BUG)
  open_wave(other)
  assert len(calls(env))==4 and calls(env)[-1].startswith('vwdb2vcd -vwdb %s' % other)
  # a form that writes the VCD into the working folder
  monkeypatch.setenv('FAKE_VWDB_FORM', 'DB')
  third = fakes.make_vwdb(str(env / 'run3'), WAVE_BUG)
  w = open_wave(third)
  assert sorted(w.vars)==sorted(open_wave(WAVE_BUG).vars)


def test_vwdb_given_form_and_the_help_when_nothing_works( env, monkeypatch ):
  from intentview.wave import open_wave
  from intentview.wave.cadence import CadenceWaveError
  monkeypatch.setenv('FAKE_VWDB_FORM', '-in DB -out OUT')
  vwdb = fakes.make_vwdb(str(env), WAVE_BUG)
  w = open_wave(vwdb, convert={'vwdb2vcd_args': '-in {db} -out {vcd}'})
  assert len(calls(env))==1 and w.converted.command.split()[1:3]==['-in', vwdb]
  monkeypatch.setenv('INTENTVIEW_VWDB2VCD_ARGS', '-in {db} -out {vcd}')
  other = fakes.make_vwdb(str(env / 'run2'), WAVE_BUG)
  assert open_wave(other).format=='VWDB' and len(calls(env))==2
  monkeypatch.delenv('INTENTVIEW_VWDB2VCD_ARGS')
  third = fakes.make_vwdb(str(env / 'run3'), WAVE_BUG)
  with pytest.raises(CadenceWaveError) as exc:               # none of the usual forms is '-in DB -out OUT'
    open_wave(third)
  text = str(exc.value)
  assert '試したコマンド' in text and 'usage: vwdb2vcd -in DB -out OUT' in text and '"vwdb2vcd_args"' in text


def test_settings():
  from intentview.wave.cadence import check_settings, settings
  assert settings(['simvisdbutil=/x/simvisdbutil', 'signals=a.b, c.d', 'vwdb2vcd_args={db} -o {vcd}']) == {
    'simvisdbutil': '/x/simvisdbutil', 'signals': ['a.b', 'c.d'], 'vwdb2vcd_args': '{db} -o {vcd}'}
  assert check_settings({'simvisdbutl': 'x', 'signals': []})==['simvisdbutl']
  assert settings(None)=={}


# ----- sessions, commands -----------------------------------------------------------------------------------------
def test_upf_session_with_shm_finds_the_same( env ):
  from intentview.session import Session, SessionConfig
  cwd = os.getcwd()
  os.chdir(DEMO)
  try:
    ref = Session(SessionConfig.load('upfview_lp_demo.json')).load()
    cfg = SessionConfig.load('upfview_lp_demo.json')
    cfg.wave = fakes.make_shm(str(env), WAVE_BUG)
    steps = []
    s = Session(cfg).load(steps.append)
  finally:
    os.chdir(cwd)
  assert 'converting the Cadence SHM to VCD with simvisdbutil' in steps
  assert s.wave.format=='SHM' and not [e for e in s.errors if e.startswith('waveform')]
  key = lambda v: (v.code, v.start, v.end, v.message)
  assert sorted(map(key, s.analysis.violations))==sorted(map(key, ref.analysis.violations))
  assert 'converted  : ' in s.summary()
  from intentview.ja.gui import upf_session_summary
  assert any('SHM を simvisdbutil で VCD に変換' in x for x in upf_session_summary(s))


def test_sdc_session_with_vwdb_finds_the_same( env ):
  from intentview.sdc.session import SdcConfig, SdcSession
  cwd = os.getcwd()
  os.chdir(SDC_DEMO)
  try:
    ref = SdcSession(SdcConfig.load('sdcview.json')).load()
    cfg = SdcConfig.load('sdcview.json')
    cfg.wave = fakes.make_vwdb(str(env), os.path.join(SDC_DEMO, 'wave', 'sdc_demo.vcd'))
    s = SdcSession(cfg).load()
  finally:
    os.chdir(cwd)
  assert s.wave.format=='VWDB'
  key = lambda v: (v.code, v.start, v.message)
  assert sorted(map(key, s.analysis.violations))==sorted(map(key, ref.analysis.violations))
  assert s.summary()!='' and 'converted  : ' in s.summary()


def test_session_file_keeps_the_settings( tmp_path ):
  from intentview.sdc.session import SdcConfig
  from intentview.session import SessionConfig
  for cls, name in ((SessionConfig, 'upf.json'), (SdcConfig, 'sdc.json')):
    cfg = cls(wave_convert={'simvisdbutil': '/tools/xlm/tools/bin/simvisdbutil', 'signals': ['a.b']})
    cfg.save(str(tmp_path / name))
    assert cls.load(str(tmp_path / name)).wave_convert==cfg.wave_convert


def run( *args, **kw ):
  env = dict(os.environ)
  env['PYTHONPATH'] = ROOT + os.pathsep + env.get('PYTHONPATH', '')
  return subprocess.run([sys.executable, '-m'] + list(args), cwd=kw.get('cwd', ROOT), env=env, stdout=subprocess.PIPE,
                        stderr=subprocess.PIPE, universal_newlines=True, encoding='utf-8', timeout=300)


def test_commands( env, monkeypatch ):
  shm = fakes.make_shm(str(env), WAVE_BUG)
  r = run('intentview', 'wave', shm, '--list')
  assert r.returncode==0, r.stderr
  assert 'format      : SHM (Cadence)' in r.stdout and 'converter   : %s' % str(env / 'bin' / 'simvisdbutil') in r.stdout
  assert '(converted now)' in r.stdout and 'tb_lp_demo.u_lp_demo.u_pmu.cpu_pwr_on' in r.stdout
  out = env / 'copy.vcd'
  r = run('intentview', 'wave', shm, '--vcd', str(out))
  assert r.returncode==0 and '(converted before)' in r.stdout and out.read_text().count('$var')>100
  r = run('intentview', 'wave', shm, '--no-cache')
  assert '(converted now)' in r.stdout
  assert run('intentview', 'wave', WAVE_BUG, '--vcd', str(out)).returncode==2
  assert 'unknown --wave-convert key' in run('intentview', 'wave', shm, '--wave-convert', 'tool=x').stderr
  # the viewers: the tool given on the command line (not on PATH)
  monkeypatch.setenv('PATH', '/usr/bin' + os.pathsep + '/bin')
  args = ['check', '-c', 'upfview_lp_demo.json', '--upf-backend', 'mini', '--wave', shm]
  r = run('intentview', 'upf', *args, cwd=DEMO)
  assert r.returncode==1 and 'simvisdbutil (Xcelium に付属) が要ります' in r.stdout + r.stderr
  r = run('intentview', 'upf', *(args + ['--wave-convert', 'simvisdbutil=%s' % (env / 'bin')]), cwd=DEMO)
  ref = run('intentview', 'upf', 'check', '-c', 'upfview_lp_demo.json', '--upf-backend', 'mini', cwd=DEMO)
  assert r.returncode==1 and r.stdout.splitlines()[-4:]==ref.stdout.splitlines()[-4:]
  assert 'error: unknown --wave-convert key' in run('intentview', 'upf', *(args + ['--wave-convert', 'x=1']),
                                                    cwd=DEMO).stderr
  r = run('intentview', 'sdc', 'check', '-c', 'sdcview.json', '--quiet', '--sdc-backend', 'mini',
          '--wave', fakes.make_shm(str(env / 'sdc'), os.path.join(SDC_DEMO, 'wave', 'sdc_demo.vcd')),
          '--wave-convert', 'simvisdbutil=%s' % (env / 'bin' / 'simvisdbutil'), cwd=SDC_DEMO)
  assert r.returncode==0 and '0 error(s)' in r.stdout


# ----- GUI ------------------------------------------------------------------------------------------------------
@pytest.fixture(scope='module')
def qapp():
  pytest.importorskip('PySide6')
  os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
  from PySide6.QtWidgets import QApplication
  return QApplication.instance() or QApplication([])


def test_gui_opens_a_cadence_folder_and_explains_failures( qapp, env, monkeypatch ):
  from PySide6.QtGui import QAction
  from PySide6.QtWidgets import QFileDialog
  from intentview.gui.app import MainWindow
  from intentview.gui.sdc_app import SdcMainWindow
  from intentview.gui.wavefile import WaveFailureDialog
  from intentview.session import SessionConfig
  for cls in (MainWindow, SdcMainWindow):
    win = cls()
    texts = [a.text() for a in win.findChildren(QAction)]
    assert 'Cadence の波形フォルダを開く (.shm / .vwdb)...' in texts and '波形を開く (VCD / FST / Cadence SHM)...' in texts
    win.close()
  w = MainWindow()
  w.load_config(SessionConfig.load(os.path.join(DEMO, 'upfview_lp_demo.json')), sync=True)
  shm = fakes.make_shm(str(env), WAVE_BUG)
  monkeypatch.setattr(QFileDialog, 'getExistingDirectory', staticmethod(lambda *a, **k: shm))
  monkeypatch.setattr(w, 'load_config', lambda cfg, path=None, sync=False: MainWindow.load_config(w, cfg, path, True))
  w.open_wave_folder()
  assert w.session.wave.format=='SHM' and 'waves.shm (SHM → VCD、simvisdbutil + ' in w.status.text()
  assert w.wave_box is None
  # a .trn chosen in the file dialog
  monkeypatch.setattr(QFileDialog, 'getOpenFileName', staticmethod(lambda *a, **k: (shm + '/waves.trn', '')))
  w.open_wave()
  assert w.cfg.wave==shm + '/waves.trn' and w.session.wave.format=='SHM'
  # the converter is missing: the viewer stays usable and says why (not a modal dialog)
  monkeypatch.setenv('PATH', '/usr/bin' + os.pathsep + '/bin')
  monkeypatch.setenv('INTENTVIEW_CACHE', str(env / 'empty_cache'))
  monkeypatch.setattr(QFileDialog, 'getExistingDirectory',
                      staticmethod(lambda *a, **k: fakes.make_vwdb(str(env / 'v'), WAVE_BUG)))
  w.open_wave_folder()
  assert isinstance(w.wave_box, WaveFailureDialog) and w.wave_box.isVisible() and not w.wave_box.isModal()
  assert 'vwdb2vcd (Xcelium / Verisium Debug に付属) が要ります' in w.wave_box.text.toPlainText()
  # a folder that is no Cadence database is refused
  from intentview.gui import wavefile
  monkeypatch.setattr(QFileDialog, 'getExistingDirectory', staticmethod(lambda *a, **k: str(env / 'cache')))
  shown = []
  monkeypatch.setattr(wavefile.QMessageBox, 'warning', staticmethod(lambda *a, **k: shown.append(a[2])))
  assert wavefile.ask_cadence_folder(w)=='' and 'Cadence の波形フォルダではありません' in shown[0]
  w.wave_box.close()
  w.close()


def test_help_explains_cadence_waveforms():
  from intentview.ja.help import sdc_sections, upf_sections
  for sections in (upf_sections(), sdc_sections()):
    html = dict((k, h) for k, _, h in sections)['cadence']
    for part in ('simvisdbutil', 'vwdb2vcd', 'INTENTVIEW_CACHE', 'wave_convert', 'intentview wave'):
      assert part in html


def test_conversion_warnings_are_findings( env ):
  """Messages of the converter after a conversion that worked, and unknown setting names, are warnings."""
  from intentview.ja.findings import CODE_JA
  from intentview.session import Session, SessionConfig
  cwd = os.getcwd()
  os.chdir(DEMO)
  try:
    cfg = SessionConfig.load('upfview_lp_demo.json')
    cfg.wave = fakes.make_shm(str(env), WAVE_BUG)
    cfg.wave_convert = {'signals': ['tb_lp_demo.u_lp_demo.u_pmu.cpu_pwr_on', 'tb_lp_demo.no_such'], 'sigals': 'x'}
    s = Session(cfg).load()
  finally:
    os.chdir(cwd)
  rows = [r for r in s.all_issues() if r['code']=='WAVE_CONVERT']
  assert len(rows)==2 and all(r['severity']=='warning' for r in rows)
  assert any('unknown key(s) sigals' in r['message'] for r in rows) and any('*E,SIGNF' in r['message'] for r in rows)
  assert 'WAVE_CONVERT' in CODE_JA and s.wave_error==''
