"""Waveform readers for OSS dump formats (VCD, FST, GHW) and Cadence databases (SHM, VWDB).

open_wave() picks the reader:
* pywellen (if installed) : VCD / FST / GHW, fast
* pure Python             : VCD
* fst2vcd (GTKWave tool)  : FST converted to a temporary VCD
* Cadence SHM / VWDB      : converted to VCD by simvisdbutil / vwdb2vcd of the Cadence installation (cadence.py),
                            then read as VCD
"""

import os
import shutil
import subprocess
import tempfile

from .base import Trace, WaveDB, WaveVar, format_time, normalize_value, timescale_to_fs  # noqa: F401
from .vcd import VcdDB
from . import cadence, wellen


def _fst_to_vcd( path ):
  tool = shutil.which('fst2vcd')
  if( tool is None ):
    raise RuntimeError('reading FST needs pywellen (pip install pywellen) or GTKWave fst2vcd on PATH')
  fd, tmp = tempfile.mkstemp(suffix='.vcd', prefix='upfview_')
  os.close(fd)
  subprocess.run([tool, '-f', path, '-o', tmp], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
  return tmp


def open_wave( path, reader='auto', progress=None, convert=None ):
  """Open a waveform dump; reader = auto | wellen | python.

  Cadence SHM / VWDB databases are converted to VCD first (convert: the "wave_convert" settings, see cadence.py);
  the returned database keeps the original path, format SHM / VWDB, and .converted (cadence.Conversion)."""
  kind, db = cadence.detect(path)
  if( kind is not None ):
    conv = cadence.to_vcd(kind, db, convert, progress)
    wdb = _open_dump(conv.vcd, reader)
    wdb.path = path
    wdb.format = kind
    wdb.reader = '%s + %s' % (os.path.basename(conv.tool), wdb.reader)
    wdb.converted = conv
    wdb.warnings = list(conv.warnings)
    return wdb
  if( os.path.isdir(path) ):
    raise RuntimeError('%s is a folder, not a waveform dump (VCD / FST / GHW, Cadence .shm / .vwdb)' % path)
  return _open_dump(path, reader)


def _open_dump( path, reader ):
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
