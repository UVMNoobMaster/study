"""Python 3.6 compatibility: no API of Python 3.7+ in the package, the packaging metadata for Python 3.6, and UTF-8
output when the locale is ASCII (LANG=C on Python 3.6).

The whole test suite is also run with Python 3.6.8 + PySide6 6.3.2 (see README.md, chapter 3)."""

import ast
import configparser
import io
import os
import re
import sys

from conftest import ROOT

PKG = os.path.join(ROOT, 'intentview')
# (pattern, why it does not work on Python 3.6)
NEWER = [
  (r'capture_output\s*=', 'subprocess.run(capture_output=) is Python 3.7+'),
  (r'\btext\s*=\s*True', 'subprocess text= is Python 3.7+'),
  (r'from __future__ import annotations', 'Python 3.7+'),
  (r'\.reconfigure\(', 'TextIOWrapper.reconfigure is Python 3.7+ (only allowed with a hasattr check)'),
  (r'\.removeprefix\(|\.removesuffix\(', 'Python 3.9+'),
  (r'@functools\.lru_cache\s*$|@lru_cache\s*$', 'lru_cache without () is Python 3.8+'),
  (r'\bimportlib\.metadata\b|\bimportlib\.resources\b', 'Python 3.7+ / 3.8+'),
  (r'\bfromisoformat\(|\.isascii\(|time_ns\(', 'Python 3.7+'),
]


def _sources():
  for root, dirs, files in os.walk(PKG):
    dirs[:] = [d for d in dirs if d!='__pycache__']
    for f in files:
      if( f.endswith('.py') ):
        yield os.path.join(root, f)


def test_no_python37_api_in_the_package():
  bad = []
  for path in _sources():
    with open(path, encoding='utf-8') as fh:
      lines = fh.read().split('\n')
    for no, line in enumerate(lines, 1):
      code = line.split('#', 1)[0] if '#' in line and "'" not in line and '"' not in line else line
      for pat, why in NEWER:
        guarded = 'reconfigure' in pat and 'hasattr' in ' '.join(lines[max(0, no - 3):no])
        if( re.search(pat, code) and not guarded ):
          bad.append('%s:%d: %s (%s)' % (os.path.relpath(path, ROOT), no, line.strip(), why))
  assert bad==[], '\n'.join(bad)


def test_no_python37_syntax_in_the_package():
  """Syntax that Python 3.6 cannot parse (checked with the AST of the running Python)."""
  bad = []
  for path in _sources():
    with open(path, encoding='utf-8') as fh:
      tree = ast.parse(fh.read(), filename=path)
    for node in ast.walk(tree):
      why = ''
      if( hasattr(ast, 'NamedExpr') and isinstance(node, ast.NamedExpr) ):
        why = 'assignment expression (Python 3.8+)'
      elif( hasattr(ast, 'Match') and isinstance(node, ast.Match) ):
        why = 'match statement (Python 3.10+)'
      elif( isinstance(node, ast.arguments) and getattr(node, 'posonlyargs', None) ):
        why = 'positional-only parameters (Python 3.8+)'
      elif( isinstance(node, ast.ImportFrom) ):
        future_annotations = node.module=='__future__' and any(a.name=='annotations' for a in node.names)
        if( future_annotations ):
          why = 'from __future__ import annotations (Python 3.7+)'
      if( why ):
        bad.append('%s:%d: %s' % (os.path.relpath(path, ROOT), getattr(node, 'lineno', 0), why))
  assert bad==[], '\n'.join(bad)


def test_packaging_metadata_supports_python36():
  cp = configparser.ConfigParser()
  cp.read(os.path.join(ROOT, 'setup.cfg'), encoding='utf-8')
  import intentview
  assert cp['metadata']['version']==intentview.__version__
  assert cp['options']['python_requires'].strip()=='>=3.6'
  assert 'dataclasses; python_version < "3.7"' in cp['options']['install_requires']
  gui = cp['options.extras_require']['gui']
  assert 'PySide6-Essentials>=6.3,<6.4; python_version < "3.7"' in gui
  assert 'python_version >= "3.8"' in cp['options.extras_require']['fast']
  with open(os.path.join(ROOT, 'pyproject.toml'), encoding='utf-8') as fh:
    pp = fh.read()
  assert 'setuptools>=40.8.0' in pp and '[project]' not in pp     # setuptools 59.6 (last for 3.6) must build it
  assert os.path.exists(os.path.join(ROOT, 'setup.py'))              # for pip without PEP 517 / PEP 660


def test_output_is_utf8_with_an_ascii_locale():
  from intentview import ensure_utf8_stdio
  raw = io.BytesIO()
  ascii_out = io.TextIOWrapper(raw, encoding='ascii', errors='strict', line_buffering=True)
  saved = sys.stdout
  sys.stdout = ascii_out
  try:
    ensure_utf8_stdio()
    print('値の決め方 = 3.3 ns')
    sys.stdout.flush()
  finally:
    replaced = sys.stdout
    sys.stdout = saved
  assert raw.getvalue().decode('utf-8').strip()=='値の決め方 = 3.3 ns'
  assert replaced.encoding.lower().replace('-', '')=='utf8'
