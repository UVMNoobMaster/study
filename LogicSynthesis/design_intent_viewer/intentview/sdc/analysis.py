"""SDC analysis against the RTL (and optionally a waveform).

1. clocks      generated clocks are derived from their masters, every clock is
               propagated from its sources through the RTL connectivity and the
               combinational logic up to the register clock pins (a clock defined
               on a pin blocks the other clocks there unless -add)
2. constants   set_case_analysis / set_logic_* values and tie-offs propagate;
               mux branches made dead by them are removed from the graph
3. paths       register / input port -> register / output port (RTL level), each
               with its launch and capture clocks; paths that only existed
               without the constants are "disabled by case analysis"
4. exceptions  per path and check (setup / hold): clock groups > false path >
               max / min delay > multicycle; within a type the more specific
               one wins (-from object > -to object > -through > -from clock >
               -to clock), then the later one
5. checks      unconstrained I/O, unclocked registers, clock crossings that are
               still timed, multicycle setup without hold adjustment, ...
6. waveform    measured clock period / duty / generated clock edges, case
               analysis values, input arrival after the clock edge
"""

import bisect
import statistics
from collections import OrderedDict
from dataclasses import dataclass, field

from ..power.analyzer import Track, Violation
from ..power.signals import SignalResolver
from .clocks import derive, edge_times, fmt_ns, lcm_period, relationship
from .objects import base_and_bit, untag
from .rtlgraph import split_node

CHECKS = ('setup', 'hold')
GROUP_ORDER = ['SDC clocks (ideal)', 'Waveform clocks', 'Case analysis', 'Inputs (arrival after the clock edge)']
SEV_RANK = {'error': 0, 'warning': 1, 'info': 2}


@dataclass
class Finding:
  code: str
  severity: str
  message: str
  objects: list = field(default_factory=list)
  idx: int = -1                  # trace index of the statement it is about (-1 = none)
  start: int = None              # waveform ticks (dynamic findings)
  end: int = None
  hint: str = ''
  loc: tuple = None              # (file, line) of the SDC text it is about, when known


@dataclass
class Path:
  start: str
  end: str
  start_kind: str                # reg | port
  end_kind: str                  # reg | port
  check: str = 'data'            # data | async
  timings: list = field(default_factory=list)


@dataclass
class Decision:
  status: str                    # timed | multicycle | max_delay | min_delay | false_path | clock_groups | unconstrained
  by: tuple = ()                 # ('exception', i) | ('group', i) | ()
  rel: float = None
  detail: str = ''
  overridden: list = field(default_factory=list)   # exception indices that matched but lost


@dataclass
class PathTiming:
  path: Path
  lclk: str = ''
  ledge: str = 'rise'
  cclk: str = ''
  cedge: str = 'rise'
  setup: Decision = None
  hold: Decision = None
  rel: dict = None               # relationship() result used

  def key( self ):
    return (self.path.start, self.path.end, self.path.check, self.lclk, self.ledge, self.cclk, self.cedge)


