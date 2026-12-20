"""Pseudo power-sequence planner: UPF (+ optional RTL) -> control waveform.

Without a simulation there is no waveform, but the UPF already says which
control signals switch which supplies (``create_power_switch`` on/off state
functions and ack ports), which signals isolate (``set_isolation``) and
save / restore (``set_retention``), and which supply combinations are legal
(PST / ``add_power_state``).  The planner turns targets such as
``goto SLEEP`` or ``domain PD_CPU off`` into an ordered control sequence

  power-down : isolation on -> retention save -> switch off -> wait for ack
  power-up   : switch on -> wait for ack -> retention restore -> isolation off

and routes multi-domain transitions through legal PST states only
(breadth-first search, one supply change at a time).  The control values
that turn a switch on / off are solved from the UPF state functions.  The
result is an ordinary WaveDB, so the regular analysis, timeline, schematic
and checks run on it unchanged.
"""

import itertools
import os
import re
from collections import OrderedDict, deque
from dataclasses import dataclass, field

from ..power.analyzer import OFF, ON, UNKNOWN, PowerAnalysis, Track
from ..power.expr import LOGIC, NAME, SUPPLY, ExprError, compile_expr, parse_verilog_number, tokenize
from ..upf.builder import join_path
from ..wave.base import Trace, format_time
from .wavedb import PseudoWaveDB

FS_PER_TICK = 1000          # 1 tick = 1 ps
_UNITS_FS = {'s': 10 ** 15, 'ms': 10 ** 12, 'us': 10 ** 9, 'ns': 10 ** 6, 'ps': 10 ** 3, 'fs': 1}
_MAX_TOGGLES = 12           # controllable supplies considered by the path search
_MAX_LOGIC = 8              # logic signals considered when solving a power state


class PseudoError( Exception ):
  pass


def parse_ticks( text, default_unit='ns' ):
  """'10ns' / '1.5us' / '50' (= 50 ns) -> ticks (ps)."""
  m = re.match(r'^\s*([0-9]*\.?[0-9]+)\s*([a-zA-Z]*)\s*$', str(text))
  if( not m ):
    raise ValueError('bad time "%s"' % text)
  unit = (m.group(2) or default_unit).lower()
  if( unit not in _UNITS_FS ):
    raise ValueError('bad time unit in "%s"' % text)
  return int(round(float(m.group(1)) * _UNITS_FS[unit] / FS_PER_TICK))


def fmt_ns( ticks ):
  """Ticks -> parseable text ('100ns', '12.345ns')."""
  ns = ticks * FS_PER_TICK / 10.0 ** 6
  text = ('%.6f' % ns).rstrip('0').rstrip('.')
  return '%sns' % (text or '0')


def fmt_time( ticks ):
  return format_time(ticks, FS_PER_TICK) if ticks else '0 ns'


def parse_value( text ):
  """'0' / '1' / "1'b0" / 'h3 / 0.72 / x -> int, float or None."""
  s = str(text).strip()
  if( s.lower() in ('x', 'z', '?') ):
    return None
  if( "'" in s ):
    return parse_verilog_number(s)
  try:
    return int(s, 0)
  except ValueError:
    pass
  try:
    return float(s)
  except ValueError:
    raise ValueError('bad value "%s"' % text)


def value_text( v ):
  if( v is None ):
    return 'x'
  if( isinstance(v, float) ):
    return ('%.3f' % v).rstrip('0').rstrip('.') if v else '0.0'
  return str(v)


# -----------------------------------------------------------------------------
# data
# -----------------------------------------------------------------------------
@dataclass
class PseudoOptions:
  step: int = 10000          # spacing of control changes (10 ns)
  ack_delay: int = 50000     # switch acknowledge delay (50 ns) unless -ack_delay is given
  pulse: int = 10000         # save / restore pulse width (10 ns)
  hold: int = 200000         # time spent in each target state (200 ns)
  auto_ack: bool = True      # drive -ack_port nets from the switch model

  def set( self, key, value ):
    key = key.lower().replace('-', '_')
    if( key in ('step', 'ack_delay', 'pulse', 'hold') ):
      setattr(self, key, parse_ticks(value))
      return
    if( key=='auto_ack' ):
      self.auto_ack = str(value).lower() in ('1', 'on', 'true', 'yes')
      return
    raise ValueError('unknown option "%s" (step, ack_delay, pulse, hold, auto_ack)' % key)

  def copy( self ):
    return PseudoOptions(self.step, self.ack_delay, self.pulse, self.hold, self.auto_ack)

  def as_lines( self ):
    return ['option step      %s' % fmt_ns(self.step), 'option ack_delay %s' % fmt_ns(self.ack_delay),
            'option pulse     %s' % fmt_ns(self.pulse), 'option hold      %s' % fmt_ns(self.hold)]

  @classmethod
  def from_dict( cls, data ):
    opts = cls()
    for k, v in (data or {}).items():
      opts.set(k, v)
    return opts


@dataclass
class PseudoStep:
  time: int
  kind: str            # command: init goto domain supply set pulse wait label | action: iso save restore switch ack ...
  text: str
  level: int = 0       # 0 = scenario command, 1 = generated action
  line: int = 0
  signal: str = ''
  value: object = None
  seq: int = 0


@dataclass
class PseudoIssue:
  code: str
  severity: str
  message: str
  time: object = None
  line: int = 0


@dataclass
class Control:
  """A supply that the scenario can switch: a power switch output or a top-level supply port."""
  gid: str
  kind: str                  # 'switch' | 'supply'
  name: str                  # switch name / supply port name
  signal: str = ''           # pseudo supply signal path (kind 'supply')
  on_value: object = None    # supply voltage when ON
  on_assign: dict = None     # switch: control path -> value that turns it ON
  off_assign: dict = None    # switch: ... OFF
  depth: int = 0

  @property
  def toggleable( self ):
    if( self.kind=='supply' ):
      return True
    return self.on_assign is not None and self.off_assign is not None

  @property
  def short( self ):
    return self.name.split('/')[-1]


class _Evaluator( PowerAnalysis ):
  """Analyzer semantics evaluated on a plain {UPF path: value} dict."""

  def __init__( self, pi, network, supply_map ):
    super().__init__(pi, network, None, None, None, supply_map)
    self.unresolved = OrderedDict()
    self.resolved = OrderedDict((p, (p, None)) for p in self.logic_refs)
    self.values = {}

  def load( self, values ):
    self.values = values
    self._sw_cache = {}
    self._grp_cache = {}
    self._ps_cache = {}
    self._ps_stack = set()
    return self


