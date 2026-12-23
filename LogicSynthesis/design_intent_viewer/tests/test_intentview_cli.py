"""The intentview command starts both viewers; python -m intentview.upf / intentview.sdc give the same results."""

import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from intentview import __version__  # noqa: E402


def run( *args, **kw ):
  env = dict(os.environ)
  env['PYTHONPATH'] = os.pathsep.join(kw.get('path', []) + [ROOT, env.get('PYTHONPATH', '')])
  env['QT_QPA_PLATFORM'] = 'offscreen'
  return subprocess.run([sys.executable, '-m'] + list(args), cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding='utf-8', errors='replace', env=env,
                        timeout=300)


def test_intentview_entry_points():
  r = run('intentview', '--help')
  assert r.returncode==0
  assert 'UPF Power Viewer' in r.stdout and 'SDC Viewer' in r.stdout
  assert 'upfview' in r.stdout and 'sdcview' in r.stdout
  assert run('intentview', '--version').stdout.strip().startswith('intentview %s' % __version__)
  # the viewers answer the same through intentview and through their own module
  assert run('intentview', 'upf', '--version').stdout.strip()=='upfview %s' % __version__
  assert run('intentview.upf', '--version').stdout.strip()=='upfview %s' % __version__
  assert run('intentview', 'sdc', '--version').stdout.strip()=='sdcview (intentview %s)' % __version__
  assert run('intentview.sdc', '--version').stdout.strip()=='sdcview (intentview %s)' % __version__
  r = run('intentview', 'nosuch')
  assert r.returncode==2 and 'choose upf, sdc or wave' in r.stderr
  # checks of the samples: the UPF session uses the bug waveform (exit 1), the SDC session the clean one (exit 0)
  a = run('intentview', 'upf', 'check', '-c', 'examples/lp_demo/upfview_lp_demo.json', '--upf-backend', 'mini')
  b = run('intentview.upf', 'check', '-c', 'examples/lp_demo/upfview_lp_demo.json', '--upf-backend', 'mini')
  assert a.returncode==1 and b.returncode==1 and a.stdout==b.stdout
  c = run('intentview', 'sdc', 'check', '-c', 'examples/sdc_demo/sdcview.json', '--quiet', '--sdc-backend', 'mini')
  d = run('intentview.sdc', 'check', '-c', 'examples/sdc_demo/sdcview.json', '--quiet', '--sdc-backend', 'mini')
  assert c.returncode==0 and d.returncode==0 and c.stdout==d.stdout
  assert '0 error(s)' in c.stdout


def test_old_install_is_reported( tmp_path ):
  """The version from before the rename (Python package upfview, window "UPF Power Viewer 1.0.0") still installed:
  its upfview / sdcview commands may start it, so the commands of this version say so."""
  r = run('intentview', '--version')
  assert '場所: %s' % os.path.join(ROOT, 'intentview') in r.stdout and 'upfview' not in r.stderr
  assert run('intentview.upf', 'info', '-c', 'examples/lp_demo/upfview_lp_demo.json').stderr.count('以前の版')==0
  old = tmp_path / 'upfview'
  old.mkdir()
  (old / '__init__.py').write_text("__version__ = '1.0.0'\n")
  r = run('intentview', '--version', path=[str(tmp_path)])
  assert '以前の版 (パッケージ名 upfview)' in r.stdout and str(old) in r.stdout and 'pip uninstall upfview' in r.stdout
  for mod in ('intentview.upf', 'intentview.sdc'):
    r = run(mod, '--version', path=[str(tmp_path)])
    assert r.returncode==0 and r.stderr.count('以前の版 (パッケージ名 upfview)')==1
  r = run('intentview', 'upf', '--version', path=[str(tmp_path)])
  assert r.stderr.count('以前の版 (パッケージ名 upfview)')==1          # once, also through intentview
