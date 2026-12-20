"""Time-domain power analysis.

Sweeps all value changes of the UPF control signals in time order and
derives, at every change:

* power switch state        (on/off/partial state functions of IEEE 1801)
* supply group state        (switch output or always-on source)
* power domain state        ON / OFF / RAMP_UP / RAMP_DOWN / PARTIAL / UNKNOWN
* isolation enable state    ACTIVE / INACTIVE / UNKNOWN
* retention save / restore  ACTIVE / INACTIVE / UNKNOWN
* PST state                 matching add_pst_state names or ILLEGAL
* add_power_state states    active state names per object

and reports power-sequence violations (isolation released while a domain
is off, save/restore while off, illegal PST state, X on controls, ...).
"""

import bisect
from collections import OrderedDict
from dataclasses import dataclass, field

from ..upf.builder import join_path
from .expr import LOGIC, NAME, STATE, SUPPLY, ExprError, compile_expr
from .signals import SignalResolver, split_bit

ON = 'ON'
OFF = 'OFF'
RAMP_UP = 'RAMP_UP'
RAMP_DOWN = 'RAMP_DOWN'
PARTIAL = 'PARTIAL'
UNKNOWN = 'UNKNOWN'
ACTIVE = 'ACTIVE'
INACTIVE = 'INACTIVE'
NOT_ON = (OFF, RAMP_UP, RAMP_DOWN, PARTIAL)


@dataclass
class Track:
  key: str
  label: str
  group: str
  kind: str
  times: list = field(default_factory=list)
  values: list = field(default_factory=list)
  width: int = 1
  meta: dict = field(default_factory=dict)

  def set( self, t, value ):
    if( self.values and self.values[-1]==value ):
      return
    if( self.times and self.times[-1]==t ):
      self.values[-1] = value
      if( len(self.values)>1 and self.values[-2]==value ):
        self.times.pop()
        self.values.pop()
      return
    self.times.append(t)
    self.values.append(value)

  def value_at( self, t ):
    i = bisect.bisect_right(self.times, t) - 1
    if( i<0 ):
      return None
    return self.values[i]

  def intervals( self, end ):
    out = []
    for i, t in enumerate(self.times):
      t2 = self.times[i + 1] if i+1<len(self.times) else end
      out.append((t, max(t, t2), self.values[i]))
    return out

  def change_times( self ):
    return list(self.times)


@dataclass
class Violation:
  code: str
  severity: str
  start: int
  end: int
  message: str
  objects: list = field(default_factory=list)


