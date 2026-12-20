"""Ideal clock waveforms and launch / capture relationships.

* generated clocks: ``-edges {1 3 5}`` = rise at master edge 1, fall at edge 3,
  next rise at edge 5 (edges are counted from the first rising edge of the
  master); ``-divide_by N`` = edges {1, N+1, 2N+1}; ``-multiply_by M`` = period / M
  with ``-duty_cycle`` (50 %); ``-invert``; ``-edge_shift``; ``-combinational``
* setup relationship: the closest capture edge strictly after each launch edge,
  the smallest over a common period of both clocks
* hold relationship (derived from the setup pair): max of (capture edge before
  the setup capture edge - launch) and (setup capture - next launch edge)
* ``set_multicycle_path N -setup`` moves the capture edge N-1 cycles later
  (``-end``, default) or the launch edge N-1 cycles earlier (``-start``);
  ``-hold M`` moves the launch edge M cycles later (``-start``, default for
  hold) or the capture edge M cycles earlier (``-end``)
"""

import math
from fractions import Fraction

EPS = 1e-9
MAX_WINDOW_PERIODS = 2000


def frac( x ):
  return Fraction(str(round(float(x), 9))).limit_denominator(10 ** 9)


def lcm_period( periods ):
  """Common period of clocks (ns) or None when it is longer than MAX_WINDOW_PERIODS periods."""
  ps = [frac(p) for p in periods if p]
  if( not ps ):
    return None
  num = ps[0].numerator
  den = ps[0].denominator
  for p in ps[1:]:
    num = num * p.numerator // math.gcd(num, p.numerator)
    den = math.gcd(den, p.denominator)
  w = Fraction(num, den)
  if( w>max(ps) * MAX_WINDOW_PERIODS ):
    return None
  return float(w)


def one_period( ck ):
  """[(time, 'rise'|'fall')] of one period starting at the first waveform edge."""
  out = []
  for i, t in enumerate(ck.waveform):
    out.append((t, 'rise' if i%2==0 else 'fall'))
  return out


def edge_times( ck, t0, t1, kind=None ):
  """Edge times of an ideal clock in [t0, t1) (kind rise / fall / None = both), sorted."""
  if( not ck.period or not ck.waveform ):
    return []
  T = ck.period
  base = one_period(ck)
  k0 = int(math.floor((t0 - ck.waveform[0]) / T)) - 1
  out = []
  k = k0
  while( True ):
    off = k * T
    if( off + ck.waveform[0]>=t1 + T ):
      break
    for t, typ in base:
      tt = t + off
      if( t0 - EPS<=tt<t1 - EPS and (kind is None or typ==kind) ):
        out.append((tt, typ) if kind is None else tt)
    k += 1
    if( k - k0>MAX_WINDOW_PERIODS * 4 ):
      break
  return out


def derive( gen, master ):
  """Waveform of a generated clock from its master (sets gen.period / gen.waveform)."""
  if( not master.period or not master.waveform ):
    raise ValueError('master clock %s has no waveform' % master.name)
  T = master.period
  if( gen.combinational or (gen.divide_by==1 and not gen.multiply_by and not gen.edges) ):
    period = T
    wf = list(master.waveform)
  elif( gen.multiply_by ):
    period = T / gen.multiply_by
    duty = (gen.duty_cycle if gen.duty_cycle is not None else 50.0) / 100.0
    r0 = master.waveform[0]
    wf = [r0, r0 + period * duty]
  else:
    edges = gen.edges or [1, gen.divide_by + 1, 2 * gen.divide_by + 1]
    seq = []
    k = 0
    base = one_period(master)
    while( len(seq)<max(edges) ):
      for t, typ in base:
        seq.append(t + k * T)
      k += 1
    times = [seq[e - 1] for e in edges]
    if( gen.edge_shift ):
      if( len(gen.edge_shift)!=len(edges) ):
        raise ValueError('-edge_shift needs one value per edge')
      times = [t + s for t, s in zip(times, gen.edge_shift)]
    period = times[-1] - times[0]
    wf = times[:-1]
    if( gen.duty_cycle is not None and len(wf)==2 ):
      wf = [wf[0], wf[0] + period * gen.duty_cycle / 100.0]
  if( period<=0 ):
    raise ValueError('derived period is not positive')
  if( gen.invert ):
    if( len(wf)==2 ):
      wf = [wf[1], wf[0] + period]
    else:
      wf = wf[1:] + [wf[0] + period]
  gen.period = period
  gen.waveform = wf


def _edges_ext( ck, kind, t0, t1 ):
  return edge_times(ck, t0, t1, kind)


def relationship( lck, ledge, cck, cedge, setup_mult=1, setup_start=False, hold_mult=0, hold_end=False ):
  """Setup / hold relationship (ns) between two ideal clocks.

  Returns dict(setup, hold, launch, capture, hold_launch, hold_capture, window) or None.
  """
  if( not lck.period or not cck.period ):
    return None
  w = lcm_period([lck.period, cck.period])
  approx = w is None
  if( approx ):
    w = max(lck.period, cck.period) * 50
  n = int(max(setup_mult, 1)) + int(max(hold_mult, 0)) + 3
  L = _edges_ext(lck, ledge, -n * lck.period, w + n * lck.period)
  C = _edges_ext(cck, cedge, -n * cck.period, w + (n + 2) * cck.period)
  if( not L or not C ):
    return None
  best = None
  for i, l in enumerate(L):
    if( l<0 - EPS or l>=w - EPS ):
      continue
    j = _first_after(C, l)
    if( j is None ):
      continue
    rel = C[j] - l
    if( best is None or rel<best[0] - EPS ):
      best = (rel, i, j)
  if( best is None ):
    return None
  _, i, j = best
  sm = int(max(setup_mult, 1))
  if( setup_start ):
    i = i - (sm - 1)
  else:
    j = j + (sm - 1)
  if( i<1 or j<1 or j + 1>=len(C) or i + 2 + hold_mult>=len(L) ):
    return None
  launch = L[i]
  capture = C[j]
  setup = capture - launch
  hm = int(max(hold_mult, 0))
  if( hold_end ):
    c_prev = C[max(j - 1 - hm, 0)]
    c_same = C[max(j - hm, 0)]
    h1 = c_prev - launch
    h2 = c_same - L[i + 1]
    hold_pair = (launch, c_prev) if h1>=h2 else (L[i + 1], c_same)
  else:
    h1 = C[j - 1] - L[i + hm]
    h2 = capture - L[i + 1 + hm]
    hold_pair = (L[i + hm], C[j - 1]) if h1>=h2 else (L[i + 1 + hm], capture)
  hold = max(h1, h2)
  return {'setup': _r(setup), 'hold': _r(hold), 'launch': _r(launch), 'capture': _r(capture),
          'hold_launch': _r(hold_pair[0]), 'hold_capture': _r(hold_pair[1]), 'window': _r(w), 'approx': approx}


def _first_after( seq, t ):
  lo, hi = 0, len(seq)
  while( lo<hi ):
    mid = (lo + hi) // 2
    if( seq[mid]<=t + EPS ):
      lo = mid + 1
    else:
      hi = mid
  return lo if lo<len(seq) else None


def _r( x ):
  return round(x, 6)


def fmt_ns( x ):
  if( x is None ):
    return '-'
  return ('%.3f' % x).rstrip('0').rstrip('.') + ' ns'
