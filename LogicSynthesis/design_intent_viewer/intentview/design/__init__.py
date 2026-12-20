"""RTL loading: pyslang (full SystemVerilog) or the built-in parser."""

import os

from .model import Conn, DesignDB, InstNode, PortInfo, parse_filelist  # noqa: F401
from . import slang_loader
from .verilog import load_builtin


def load_design( files=None, filelists=None, top=None, defines=None, incdirs=None, backend='auto' ):
  """Load and elaborate RTL.

  files     : list of Verilog/SV source files
  filelists : list of .f files (simulator style)
  backend   : auto | slang | builtin
  """
  files = list(files or [])
  defines = dict(defines or {})
  incdirs = list(incdirs or [])
  all_files = list(files)
  for fl in filelists or []:
    f2, i2, d2, t2 = parse_filelist(fl)
    all_files.extend(f2)
    incdirs.extend(i2)
    defines.update(d2)
    top = top or t2
  missing = [f for f in all_files if not os.path.isfile(f)]
  use_slang = backend=='slang' or (backend=='auto' and slang_loader.available())
  db = None
  if( use_slang ):
    try:
      db = slang_loader.load_slang([f for f in all_files if os.path.isfile(f)], top, defines, incdirs)
    except Exception as exc:
      if( backend=='slang' ):
        raise
      db = None
      fallback_msg = 'pyslang failed (%s); using the built-in parser' % exc
    else:
      fallback_msg = ''
    if( db is not None and db.top is None and backend=='auto' ):
      fallback_msg = 'pyslang found no top; using the built-in parser'
      db = None
  if( db is None ):
    db = load_builtin([f for f in all_files if os.path.isfile(f)], top, defines, incdirs)
    if( use_slang and fallback_msg ):
      db.messages.insert(0, fallback_msg)
  for f in missing:
    db.messages.append('file not found: %s' % f)
  db.files = all_files
  return db
