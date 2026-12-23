"""Design Intent Viewer: view design-intent files with the RTL and OSS waveforms (VCD / FST).

Two viewers share the RTL reader, the waveform readers, the schematic, the timeline and the
statement-status display:

  intentview.upf   UPF Power Viewer (command upfview): power intent, IEEE 1801 UPF
  intentview.sdc   SDC Viewer (command sdcview): timing constraints, SDC

The command intentview starts either of them (intentview upf ... / intentview sdc ...).
"""

__version__ = '1.5.0'

import codecs
import io
import sys

if( sys.version_info<(3, 6) ):
  raise ImportError('intentview needs Python 3.6 or later (this is Python %d.%d)' % sys.version_info[:2])
if( sys.version_info<(3, 7) ):
  try:
    import dataclasses  # noqa: F401  (standard library from Python 3.7)
  except ImportError:
    raise ImportError('Python 3.6 needs the dataclasses backport: python3.6 -m pip install --user dataclasses')


def _is_ascii( encoding ):
  try:
    return codecs.lookup(encoding or 'ascii').name=='ascii'
  except LookupError:
    return False


def ensure_utf8_stdio():
  """Make print() of Japanese text safe on Python 3.6 with an ASCII locale (LANG=C / POSIX): Python 3.7 and later
  switch to UTF-8 there by themselves (PEP 538 / PEP 540).  Other encodings (UTF-8, EUC-JP, CP932) are kept."""
  for name in ('stdout', 'stderr'):
    stream = getattr(sys, name, None)
    keep = stream is None or not hasattr(stream, 'buffer') or not _is_ascii(getattr(stream, 'encoding', None))
    if( keep ):
      continue
    if( hasattr(stream, 'reconfigure') ):
      stream.reconfigure(encoding='utf-8', errors='replace')
    else:
      setattr(sys, name, io.TextIOWrapper(stream.buffer, encoding='utf-8', errors='replace', line_buffering=True))


def package_dir():
  """The folder this package is loaded from (to see which copy a command starts)."""
  import os
  return os.path.dirname(os.path.abspath(__file__))


def old_install_note():
  """A note when the version from before the rename (Python package upfview, window "UPF Power Viewer 1.0.0" with
  an English menu) can still be imported by this Python: its commands upfview / sdcview may start that old
  version instead of this one.  None when it is not there."""
  try:
    import importlib.util
    spec = importlib.util.find_spec('upfview')
  except( ImportError, ValueError ):
    return None
  if( spec is None ):
    return None
  where = spec.origin or ', '.join(spec.submodule_search_locations or []) or '?'
  return ('注意: 以前の版 (パッケージ名 upfview) も入っています: %s\n'
          '  コマンド upfview / sdcview がその古い版を起動することがあります (画面のタイトルの版数が %s 以外)。\n'
          '  pip uninstall upfview で外してから、design_intent_viewer フォルダで pip install -e ".[all]" を実行して'
          'ください。' % (where, __version__))


def print_old_install_note():
  note = old_install_note()
  if( note ):
    print(note, file=sys.stderr)
