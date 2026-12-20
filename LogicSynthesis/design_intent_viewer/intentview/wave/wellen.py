"""pywellen adapter (fast Rust reader for VCD / FST / GHW)."""

from .base import Trace, WaveDB, WaveVar, normalize_value

_UNIT_FS = {'fs': 1, 'ps': 10 ** 3, 'ns': 10 ** 6, 'us': 10 ** 9, 'ms': 10 ** 12, 's': 10 ** 15}


def available():
  try:
    import pywellen  # noqa: F401
    return True
  except ImportError:
    return False


def _get( obj, attr ):
  value = getattr(obj, attr, None)
  if( callable(value) ):
    try:
      return value()
    except TypeError:
      return None
  return value


class WellenDB( WaveDB ):

  def __init__( self, path ):
    super().__init__(path)
    import pywellen
    self.reader = 'pywellen'
    self._wave = pywellen.Waveform(path)
    self.format = str(_get(self._wave, 'file_format') or 'wave').upper()
    ts = _get(self._wave, 'timescale')
    if( ts is not None ):
      factor = int(_get(ts, 'factor') or 1)
      unit = str(_get(ts, 'unit') or 'ps').split('.')[-1].lower()
      self.fs_per_tick = factor * _UNIT_FS.get(unit, 1000)
    for scope in _get(self._wave, 'all_scopes') or []:
      name = _get(scope, 'full_name')
      if( name ):
        self.scopes.add(str(name))
    for var in _get(self._wave, 'all_vars') or []:
      name = str(_get(var, 'full_name'))
      width = int(_get(var, 'bitwidth') or 1)
      direction = str(_get(var, 'direction') or '').lower()
      if( direction=='unknown' ):
        direction = ''
      kind = str(_get(var, 'var_type') or '')
      if( name not in self.vars ):
        self.vars[name] = WaveVar(name, width, kind, direction, None, None, var)

  def probe_end_time( self, limit=40 ):
    """Estimate the dump end from a few variables (clocks first)."""
    names = sorted(self.vars, key=lambda n: (0 if 'clk' in n.lower() or 'clock' in n.lower() else 1, n.count('.')))
    self.load(names[:limit])
    return self.end_time

  def load( self, names ):
    traces = {}
    end = self.end_time
    for name in names:
      var = self.vars.get(name)
      if( var is None ):
        continue
      tr = Trace(name, var.width)
      signal = _get(var.handle, 'signal')
      if( signal is None ):
        continue
      for t, v in signal:
        tr.append(int(t), normalize_value(v))
        if( t>end ):
          end = int(t)
      traces[name] = tr
    self.end_time = end
    return traces
