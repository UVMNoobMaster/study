"""In-memory waveform database for pseudo waveforms, and a VCD writer."""

import datetime

from .. import __version__
from ..power.signals import to_wave_name
from ..wave.base import Trace, WaveDB, WaveVar

_TS_UNITS = (('s', 10 ** 15), ('ms', 10 ** 12), ('us', 10 ** 9), ('ns', 10 ** 6), ('ps', 10 ** 3), ('fs', 1))


class PseudoWaveDB( WaveDB ):
  """Waveform built from a pseudo scenario (no simulation).

  ``traces`` maps UPF paths (``u_pmu/cpu_sw_en``) to Trace objects; they are
  published under ``<top>.<dotted path>`` like a simulator dump would be.
  """

  format = 'pseudo'

  def __init__( self, top, fs_per_tick, traces, widths=None, kinds=None, end_time=0 ):
    super().__init__('<pseudo>')
    self.reader = 'upfview pseudo'
    self.top = top
    self.fs_per_tick = fs_per_tick
    self.paths = {}
    self._traces = {}
    widths = widths or {}
    kinds = kinds or {}
    for path, tr in traces.items():
      name = to_wave_name(top, path)
      width = widths.get(path, 1)
      kind = kinds.get(path, 'reg')
      self.vars[name] = WaveVar(name, width, kind)
      self._traces[name] = Trace(name, width, list(tr.times), list(tr.values))
      self.paths[name] = path
      scope = self.scope_of(name)
      while( scope ):
        self.scopes.add(scope)
        scope = self.scope_of(scope)
    last = [tr.times[-1] for tr in self._traces.values() if tr.times]
    self.end_time = max([end_time] + last)

  def load( self, names ):
    return {n: self._traces[n] for n in names if n in self._traces}

  def trace( self, name ):
    return self._traces.get(name)


def _vcd_id( index ):
  out = ''
  while( True ):
    out = chr(33 + index % 94) + out
    index = index // 94
    if( index==0 ):
      return out


def _timescale( fs_per_tick ):
  for unit, scale in _TS_UNITS:
    if( fs_per_tick % scale==0 ):
      n = fs_per_tick // scale
      if( n in (1, 10, 100) ):
        return '%d%s' % (n, unit)
  return '%dfs' % fs_per_tick


def _fmt_value( value, var, ident ):
  if( var.kind=='real' ):
    if( value is None ):
      return 'r0 %s' % ident
    return 'r%.12g %s' % (float(value), ident)
  if( var.width==1 ):
    if( isinstance(value, (int, float)) ):
      return '%d%s' % (int(value) & 1, ident)
    return 'x%s' % ident
  if( isinstance(value, (int, float)) ):
    return 'b%s %s' % (format(int(value), 'b'), ident)
  return 'bx %s' % ident


def write_vcd( db, path, comment='' ):
  """Write a WaveDB (normally a PseudoWaveDB) as an IEEE 1364 VCD file."""
  names = sorted(db.vars)
  ids = {n: _vcd_id(i) for i, n in enumerate(names)}
  lines = ['$date %s $end' % datetime.datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
           '$version upfview %s pseudo waveform $end' % __version__]
  if( comment ):
    lines.append('$comment %s $end' % comment.replace('$end', ''))
  lines.append('$timescale %s $end' % _timescale(db.fs_per_tick))
  tree = {}
  for n in names:
    node = tree
    for part in n.split('.')[:-1]:
      node = node.setdefault(part, {})
    node.setdefault('', []).append(n)

  def emit( node, name ):
    lines.append('$scope module %s $end' % name)
    for n in node.get('', []):
      var = db.vars[n]
      leaf = n.split('.')[-1]
      if( var.kind=='real' ):
        lines.append('$var real 64 %s %s $end' % (ids[n], leaf))
      elif( var.width==1 ):
        lines.append('$var wire 1 %s %s $end' % (ids[n], leaf))
      else:
        lines.append('$var wire %d %s %s [%d:0] $end' % (var.width, ids[n], leaf, var.width - 1))
    for key in sorted(k for k in node if k):
      emit(node[key], key)
    lines.append('$upscope $end')

  for key in sorted(k for k in tree if k):
    emit(tree[key], key)
  lines.append('$enddefinitions $end')
  changes = {}
  for n in names:
    tr = db.load([n]).get(n)
    if( tr is None ):
      continue
    for t, v in zip(tr.times, tr.values):
      changes.setdefault(t, []).append((n, v))
  last = 0
  for t in sorted(changes):
    lines.append('#%d' % t)
    if( t==0 ):
      lines.append('$dumpvars')
    for n, v in changes[t]:
      lines.append(_fmt_value(v, db.vars[n], ids[n]))
    if( t==0 ):
      lines.append('$end')
    last = t
  if( db.end_time>last ):
    lines.append('#%d' % db.end_time)
  with open(path, 'w', encoding='utf-8') as fh:
    fh.write('\n'.join(lines) + '\n')
  return path