# -----------------------------------------------------------------------------
# planner
# -----------------------------------------------------------------------------
class PseudoPlanner:

  def __init__( self, pi, network, plan=None, design=None, options=None, top=None, extra_supplies=() ):
    self.pi = pi
    self.net = network
    self.plan = plan
    self.design = design
    self.opts = options.copy() if options is not None else PseudoOptions()
    if( top ):
      self.top = top
    elif( design is not None and design.top is not None ):
      self.top = design.top.module
    else:
      self.top = 'upf_top'
    self.issues = []
    self._issue_keys = set()
    self.steps = []
    self.cmd_marks = []
    self.act_marks = []
    self.events = []            # [t, seq, path, value, state(0 pending / 1 applied / 2 cancelled), note]
    self._ev_by_path = {}
    self._seq = 0
    self.t = 0
    self.vals = {}
    self.line = 0
    self.low_level = False
    self.init_target = ''
    self.supply_map = OrderedDict()
    self.controls = OrderedDict()
    self._setup_supplies(set(extra_supplies or ()))
    self.ev = _Evaluator(pi, network, self.supply_map)
    self.signals = OrderedDict((p, list(u)) for p, u in self.ev.logic_refs.items())
    self.widths = {}
    self.kinds = {}
    for c in self.controls.values():
      self.signals[c.signal] = ['pseudo supply %s' % c.name]
      self.widths[c.signal] = 64
      self.kinds[c.signal] = 'real'
    self._setup_switches()
    self._order_controls()
    for path in self.signals:
      if( path not in self.widths ):
        self.widths[path] = self._rtl_width(path) or 1
    self._ack_paths = OrderedDict()
    for sw in pi.switches.values():
      for _, path, _ in sw.ack_ports:
        self._ack_paths[path] = sw.name
    self._scope_nets = {}
    self.iso_sources = self._compute_iso_sources()
    self._illegal_pst_rules = OrderedDict()
    for tr in getattr(pi, 'transitions', []):
      if( (not tr.legal) and tr.obj in pi.psts ):
        self._illegal_pst_rules.setdefault(tr.obj, []).append(tr)

  # ----- bookkeeping ------------------------------------------------------------------
  def issue( self, code, severity, message, key=None, time=None ):
    k = key or (code, message)
    if( k in self._issue_keys ):
      return
    self._issue_keys.add(k)
    self.issues.append(PseudoIssue(code, severity, message, self.t if time is None else time, self.line))

  def _step( self, kind, text, level, signal='', value=None, time=None ):
    self._seq += 1
    self.steps.append(PseudoStep(self.t if time is None else time, kind, text, level, self.line, signal, value, self._seq))

  def mark_command( self, text ):
    self.cmd_marks.append((self.t, text))

  def mark_action( self, text ):
    self.act_marks.append((self.t, text))

  def _event( self, t, path, value, note='' ):
    self._seq += 1
    applied = t<=self.t
    ev = [t, self._seq, path, value, 1 if applied else 0, note]
    self.events.append(ev)
    self._ev_by_path.setdefault(path, []).append(ev)
    if( applied ):
      self.vals[path] = value
    return ev

  def _latest( self, path ):
    for ev in reversed(self._ev_by_path.get(path, [])):
      if( ev[4]!=2 ):
        return ev[3]
    return self.vals.get(path)

  def set_signal( self, path, value, kind=None, text='', note='' ):
    if( path not in self.signals ):
      self.signals[path] = ['scenario']
      self.widths.setdefault(path, self._rtl_width(path) or 1)
    self._event(self.t, path, value, note or text)
    if( kind is not None ):
      self._step(kind, text or '%s = %s' % (path, value_text(value)), 1, path, value)

  def advance( self, dt, idle=False ):
    if( idle and dt>0 ):
      self.mark_action('-')
    t_new = self.t + max(0, int(dt))
    due = sorted([ev for ev in self.events if ev[4]==0 and ev[0]<=t_new], key=lambda e: (e[0], e[1]))
    for ev in due:
      self.vals[ev[2]] = ev[3]
      ev[4] = 1
    self.t = t_new

  def advance_to( self, t ):
    if( t>self.t ):
      self.advance(t - self.t)
      return True
    return t==self.t

  # ----- setup ------------------------------------------------------------------------
  def _entry_off( self, grp, entry ):
    """True = OFF, False = ON, None = don't care, '?' = unknown state name."""
    e = str(entry).strip()
    if( e in ('*', 'DONT_CARE', '') ):
      return None
    if( e in grp.states ):
      return grp.states[e] is None
    if( e.upper()=='OFF' ):
      return True
    if( e.upper() in ('ON', 'FULL_ON') ):
      return False
    return '?'

  def _setup_supplies( self, extra ):
    pst_off = set()
    for pst in self.pi.psts.values():
      for i, sup in enumerate(pst.supplies):
        grp = self.net.group_of_net(sup)
        if( grp is None ):
          continue
        for entries in pst.states.values():
          entry = entries[i] if i<len(entries) else '*'
          if( self._entry_off(grp, entry) is True ):
            pst_off.add(grp.gid)
    for gid, grp in self.net.groups.items():
      if( grp.driver_switch or not grp.sources ):
        continue
      named = any(n in extra for n in grp.nets + grp.ports + grp.sources)
      can_off = any(v is None for v in grp.states.values()) or gid in pst_off or named
      if( not can_off ):
        continue
      port = grp.sources[0]
      path = 'upf_supply/' + port.replace('#net', '').replace('/', '_')
      self.supply_map[port] = path
      on_v = grp.nominal if grp.nominal is not None else 1.0
      self.controls[gid] = Control(gid, 'supply', port, signal=path, on_value=float(on_v))

  def _rtl_width( self, path ):
    if( self.design is None or '[' in path ):
      return None
    parts = path.split('/')
    node = self.design.find('/'.join(parts[:-1]))
    if( node is None ):
      return None
    port = node.port(parts[-1])
    if( port is not None and isinstance(port.width, int) and port.width>0 ):
      return port.width
    w = node.nets.get(parts[-1]) if isinstance(node.nets, dict) else None
    return w if isinstance(w, int) and w>0 else None

  def _switch_values( self, sw ):
    paths = list(OrderedDict.fromkeys(sw.control_ports.values()))
    lits = set()
    for st in sw.on_states + sw.off_states + sw.partial_states + sw.error_states:
      try:
        for kind, tok in tokenize(st.expr):
          if( kind=='num' ):
            v = parse_verilog_number(tok)
            if( isinstance(v, int) and 0<=v<256 ):
              lits.add(v)
      except ExprError:
        pass
    values = sorted({0, 1} | lits)
    return paths, values

  def switch_truth( self, sw, assign ):
    """(on, off, partial, error) truth values; input supplies assumed ON."""

    def resolver( ident ):
      if( ident in sw.control_ports ):
        return (LOGIC, assign.get(sw.control_ports[ident]))
      if( ident in sw.input_ports ):
        return (SUPPLY, 'FULL_ON')
      path = join_path(sw.scope, ident)
      if( path in assign ):
        return (LOGIC, assign[path])
      return (NAME, ident)

    def any_true( states ):
      res = False
      for st in states:
        try:
          v = compile_expr(st.expr).truth(resolver)
        except ExprError:
          v = None
        if( v is True ):
          return True
        if( v is None ):
          res = None
      return res

    return any_true(sw.on_states), any_true(sw.off_states), any_true(sw.partial_states), any_true(sw.error_states)

  def _solve_switch( self, sw ):
    """Control assignments that turn the switch ON / OFF, plus static UPF checks."""
    paths, values = self._switch_values(sw)
    if( not sw.on_states ):
      return {}, None
    if( len(paths)>10 ):
      self.issue('PSEUDO_SWITCH_TOO_COMPLEX', 'warning', 'power switch %s: %d control ports, not solved' % (sw.name, len(paths)))
      return None, None
    on_sols = []
    off_sols = []
    overlap = []
    gap = []
    for combo in itertools.product(values, repeat=len(paths)):
      a = dict(zip(paths, combo))
      on, off, part, err = self.switch_truth(sw, a)
      if( err is True ):
        continue
      if( on is True and off is True ):
        overlap.append(a)
        continue
      if( on is True ):
        on_sols.append(a)
        continue
      is_off = off is True or (on is False and not sw.off_states)
      if( is_off and part is not True ):
        off_sols.append(a)
      elif( part is not True and sw.off_states ):
        gap.append(a)
    if( overlap ):
      txt = ', '.join('%s=%s' % kv for kv in overlap[0].items())
      self.issue('SWITCH_STATE_OVERLAP', 'error', 'power switch %s: -on_state and -off_state are both true for %s (%s)'
                 % (sw.name, txt, sw.loc.short()))
    if( gap and on_sols and off_sols ):
      txt = ', '.join('%s=%s' % kv for kv in gap[0].items())
      self.issue('SWITCH_STATE_GAP', 'warning', 'power switch %s: no on / off / partial state is true for %s (%s)'
                 % (sw.name, txt, sw.loc.short()))
    if( not on_sols ):
      self.issue('PSEUDO_SWITCH_UNSOLVABLE', 'error', 'power switch %s: no control value makes -on_state true' % sw.name)
    if( not off_sols ):
      self.issue('PSEUDO_SWITCH_UNSOLVABLE', 'error', 'power switch %s: no control value makes -off_state true' % sw.name)
    if( not on_sols or not off_sols ):
      return (on_sols[0] if on_sols else None), (off_sols[0] if off_sols else None)
    best = None
    for a in on_sols:
      for b in off_sols:
        d = sum(1 for p in paths if a.get(p)!=b.get(p))
        if( best is None or d<best[0] ):
          best = (d, a, b)
    return best[1], best[2]

  def _setup_switches( self ):
    for sw in self.pi.switches.values():
      grp = None
      for g in self.net.groups.values():
        if( g.driver_switch==sw.name ):
          grp = g
          break
      if( grp is None ):
        self.issue('PSEUDO_SWITCH_UNUSED', 'warning', 'power switch %s drives no supply group' % sw.name)
        continue
      on_a, off_a = self._solve_switch(sw)
      self.controls[grp.gid] = Control(grp.gid, 'switch', sw.name, on_assign=on_a, off_assign=off_a)

  def _order_controls( self ):
    """Domain definition order; depth = distance from the chip-level supplies."""
    order = []
    for dom in self.pi.domains.values():
      grp = self.net.domain_power_group(dom)
      if( grp is not None and grp.gid in self.controls and grp.gid not in order ):
        order.append(grp.gid)
    for gid in self.controls:
      if( gid not in order ):
        order.append(gid)

    def depth( gid, seen=() ):
      c = self.controls[gid]
      if( c.kind=='supply' or gid in seen ):
        return 0
      sw = self.pi.switches[c.name]
      d = 0
      for net in sw.input_ports.values():
        grp = self.net.group_of_net(net)
        if( grp is not None and grp.gid in self.controls ):
          d = max(d, depth(grp.gid, seen + (gid,)) + 1)
      return d

    self.controls = OrderedDict((g, self.controls[g]) for g in order)
    for gid, c in self.controls.items():
      c.depth = depth(gid)

  def _domains_matching( self, spec ):
    out = set()
    spec = spec.strip()
    for name, dom in self.pi.domains.items():
      prim = dom.supply.get('primary', '')
      cands = {name, name.split('/')[-1], prim, prim.split('/')[-1], name + '.primary',
               name.split('/')[-1] + '.primary'}
      if( spec in cands ):
        out.add(name)
    return out

  def domain_can_be_off( self, dname ):
    dom = self.pi.domains.get(dname)
    grp = self.net.domain_power_group(dom) if dom is not None else None
    return grp is not None and grp.gid in self.controls

  def _input_driver_domains( self, path, port ):
    """Domains that drive an input port (RTL connectivity of the parent scope)."""
    from ..power.cells import ScopeNets
    out = set()
    if( self.design is None or self.plan is None ):
      return out
    node = self.design.find(path)
    if( node is None or node.parent is None ):
      return out
    key = node.parent.path
    if( key not in self._scope_nets ):
      self._scope_nets[key] = ScopeNets(node.parent)
    for kind, ppath, pname, pdir in self._scope_nets[key].peers(node, port):
      if( kind=='child' and pdir in ('out', 'inout') ):
        out.add(self.plan.dom_of(ppath))
      elif( kind!='child' and pdir in ('in', 'inout') ):
        out.add(self.plan.dom_of(node.parent.path))
    return out

  def _compute_iso_sources( self ):
    """Isolation strategy -> domains whose power-down requires it to be enabled."""
    out = OrderedDict()
    switchable = [d for d in self.pi.domains if self.domain_can_be_off(d)]
    for iso in self.pi.isolations.values():
      if( iso.no_isolation ):
        continue
      src = set()
      if( iso.applies_to in ('outputs', 'both', '') ):
        src.add(iso.domain)
      if( iso.applies_to in ('inputs', 'both', '') ):
        found = False
        if( self.plan is not None ):
          for (path, port), cells in self.plan.port_cells.items():
            for c in cells:
              if( c.strategy==iso.key and c.direction in ('in', 'inout') ):
                found = True
                src.update(d for d in self._input_driver_domains(path, port) if d and d!=iso.domain)
        if( iso.source ):
          src.update(self._domains_matching(iso.source))
          found = True
        if( not found and iso.applies_to=='inputs' ):
          src.update(d for d in switchable if d!=iso.domain)
          self.issue('PSEUDO_ISO_INPUT_DRIVERS', 'info',
                     'isolation %s (inputs): drivers unknown without RTL, enabled whenever another switchable domain is off'
                     % iso.name)
      out[iso.key] = src
    return out

  # ----- evaluation ------------------------------------------------------------------------
  def dom_power( self, vals ):
    """Domain -> ON / OFF from the supplies alone (acks ignored)."""
    self.ev.load(vals)
    out = OrderedDict()
    for dom in self.pi.domains.values():
      p, g = self.net.domain_nets(dom)
      ps = self.ev.net_state(p) if p else UNKNOWN
      gs = self.ev.net_state(g) if g else ON
      if( ps==ON and gs==ON ):
        out[dom.name] = ON
      elif( ps==OFF or gs==OFF ):
        out[dom.name] = OFF
      else:
        out[dom.name] = ps if ps!=ON else gs
    return out

  def group_states( self, vals ):
    self.ev.load(vals)
    return {gid: self.ev.group_state(gid) for gid in self.net.groups}

  def pst_names( self, vals ):
    """PST name -> set of matching state names."""
    gs = self.group_states(vals)
    out = OrderedDict()
    for pst in self.pi.psts.values():
      names = set()
      for sname, entries in pst.states.items():
        ok = True
        for sup, entry in zip(pst.supplies, entries):
          grp = self.net.group_of_net(sup)
          if( grp is None ):
            ok = False
            break
          want = self._entry_off(grp, entry)
          if( want is None ):
            continue
          if( want=='?' or want!=(gs[grp.gid]==OFF) ):
            ok = False
            break
        if( ok ):
          names.add(sname)
      out[pst.name] = names
    return out

  def legal( self, vals ):
    return all(names for names in self.pst_names(vals).values())

  def _edge_ok( self, a_names, b_names ):
    for pst, rules in self._illegal_pst_rules.items():
      a = a_names.get(pst, set())
      b = b_names.get(pst, set())
      for x in a - b:
        for y in b - a:
          if( any(r.matches(x, y) for r in rules) ):
            return False
    return True

  def object_states( self, obj, vals ):
    self.ev.load(vals)
    st = self.ev.object_states(obj)
    return set(st) if st else set()

  def intent( self, c, vals ):
    if( c.kind=='supply' ):
      v = vals.get(c.signal)
      return isinstance(v, (int, float)) and v>0
    sw = self.pi.switches[c.name]
    on, _, _, _ = self.switch_truth(sw, vals)
    return on is True

  def toggle_keys( self ):
    keys = [g for g, c in self.controls.items() if c.toggleable]
    return keys[:_MAX_TOGGLES]

  def apply_intents( self, vals, intents ):
    out = dict(vals)
    for gid, on in intents.items():
      c = self.controls[gid]
      if( c.kind=='supply' ):
        out[c.signal] = c.on_value if on else 0.0
      else:
        a = c.on_assign if on else c.off_assign
        if( a is not None ):
          out.update(a)
    return out

  # ----- path search ---------------------------------------------------------------------
  def plan_path( self, goal, max_states=5000 ):
    """Shortest list of (gid, on) toggles from the current values to a vector with
    goal(vals) true, visiting legal PST states only.  None if there is no such path."""
    keys = self.toggle_keys()
    start = tuple(self.intent(self.controls[g], self.vals) for g in keys)

    def vals_of( vec ):
      return self.apply_intents(self.vals, dict(zip(keys, vec)))

    if( goal(vals_of(start)) ):
      return []
    parent = {start: None}
    queue = deque([start])
    while( queue ):
      vec = queue.popleft()
      names = self.pst_names(vals_of(vec))
      for i, gid in enumerate(keys):
        nxt = list(vec)
        nxt[i] = not nxt[i]
        nxt = tuple(nxt)
        if( nxt in parent ):
          continue
        nvals = vals_of(nxt)
        nnames = self.pst_names(nvals)
        if( not all(nnames.values()) or not self._edge_ok(names, nnames) ):
          continue
        parent[nxt] = (vec, gid, nxt[i])
        if( goal(nvals) ):
          path = []
          cur = nxt
          while( parent[cur] is not None ):
            prev, g, on = parent[cur]
            path.append((g, on))
            cur = prev
          return list(reversed(path))
        queue.append(nxt)
        if( len(parent)>max_states ):
          return None
    return None

  def _vectors_by_distance( self, start ):
    """Intent vectors in order of increasing Hamming distance from start: (distance, vector)."""
    n = len(start)
    for d in range(n + 1):
      for flips in itertools.combinations(range(n), d):
        vec = list(start)
        for i in flips:
          vec[i] = not vec[i]
        yield d, tuple(vec)

  def direct_path( self, goal ):
    """Toggles (ignoring legality) to the nearest vector with goal(vals) true:
    power-downs first (deepest first), then power-ups (supplies first)."""
    keys = self.toggle_keys()
    start = tuple(self.intent(self.controls[g], self.vals) for g in keys)
    best = None
    for d, vec in self._vectors_by_distance(start):
      if( goal(self.apply_intents(self.vals, dict(zip(keys, vec)))) ):
        best = (d, vec)
        break
    if( best is None ):
      return None
    offs = [(g, False) for g, a, b in zip(keys, best[1], start) if a!=b and not a]
    ons = [(g, True) for g, a, b in zip(keys, best[1], start) if a!=b and a]
    offs.sort(key=lambda x: -self.controls[x[0]].depth)
    ons.sort(key=lambda x: self.controls[x[0]].depth)
    return offs + ons

  # ----- protocol --------------------------------------------------------------------------
  def _iso_pairs( self, iso ):
    senses = iso.senses or []
    out = []
    for i, sig in enumerate(iso.signals):
      sense = senses[i] if i<len(senses) else (senses[0] if senses else 'high')
      out.append((sig, 0 if sense=='low' else 1))
    return out

  def iso_required( self, iso, power ):
    return any(power.get(d)!=ON for d in self.iso_sources.get(iso.key, ()))

  def _active_isos( self ):
    return [i for i in self.pi.isolations.values() if not i.no_isolation]

  def _isolate( self, down ):
    acts = OrderedDict()
    for iso in self._active_isos():
      if( not (self.iso_sources.get(iso.key, set()) & set(down)) ):
        continue
      pairs = self._iso_pairs(iso)
      if( not pairs ):
        self.issue('PSEUDO_NO_ISOLATION_SIGNAL', 'warning',
                   'isolation %s has no -isolation_signal; %s is powered down unisolated' % (iso.name, iso.domain),
                   key=('noiso', iso.key))
        continue
      for sig, val in pairs:
        acts.setdefault((sig, val), []).append(iso.name)
    done = False
    for (sig, val), names in acts.items():
      if( self.vals.get(sig)!=val ):
        if( not done ):
          self.mark_action('isolate %s' % ', '.join(d.split('/')[-1] for d in down))
        text = 'isolation on: %s (%s power-down)' % (', '.join(names), ', '.join(d.split('/')[-1] for d in down))
        self.set_signal(sig, val, 'iso', text, note=text)
        done = True
    if( done ):
      self.advance(self.opts.step)

  def _release_isolation( self, up, keep=(), all_up=False ):
    power = self.dom_power(self.vals)
    sigs = OrderedDict()
    for iso in self._active_isos():
      relevant = all_up or bool(self.iso_sources.get(iso.key, set()) & set(up))
      if( not relevant ):
        continue
      for sig, val in self._iso_pairs(iso):
        sigs.setdefault((sig, 1 - val), []).append(iso.name)
    done = False
    for (sig, inactive), names in sigs.items():
      if( sig in keep ):
        continue
      users = [i for i in self._active_isos() if sig in i.signals]
      if( any(self.iso_required(i, power) for i in users) ):
        continue
      if( self.vals.get(sig)!=inactive ):
        if( not done ):
          self.mark_action('release isolation')
        text = 'isolation off: %s' % ', '.join(names)
        self.set_signal(sig, inactive, 'iso', text, note=text)
        done = True
    if( done ):
      self.advance(self.opts.step)

  def _ret_levels( self, ret ):
    save_on = 0 if ret.save_sense in ('low', 'negedge') else 1
    restore_on = 0 if ret.restore_sense in ('low', 'negedge') else 1
    return save_on, restore_on

  def _retention( self, doms, kind ):
    rets = [r for r in self.pi.retentions.values() if (not r.no_retention) and r.domain in doms]
    done = False
    for ret in rets:
      save_on, restore_on = self._ret_levels(ret)
      sig = ret.save_signal if kind=='save' else ret.restore_signal
      level = save_on if kind=='save' else restore_on
      if( not sig ):
        self.issue('PSEUDO_NO_RETENTION_SIGNAL', 'warning', 'retention %s has no -%s_signal' % (ret.name, kind),
                   key=('noret', ret.key, kind))
        continue
      label = '%s %s' % (kind, ret.name.split('/')[-1])
      same = ret.save_signal==ret.restore_signal
      if( same ):
        if( self.vals.get(sig)!=level ):
          text = 'retention %s: %s (%s %s)' % (kind, ret.name, ret.save_sense if kind=='save' else ret.restore_sense, sig)
          self.mark_action(label)
          self.set_signal(sig, level, kind, text, note=text)
          done = True
        continue
      text = 'retention %s pulse: %s (%s)' % (kind, ret.name, fmt_time(self.opts.pulse))
      self.mark_action(label)
      self.set_signal(sig, level, kind, text, note=text)
      self.advance(self.opts.pulse)
      self.set_signal(sig, 1 - level, None, note='%s end' % text)
      done = True
    if( done ):
      self.advance(self.opts.step)

  def _ack_delay( self, sw ):
    best = None
    for text in sw.ack_delays.values():
      try:
        d = parse_ticks(text)
      except ValueError:
        continue
      best = d if best is None else max(best, d)
    return best if best is not None else self.opts.ack_delay

  def update_acks( self ):
    """Schedule ack port changes that follow the switch model; returns the wait time."""
    if( not self.opts.auto_ack ):
      return 0
    self.ev.load(self.vals)
    wait = 0
    for sw in self.pi.switches.values():
      if( not sw.ack_ports ):
        continue
      on = self.ev.switch_state(sw)==ON
      wants = []
      for port, path, expr in sw.ack_ports:
        want = 1 if on else 0
        if( expr ):

          def resolver( ident, sw=sw ):
            if( ident in sw.control_ports ):
              return (LOGIC, self.vals.get(sw.control_ports[ident]))
            return (NAME, ident)

          try:
            tv = compile_expr(expr).truth(resolver)
            if( tv is not None ):
              want = 1 if tv else 0
          except ExprError:
            pass
        wants.append((path, want))
      if( all(self._latest(p)==w for p, w in wants) ):
        continue
      d = self._ack_delay(sw)
      for p, w in wants:
        for ev in self._ev_by_path.get(p, []):
          if( ev[4]==0 ):
            ev[4] = 2
        text = '%s ack: %s = %d' % (sw.short_name, p, w)
        self._event(self.t + d, p, w, text)
        self._step('ack', text, 1, p, w, time=self.t + d)
      wait = max(wait, d)
    return wait

  def transition( self, changes, kind, text, keep=() ):
    """Apply supply / switch control changes with the power-down / power-up protocol."""
    before = self.dom_power(self.vals)
    after_vals = dict(self.vals)
    after_vals.update(changes)
    after = self.dom_power(after_vals)
    down = [d for d in before if before[d]==ON and after[d]!=ON]
    up = [d for d in before if before[d]!=ON and after[d]==ON]
    if( down ):
      self._isolate(down)
      self._retention(down, 'save')
    self.mark_action(text)
    first = True
    for path, v in changes.items():
      self.set_signal(path, v, kind if first else None, text, note=text)
      first = False
    wait = self.update_acks()
    self.advance(wait + self.opts.step)
    if( up ):
      self._retention(up, 'restore')
      self._release_isolation(up, keep)
    return down, up

  def toggle( self, gid, on, keep=() ):
    c = self.controls[gid]
    if( c.kind=='supply' ):
      changes = {c.signal: (c.on_value if on else 0.0)}
      text = 'supply %s %s' % (c.name, 'on' if on else 'off')
      kind = 'supply'
    else:
      a = c.on_assign if on else c.off_assign
      if( a is None ):
        self.issue('PSEUDO_SWITCH_UNSOLVABLE', 'error', 'power switch %s cannot be turned %s' % (c.name, 'on' if on else 'off'))
        return
      changes = dict(a)
      text = 'switch %s %s (%s)' % (c.short, 'on' if on else 'off', ', '.join('%s=%s' % kv for kv in a.items()))
      kind = 'switch'
    return self.transition(changes, kind, text, keep)

  def run_path( self, path, keep=() ):
    for gid, on in path:
      self.toggle(gid, on, keep)

  # ----- initial state ----------------------------------------------------------------------
  def initialize( self, target='auto' ):
    """Set every signal at t = 0 (no protocol): all supplies on, then the target state."""
    vals = OrderedDict((p, 0) for p in self.signals)
    for c in sorted(self.controls.values(), key=lambda x: x.depth):
      if( c.kind=='supply' ):
        vals[c.signal] = c.on_value
      elif( c.on_assign ):
        vals.update(c.on_assign)
    for ret in self.pi.retentions.values():
      if( ret.no_retention ):
        continue
      save_on, restore_on = self._ret_levels(ret)
      if( ret.save_signal ):
        vals[ret.save_signal] = 1 - save_on
      if( ret.restore_signal and ret.restore_signal!=ret.save_signal ):
        vals[ret.restore_signal] = 1 - restore_on
    for iso in self._active_isos():
      for sig, val in self._iso_pairs(iso):
        vals[sig] = 1 - val
    target = (target or 'auto').strip()
    chosen = target
    keys = self.toggle_keys()
    if( target.lower() in ('auto', 'all_on', 'allon') ):
      chosen = 'all_on'
      if( self.pi.psts and not self.legal(vals) ):
        first = self.default_init()
        if( first!='all_on' ):
          target = first
          chosen = first
    if( chosen!='all_on' ):
      tgt = self.resolve_target(target)
      if( tgt is None ):
        self.issue('PSEUDO_UNKNOWN_TARGET', 'error', 'init: unknown state "%s" (all_on used)' % target)
        chosen = 'all_on'
      else:
        goal = self.goal_of(tgt)
        sol = None
        for vec in sorted(itertools.product((True, False), repeat=len(keys)), key=lambda v: -sum(v)):
          cand = self.apply_intents(vals, dict(zip(keys, vec)))
          if( goal(cand) ):
            sol = cand
            break
        if( sol is None and tgt[0]=='pstate' ):
          sol = self._solve_state_values(vals, tgt[1], tgt[2])
        if( sol is None ):
          self.issue('PSEUDO_STATE_UNREACHABLE', 'error', 'init: state %s cannot be reached' % target)
          chosen = 'all_on'
        else:
          vals = OrderedDict(sol)
    power = self.dom_power(vals)
    for iso in self._active_isos():
      if( self.iso_required(iso, power) ):
        for sig, val in self._iso_pairs(iso):
          vals[sig] = val
    self.ev.load(vals)
    for sw in self.pi.switches.values():
      on = self.ev.switch_state(sw)==ON
      for port, path, expr in sw.ack_ports:
        want = 1 if on else 0
        if( expr ):
          try:
            tv = compile_expr(expr).truth(lambda ident, sw=sw: (LOGIC, vals.get(sw.control_ports[ident]))
                                          if ident in sw.control_ports else (NAME, ident))
            if( tv is not None ):
              want = 1 if tv else 0
          except ExprError:
            pass
        vals[path] = want
    self.vals = {}
    for p, v in vals.items():
      self._event(0, p, v, 'init')
    self.init_target = chosen
    self._step('init', 'init %s' % chosen, 0)
    self.mark_command('init %s' % chosen)
    self.mark_action('-')
    return chosen

  def default_init( self ):
    """Initial state of the automatic scenario: the PST state with the most supplies on."""
    if( not self.pi.psts ):
      return 'all_on'
    pst = list(self.pi.psts.values())[0]
    best = None
    for sname, entries in pst.states.items():
      ons = 0
      for sup, entry in zip(pst.supplies, entries):
        grp = self.net.group_of_net(sup)
        if( grp is not None and self._entry_off(grp, entry) is False ):
          ons += 1
      if( best is None or ons>best[0] ):
        best = (ons, sname)
    return best[1] if best else 'all_on'

  # ----- targets ------------------------------------------------------------------------------
  def power_state_objects( self ):
    return OrderedDict((obj, [p.name for p in defs]) for obj, defs in self.ev._ps_defs.items())

  def resolve_target( self, name ):
    """'all_on' | PST state | PST.STATE | OBJ.STATE | OBJ:STATE | unique power state name."""
    n = name.strip()
    if( n.lower() in ('all_on', 'allon') ):
      return ('all_on', '', '')
    objs = self.power_state_objects()
    for sep in (':', '.'):
      if( sep not in n ):
        continue
      obj, st = n.rsplit(sep, 1)
      if( obj in self.pi.psts and st in self.pi.psts[obj].states ):
        return ('pst', obj, st)
      cands = [o for o in objs if o==obj] or [o for o in objs if o.split('/')[-1]==obj]
      if( not cands ):
        pk = [k for k in self.pi.psts if k.split('/')[-1]==obj]
        if( pk and st in self.pi.psts[pk[0]].states ):
          return ('pst', pk[0], st)
      if( len(cands)==1 and st in objs[cands[0]] ):
        return ('pstate', cands[0], st)
    for pst in self.pi.psts.values():
      if( n in pst.states ):
        return ('pst', pst.name, n)
    hits = [(o, n) for o, states in objs.items() if n in states]
    if( len(hits)==1 ):
      return ('pstate', hits[0][0], n)
    return None

  def goal_of( self, tgt ):
    kind, obj, st = tgt
    if( kind=='pst' ):
      return lambda vals: st in self.pst_names(vals).get(obj, set())
    if( kind=='pstate' ):
      return lambda vals: st in self.object_states(obj, vals)
    keys = self.toggle_keys()
    return lambda vals: all(self.intent(self.controls[g], vals) for g in keys)

  def _logic_vars( self, obj, state ):
    """Logic paths (not switch controls / acks / supplies) that a power state depends on."""
    ctrl = set(c.signal for c in self.controls.values() if c.kind=='supply')
    out = OrderedDict()
    seen = set()

    def visit( o, only=None ):
      if( o in seen ):
        return
      seen.add(o)
      for ps in self.ev._ps_defs.get(o, []):
        if( only is not None and ps.name!=only ):
          continue
        for text in (ps.supply_expr, ps.logic_expr):
          if( not text ):
            continue
          try:
            expr = compile_expr(text)
            toks = tokenize(text)
          except ExprError:
            continue
          lits = set()
          for kind, tok in toks:
            if( kind=='num' ):
              v = parse_verilog_number(tok)
              if( isinstance(v, int) and 0<=v<256 ):
                lits.add(v)
          for ident in expr.identifiers():
            kind = self.ev._upf_object_kind(ident, ps)
            base = ident.split('[')[0]
            if( kind is None ):
              path = join_path(ps.scope, ident)
              if( path not in ctrl and path not in self._ack_paths ):
                out.setdefault(path, set()).update({0, 1} | lits)
            elif( kind=='object' ):
              for cand in (join_path(ps.scope, base), base):
                if( cand in self.ev._ps_defs ):
                  visit(cand)
                  break
              else:
                if( base in self.pi.domains ):
                  visit(self.pi.domains[base].supply.get('primary', ''))

    visit(obj, state)
    return OrderedDict((p, sorted(v)) for p, v in list(out.items())[:_MAX_LOGIC])

  def _solve_state_values( self, base_vals, obj, state, budget=20000 ):
    keys = self.toggle_keys()
    logic = self._logic_vars(obj, state)
    paths = list(logic)
    combos = list(itertools.product(*[logic[p] for p in paths]))[:256] if paths else [()]
    ranked = sorted(combos, key=lambda c: sum(1 for p, v in zip(paths, c) if base_vals.get(p)!=v))
    start = tuple(self.intent(self.controls[g], base_vals) for g in keys)
    best = None
    spent = 0
    for hd, vec in self._vectors_by_distance(start):
      if( best is not None and best[0]==0 and hd>best[1] ):
        break
      if( spent>budget ):
        break
      vals = self.apply_intents(base_vals, dict(zip(keys, vec)))
      legal = self.legal(vals)
      if( best is not None and (best[0], best[1])<=(0 if legal else 1, hd) ):
        continue
      for combo in ranked:
        spent += 1
        cand = dict(vals)
        cand.update(zip(paths, combo))
        if( state in self.object_states(obj, cand) ):
          ld = sum(1 for p, v in zip(paths, combo) if base_vals.get(p)!=v)
          key = (0 if legal else 1, hd, ld)
          if( best is None or key<best[:3] ):
            best = key + (cand, vec, dict(zip(paths, combo)))
          break
    if( best is None ):
      return None
    return best[3]

  def solve_state( self, obj, state ):
    """(intent vector dict, logic assignment) for an add_power_state target, or None."""
    keys = self.toggle_keys()
    logic = self._logic_vars(obj, state)
    sol = self._solve_state_values(self.vals, obj, state)
    if( sol is None ):
      return None
    intents = {g: self.intent(self.controls[g], sol) for g in keys}
    assign = OrderedDict((p, sol.get(p)) for p in logic)
    return intents, assign, self.legal(sol)

  # ----- commands -----------------------------------------------------------------------------
  def cmd_goto( self, target ):
    tgt = self.resolve_target(target)
    self._step('goto', 'goto %s' % target, 0)
    self.mark_command('goto %s' % target)
    if( tgt is None ):
      self.issue('PSEUDO_UNKNOWN_TARGET', 'error', 'goto: unknown state "%s"' % target)
      return
    kind, obj, st = tgt
    keep = ()
    assign = OrderedDict()
    if( kind=='pstate' ):
      sol = self.solve_state(obj, st)
      if( sol is None ):
        self.issue('PSEUDO_STATE_UNREACHABLE', 'error', 'goto %s: no supply / control combination satisfies %s.%s'
                   % (target, obj, st))
        return
      intents, assign, legal = sol
      if( not legal ):
        self.issue('PSEUDO_STATE_NOT_IN_PST', 'warning', 'goto %s: %s.%s is only reachable in a supply combination that is not a PST state'
                   % (target, obj, st))
      keys = list(intents)
      want = tuple(intents[g] for g in keys)

      def goal( vals ):
        return tuple(self.intent(self.controls[g], vals) for g in keys)==want
      keep = tuple(p for p, v in assign.items())
    else:
      goal = self.goal_of(tgt)
    path = self.plan_path(goal)
    if( path is None ):
      path = self.direct_path(goal)
      if( path is None ):
        self.issue('PSEUDO_STATE_UNREACHABLE', 'error', 'goto %s: no supply combination reaches it' % target)
        return
      if( self.pi.psts ):
        self.issue('PSEUDO_NO_LEGAL_PATH', 'warning',
                   'goto %s: no path through legal PST states (one supply change at a time); direct order used'
                   % target, key=('nolegal', target, self.t))
    self.run_path(path, keep)
    changed = False
    for p, v in assign.items():
      if( self.vals.get(p)!=v ):
        text = '%s.%s: %s = %s' % (obj.split('/')[-1], st, p, value_text(v))
        self.mark_action(text)
        self.set_signal(p, v, 'set', text, note=text)
        changed = True
    if( changed ):
      wait = self.update_acks()
      self.advance(max(wait, self.opts.step))
    if( kind=='all_on' ):
      self._release_isolation([], all_up=True)
    if( not path and not changed ):
      self._step('note', 'already in %s' % target, 1)
    self.advance(self.opts.hold, idle=True)

  def find_domain( self, name ):
    if( name in self.pi.domains ):
      return self.pi.domains[name]
    hits = [d for k, d in self.pi.domains.items() if k.split('/')[-1]==name]
    return hits[0] if len(hits)==1 else None

  def cmd_domain( self, name, on ):
    self._step('domain', 'domain %s %s' % (name, 'on' if on else 'off'), 0)
    self.mark_command('domain %s %s' % (name.split('/')[-1], 'on' if on else 'off'))
    dom = self.find_domain(name)
    if( dom is None ):
      self.issue('PSEUDO_UNKNOWN_DOMAIN', 'error', 'domain: unknown power domain "%s"' % name)
      return
    grp = self.net.domain_power_group(dom)
    c = self.controls.get(grp.gid) if grp is not None else None
    if( c is None or not c.toggleable ):
      self.issue('PSEUDO_UNCONTROLLABLE', 'error', 'domain %s: its supply %s has no power switch or switchable supply port'
                 % (dom.name, grp.gid if grp else '?'))
      return
    if( on ):
      for up_gid in self._upstream(c):
        if( not self.intent(self.controls[up_gid], self.vals) ):
          self._step('note', 'input supply %s is off: turned on first' % self.controls[up_gid].name, 1)
          self.toggle(up_gid, True)
    if( self.intent(c, self.vals)==on ):
      self._step('note', '%s already %s' % (dom.name, 'on' if on else 'off'), 1)
    else:
      self.toggle(grp.gid, on)
    self.advance(self.opts.hold, idle=True)

  def _upstream( self, c ):
    out = []
    if( c.kind!='switch' ):
      return out
    sw = self.pi.switches[c.name]
    for net in sw.input_ports.values():
      grp = self.net.group_of_net(net)
      if( grp is not None and grp.gid in self.controls ):
        out.extend(self._upstream(self.controls[grp.gid]))
        out.append(grp.gid)
    return out

  def find_supply_control( self, name ):
    for gid, c in self.controls.items():
      grp = self.net.groups[gid]
      if( c.kind=='supply' and (name in grp.ports or name in grp.nets or name==c.name or name==gid) ):
        return c
    return None

  def cmd_supply( self, name, state ):
    self._step('supply', 'supply %s %s' % (name, state), 0)
    self.mark_command('supply %s %s' % (name, state))
    c = self.find_supply_control(name)
    if( c is None ):
      grp = self.net.group_of_net(name)
      hint = ' (driven by power switch %s: use "domain")' % grp.driver_switch if grp is not None and grp.driver_switch else ''
      self.issue('PSEUDO_UNCONTROLLABLE', 'error', 'supply: %s is not a top-level supply port%s' % (name, hint))
      return
    grp = self.net.groups[c.gid]
    s = str(state).strip()
    if( s.lower()=='on' ):
      v = c.on_value
    elif( s.lower()=='off' ):
      v = 0.0
    elif( s in grp.states ):
      v = grp.states[s] if grp.states[s] is not None else 0.0
    else:
      try:
        v = float(s)
      except ValueError:
        self.issue('PSEUDO_SCENARIO_ERROR', 'error', 'supply %s: unknown state "%s"' % (name, state))
        return
    if( self.vals.get(c.signal)==v ):
      self._step('note', 'supply %s already %s' % (name, state), 1)
    else:
      self.transition({c.signal: float(v)}, 'supply', 'supply %s %s (%sV)' % (c.name, state, value_text(float(v))))
    self.advance(self.opts.hold, idle=True)

  def normalize_signal( self, path ):
    p = path.strip()
    if( p in self.signals ):
      return p
    if( '/' not in p and '.' in p ):
      q = p.replace('.', '/')
      if( q in self.signals ):
        return q
      if( q.startswith(self.top + '/') and q[len(self.top) + 1:] in self.signals ):
        return q[len(self.top) + 1:]
    return p

  def cmd_set( self, path, value ):
    p = self.normalize_signal(path)
    if( p not in self.signals ):
      self.issue('PSEUDO_NEW_SIGNAL', 'info', 'set: %s is not referenced by the UPF (added to the waveform)' % p,
                 key=('newsig', p))
    text = 'set %s = %s' % (p, value_text(value))
    self._step('set', text, 0, p, value)
    if( not self.low_level ):
      self.mark_command(text)
    self.mark_action(text)
    self.set_signal(p, value, None, text, note='scenario')
    self.update_acks()

  def cmd_pulse( self, path, width ):
    p = self.normalize_signal(path)
    v0 = self.vals.get(p, 0)
    v1 = 1 - v0 if v0 in (0, 1) else 1
    text = 'pulse %s (%s)' % (p, fmt_time(width))
    self._step('pulse', text, 0, p, v1)
    if( not self.low_level ):
      self.mark_command(text)
    self.mark_action(text)
    self.set_signal(p, v1, None, text, note='scenario')
    self.update_acks()
    self.advance(width)
    self.set_signal(p, v0, None, text, note='scenario')
    self.update_acks()

  def cmd_wait( self, dt, kind='wait' ):
    self._step(kind, '%s %s' % (kind, fmt_time(dt)), 0)
    self.advance(dt, idle=True)

  def cmd_label( self, text ):
    self._step('label', text, 0)
    self.mark_command(text)

  # ----- static checks over the reachable state space -----------------------------------------
  def check_reachability( self ):
    """PST states that cannot be reached from the initial state through legal states."""
    if( not self.pi.psts ):
      return
    keys = self.toggle_keys()
    start = tuple(self.intent(self.controls[g], self.vals) for g in keys)

    def vals_of( vec ):
      return self.apply_intents(self.vals, dict(zip(keys, vec)))

    seen = {start}
    queue = deque([start])
    reached = OrderedDict((p, set()) for p in self.pi.psts)
    for p, names in self.pst_names(vals_of(start)).items():
      reached[p].update(names)
    total = sum(len(p.states) for p in self.pi.psts.values())
    while( queue and len(seen)<3000 ):
      if( sum(len(v) for v in reached.values())>=total ):
        break
      vec = queue.popleft()
      names = self.pst_names(vals_of(vec))
      for i in range(len(keys)):
        nxt = list(vec)
        nxt[i] = not nxt[i]
        nxt = tuple(nxt)
        if( nxt in seen ):
          continue
        nnames = self.pst_names(vals_of(nxt))
        if( not all(nnames.values()) or not self._edge_ok(names, nnames) ):
          continue
        seen.add(nxt)
        for p, ns in nnames.items():
          reached[p].update(ns)
        queue.append(nxt)
    for pst in self.pi.psts.values():
      for sname in pst.states:
        if( sname not in reached[pst.name] ):
          self.issue('PST_STATE_UNREACHABLE', 'warning',
                     '%s state %s cannot be reached from %s through legal states (one supply change at a time)'
                     % (pst.name, sname, self.init_target), time=0)

  # ----- result ---------------------------------------------------------------------------------
  def build( self, scenario_text='', scenario_name='' ):
    traces = OrderedDict()
    live = sorted([ev for ev in self.events if ev[4]!=2], key=lambda e: (e[0], e[1]))
    for path in self.signals:
      traces[path] = Trace(path, self.widths.get(path, 1))
    for ev in live:
      tr = traces.get(ev[2])
      if( tr is not None ):
        tr.append(ev[0], ev[3])
    end = max([self.t] + [ev[0] for ev in live])
    wave = PseudoWaveDB(self.top, FS_PER_TICK, traces, self.widths, self.kinds, end)
    steps = sorted(self.steps, key=lambda s: (s.time, s.seq))
    return PseudoResult(wave=wave, top=self.top, steps=steps, issues=list(self.issues),
                        cmd_marks=list(self.cmd_marks), act_marks=list(self.act_marks),
                        supply_map=dict(self.supply_map), options=self.opts.copy(),
                        scenario_text=scenario_text, scenario_name=scenario_name, init_target=self.init_target,
                        events=[(ev[0], ev[2], ev[3], ev[5]) for ev in live], end_time=end)


