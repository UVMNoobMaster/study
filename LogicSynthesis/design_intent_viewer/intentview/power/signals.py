"""Mapping of UPF logic references to waveform variables.

UPF refers to control nets relative to the design top with '/' separators
(``u_pmu/isolate_CPU_CORE``).  In the dump the same net is
``tb_lp_demo.u_lp_demo.u_pmu.isolate_CPU_CORE`` (or ``TOP.tb_lp_demo...`` for
Verilator).  The wave scope that corresponds to the UPF design top is
detected automatically by counting how many references resolve under each
scope; it can also be given explicitly, and single references can be
overridden.
"""

import re

_BIT_RE = re.compile(r'^(.*?)\[(\d+)\]$')


def split_bit( path ):
  m = _BIT_RE.match(path)
  if( m ):
    return m.group(1), int(m.group(2))
  return path, None


def to_wave_name( scope, path ):
  dotted = path.replace('/', '.')
  if( scope ):
    return scope + '.' + dotted
  return dotted


class SignalResolver:

  def __init__( self, wave, refs, wave_top=None, overrides=None ):
    self.wave = wave
    self.overrides = dict(overrides or {})
    self.refs = list(refs)
    if( wave_top is None or wave_top=='auto' ):
      self.top, self.top_score = self.detect_top(self.refs)
      self.top_auto = True
    else:
      self.top = wave_top
      self.top_score = self._score(wave_top, self.refs)
      self.top_auto = False

  def _score( self, scope, refs ):
    score = 0
    for r in refs:
      base, _ = split_bit(r)
      if( to_wave_name(scope, base) in self.wave.vars ):
        score += 1
    return score

  def detect_top( self, refs ):
    if( self.wave is None ):
      return '', 0
    best = ('', self._score('', refs))
    for scope in sorted(self.wave.scopes, key=lambda s: (s.count('.'), s)):
      score = self._score(scope, refs)
      if( score>best[1] ):
        best = (scope, score)
    return best

  def candidates( self ):
    """Scopes ranked by how many references resolve (for the GUI)."""
    out = []
    if( self.wave is None ):
      return out
    for scope in sorted(self.wave.scopes):
      score = self._score(scope, self.refs)
      if( score>0 ):
        out.append((scope, score))
    out.sort(key=lambda x: (-x[1], x[0].count('.')))
    return out

  def resolve( self, path ):
    """UPF path -> (wave variable name, bit index or None) or (None, None)."""
    if( self.wave is None ):
      return None, None
    if( path in self.overrides ):
      name, bit = split_bit(self.overrides[path])
      if( name in self.wave.vars ):
        return name, bit
      if( self.overrides[path] in self.wave.vars ):
        return self.overrides[path], None
      return None, None
    base, bit = split_bit(path)
    if( '/' not in path and path in self.wave.vars ):
      return path, None
    if( '/' not in base and base in self.wave.vars and '.' in base ):
      return base, bit
    full = to_wave_name(self.top, base)
    if( full in self.wave.vars ):
      return full, bit
    if( bit is not None ):
      whole = to_wave_name(self.top, path)
      if( whole in self.wave.vars ):
        return whole, None
    lower = full.lower()
    for name in self.wave.vars:
      if( name.lower()==lower ):
        return name, bit
    suffix = '.' + base.replace('/', '.')
    hits = [n for n in self.wave.vars if n.endswith(suffix) and n.startswith(self.top)]
    if( not hits ):
      hits = [n for n in self.wave.vars if n.endswith(suffix)]
    if( len(hits)==1 ):
      return hits[0], bit
    return None, None
