"""Streaming VCD reader (IEEE 1364 value change dump), pure Python.

The header is parsed once; value changes are loaded only for the requested
variables, so large dumps can be used when only power control signals are
needed.
"""

import re

from .base import Trace, WaveDB, WaveVar, normalize_value, timescale_to_fs

_RANGE_RE = re.compile(r'^\[(-?\d+)(?::(-?\d+))?\]$')
_REF_RANGE_RE = re.compile(r'^(.*?)(\[(-?\d+)(?::(-?\d+))?\])$')


class VcdDB( WaveDB ):

  format = 'VCD'

  def __init__( self, path ):
    super().__init__(path)
    self.src_path = path
    self.reader = 'python-vcd'
    self._id_vars = {}
    self._body_offset = 0
    self._parse_header()

  def _parse_header( self ):
    scope = []
    with open(self.src_path, 'r', encoding='utf-8', errors='replace') as fh:
      buf = []
      while( True ):
        line = fh.readline()
        if( line=='' ):
          break
        buf.extend(line.split())
        while( '$end' in buf ):
          k = buf.index('$end')
          cmd = buf[:k]
          buf = buf[k + 1:]
          if( not cmd ):
            continue
          kw = cmd[0]
          if( kw=='$timescale' ):
            self.fs_per_tick = timescale_to_fs(' '.join(cmd[1:]).replace(' ', ''))
          elif( kw=='$scope' ):
            scope.append(cmd[2] if len(cmd)>2 else cmd[-1])
            self.scopes.add('.'.join(scope))
          elif( kw=='$upscope' ):
            if( scope ):
              scope.pop()
          elif( kw=='$var' and len(cmd)>=5 ):
            self._add_var(scope, cmd)
          elif( kw=='$enddefinitions' ):
            self._body_offset = fh.tell()
            return
      self._body_offset = fh.tell()

  def _add_var( self, scope, cmd ):
    kind = cmd[1]
    try:
      width = int(cmd[2])
    except ValueError:
      width = 1
    ident = cmd[3]
    ref = cmd[4]
    msb = None
    lsb = None
    if( len(cmd)>5 ):
      m = _RANGE_RE.match(cmd[5])
      if( m ):
        msb = int(m.group(1))
        lsb = int(m.group(2)) if m.group(2) is not None else msb
    else:
      m = _REF_RANGE_RE.match(ref)
      if( m and (m.group(4) is not None or width>1) ):
        ref = m.group(1)
        msb = int(m.group(3))
        lsb = int(m.group(4)) if m.group(4) is not None else msb
    name = '.'.join(scope + [ref])
    if( name in self.vars ):
      return
    self.vars[name] = WaveVar(name, width, kind, '', msb, lsb, ident)
    self._id_vars.setdefault(ident, []).append(name)

  def load( self, names ):
    wanted = {}
    traces = {}
    for name in names:
      var = self.vars.get(name)
      if( var is None ):
        continue
      tr = Trace(name, var.width)
      traces[name] = tr
      wanted.setdefault(var.handle, []).append(tr)
    if( not wanted ):
      return traces
    t = 0
    end = 0
    pending_vec = None
    with open(self.src_path, 'r', encoding='utf-8', errors='replace') as fh:
      fh.seek(self._body_offset)
      in_comment = False
      for line in fh:
        for tok in line.split():
          if( in_comment ):
            if( tok=='$end' ):
              in_comment = False
            continue
          if( pending_vec is not None ):
            lst = wanted.get(tok)
            if( lst ):
              v = normalize_value(pending_vec)
              for tr in lst:
                tr.append(t, v)
            pending_vec = None
            continue
          c = tok[0]
          if( c=='#' ):
            try:
              t = int(tok[1:])
            except ValueError:
              continue
            if( t>end ):
              end = t
          elif( c in '01xzXZuUwWlLhH-' and len(tok)>1 ):
            lst = wanted.get(tok[1:])
            if( lst ):
              v = None if c not in '01' else int(c)
              for tr in lst:
                tr.append(t, v)
          elif( c in 'bBrRsS' ):
            if( len(tok)>1 ):
              pending_vec = tok if c not in 'sS' else 's' + tok[1:]
          elif( c=='$' ):
            if( tok=='$comment' ):
              in_comment = True
            elif( tok=='$dumpoff' ):
              for lst in wanted.values():
                for tr in lst:
                  tr.append(t, None)
    self.end_time = max(end, self.end_time)
    return traces

  def scan_end_time( self ):
    """Find the last timestamp (cheap tail scan)."""
    last = 0
    with open(self.src_path, 'rb') as fh:
      fh.seek(0, 2)
      size = fh.tell()
      fh.seek(max(self._body_offset, size - 65536))
      data = fh.read().decode('utf-8', 'replace')
    for m in re.finditer(r'(?m)^#(\d+)', data):
      last = max(last, int(m.group(1)))
    self.end_time = max(self.end_time, last)
    return self.end_time