# -----------------------------------------------------------------------------
# result
# -----------------------------------------------------------------------------
@dataclass
class PseudoResult:
  wave: object
  top: str
  steps: list
  issues: list
  cmd_marks: list
  act_marks: list
  supply_map: dict
  options: PseudoOptions
  scenario_text: str = ''
  scenario_name: str = ''
  init_target: str = ''
  events: list = field(default_factory=list)   # (t, path, value, note)
  end_time: int = 0

  @property
  def fs_per_tick( self ):
    return FS_PER_TICK

  def add_tracks( self, analysis ):
    """Scenario command / action rows on the timeline ('Pseudo scenario' group)."""
    cmd = Track('scenario:command', 'scenario command', 'Pseudo scenario', 'scenario')
    for t, text in self.cmd_marks:
      cmd.set(t, text)
    act = Track('scenario:action', 'generated action', 'Pseudo scenario', 'scenario')
    for t, text in self.act_marks:
      act.set(t, text)
    tracks = OrderedDict()
    tracks[cmd.key] = cmd
    tracks[act.key] = act
    for k, v in analysis.tracks.items():
      tracks[k] = v
    analysis.tracks = tracks

  def expanded_text( self ):
    """Low-level scenario: one absolute-time line per signal change (editable, replayable)."""
    lines = ['# upfview expanded pseudo scenario / 展開済み疑似シナリオ',
             '#   1 行 = 1 信号変化 (時刻は絶対時刻)。時刻や値を書き換えて再実行すると、',
             '#   順序違反・タイミング違反を試せます (例: isolation 解除を ack より前にする)。',
             '#   source scenario: %s' % (os.path.basename(self.scenario_name) or 'auto'), '']
    lines += self.options.as_lines()
    lines.append('option auto_ack off')
    lines.append('')
    lines.append('init %s' % (self.init_target or 'all_on'))
    marks = [m for m in self.cmd_marks if m[0]>0 or not m[1].startswith('init')]
    items = []
    for t, text in marks:
      items.append((t, 0, 'label "%s"' % text.replace('"', "'"), ''))
    for i, (t, path, value, note) in enumerate(self.events):
      if( t==0 and note=='init' ):
        continue
      items.append((t, 1 + i, 'set %s %s' % (path, value_text(value)), note))
    items.sort(key=lambda x: (x[0], x[1]))
    width = max([len(fmt_ns(t)) for t, _, _, _ in items] + [5])
    cmd_w = max([len(c) for _, _, c, _ in items] + [10])
    for t, _, cmd, note in items:
      line = 'at %-*s %-*s' % (width, fmt_ns(t), cmd_w, cmd)
      if( note and note!='scenario' ):
        line += '  # %s' % note
      lines.append(line.rstrip())
    lines.append('at %s wait 0ns' % fmt_ns(self.end_time))
    return '\n'.join(lines) + '\n'

  def step_rows( self ):
    """[(time, scenario command, generated action, signal = value)]."""
    rows = []
    for s in self.steps:
      sv = '%s = %s' % (s.signal, value_text(s.value)) if s.signal else ''
      if( s.level==0 ):
        rows.append((s.time, s.text, '', sv, s.line))
      else:
        rows.append((s.time, '', s.text, sv, s.line))
    return rows

  def steps_markdown( self, fmt=fmt_time ):
    out = ['| 時刻 | シナリオ | 生成された動作 | 信号 = 値 |', '|---|---|---|---|']
    for t, cmd, act, sv, _ in self.step_rows():
      cells = [fmt(t), cmd, act, '`%s`' % sv if sv else '']
      out.append('| ' + ' | '.join(c.replace('|', '\\|') for c in cells) + ' |')
    return '\n'.join(out) + '\n'
