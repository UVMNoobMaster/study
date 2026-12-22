"""Design Intent Viewer: view design-intent files with the RTL and OSS waveforms (VCD / FST).

Two viewers share the RTL reader, the waveform readers, the schematic, the timeline and the
statement-status display:

  intentview.upf   UPF Power Viewer (command upfview): power intent, IEEE 1801 UPF
  intentview.sdc   SDC Viewer (command sdcview): timing constraints, SDC

The command intentview starts either of them (intentview upf ... / intentview sdc ...).
"""

__version__ = '1.3.1'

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