class PowerAnalysis:
  """Run with PowerAnalysis(pi, network, wave, ...).run()."""

  def __init__( self, pi, network, wave, wave_top=None, overrides=None, supply_map=None,
                extra_signals=None, ignore_before=0 ):
    self.pi = pi
    self.ignore_before = int(ignore_before or 0)
    self.net = network
    self.wave = wave
    self.supply_map = dict(supply_map or {})
    self.extra_signals = list(extra_signals or [])
    self.tracks = OrderedDict()
    self.aux = OrderedDict()        # hidden tracks (not drawn): matched switch state clauses
    self._sw_clause = {}
    self.violations = []
    self.unresolved = OrderedDict()
    self.resolved = OrderedDict()
    self.end_time = 0
    self.fs_per_tick = wave.fs_per_tick if wave is not None else 1000
    self.values = {}
    self._ps_defs = OrderedDict()
    self._ps_objects = set()
    self._ps_cache = {}
    self._ps_stack = set()
    self.logic_refs = OrderedDict(pi.logic_references())
    self._collect_power_state_refs()
    for sig in self.supply_map.values():
      self.logic_refs.setdefault(sig, ['supply map'])
    for sig in self.extra_signals:
      self.logic_refs.setdefault(sig, ['user signal'])
    self.resolver = SignalResolver(wave, list(self.logic_refs.keys()), wave_top, overrides)

  # ----- setup -------------------------------------------------------------------
  def _collect_power_state_refs( self ):
    for ps in self.pi.power_states:
      self._ps_defs.setdefault(ps.obj, []).append(ps)
      self._ps_objects.add(ps.obj)
    for ps in self.pi.power_states:
      for text in (ps.supply_expr, ps.logic_expr):
        if( not text ):
          continue
        try:
          ids = compile_expr(text).identifiers()
        except ExprError:
          continue
        for ident in ids:
          if( self._upf_object_kind(ident, ps) is None ):
            path = join_path(ps.scope, ident)
            self.logic_refs.setdefault(path, []).append('power state %s.%s' % (ps.obj, ps.name))

  def _upf_object_kind( self, ident, ps ):
    base = ident.split('[')[0]
    if( base in ('power', 'ground', 'nwell', 'pwell', 'deepnwell', 'deeppwell') ):
      return 'function'
    if( base in ('primary', 'default_isolation', 'default_retention') ):
      return 'handle'
    cand = [base, join_path(ps.scope, base)]
    for c in cand:
      if( c in self.pi.supply_sets or c in self.pi.domains or c in self._ps_objects ):
        return 'object'
      if( c in self.pi.supply_nets or c in self.pi.supply_ports ):
        return 'net'
      if( '.' in c ):
        head, fn = c.rsplit('.', 1)
        if( head in self.pi.supply_sets or head in self.pi.domains ):
          return 'function'
    if( base.upper() in ('ON', 'OFF', 'FULL_ON', 'PARTIAL_ON', 'UNDETERMINED') ):
      return 'name'
    return None

  # ----- logic values ----------------------------------------------------------------
  def logic( self, path ):
    return self.values.get(path)

  # ----- main ----------------------------------------------------------------------
  def run( self ):
    traces = {}
    names = set()
    for path in self.logic_refs:
      name, bit = self.resolver.resolve(path)
      if( name is None ):
        self.unresolved[path] = self.logic_refs[path]
        continue
      self.resolved[path] = (name, bit)
      names.add(name)
    loaded = self.wave.load(sorted(names)) if self.wave is not None else {}
    for path, (name, bit) in self.resolved.items():
      tr = loaded.get(name)
      if( tr is None ):
        continue
      traces[path] = tr.bit(bit) if bit is not None else tr
    self.end_time = max([self.wave.end_time if self.wave is not None else 0] +
                        [tr.times[-1] for tr in traces.values() if tr.times])
    self._init_tracks(traces)
    events = sorted(set(t for tr in traces.values() for t in tr.times) | {0})
    cursors = {p: 0 for p in traces}
    for t in events:
      for path, tr in traces.items():
        i = cursors[path]
        while( i<len(tr.times) and tr.times[i]<=t ):
          self.values[path] = tr.values[i]
          i += 1
        cursors[path] = i
      self._evaluate(t)
    self._check()
    return self

  def _init_tracks( self, traces ):
    for path, tr in traces.items():
      tk = Track('sig:' + path, path, 'Signals', 'signal', width=tr.width,
                 meta={'wave': self.resolved[path][0], 'usage': self.logic_refs.get(path, [])})
      for t, v in zip(tr.times, tr.values):
        tk.set(t, v)
      self.tracks[tk.key] = tk
    for dom in self.pi.domains.values():
      power, ground = self.net.domain_nets(dom)
      self._track('domain:' + dom.name, dom.name, 'Power domains', 'domain',
                  meta={'power': power, 'ground': ground, 'switch': self.net.domain_switch(dom)})
    for grp in self.net.groups.values():
      if( grp.nets ):
        self._track('supply:' + grp.gid, grp.gid, 'Supply nets', 'supply',
                    meta={'nets': grp.nets, 'switch': grp.driver_switch, 'nominal': grp.nominal})
    for sw in self.pi.switches.values():
      self._track('switch:' + sw.name, sw.name, 'Power switches', 'switch', meta={'domain': sw.domain})
      self.aux['swclause:' + sw.name] = Track('swclause:' + sw.name, sw.name, 'Power switches', 'swclause')
    for iso in self.pi.isolations.values():
      if( not iso.no_isolation ):
        self._track('iso:' + iso.key, '%s (%s)' % (iso.name, iso.domain), 'Isolation', 'iso',
                    meta={'signal': iso.signal, 'sense': iso.sense, 'domain': iso.domain})
    for ret in self.pi.retentions.values():
      if( not ret.no_retention ):
        self._track('save:' + ret.key, '%s save' % ret.name, 'Retention', 'ret',
                    meta={'signal': ret.save_signal, 'domain': ret.domain})
        self._track('restore:' + ret.key, '%s restore' % ret.name, 'Retention', 'ret',
                    meta={'signal': ret.restore_signal, 'domain': ret.domain})
    for pst in self.pi.psts.values():
      self._track('pst:' + pst.name, pst.name, 'Power states', 'pst', meta={'supplies': pst.supplies})
    for obj in self._ps_defs:
      self._track('pstate:' + obj, obj, 'Power states', 'pstate',
                  meta={'states': [p.name for p in self._ps_defs[obj]]})

  def _track( self, key, label, group, kind, meta=None ):
    self.tracks[key] = Track(key, label, group, kind, meta=meta or {})

  # ----- evaluation at one time --------------------------------------------------------
  def _evaluate( self, t ):
    self._sw_cache = {}
    self._grp_cache = {}
    self._ps_cache = {}
    for sw in self.pi.switches.values():
      self.tracks['switch:' + sw.name].set(t, self.switch_state(sw))
      self.aux['swclause:' + sw.name].set(t, self._sw_clause.get(sw.name, '-'))
    for grp in self.net.groups.values():
      key = 'supply:' + grp.gid
      if( key in self.tracks ):
        self.tracks[key].set(t, self.group_state(grp.gid))
    for dom in self.pi.domains.values():
      self.tracks['domain:' + dom.name].set(t, self.domain_state(dom))
    for iso in self.pi.isolations.values():
      if( not iso.no_isolation ):
        self.tracks['iso:' + iso.key].set(t, self._active(iso.signal, iso.sense))
    for ret in self.pi.retentions.values():
      if( not ret.no_retention ):
        self.tracks['save:' + ret.key].set(t, self._active(ret.save_signal, ret.save_sense))
        self.tracks['restore:' + ret.key].set(t, self._active(ret.restore_signal, ret.restore_sense))
    for pst in self.pi.psts.values():
      self.tracks['pst:' + pst.name].set(t, self.pst_state(pst))
    for obj in self._ps_defs:
      states = self.object_states(obj)
      if( states is None ):
        value = UNKNOWN
      elif( not states ):
        value = '-'
      else:
        value = '|'.join(sorted(states))
      self.tracks['pstate:' + obj].set(t, value)

  def _active( self, path, sense ):
    if( not path ):
      return 'NO_SIGNAL'
    if( path in self.unresolved ):
      return UNKNOWN
    v = self.logic(path)
    if( v is None or not isinstance(v, int) ):
      return UNKNOWN
    want = 0 if sense in ('low', 'negedge') else 1
    return ACTIVE if (v & 1)==want else INACTIVE

  def switch_state( self, sw ):
    if( sw.name in self._sw_cache ):
      return self._sw_cache[sw.name]
    self._sw_cache[sw.name] = UNKNOWN

    def resolver( ident ):
      if( ident in sw.control_ports ):
        return (LOGIC, self.logic(sw.control_ports[ident]))
      if( ident in sw.input_ports ):
        st = self.net_state(sw.input_ports[ident])
        return (SUPPLY, _to_supply_word(st))
      path = join_path(sw.scope, ident)
      if( path in self.values ):
        return (LOGIC, self.logic(path))
      return (NAME, ident)

    def truths( states ):
      out = []
      for st in states:
        try:
          out.append((st, compile_expr(st.expr).truth(resolver)))
        except ExprError:
          out.append((st, None))
      return out

    if( not sw.on_states ):
      result = ON
    else:
      on = truths(sw.on_states)
      off = truths(sw.off_states)
      part = truths(sw.partial_states)
      err = truths(sw.error_states)
      tokens = []
      for prefix, items in (('on', on), ('off', off), ('partial', part), ('error', err)):
        tokens.extend('%s:%s' % (prefix, st.name) for st, v in items if v is True)
      self._sw_clause[sw.name] = '|'.join(tokens) or '-'
      on_true = [st for st, v in on if v is True]
      off_true = [st for st, v in off if v is True]
      unknown = any(v is None for _, v in on + off)
      if( any(v is True for _, v in err) ):
        result = 'ERROR'
      elif( on_true and off_true ):
        result = 'ERROR'
      elif( on_true ):
        result = ON
        for st in on_true:
          src = sw.input_ports.get(st.port)
          if( src and self.net_state(src)!=ON ):
            result = OFF
      elif( any(v is True for _, v in part) ):
        result = PARTIAL
      elif( off_true ):
        result = OFF
      elif( unknown ):
        result = UNKNOWN
      elif( not sw.off_states ):
        result = OFF
      else:
        result = UNKNOWN
    self._sw_cache[sw.name] = result
    return result

  def net_state( self, net ):
    grp = self.net.group_of_net(net)
    if( grp is None ):
      return UNKNOWN
    return self.group_state(grp.gid)

  def group_state( self, gid ):
    if( gid in self._grp_cache ):
      return self._grp_cache[gid]
    self._grp_cache[gid] = UNKNOWN
    grp = self.net.groups[gid]
    mapped = None
    for n in grp.nets + grp.ports:
      if( n in self.supply_map ):
        mapped = self.supply_map[n]
    if( mapped is not None ):
      v = self.logic(mapped)
      if( isinstance(v, float) ):
        result = ON if v>0.0 else OFF
      elif( v is None ):
        result = UNKNOWN
      else:
        result = ON if v else OFF
    elif( grp.driver_switch ):
      sw = self.pi.switches.get(grp.driver_switch)
      result = self.switch_state(sw) if sw is not None else UNKNOWN
      if( result=='ERROR' ):
        result = UNKNOWN
    elif( grp.sources ):
      result = ON
    else:
      result = OFF
    self._grp_cache[gid] = result
    return result

  def _ack_settled( self, sw ):
    """True: ack matches the switch target, False: still ramping, None: no ack."""
    if( not sw.ack_ports ):
      return None
    target_on = self.switch_state(sw)==ON
    settled = True
    seen = False
    for port, path, expr in sw.ack_ports:
      if( path in self.unresolved or path not in self.resolved ):
        continue
      v = self.logic(path)
      if( not isinstance(v, int) ):
        continue
      seen = True
      want = 1 if target_on else 0
      if( expr ):
        def resolver( ident ):
          if( ident in sw.control_ports ):
            return (LOGIC, self.logic(sw.control_ports[ident]))
          return (NAME, ident)
        try:
          tv = compile_expr(expr).truth(resolver)
          if( tv is not None ):
            want = 1 if tv else 0
        except ExprError:
          pass
      if( (v & 1)!=want ):
        settled = False
    return settled if seen else None

  def domain_state( self, dom ):
    power, ground = self.net.domain_nets(dom)
    p = self.net_state(power) if power else UNKNOWN
    g = self.net_state(ground) if ground else ON
    sw = self.pi.switches.get(self.net.domain_switch(dom))
    settled = self._ack_settled(sw) if sw is not None else None
    if( p==ON and g==ON ):
      if( settled is False ):
        return RAMP_UP
      return ON
    if( p==OFF or g==OFF ):
      if( settled is False ):
        return RAMP_DOWN
      return OFF
    if( p==PARTIAL ):
      return PARTIAL
    return UNKNOWN

  def pst_state( self, pst ):
    matches = []
    unknown = False
    for sname, entries in pst.states.items():
      ok = True
      for supply, entry in zip(pst.supplies, entries):
        grp = self.net.group_of_net(supply)
        if( grp is None ):
          ok = False
          break
        st = self.group_state(grp.gid)
        if( st==UNKNOWN ):
          unknown = True
        if( entry in ('*', 'DONT_CARE') ):
          continue
        if( entry in grp.states ):
          want_off = grp.states[entry] is None
        elif( entry.upper()=='OFF' ):
          want_off = True
        elif( entry.upper() in ('ON', 'FULL_ON') ):
          want_off = False
        else:
          ok = False
          break
        if( want_off!=(st==OFF) ):
          ok = False
          break
      if( ok ):
        matches.append(sname)
    if( matches ):
      return '|'.join(matches)
    return UNKNOWN if unknown else 'ILLEGAL'

  # ----- add_power_state -----------------------------------------------------------
  def object_states( self, obj ):
    """Active power state names of a UPF object (set), or None if unknown."""
    if( obj in self._ps_cache ):
      return self._ps_cache[obj]
    if( obj in self._ps_stack ):
      return None
    self._ps_stack.add(obj)
    result = set()
    unknown = False
    for ps in self._ps_defs.get(obj, []):
      ok = True
      for text, kind in ((ps.supply_expr, 'supply'), (ps.logic_expr, 'logic')):
        if( not text ):
          continue
        try:
          tv = compile_expr(text).truth(lambda ident, ps=ps: self._ps_resolve(ident, ps))
        except ExprError:
          tv = None
        if( tv is None ):
          unknown = True
          ok = False
        elif( not tv ):
          ok = False
      if( ok ):
        result.add(ps.name)
    self._ps_stack.discard(obj)
    if( unknown and not result ):
      self._ps_cache[obj] = None
      return None
    self._ps_cache[obj] = result
    return result

  def _ps_resolve( self, ident, ps ):
    base = ident.split('[')[0]
    obj_ss = self.pi.supply_sets.get(ps.obj)
    if( base in ('power', 'ground', 'nwell', 'pwell', 'deepnwell', 'deeppwell') ):
      ss = obj_ss
      if( ss is None and ps.obj in self.pi.domains ):
        ss = self.pi.supply_sets.get(self.pi.domains[ps.obj].supply.get('primary', ''))
      net = ss.functions.get(base, '') if ss is not None else ''
      return (SUPPLY, _to_supply_word(self.net_state(net)) if net else None)
    if( base in ('primary', 'default_isolation', 'default_retention') and ps.obj in self.pi.domains ):
      ss_name = self.pi.domains[ps.obj].supply.get(base, '')
      return (STATE, _frozen(self.object_states(ss_name)))
    for cand in (join_path(ps.scope, base), base):
      if( cand in self._ps_objects ):
        return (STATE, _frozen(self.object_states(cand)))
      if( cand in self.pi.supply_sets ):
        return (STATE, _frozen(self.object_states(cand)))
      if( cand in self.pi.supply_nets or cand in self.pi.supply_ports ):
        return (SUPPLY, _to_supply_word(self.net_state(cand)))
      if( '.' in cand ):
        head, fn = cand.rsplit('.', 1)
        ss = self.pi.supply_sets.get(head)
        if( ss is None and head in self.pi.domains ):
          ss = self.pi.supply_sets.get(self.pi.domains[head].supply.get(fn, ''))
          if( ss is not None ):
            return (STATE, _frozen(self.object_states(ss.name)))
        if( ss is not None and fn in ss.functions ):
          return (SUPPLY, _to_supply_word(self.net_state(ss.functions[fn])))
    path = join_path(ps.scope, ident)
    if( path in self.resolved ):
      return (LOGIC, self.logic(path))
    if( path in self.unresolved ):
      return (LOGIC, None)
    return (NAME, ident)

  # ----- checks ------------------------------------------------------------------
  def _check( self ):
    end = self.end_time
    for iso in self.pi.isolations.values():
      if( iso.no_isolation or iso.applies_to=='inputs' ):
        continue
      dkey = 'domain:' + iso.domain
      ikey = 'iso:' + iso.key
      if( dkey not in self.tracks or ikey not in self.tracks ):
        continue
      self._pairwise(dkey, ikey, lambda d, i: d in NOT_ON and i==INACTIVE, 'ISO_NOT_ENABLED', 'error',
                     'isolation %s inactive while %s is %%s' % (iso.name, iso.domain), [iso.key, iso.domain])
      self._pairwise(dkey, ikey, lambda d, i: d in NOT_ON and i==UNKNOWN, 'ISO_UNKNOWN', 'warning',
                     'isolation %s control is X while %s is %%s' % (iso.name, iso.domain), [iso.key, iso.domain])
    for ret in self.pi.retentions.values():
      if( ret.no_retention ):
        continue
      dkey = 'domain:' + ret.domain
      for kind in ('save', 'restore'):
        rkey = '%s:%s' % (kind, ret.key)
        sense = ret.save_sense if kind=='save' else ret.restore_sense
        path = ret.save_signal if kind=='save' else ret.restore_signal
        if( sense in ('posedge', 'negedge') ):
          self._check_edge_while_off(ret, kind, path, sense)
        elif( dkey in self.tracks and rkey in self.tracks ):
          self._pairwise(dkey, rkey, lambda d, r: d in (OFF, RAMP_DOWN) and r==ACTIVE,
                         'RET_%s_WHILE_OFF' % kind.upper(), 'error',
                         'retention %s %s asserted while %s is %%s' % (ret.name, kind, ret.domain),
                         [ret.key, ret.domain])
      self._check_save_restore(ret)
    for pst in self.pi.psts.values():
      tk = self.tracks['pst:' + pst.name]
      for t0, t1, v in tk.intervals(end):
        if( v=='ILLEGAL' ):
          combo = ', '.join(self._supply_desc(x, t0) for x in pst.supplies)
          self.violations.append(Violation('PST_ILLEGAL', 'error', t0, t1,
                                           'supply combination is not a state of %s (%s)' % (pst.name, combo), [pst.name]))
    for sw in self.pi.switches.values():
      tk = self.tracks['switch:' + sw.name]
      for t0, t1, v in tk.intervals(end):
        if( v=='ERROR' ):
          self.violations.append(Violation('SWITCH_ERROR', 'error', t0, t1,
                                           'power switch %s: on and off states true at the same time' % sw.name, [sw.name]))
    self._check_transitions()
    self._check_x()
    for path, usage in self.unresolved.items():
      self.violations.append(Violation('SIGNAL_NOT_FOUND', 'warning', 0, 0,
                                       'UPF signal %s not found in the waveform (%s)' % (path, '; '.join(usage)), [path]))
    if( self.ignore_before>0 ):
      kept = []
      for v in self.violations:
        if( v.code=='SIGNAL_NOT_FOUND' ):
          kept.append(v)
        elif( v.end>self.ignore_before ):
          v.start = max(v.start, self.ignore_before)
          kept.append(v)
      self.violations = kept
    self.violations.sort(key=lambda v: (v.start, v.severity!='error', v.code))

  def _pairwise( self, key_a, key_b, pred, code, severity, fmt, objects ):
    a = self.tracks[key_a]
    b = self.tracks[key_b]
    times = sorted(set(a.times) | set(b.times))
    end = self.end_time
    open_t = None
    open_state = None
    for i, t in enumerate(times):
      va = a.value_at(t)
      vb = b.value_at(t)
      hit = pred(va, vb)
      if( hit and open_t is None ):
        open_t = t
        open_state = va
      elif( (not hit) and open_t is not None ):
        self.violations.append(Violation(code, severity, open_t, t, fmt % open_state, list(objects)))
        open_t = None
    if( open_t is not None ):
      self.violations.append(Violation(code, severity, open_t, end, fmt % open_state, list(objects)))

  def _check_edge_while_off( self, ret, kind, path, sense ):
    """Edge-sensitive save/restore (posedge / negedge): only the edge itself matters."""
    dom = self.tracks.get('domain:' + ret.domain)
    sig = self.tracks.get('sig:' + path) if path else None
    if( dom is None or sig is None ):
      return
    want = (0, 1) if sense=='posedge' else (1, 0)
    prev = None
    for t, v in zip(sig.times, sig.values):
      bit = (v & 1) if isinstance(v, int) else None
      if( prev is not None and bit is not None and (prev, bit)==want ):
        d = dom.value_at(t)
        if( d in (OFF, RAMP_DOWN) ):
          self.violations.append(Violation('RET_%s_WHILE_OFF' % kind.upper(), 'error', t, t,
                                           'retention %s %s %s while %s is %s' % (ret.name, kind, sense, ret.domain, d),
                                           [ret.key, ret.domain]))
      prev = bit
    return

  def _check_transitions( self ):
    """describe_state_transition / add_state_transition -illegal."""
    from .coverage import state_changes
    rules = OrderedDict()
    for tr in getattr(self.pi, 'transitions', []):
      if( not tr.legal ):
        rules.setdefault(tr.obj, []).append(tr)
    for obj, rlist in rules.items():
      tk = self.tracks.get('pst:' + obj) or self.tracks.get('pstate:' + obj)
      if( tk is None ):
        continue
      changes = state_changes(tk)
      for i, (t, a, b) in enumerate(changes):
        later = [x[0] for x in changes[i + 1:] if x[0]>t]
        for r in rlist:
          if( r.matches(a, b) ):
            self.violations.append(Violation('STATE_TRANSITION_ILLEGAL', 'error', t, later[0] if later else self.end_time,
                                             '%s: transition %s -> %s is declared illegal (%s, %s)'
                                             % (obj, a, b, r.name, r.loc.short()), [obj, r.name]))

  def _check_save_restore( self, ret ):
    dom = self.tracks.get('domain:' + ret.domain)
    save = self.tracks.get('save:' + ret.key)
    restore = self.tracks.get('restore:' + ret.key)
    if( dom is None or save is None or restore is None ):
      return
    save_times = [t for t, v in zip(save.times, save.values) if v==ACTIVE]
    restore_times = [t for t, v in zip(restore.times, restore.values) if v==ACTIVE]
    on_since = None
    up_start = None
    was_down = False
    prev = None
    for i, (t, v) in enumerate(zip(dom.times, dom.values)):
      if( prev==OFF and v!=OFF ):
        up_start = t
      if( v==ON and prev!=ON ):
        on_since = t
        if( was_down ):
          later = [x for x, y in zip(dom.times[i + 1:], dom.values[i + 1:]) if y!=ON]
          stop = later[0] if later else self.end_time
          start = up_start if up_start is not None else t
          if( not any(start<=r<=stop for r in restore_times) ):
            self.violations.append(Violation('RET_NO_RESTORE', 'warning', t, stop,
                                             '%s powered up without a %s restore' % (ret.domain, ret.name),
                                             [ret.key, ret.domain]))
      if( prev==ON and v!=ON ):
        start = on_since if on_since is not None else 0
        if( not any(start<=s<=t for s in save_times) ):
          self.violations.append(Violation('RET_NO_SAVE', 'warning', t, t,
                                           '%s powered down without a %s save since it was powered up' % (ret.domain, ret.name),
                                           [ret.key, ret.domain]))
        was_down = True
      prev = v

  def _supply_desc( self, supply, t ):
    grp = self.net.group_of_net(supply)
    if( grp is None ):
      return '%s=?' % supply
    tk = self.tracks.get('supply:' + grp.gid)
    return '%s=%s' % (supply, tk.value_at(t) if tk is not None else '?')

  def _check_x( self ):
    ctrl = OrderedDict()
    for sw in self.pi.switches.values():
      for path in sw.control_ports.values():
        ctrl.setdefault(path, 'switch %s control' % sw.short_name)
    for iso in self.pi.isolations.values():
      for path in iso.signals:
        ctrl.setdefault(path, 'isolation %s' % iso.name)
    end = self.end_time
    for path, usage in ctrl.items():
      tk = self.tracks.get('sig:' + path)
      if( tk is None ):
        continue
      known = False
      for t0, t1, v in tk.intervals(end):
        if( isinstance(v, int) ):
          known = True
        elif( known and v is None ):
          self.violations.append(Violation('CONTROL_X', 'warning', t0, t1,
                                           '%s (%s) is X/Z' % (path, usage), [path]))

  # ----- queries -------------------------------------------------------------------
  def state_at( self, t ):
    return {k: tk.value_at(t) for k, tk in self.tracks.items()}

  def event_times( self, kinds=('domain', 'iso', 'ret', 'switch', 'pst', 'scenario') ):
    times = set()
    for tk in self.tracks.values():
      if( tk.kind in kinds ):
        times.update(tk.times)
    for v in self.violations:
      times.add(v.start)
    return sorted(times)

  GROUP_ORDER = ('Pseudo scenario', 'Power domains', 'Power states', 'Isolation', 'Retention', 'Power switches',
                 'Supply nets', 'Signals')

  def track_groups( self ):
    groups = OrderedDict()
    for g in self.GROUP_ORDER:
      groups[g] = []
    for tk in self.tracks.values():
      groups.setdefault(tk.group, []).append(tk)
    return OrderedDict((k, v) for k, v in groups.items() if v)


def _to_supply_word( state ):
  if( state==ON ):
    return 'FULL_ON'
  if( state==OFF ):
    return 'OFF'
  if( state==PARTIAL ):
    return 'PARTIAL_ON'
  if( state==UNKNOWN ):
    return None
  return 'UNDETERMINED'


def _frozen( states ):
  if( states is None ):
    return None
  return frozenset(states)


def make_analysis( pi, network, wave, **kwargs ):
  return PowerAnalysis(pi, network, wave, **kwargs).run()


def split_signal_path( path ):
  return split_bit(path)
