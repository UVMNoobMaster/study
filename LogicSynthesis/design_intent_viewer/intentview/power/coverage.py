"""Power state / transition coverage.

Works on any analysis (real waveform or pseudo waveform): for every PST and
every object with ``add_power_state`` states it counts how often each defined
state was entered, the first time and the total time spent in it, and which
state-to-state transitions occurred.  Transitions declared with
``describe_state_transition`` / ``add_state_transition`` are matched by name,
so declared-but-never-exercised transitions show up with a count of 0.
"""

from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Optional

SKIP = (None, 'UNKNOWN', 'ILLEGAL', '-', 'UNDETERMINED', 'NO_SIGNAL')


@dataclass
class StateCov:
  kind: str             # 'PST' | 'power state'
  obj: str
  state: str
  defined: bool = True
  hits: int = 0
  first: Optional[int] = None
  dwell: int = 0


@dataclass
class TransitionCov:
  obj: str
  frm: str
  to: str
  count: int = 0
  first: Optional[int] = None
  rules: list = field(default_factory=list)   # names of matching declared transitions
  legal: Optional[bool] = None                # None = not declared


def _names( v ):
  if( not isinstance(v, str) or v in SKIP ):
    return None
  return frozenset(x for x in v.split('|') if x)


def known_sequence( tk ):
  """[(time, frozenset(state names))] with unknown / illegal values skipped."""
  seq = []
  for t, v in zip(tk.times, tk.values):
    names = _names(v)
    if( not names ):
      continue
    if( seq and seq[-1][1]==names ):
      continue
    seq.append((t, names))
  return seq


def state_changes( tk ):
  """[(time, from_state, to_state)] between consecutive known values."""
  seq = known_sequence(tk)
  out = []
  for (_, a), (t1, b) in zip(seq, seq[1:]):
    for x in sorted(a - b):
      for y in sorted(b - a):
        out.append((t1, x, y))
  return out


def state_objects( pi, analysis ):
  """[(kind, object, track key, defined state names)]."""
  out = []
  for pst in pi.psts.values():
    out.append(('PST', pst.name, 'pst:' + pst.name, list(pst.states.keys())))
  defs = OrderedDict()
  for ps in pi.power_states:
    defs.setdefault(ps.obj, []).append(ps.name)
  for obj, names in defs.items():
    out.append(('power state', obj, 'pstate:' + obj, names))
  return out


def power_state_coverage( pi, analysis ):
  """Return (state rows, transition rows)."""
  states = []
  trans = []
  if( analysis is None ):
    return states, trans
  end = analysis.end_time
  rules = OrderedDict()
  for tr in getattr(pi, 'transitions', []):
    rules.setdefault(tr.obj, []).append(tr)
  for kind, obj, key, defined in state_objects(pi, analysis):
    tk = analysis.tracks.get(key)
    rows = OrderedDict((s, StateCov(kind, obj, s)) for s in defined)
    if( tk is not None ):
      prev = frozenset()
      for t0, t1, v in tk.intervals(end):
        names = _names(v) or frozenset()
        for n in names:
          if( n not in rows ):
            rows[n] = StateCov(kind, obj, n, defined=False)
          row = rows[n]
          if( n not in prev ):
            row.hits += 1
            if( row.first is None ):
              row.first = t0
          row.dwell += max(0, t1 - t0)
        prev = names
    states.extend(rows.values())
    tmap = OrderedDict()
    if( tk is not None ):
      for t, a, b in state_changes(tk):
        row = tmap.get((a, b))
        if( row is None ):
          row = tmap[(a, b)] = TransitionCov(obj, a, b)
        row.count += 1
        if( row.first is None ):
          row.first = t
    for r in rules.get(obj, []):
      for f, t in r.pairs:
        if( '*' in (f, t) ):
          continue
        if( (f, t) not in tmap ):
          tmap[(f, t)] = TransitionCov(obj, f, t)
    for (a, b), row in tmap.items():
      for r in rules.get(obj, []):
        if( r.matches(a, b) ):
          row.rules.append(r.name)
          row.legal = r.legal if row.legal is None else (row.legal and r.legal)
    trans.extend(tmap.values())
  return states, trans


def coverage_summary( states, trans ):
  """Short text: 'PST_LP_DEMO 3/3, PD_CPU 3/3, transitions 6'."""
  per = OrderedDict()
  for s in states:
    if( not s.defined ):
      continue
    hit, tot = per.get(s.obj, (0, 0))
    per[s.obj] = (hit + (1 if s.hits else 0), tot + 1)
  parts = ['%s %d/%d' % (obj.split('/')[-1], h, n) for obj, (h, n) in per.items()]
  seen = sum(1 for t in trans if t.count)
  parts.append('transitions %d' % seen)
  return ', '.join(parts)
