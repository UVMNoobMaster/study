"""Common waveform database interface.

Values are normalised to:
* int   : known value of a bit or vector
* None  : X / Z / unknown (any unknown bit makes the whole vector None)
* float : real variables
* str   : string variables
"""

import bisect
import re
from dataclasses import dataclass
from typing import Optional

_UNITS_FS = {'s': 10 ** 15, 'ms': 10 ** 12, 'us': 10 ** 9, 'ns': 10 ** 6, 'ps': 10 ** 3, 'fs': 1}


def timescale_to_fs( text ):
  """'1ps' / '10 ns' / ('1', 'ps') -> femtoseconds per tick."""
  m = re.match(r'\s*(\d+)\s*([a-zA-Z]+)\s*$', text)
  if( not m ):
    return 1000
  return int(m.group(1)) * _UNITS_FS.get(m.group(2).lower(), 1000)


def format_time( ticks, fs_per_tick, digits=3 ):
  """Human readable time for a tick count ('1.235 us')."""
  if( ticks is None ):
    return '-'
  if( ticks==0 ):
    return '0 ns'
  fs = ticks * fs_per_tick
  for unit, scale in (('s', 10 ** 15), ('ms', 10 ** 12), ('us', 10 ** 9), ('ns', 10 ** 6), ('ps', 10 ** 3)):
    if( abs(fs)>=scale ):
      num = ('%.*f' % (digits, fs / scale))
      if( '.' in num ):
        num = num.rstrip('0').rstrip('.')
      return '%s %s' % (num, unit)
  return '%d fs' % fs


def normalize_value( raw ):
  """Convert a raw dump value (VCD text or pywellen value) to int/None/float/str."""
  if( raw is None ):
    return None
  if( isinstance(raw, bool) ):
    return int(raw)
  if( isinstance(raw, (int, float)) ):
    return raw
  s = str(raw).strip()
  if( s=='' ):
    return None
  low = s.lower()
  if( low[0] in 'br' and len(s)>1 ):
    body = s[1:]
    if( low[0]=='r' ):
      try:
        return float(body)
      except ValueError:
        return None
    s = body
    low = s.lower()
  if( re.fullmatch(r'[01]+', s) ):
    return int(s, 2)
  if( re.fullmatch(r'[01xzuwlh\-]+', low) ):
    return None
  try:
    return int(s)
  except ValueError:
    return s


@dataclass
class WaveVar:
  name: str
  width: int = 1
  kind: str = ''
  direction: str = ''
  msb: Optional[int] = None
  lsb: Optional[int] = None
  handle: object = None


class Trace:
  """Value changes of one variable: sorted times and values."""

  def __init__( self, name, width=1, times=None, values=None ):
    self.name = name
    self.width = width
    self.times = times if times is not None else []
    self.values = values if values is not None else []

  def append( self, t, v ):
    if( self.times and self.times[-1]==t ):
      self.values[-1] = v
      return
    if( self.values and self.values[-1]==v and type(self.values[-1]) is type(v) ):
      return
    self.times.append(t)
    self.values.append(v)

  def value_at( self, t ):
    i = bisect.bisect_right(self.times, t) - 1
    if( i<0 ):
      return None
    return self.values[i]

  def bit( self, index ):
    """Trace of a single bit (index relative to lsb 0)."""
    out = Trace('%s[%d]' % (self.name, index), 1)
    for t, v in zip(self.times, self.values):
      if( isinstance(v, int) ):
        out.append(t, (v >> index) & 1)
      else:
        out.append(t, None)
    return out

  def __len__( self ):
    return len(self.times)


class WaveDB:
  """Abstract waveform database."""

  format = '?'

  def __init__( self, path ):
    self.path = path
    self.fs_per_tick = 1000
    self.end_time = 0
    self.vars = {}
    self.scopes = set()
    self.reader = ''
    self.warnings = []          # messages of the converter (Cadence databases)
    self.converted = None       # cadence.Conversion when the dump was converted to VCD first

  def load( self, names ):
    raise NotImplementedError

  def scope_of( self, name ):
    return name.rsplit('.', 1)[0] if '.' in name else ''

  def children( self, scope ):
    prefix = scope + '.' if scope else ''
    out = set()
    for s in self.scopes:
      if( s.startswith(prefix) ):
        rest = s[len(prefix):]
        if( rest and '.' not in rest ):
          out.add(rest)
    return sorted(out)