class SdcAnalysis:

  def __init__( self, si, db, graph, design, wave=None, wave_top=None, overrides=None ):
    self.si = si
    self.db = db
    self.graph = graph
    self.design = design
    self.wave = wave
    self.wave_top = wave_top
    self.overrides = dict(overrides or {})
    self.findings = []
    self.node_clocks = {}          # node -> set(clock names)
    self.reg_clocks = OrderedDict()  # register key -> [clock names]
    self.clock_regs = OrderedDict()  # clock -> [register keys]
    self.clock_nodes = {}          # clock -> set(nodes it reaches)
    self.clock_root = {}           # clock -> primary clock it derives from
    self.consts = {}               # node -> (value, origin trace idx)
    self.case_origin = {}          # case analysis idx -> nodes it set (directly + propagated)
    self.paths = []
    self.timings = []
    self.disabled = []             # paths removed by constants: (Path, [case idx])
    self.prune_log = []
    self.exc_res = []              # per exception: resolved matcher dict
    self.exc_effect = []           # per exception: {'won': [(pt, check)], 'lost': [(pt, check, by)]}
    self.group_effect = []         # per clock group: [(pt, check)]
    self.io_rows = []
    self.matrix = OrderedDict()    # (lclk, cclk) -> summary dict
    self.tracks = OrderedDict()
    self.violations = []
    self.overlays = []
    self.fs_per_tick = wave.fs_per_tick if wave is not None else 1000
    self.end_time = 1
    self.resolver = None
    self.measured = {}             # clock -> dict(period, duty, first, edges, signal)
    self.io_observed = {}          # port -> (min, max) observed arrival after the clock edge (ns)
    self.align_ideal = False

  # ----- helpers ----------------------------------------------------------------------------
  def where( self, idx ):
    if( idx is None or idx<0 or idx>=len(self.si.trace) ):
      return ''
    tr = self.si.trace[idx]
    return '%s:%d' % (tr.file.replace('\\', '/').split('/')[-1], tr.line)

  def add( self, code, severity, message, objects=None, idx=-1, start=None, end=None, hint='' ):
    self.findings.append(Finding(code, severity, message, list(objects or []), idx, start, end, hint))

  def obj_node( self, obj ):
    """Graph node of a tagged object (None if it has none)."""
    k, n = untag(obj)
    base, _ = base_and_bit(n)
    if( k in ('port', 'net') ):
      return base
    if( k=='pin' ):
      d = self.db.info('pin', base) or {}
      if( d.get('cls') in ('clock', 'data', 'output') ):
        cell = base.rsplit('/', 1)[0]
        reg = self.db.info('cell', cell) or {}
        key = reg.get('reg')
        if( key is None ):
          return None
        if( d.get('cls')=='output' ):
          return key
        if( d.get('cls')=='clock' ):
          return self.graph.regs[key].clock_node if key in self.graph.regs else None
        return None
      return base
    if( k=='cell' ):
      d = self.db.info('cell', base) or {}
      return d.get('reg')
    return None

  def ns2t( self, ns ):
    return int(round(ns * 1e6 / self.fs_per_tick))

  def t2ns( self, t ):
    return t * self.fs_per_tick / 1e6

  # ----- run -----------------------------------------------------------------------------------
  def run( self ):
    self._constants()
    self._fanin()
    self._clocks()
    self._paths()
    self._exceptions()
    self._io()
    self._static_checks()
    if( self.wave is not None ):
      self._wave()
    self._tracks()
    self.findings.sort(key=lambda f: (SEV_RANK.get(f.severity, 3), f.start if f.start is not None else -1))
    return self

  # ----- constants ---------------------------------------------------------------------------------
  def _constants( self ):
    si = self.si
    seeds = {}
    origin_idx = {}
    for i, ca in enumerate(si.cases):
      if( ca.value not in ('0', '1') ):
        continue
      for o in ca.objects:
        node = self.obj_node(o)
        if( node is None ):
          continue
        if( node in seeds and seeds[node][0]!=int(ca.value) ):
          prev = seeds[node][1]
          self.add('CASE_ANALYSIS_CONFLICT', 'warning', 'set_case_analysis %s on %s replaces the value %s set at %s'
                   % (ca.value, node, seeds[node][0], self.where(si.cases[prev].idx)), [node], ca.idx)
        seeds[node] = (int(ca.value), i)
    for (kind, name), props in si.props.items():
      for p, (val, idx) in props.items():
        if( p in ('logic_zero', 'logic_one') ):
          node = self.obj_node('%s:%s' % (kind, name))
          if( node is not None ):
            seeds[node] = (0 if p=='logic_zero' else 1, -1 - idx)
    vals = self.graph.propagate_consts({n: v for n, (v, _) in seeds.items()})
    for node, (v, origin) in vals.items():
      case_i = seeds.get(origin, (None, None))[1]
      self.consts[node] = (v, case_i)
      if( case_i is not None and case_i>=0 ):
        self.case_origin.setdefault(case_i, []).append(node)
    self.seed_nodes = seeds

  def _fanin( self ):
    consts = {n: v for n, (v, _) in self.consts.items()}
    self.fanin, self.reg_fanin, self.prune_log = self.graph.build_fanin(consts)
    self.fanin0, self.reg_fanin0, _ = self.graph.build_fanin({n: v for n, (v, o) in self.consts.items()
                                                              if o is None})
    self.fanout = {}
    for dst, srcs in self.fanin.items():
      for s in srcs:
        self.fanout.setdefault(s, set()).add(dst)
    self.reg_fanout = {}
    for reg, srcs in self.reg_fanin.items():
      for s in srcs:
        self.reg_fanout.setdefault(s, set()).add(reg)

  # ----- clocks ------------------------------------------------------------------------------------
  def _clock_source_nodes( self, ck ):
    out = []
    for s in ck.sources:
      if( s in ck.lost_sources ):
        continue
      n = self.obj_node(s)
      if( n is None ):
        self.add('CLOCK_SOURCE_NOT_IN_RTL', 'warning', 'clock %s: source %s is not a net of the RTL graph'
                 % (ck.name, untag(s)[1]), [ck.name], ck.idx)
        continue
      out.append(n)
    return out

  def _clocks( self ):
    si = self.si
    defined_at = {}
    for ck in si.live_clocks():
      for n in self._clock_source_nodes(ck):
        defined_at.setdefault(n, []).append(ck)
    self.defined_at = defined_at
    done = set()
    for ck in si.live_clocks():
      if( not ck.generated ):
        self.clock_root[ck.name] = ck.name
        self._propagate(ck, defined_at)
        done.add(ck.name)
    pending = [ck for ck in si.live_clocks() if ck.generated]
    progress = True
    while( pending and progress ):
      progress = False
      for ck in list(pending):
        master = self._master_of(ck)
        if( master is None ):
          continue
        if( master.name not in done ):
          continue
        try:
          derive(ck, master)
        except ValueError as exc:
          ck.derive_error = str(exc)
          self.add('GENERATED_CLOCK_ERROR', 'error', 'generated clock %s: %s' % (ck.name, exc), [ck.name], ck.idx)
        ck.master_clock = master.name
        self.clock_root[ck.name] = self.clock_root.get(master.name, master.name)
        self._propagate(ck, defined_at)
        done.add(ck.name)
        pending.remove(ck)
        progress = True
    for ck in pending:
      if( not ck.derive_error ):
        ck.derive_error = 'master clock not found at %s' % untag(ck.master_source)[1]
        self.add('GENERATED_CLOCK_NO_MASTER', 'error', 'generated clock %s: no clock reaches its -source %s%s'
                 % (ck.name, untag(ck.master_source)[1], ' (-master_clock %s)' % ck.master_clock if ck.master_clock else ''),
                 [ck.name], ck.idx)
    for key, reg in self.graph.regs.items():
      cl = sorted(self.node_clocks.get(reg.clock_node, ()))
      self.reg_clocks[key] = cl
      for c in cl:
        self.clock_regs.setdefault(c, []).append(key)

  def _master_of( self, ck ):
    si = self.si
    if( ck.master_clock ):
      m = si.clock(ck.master_clock)
      return m
    node = self.obj_node(ck.master_source) if ck.master_source else None
    if( node is None ):
      return None
    here = [c for c in self.node_clocks.get(node, ()) if c!=ck.name]
    if( not here ):
      direct = [c for c in self.defined_at.get(node, []) if c.name!=ck.name and not c.generated]
      here = [c.name for c in direct]
    if( not here ):
      return None
    if( len(here)>1 ):
      self.add('GENERATED_CLOCK_MASTER_AMBIGUOUS', 'warning', 'generated clock %s: several clocks reach %s (%s); '
               'using %s, give -master_clock' % (ck.name, node, ', '.join(sorted(here)), sorted(here)[0]),
               [ck.name], ck.idx)
    return si.clock(sorted(here)[0])

  def _propagate( self, ck, defined_at ):
    seen = set()
    work = list(self._clock_source_nodes(ck))
    for n in work:
      seen.add(n)
    while( work ):
      n = work.pop()
      self.node_clocks.setdefault(n, set()).add(ck.name)
      for m in self.fanout.get(n, ()):
        if( m in seen or m in self.graph.regs ):
          continue
        others = [c for c in defined_at.get(m, []) if c.name!=ck.name]
        if( others and not any(c.add for c in others) ):
          continue
        seen.add(m)
        work.append(m)
    self.clock_nodes[ck.name] = seen

  # ----- paths ---------------------------------------------------------------------------------------
  def _is_start( self, n ):
    return n in self.graph.regs or n in self.graph.top_inputs or n in self.graph.top_inouts

  def _starts( self, seeds, fanin ):
    out = set()
    seen = set()
    work = list(seeds)
    while( work ):
      n = work.pop()
      if( n in seen ):
        continue
      seen.add(n)
      if( self._is_start(n) ):
        out.add(n)
        continue
      for f in fanin.get(n, ()):
        if( f not in seen ):
          work.append(f)
    return out

  def _endpoint_seeds( self ):
    """(end, kind, check, seeds with constants, seeds without)"""
    out = []
    for key in self.graph.regs:
      out.append((key, 'reg', 'data', self.reg_fanin.get(key, set()), self.reg_fanin0.get(key, set())))
      asy = self.graph.async_fanin(key)
      if( asy ):
        out.append((key, 'reg', 'async', asy, asy))
    for p in self.graph.top_outputs + self.graph.top_inouts:
      out.append((p, 'port', 'data', self.fanin.get(p, set()), self.fanin0.get(p, set())))
    return out

  def _paths( self ):
    consts = self.consts
    for end, ekind, check, seeds, seeds0 in self._endpoint_seeds():
      live_seeds = [s for s in seeds if s not in consts]
      starts = self._starts(live_seeds, self.fanin)
      starts0 = self._starts(seeds0, self.fanin0) if consts else starts
      for s in sorted(starts):
        if( s in consts ):
          continue
        p = Path(s, end, 'reg' if s in self.graph.regs else 'port', ekind, check)
        self.paths.append(p)
      for s in sorted(starts0 - starts):
        p = Path(s, end, 'reg' if s in self.graph.regs else 'port', ekind, check)
        self.disabled.append((p, self._why_disabled(p)))
    for p in self.paths:
      for lclk, ledge in self._launch(p):
        for cclk, cedge in self._capture(p):
          pt = PathTiming(p, lclk, ledge, cclk, cedge)
          p.timings.append(pt)
          self.timings.append(pt)

  def _why_disabled( self, p ):
    cases = set()
    if( p.start in self.consts ):
      ci = self.consts[p.start][1]
      if( ci is not None and ci>=0 ):
        cases.add(ci)
    inst = split_node(p.end)[0]
    for path, cond, v, line, ids in self.prune_log:
      if( path!=inst and not p.end.startswith(path + '/') ):
        continue
      for idn in ids:
        node = (path + '/' + idn) if path else idn
        if( node in self.consts and self.consts[node][1] is not None and self.consts[node][1]>=0 ):
          cases.add(self.consts[node][1])
    if( not cases ):
      cases = set(i for i in range(len(self.si.cases)) if self.si.cases[i].value in ('0', '1'))
    return sorted(cases)

  def io_for( self, port, kind ):
    """Alive I/O delay entries of a port (also those set on its bits)."""
    out = list(self.si.io_entries(port, kind))
    for name in self.si.io:
      if( name!=port and base_and_bit(name)[0]==port ):
        out.extend(self.si.io_entries(name, kind))
    return out

  def _launch( self, p ):
    if( p.start_kind=='reg' ):
      reg = self.graph.regs[p.start]
      cl = self.reg_clocks.get(p.start, [])
      return [(c, reg.info.edge) for c in cl] or [('', reg.info.edge)]
    ents = self.io_for(p.start, 'input')
    out = []
    for e in ents:
      item = (e.clock, 'fall' if e.clock_fall else 'rise')
      if( item not in out ):
        out.append(item)
    return out or [('', 'rise')]

  def _capture( self, p ):
    if( p.end_kind=='reg' ):
      reg = self.graph.regs[p.end]
      cl = self.reg_clocks.get(p.end, [])
      return [(c, reg.info.edge) for c in cl] or [('', reg.info.edge)]
    ents = self.io_for(p.end, 'output')
    out = []
    for e in ents:
      item = (e.clock, 'fall' if e.clock_fall else 'rise')
      if( item not in out ):
        out.append(item)
    return out or [('', 'rise')]

  # ----- exceptions -------------------------------------------------------------------------------------
  def _resolve_exception( self, ex ):
    r = {'from_clocks': set(), 'from_nodes': set(), 'to_clocks': set(), 'to_nodes': set(), 'thru': [],
         'invalid': [], 'pairs': None}
    for side, objs in (('from', ex.froms), ('to', ex.tos)):
      for o in objs:
        k, n = untag(o)
        base, _ = base_and_bit(n)
        if( k=='clock' ):
          if( self.si.clock(base) is None ):
            r['invalid'].append('clock %s is not defined' % base)
          r[side + '_clocks'].add(base)
          continue
        nodes = self._point_nodes(side, k, base)
        if( nodes is None ):
          r['invalid'].append('%s %s is not a valid %spoint' % (k, base, 'start' if side=='from' else 'end'))
          continue
        r[side + '_nodes'].update(nodes)
    for lst in ex.throughs:
      nodes = set()
      for o in lst:
        k, n = untag(o)
        base, _ = base_and_bit(n)
        if( k in ('pin', 'net', 'port') ):
          nd = self.obj_node(o)
          if( nd is not None ):
            nodes.add(nd)
          else:
            r['invalid'].append('%s %s is not on any data path' % (k, base))
        elif( k=='cell' ):
          d = self.db.info('cell', base) or {}
          if( d.get('reg') ):
            nodes.add(d['reg'])
          else:
            node = self.design.find(base) if self.design is not None else None
            if( node is not None ):
              nodes.update('%s/%s' % (base, p.name) for p in node.ports)
      r['thru'].append(nodes)
    if( r['thru'] ):
      r['pairs'] = self._thru_pairs(r['thru'])
    return r

  def _point_nodes( self, side, k, base ):
    if( k=='port' ):
      d = self.db.info('port', base) or {}
      if( side=='from' and d.get('direction')=='out' ):
        return None
      if( side=='to' and d.get('direction')=='in' ):
        return None
      return {base}
    if( k=='cell' ):
      d = self.db.info('cell', base) or {}
      if( d.get('reg') ):
        return {d['reg']}
      if( d.get('hier') ):
        pre = base + '/'
        return set(r for r in self.graph.regs if r.startswith(pre))
      return None
    if( k=='pin' ):
      d = self.db.info('pin', base) or {}
      cls = d.get('cls')
      if( cls in ('clock', 'output', 'data') ):
        reg = (self.db.info('cell', base.rsplit('/', 1)[0]) or {}).get('reg')
        if( side=='from' and cls in ('clock', 'output') ):
          return {reg}
        if( side=='to' and cls in ('data', 'clock') ):
          return {reg}
      return None
    return None

  def _fwd( self, node ):
    seen = {node}
    work = [node]
    ends = set()
    if( node in self.graph.top_outputs or node in self.graph.top_inouts ):
      ends.add(node)
    while( work ):
      n = work.pop()
      for r in self.reg_fanout.get(n, ()):
        ends.add(r)
      for m in self.fanout.get(n, ()):
        if( m in seen ):
          continue
        seen.add(m)
        if( m in self.graph.top_outputs or m in self.graph.top_inouts ):
          ends.add(m)
        if( m in self.graph.regs ):
          continue
        work.append(m)
    return seen, ends

  def _thru_pairs( self, lists ):
    state = set()
    for t in lists[0]:
      for s in self._starts([t], self.fanin):
        state.add((s, t))
    for nxt in lists[1:]:
      new = set()
      for s, t in state:
        seen, _ = self._fwd(t)
        for t2 in nxt:
          if( t2 in seen ):
            new.add((s, t2))
      state = new
    pairs = set()
    for s, t in state:
      _, ends = self._fwd(t)
      for e in ends:
        pairs.add((s, e))
    return pairs

  def _match( self, ex, r, pt ):
    """Specificity score (>=0) when the exception covers the path timing, else None."""
    p = pt.path
    score = 0
    if( ex.froms ):
      node_hit = p.start in r['from_nodes']
      clock_hit = pt.lclk in r['from_clocks'] and (not ex.from_edge or ex.from_edge==pt.ledge)
      if( not node_hit and not clock_hit ):
        return None
      score += 16 if node_hit else 2
    if( ex.tos ):
      node_hit = p.end in r['to_nodes']
      clock_hit = pt.cclk in r['to_clocks'] and (not ex.to_edge or ex.to_edge==pt.cedge)
      if( not node_hit and not clock_hit ):
        return None
      score += 8 if node_hit else 1
    if( ex.throughs ):
      if( r['pairs'] is None or (p.start, p.end) not in r['pairs'] ):
        return None
      score += 4
    return score

  def _exceptions( self ):
    si = self.si
    self.exc_res = [self._resolve_exception(ex) for ex in si.exceptions]
    self.exc_effect = [{'won': [], 'lost': [], 'matched': 0} for _ in si.exceptions]
    self.group_effect = [[] for _ in si.groups]
    for i, ex in enumerate(si.exceptions):
      for msg in self.exc_res[i]['invalid']:
        self.add('EXCEPTION_OBJECT', 'warning', '%s: %s' % (_ex_cmd(ex), msg), [], ex.idx)
    for pt in self.timings:
      self._decide(pt)

  def _group_of( self, a, b ):
    if( not a or not b or a==b ):
      return None
    for gi, g in enumerate(self.si.groups):
      if( g.separates(a, b) ):
        return gi
    return None

  def _decide( self, pt ):
    si = self.si
    matches = {c: [] for c in CHECKS}
    for i, ex in enumerate(si.exceptions):
      score = self._match(ex, self.exc_res[i], pt)
      if( score is None ):
        continue
      self.exc_effect[i]['matched'] += 1
      for c in CHECKS:
        if( c in ex.checks() ):
          matches[c].append((i, score))
    if( not pt.lclk or not pt.cclk ):
      why = 'no launch clock' if not pt.lclk else 'no capture clock'
      if( pt.path.start_kind=='port' and not pt.lclk ):
        why = 'input %s has no set_input_delay' % pt.path.start
      if( pt.path.end_kind=='port' and not pt.cclk ):
        why = 'output %s has no set_output_delay' % pt.path.end
      for c in CHECKS:
        cut = [(i, s) for i, s in matches[c] if si.exceptions[i].kind=='false_path']
        if( cut ):
          win = max(cut, key=lambda x: (x[1], x[0]))
          setattr(pt, c, Decision('false_path', ('exception', win[0]), None, 'false path (%s)' % why,
                                  [i for i, _ in matches[c] if i!=win[0]]))
          self.exc_effect[win[0]]['won'].append((pt, c))
          for i, _ in matches[c]:
            if( i!=win[0] ):
              self.exc_effect[i]['lost'].append((pt, c, ('exception', win[0])))
        else:
          setattr(pt, c, Decision('unconstrained', (), None, why))
      return
    gi = self._group_of(pt.lclk, pt.cclk)
    winners = {}
    for c in CHECKS:
      cands = matches[c]
      if( gi is not None ):
        g = si.groups[gi]
        d = Decision('clock_groups', ('group', gi), None, '%s clocks (set_clock_groups %s)' % (g.kind, g.name),
                     [i for i, _ in cands])
        setattr(pt, c, d)
        self.group_effect[gi].append((pt, c))
        for i, _ in cands:
          self.exc_effect[i]['lost'].append((pt, c, ('group', gi)))
        continue
      order = ('false_path', 'max_delay' if c=='setup' else 'min_delay', 'multicycle')
      win = None
      for kind in order:
        ks = [(i, s) for i, s in cands if si.exceptions[i].kind==kind]
        if( ks ):
          win = max(ks, key=lambda x: (x[1], x[0]))
          break
      winners[c] = win
      lost = [i for i, _ in cands if win is None or i!=win[0]]
      for i in lost:
        self.exc_effect[i]['lost'].append((pt, c, ('exception', win[0]) if win else ()))
      if( win is not None ):
        self.exc_effect[win[0]]['won'].append((pt, c))
      setattr(pt, c, Decision('timed', ('exception', win[0]) if win else (), None, '', lost))
    if( gi is not None ):
      return
    lck = si.clock(pt.lclk)
    cck = si.clock(pt.cclk)
    sm, s_start, hm, h_end = 1, False, 0, False
    ws = winners.get('setup')
    wh = winners.get('hold')
    if( ws is not None and si.exceptions[ws[0]].kind=='multicycle' ):
      ex = si.exceptions[ws[0]]
      sm, s_start = int(ex.value), ex.start
    if( wh is not None and si.exceptions[wh[0]].kind=='multicycle' ):
      ex = si.exceptions[wh[0]]
      hm, h_end = int(ex.value), ex.end
    rel = relationship(lck, pt.ledge, cck, pt.cedge, sm, s_start, hm, h_end) if (lck and cck) else None
    pt.rel = rel
    for c in CHECKS:
      d = getattr(pt, c)
      w = winners.get(c)
      if( w is not None ):
        ex = si.exceptions[w[0]]
        if( ex.kind=='false_path' ):
          d.status = 'false_path'
          d.detail = 'false path'
          continue
        if( ex.kind in ('max_delay', 'min_delay') ):
          d.status = ex.kind
          d.rel = ex.value
          d.detail = '%s %s' % ('set_max_delay' if ex.kind=='max_delay' else 'set_min_delay', fmt_ns(ex.value))
          continue
        d.status = 'multicycle'
      if( rel is None ):
        d.detail = 'relationship not computable'
        continue
      d.rel = rel[c]
      if( d.status=='multicycle' ):
        ex = si.exceptions[w[0]]
        d.detail = 'multicycle %d%s: %s %s' % (int(ex.value), ' -start' if ex.start else (' -end' if ex.end else ''), c,
                                              fmt_ns(rel[c]))
      else:
        d.detail = '%s %s' % (c, fmt_ns(rel[c]))

  # ----- I/O ----------------------------------------------------------------------------------------------
  def _io( self ):
    si = self.si
    clock_src_ports = set()
    for ck in si.live_clocks():
      for s in ck.sources:
        k, n = untag(s)
        if( k=='port' ):
          clock_src_ports.add(base_and_bit(n)[0])
    by_start = {}
    by_end = {}
    for pt in self.timings:
      if( pt.path.start_kind=='port' ):
        by_start.setdefault(pt.path.start, []).append(pt)
      if( pt.path.end_kind=='port' ):
        by_end.setdefault(pt.path.end, []).append(pt)
    for p in self.db.objs['port']:
      d = self.db.objs['port'][p]
      direction = d.get('direction')
      ents = []
      removed = []
      for e in si.io.get(p, []):
        (ents if e.removed_by is None else removed).append(e)
      for name, e2 in si.io.items():
        if( name!=p and base_and_bit(name)[0]==p ):
          ents.extend(x for x in e2 if x.removed_by is None)
      kind = 'input' if direction in ('in', '?') else ('output' if direction=='out' else 'inout')
      pts = by_start.get(p, []) if kind!='output' else by_end.get(p, [])
      statuses = sorted(set(pt.setup.status for pt in pts if pt.setup is not None))
      case = self.consts.get(p)
      props = OrderedDict()
      for key in (('port', p),):
        props.update({k: v[0] for k, v in si.props.get(key, {}).items()})
      row = {'port': p, 'dir': direction, 'width': d.get('width', 1), 'kind': kind,
             'clock_source': p in clock_src_ports,
             'clocks': ', '.join(c for c in (self.node_clocks.get(p, ())) if True),
             'delays': [e for e in ents if (e.kind=='input') == (kind!='output')],
             'removed': removed, 'paths': len(pts), 'statuses': statuses,
             'case': case[0] if case is not None else None, 'props': props,
             'observed': self.io_observed.get(p)}
      row['missing_bits'] = []
      width = d.get('width') or 1
      mine = [e for e in row['delays']]
      if( width>1 and mine and not any(base_and_bit(e.port)[1] is None for e in mine) ):
        msb, lsb = d.get('msb'), d.get('lsb')
        if( msb is None or lsb is None ):
          msb, lsb = width - 1, 0
        covered = set(base_and_bit(e.port)[1] for e in mine)
        row['missing_bits'] = [i for i in range(min(msb, lsb), max(msb, lsb) + 1) if i not in covered]
      cut_all = pts and all(pt.setup.status in ('false_path', 'clock_groups') for pt in pts)
      if( row['clock_source'] ):
        row['state'] = 'clock'
      elif( case is not None ):
        row['state'] = 'constant'
      elif( not row['delays'] and pts and not cut_all ):
        row['state'] = 'unconstrained'
      elif( not row['delays'] and not pts ):
        row['state'] = 'no paths'
      elif( cut_all ):
        row['state'] = 'cut'
      else:
        row['state'] = 'constrained'
      self.io_rows.append(row)

  # ----- static checks ---------------------------------------------------------------------------------------
  def _static_checks( self ):
    si = self.si
    no_match_at = set((m.loc.file, m.loc.line) for m in si.messages if m.code=='SDC_NO_MATCH')
    for m in si.messages:
      if( m.code=='SDC_EMPTY_OBJECTS' and (m.loc.file, m.loc.line) in no_match_at ):
        continue
      if( m.severity in ('error', 'warning') or (m.severity=='info' and m.code) ):
        code = m.code or ('SDC_' + m.severity.upper())
        idx = -1
        for tr in si.trace:
          if( tr.file==m.loc.file and tr.line==m.loc.line ):
            idx = tr.idx
        self.add(code, m.severity, '%s (%s)' % (m.text, m.loc.short()), [], idx)
        if( m.loc.file ):
          self.findings[-1].loc = (m.loc.file, m.loc.line)
    if( self.graph.missing ):
      self.add('RTL_MODULE_NOT_SCANNED', 'warning', 'no RTL body found for module(s) %s: their registers and logic '
               'are unknown' % ', '.join(sorted(set(self.graph.missing))))
    for row in self.io_rows:
      if( row['missing_bits'] and row['state']=='constrained' ):
        what = 'set_input_delay' if row['kind']!='output' else 'set_output_delay'
        self.add('PARTIALLY_CONSTRAINED_PORT', 'warning', '%s port %s: %s covers only some bits; bit(s) %s have none'
                 % (row['kind'], row['port'], what, _bits_text(row['missing_bits'])), [row['port']],
                 hint='constrain the whole bus ([get_ports %s]) or the missing bits' % row['port'])
      if( row['state']=='unconstrained' ):
        what = 'set_input_delay' if row['kind']!='output' else 'set_output_delay'
        self.add('UNCONSTRAINED_%s' % ('INPUT' if row['kind']!='output' else 'OUTPUT'), 'warning',
                 '%s port %s has timed paths but no %s (the paths are not checked)' % (row['kind'], row['port'], what),
                 [row['port']], hint='add %s -clock <clock> ... [get_ports %s] or a false path' % (what, row['port']))
    for key, cl in self.reg_clocks.items():
      reg = self.graph.regs[key]
      if( not cl ):
        why = self._clock_trace(reg.clock_node)
        self.add('UNCLOCKED_REGISTER', 'warning', 'register %s (clock pin %s) is not reached by any SDC clock%s'
                 % (reg.cell, reg.clock_node, why), [reg.cell],
                 hint='define the clock at its source (create_clock / create_generated_clock)')
      elif( len(cl)>1 ):
        excl = all(self._group_of(a, b) is not None for a in cl for b in cl if a<b)
        if( not excl ):
          self.add('MULTIPLE_CLOCKS_ON_REGISTER', 'warning', 'register %s is clocked by %s; they are not exclusive '
                   '(set_clock_groups -logically_exclusive / set_case_analysis on the clock mux)'
                   % (reg.cell, ', '.join(cl)), [reg.cell])
    used = set()
    for ents in si.io.values():
      for e in ents:
        if( e.removed_by is None and e.clock ):
          used.add(e.clock)
    for ck in si.live_clocks():
      if( ck.virtual ):
        if( ck.name not in used ):
          self.add('VIRTUAL_CLOCK_UNUSED', 'info', 'virtual clock %s is not used by any input / output delay'
                   % ck.name, [ck.name], ck.idx)
        continue
      if( not self.clock_regs.get(ck.name) and ck.name not in used ):
        self.add('CLOCK_REACHES_NO_REGISTER', 'warning', 'clock %s reaches no register of the RTL' % ck.name,
                 [ck.name], ck.idx)
    seen_cdc = set()
    for pt in self.timings:
      if( not pt.lclk or not pt.cclk or pt.lclk==pt.cclk ):
        continue
      lc = si.clock(pt.lclk)
      cc = si.clock(pt.cclk)
      if( lc is None or cc is None or lc.virtual or cc.virtual ):
        continue
      if( self.clock_root.get(pt.lclk)==self.clock_root.get(pt.cclk) ):
        continue
      if( pt.setup.status not in ('timed', 'multicycle') ):
        continue
      key = (pt.lclk, pt.cclk)
      if( key in seen_cdc ):
        continue
      seen_cdc.add(key)
      n = sum(1 for x in self.timings if x.lclk==pt.lclk and x.cclk==pt.cclk and x.setup.status in ('timed', 'multicycle'))
      self.add('CDC_TIMED', 'warning', 'clocks %s -> %s come from different sources but %d path(s) between them are '
               'timed (setup %s)' % (pt.lclk, pt.cclk, n, fmt_ns(pt.setup.rel)), [pt.lclk, pt.cclk],
               hint='set_clock_groups -asynchronous, set_false_path or set_max_delay for the crossing')
    seen_mcp = set()
    for pt in self.timings:
      d = pt.setup
      if( d is None or d.status!='multicycle' or pt.rel is None ):
        continue
      ex_i = d.by[1]
      ex = si.exceptions[ex_i]
      if( ex.value<=1 or pt.hold.status=='multicycle' ):
        continue
      if( pt.rel['hold']>0 and ex_i not in seen_mcp ):
        seen_mcp.add(ex_i)
        ref = '-start' if ex.start else '-end'
        self.add('MCP_HOLD_NOT_ADJUSTED', 'warning', 'set_multicycle_path %d -setup %s (%s): the hold check moves with '
                 'it, hold relationship is +%s on %s -> %s' % (int(ex.value), ref, self.where(ex.idx),
                                                               fmt_ns(pt.rel['hold']), pt.lclk, pt.cclk), [], ex.idx,
                 hint='add set_multicycle_path %d -hold %s with the same -from / -to' % (int(ex.value) - 1,
                                                                                         '-start' if ex.start else '-end'))

  def _clock_trace( self, node ):
    seen = {node}
    work = [node]
    while( work ):
      n = work.pop()
      if( n in self.graph.regs ):
        return ': it is driven by the register %s_reg (a divided clock needs create_generated_clock)' % n
      for f in self.fanin.get(n, ()):
        if( f not in seen ):
          seen.add(f)
          work.append(f)
    roots = [n for n in seen if not self.fanin.get(n)]
    if( roots ):
      return ' (its source: %s)' % ', '.join(sorted(roots)[:3])
    return ''

  # ----- waveform -------------------------------------------------------------------------------------------
  def _wave( self ):
    si = self.si
    wave = self.wave
    refs = []
    for ck in si.live_clocks():
      for s in ck.sources:
        n = self.obj_node(s)
        if( n ):
          refs.append(n)
    for ca in si.cases:
      for o in ca.objects:
        n = self.obj_node(o)
        if( n ):
          refs.append(n)
    for row in self.io_rows:
      refs.append(row['port'])
    self.resolver = SignalResolver(wave, refs, self.wave_top, self.overrides)
    self.end_time = max(wave.end_time, 1)
    names = {}
    for r in set(refs):
      name, bit = self.resolver.resolve(r)
      if( name is not None ):
        names[r] = (name, bit)
    traces = wave.load(sorted(set(v[0] for v in names.values()))) if names else {}

    def trace_of( node ):
      if( node not in names ):
        return None
      name, bit = names[node]
      tr = traces.get(name)
      if( tr is not None and bit is not None ):
        tr = tr.bit(bit)
      return tr

    self.trace_of = trace_of
    self.wave_names = names
    for ck in si.live_clocks():
      srcs = [self.obj_node(s) for s in ck.sources if self.obj_node(s)]
      if( not srcs or not ck.period ):
        continue
      tr = trace_of(srcs[0])
      if( tr is None ):
        self.add('SIGNAL_NOT_FOUND', 'info', 'clock %s: source %s is not in the waveform' % (ck.name, srcs[0]),
                 [ck.name], ck.idx)
        continue
      self._check_clock(ck, tr, srcs[0])
    for ck in si.live_clocks():
      if( ck.generated and ck.name in self.measured and ck.master_clock in self.measured ):
        self._check_generated(ck)
    for i, ca in enumerate(si.cases):
      if( ca.value not in ('0', '1') ):
        continue
      for o in ca.objects:
        n = self.obj_node(o)
        tr = trace_of(n) if n else None
        if( tr is None ):
          continue
        self._check_case(ca, n, tr)
    self._check_inputs(trace_of)

  def _edges( self, tr ):
    rise, fall = [], []
    prev = None
    for t, v in zip(tr.times, tr.values):
      if( prev==0 and v==1 ):
        rise.append(t)
      elif( prev==1 and v==0 ):
        fall.append(t)
      prev = v
    return rise, fall

  def _check_clock( self, ck, tr, node ):
    rise, fall = self._edges(tr)
    info = {'signal': self.wave_names[node][0], 'node': node, 'rise': rise, 'fall': fall, 'period': None,
            'duty': None}
    self.measured[ck.name] = info
    if( len(rise)<3 ):
      self.add('CLOCK_NOT_TOGGLING', 'warning', 'clock %s: %s toggles %d time(s) in the waveform'
               % (ck.name, info['signal'], len(rise)), [ck.name], ck.idx)
      return
    per = [self.t2ns(b - a) for a, b in zip(rise, rise[1:])]
    period = statistics.median(per)
    info['period'] = period
    highs = []
    for r in rise:
      j = bisect.bisect_right(fall, r)
      if( j<len(fall) ):
        highs.append(self.t2ns(fall[j] - r))
    if( highs ):
      info['duty'] = statistics.median(highs) / period * 100.0
    tol = max(ck.period * 0.005, 0.002)
    bad = [(rise[k], rise[k + 1]) for k, p in enumerate(per) if abs(p - ck.period)>tol]
    if( bad ):
      self.add('CLOCK_PERIOD_MISMATCH', 'error', 'clock %s: %s has period %s in the waveform, the SDC says %s'
               % (ck.name, info['signal'], fmt_ns(statistics.median([self.t2ns(b - a) for a, b in bad])),
                  fmt_ns(ck.period)), [ck.name], ck.idx, bad[0][0], bad[-1][1],
               hint='the constraint is %s than the clock in the simulation' %
               ('slower (optimistic)' if ck.period>period else 'faster (pessimistic)'))
    if( info['duty'] is not None and len(ck.waveform)==2 ):
      want = (ck.waveform[1] - ck.waveform[0]) / ck.period * 100.0
      if( abs(info['duty'] - want)>2.0 ):
        self.add('CLOCK_DUTY_MISMATCH', 'warning', 'clock %s: duty cycle %.1f %% in the waveform, the SDC waveform '
                 'gives %.1f %%' % (ck.name, info['duty'], want), [ck.name], ck.idx, rise[0], rise[-1])

  def _check_generated( self, ck ):
    g = self.measured[ck.name]
    m = self.measured[ck.master_clock]
    master = self.si.clock(ck.master_clock)
    if( not g['rise'] or not m['rise'] or master is None ):
      return
    medges = sorted(m['rise'] + m['fall'])
    tol = max(self.ns2t(master.period * 0.01), 1)
    off = []
    for t in g['rise']:
      j = bisect.bisect_left(medges, t)
      near = min([abs(medges[k] - t) for k in (j - 1, j) if 0<=k<len(medges)] or [tol + 1])
      if( near>tol ):
        off.append(t)
    if( off ):
      self.add('GENERATED_CLOCK_EDGE_MISMATCH', 'warning', 'generated clock %s: %d rising edge(s) of %s do not line '
               'up with an edge of the master %s' % (ck.name, len(off), g['signal'], ck.master_clock), [ck.name],
               ck.idx, off[0], off[-1])

  def _check_case( self, ca, node, tr ):
    want = int(ca.value)
    bad = []
    start = None
    for i, (t, v) in enumerate(zip(tr.times, tr.values)):
      t_next = tr.times[i + 1] if i+1<len(tr.times) else self.end_time
      if( isinstance(v, int) and v!=want ):
        if( start is None ):
          start = t
        end = t_next
      else:
        if( start is not None ):
          bad.append((start, end))
          start = None
    if( start is not None ):
      bad.append((start, end))
    for a, b in bad:
      self.add('CASE_ANALYSIS_VIOLATED', 'error', 'set_case_analysis %s %s: the waveform has %s = %d for %s'
               % (ca.value, node, node, 1 - want, fmt_ns(self.t2ns(b - a))), [node], ca.idx, a, b,
               hint='the timing analysis assumes the constant; paths through %s are not checked in this mode' % node)

  def _check_inputs( self, trace_of ):
    si = self.si
    for row in self.io_rows:
      if( row['kind']=='output' or row['state'] in ('clock', 'constant', 'cut', 'no paths') ):
        continue
      tr = trace_of(row['port'])
      if( tr is None ):
        continue
      for e in row['delays']:
        ck = si.clock(e.clock)
        if( ck is None or ck.name not in self.measured ):
          continue
        meas = self.measured[ck.name]
        edges = meas['fall'] if e.clock_fall else meas['rise']
        if( len(edges)<2 ):
          continue
        mx = e.value('max')
        dmin, dmax = None, None
        late = []
        for t in tr.times[1:]:
          j = bisect.bisect_right(edges, t) - 1
          if( j<0 ):
            continue
          d = self.t2ns(t - edges[j])
          period = meas['period'] or ck.period
          if( d>period ):
            continue
          dmin = d if dmin is None else min(dmin, d)
          dmax = d if dmax is None else max(dmax, d)
          if( mx is not None and d>mx + 0.001 ):
            late.append((t, d))
        if( dmin is not None ):
          self.io_observed[row['port']] = (dmin, dmax)
          row['observed'] = (dmin, dmax)
        if( late ):
          self.add('INPUT_DELAY_EXCEEDED', 'warning', 'input %s changes %s after the %s edge of %s in the waveform; '
                   'set_input_delay -max is %s' % (row['port'], fmt_ns(max(d for _, d in late)),
                                                   'falling' if e.clock_fall else 'rising', ck.name, fmt_ns(mx)),
                   [row['port']], e.idxs[-1] if e.idxs else -1, late[0][0], late[-1][0],
                   hint='the external delay in the testbench is larger than the constraint')

  # ----- timeline ---------------------------------------------------------------------------------------------
  def window_ns( self ):
    periods = [c.period for c in self.si.live_clocks() if c.period]
    if( not periods ):
      return 100.0
    w = lcm_period(periods)
    if( w is None or w>50 * max(periods) ):
      w = 8 * max(periods)
    return max(w * 2, 4 * max(periods))

  def _align( self, ck ):
    """Offset (ns) of the ideal waveform: 0 = the SDC time origin, shared by all clocks (default).

    With align_ideal each ideal clock is moved onto the first measured rising edge of its source.
    """
    if( not self.align_ideal ):
      return 0.0
    m = self.measured.get(ck.name)
    if( m is not None and m['rise'] and ck.waveform ):
      first = self.t2ns(m['rise'][0])
      return first - ck.waveform[0]
    if( ck.generated and ck.master_clock ):
      master = self.si.clock(ck.master_clock)
      if( master is not None and master.name!=ck.name ):
        return self._align(master)
    return 0.0

  def ideal_edges( self, ck, t0_ns, t1_ns ):
    off = self._align(ck)
    return [(t + off, typ) for t, typ in edge_times(ck, t0_ns - off, t1_ns - off)]

  def _tracks( self ):
    si = self.si
    if( self.wave is None ):
      self.end_time = self.ns2t(self.window_ns())
    end_ns = self.t2ns(self.end_time)
    for ck in si.live_clocks():
      if( not ck.period ):
        continue
      tk = Track('sdc:' + ck.name, '%s  %s%s' % (ck.name, fmt_ns(ck.period), ' (virtual)' if ck.virtual else ''),
                 GROUP_ORDER[0], 'signal', meta={'clock': ck.name, 'ideal': True})
      off = self._align(ck)
      level = None
      if( ck.waveform ):
        T = ck.period
        x = (0 - off - ck.waveform[0]) % T
        level = 1 if (len(ck.waveform)==2 and x<(ck.waveform[1] - ck.waveform[0])) else 0
      tk.set(0, level)
      for t, typ in self.ideal_edges(ck, 0, end_ns):
        if( t<0 ):
          continue
        tk.set(self.ns2t(t), 1 if typ=='rise' else 0)
      self.tracks[tk.key] = tk
    if( self.wave is not None ):
      for name, m in self.measured.items():
        tr = self.trace_of(m['node'])
        if( tr is None ):
          continue
        tk = Track('wave:' + name, '%s  (%s)' % (m['signal'].split('.')[-1], name), GROUP_ORDER[1], 'signal',
                   list(tr.times), list(tr.values), 1, {'wave': m['signal'], 'clock': name})
        self.tracks[tk.key] = tk
      for ca in si.cases:
        for o in ca.objects:
          n = self.obj_node(o)
          tr = self.trace_of(n) if n else None
          if( tr is None or ('case:' + n) in self.tracks ):
            continue
          tk = Track('case:' + n, '%s  (case %s)' % (n, ca.value), GROUP_ORDER[2], 'signal', list(tr.times),
                     list(tr.values), 1, {'wave': self.wave_names[n][0]})
          self.tracks[tk.key] = tk
      for f in self.findings:
        if( f.code=='INPUT_DELAY_EXCEEDED' and f.objects ):
          n = f.objects[0]
          tr = self.trace_of(n)
          if( tr is None or ('in:' + n) in self.tracks ):
            continue
          tk = Track('in:' + n, n, GROUP_ORDER[3], 'signal', list(tr.times), list(tr.values),
                     self.db.objs['port'].get(n, {}).get('width', 1) or 1, {'wave': self.wave_names[n][0]})
          self.tracks[tk.key] = tk
    for f in self.findings:
      if( f.start is not None ):
        self.violations.append(Violation(f.code, f.severity, f.start, f.end if f.end is not None else f.start,
                                         f.message, f.objects))

  def track_groups( self ):
    groups = OrderedDict((g, []) for g in GROUP_ORDER)
    for tk in self.tracks.values():
      groups.setdefault(tk.group, []).append(tk)
    return OrderedDict((k, v) for k, v in groups.items() if v)

  def state_at( self, t ):
    return {k: tk.value_at(t) for k, tk in self.tracks.items()}

  def event_times( self ):
    ts = set()
    for tk in self.tracks.values():
      if( tk.key.startswith('sdc:') ):
        ts.update(tk.times)
    return sorted(ts)

  # ----- relationships for the GUI / report -------------------------------------------------------------------
  def arrows( self, pt, near_tick=0 ):
    """Launch -> capture arrows (setup, hold) on the ideal clock rows near a time."""
    if( pt is None or pt.rel is None or not pt.lclk or not pt.cclk ):
      return []
    lck = self.si.clock(pt.lclk)
    cck = self.si.clock(pt.cclk)
    if( lck is None or cck is None ):
      return []
    rel = pt.rel
    w = rel['window']
    near = self.t2ns(near_tick)
    k = max(0, int((near - rel['launch']) // w))
    base = k * w
    while( base + min(rel['launch'], rel['hold_launch'], rel['hold_capture'])<0 ):
      base += w
    out = []
    shift = 0.0
    out.append({'kind': 'setup', 'from': 'sdc:' + pt.lclk, 'to': 'sdc:' + pt.cclk,
                't0': self.ns2t(base + rel['launch']), 't1': self.ns2t(base + rel['capture'] + shift),
                'label': 'setup %s' % fmt_ns(pt.setup.rel if pt.setup.rel is not None else rel['setup'])})
    if( pt.hold is not None and pt.hold.status not in ('false_path', 'clock_groups') ):
      out.append({'kind': 'hold', 'from': 'sdc:' + pt.lclk, 'to': 'sdc:' + pt.cclk,
                  't0': self.ns2t(base + rel['hold_launch']), 't1': self.ns2t(base + rel['hold_capture'] + shift),
                  'label': 'hold %s' % fmt_ns(pt.hold.rel if pt.hold.rel is not None else rel['hold'])})
    return out

  def clock_matrix( self ):
    """{(launch, capture): {'paths': n, 'status': {...}, 'setup': rel, 'hold': rel, 'by': ...}}"""
    out = OrderedDict()
    for pt in self.timings:
      if( not pt.lclk or not pt.cclk ):
        continue
      key = (pt.lclk, pt.cclk)
      row = out.setdefault(key, {'paths': 0, 'status': OrderedDict(), 'setup': None, 'hold': None, 'timings': []})
      row['paths'] += 1
      row['timings'].append(pt)
      st = pt.setup.status
      row['status'][st] = row['status'].get(st, 0) + 1
      if( pt.setup.status in ('timed', 'multicycle') and pt.setup.rel is not None ):
        row['setup'] = pt.setup.rel if row['setup'] is None else min(row['setup'], pt.setup.rel)
      if( pt.hold.status in ('timed', 'multicycle') and pt.hold.rel is not None ):
        row['hold'] = pt.hold.rel if row['hold'] is None else max(row['hold'], pt.hold.rel)
    return out

  def summary_counts( self ):
    c = OrderedDict()
    for pt in self.timings:
      st = pt.setup.status if pt.setup is not None else '?'
      c[st] = c.get(st, 0) + 1
    return c

  def describe_point( self, node ):
    if( node in self.graph.regs ):
      return self.graph.regs[node].cell
    return node


def _bits_text( bits ):
  out = []
  start = prev = None
  for b in sorted(bits):
    if( start is None ):
      start = prev = b
    elif( b==prev + 1 ):
      prev = b
    else:
      out.append(str(start) if start==prev else '%d:%d' % (prev, start))
      start = prev = b
  if( start is not None ):
    out.append(str(start) if start==prev else '%d:%d' % (prev, start))
  return ', '.join(out)


def _ex_cmd( ex ):
  return {'false_path': 'set_false_path', 'multicycle': 'set_multicycle_path', 'max_delay': 'set_max_delay',
          'min_delay': 'set_min_delay'}[ex.kind]
