"""Waveform readers for OSS dump formats (VCD, FST, GHW).

open_wave() picks the reader:
* pywellen (if installed) : VCD / FST / GHW, fast
* pure Python             : VCD
* fst2vcd (GTKWave tool)  : FST converted to a temporary VCD
"""

import os
import shutil
import subprocess
import tempfile

from .base import Trace, WaveDB, WaveVar, format_time, normalize_value, timescale_to_fs  # noqa: F401
from .vcd import VcdDB
from . import wellen


def _fst_to_vcd( path ):
  tool = shutil.which('fst2vcd')
  if( tool is None ):
    raise RuntimeError('reading FST needs pywellen (pip install pywellen) or GTKWave fst2vcd on PATH')
  fd, tmp = tempfile.mkstemp(suffix='.vcd', prefix='upfview_')
  os.close(fd)
  subprocess.run([tool, '-f', path, '-o', tmp], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
  return tmp


def open_wave( path, reader='auto' ):
  """Open a waveform dump; reader = auto | wellen | python."""
  ext = os.path.splitext(path)[1].lower()
  if( reader in ('auto', 'wellen') and wellen.available() ):
    try:
      db = wellen.WellenDB(path)
    except Exception:
      if( reader=='wellen' ):
        raise
    else:
      if( ext=='.vcd' ):
        probe = VcdDB.__new__(VcdDB)
        probe.src_path = path
        probe._body_offset = 0
        probe.end_time = 0
        db.end_time = max(db.end_time, probe.scan_end_time())
      else:
        db.probe_end_time()
      return db
  if( ext in ('.fst', '.ghw') ):
    if( ext=='.ghw' ):
      raise RuntimeError('reading GHW needs pywellen (pip install pywellen)')
    tmp = _fst_to_vcd(path)
    db = VcdDB(tmp)
    db.path = path
    db.format = 'FST'
    db.reader = 'fst2vcd+python'
    db.scan_end_time()
    return db
  db = VcdDB(path)
  db.scan_end_time()
  return db
