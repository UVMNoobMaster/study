"""Which UPF statements are in effect.

Static status of every statement of the UPF files (after the Tcl has been
evaluated and the cells have been inferred):

  applied       the command did what it says
  partial       it applies, but other statements take part of it over
                (a strategy that loses some ports to a more specific one)
  overridden    everything it would cover is taken by statements of higher
                precedence, or a later command replaced the value it set
  no_effect     it ran, but nothing matches it (no port, unused supply set ...)
  not_executed  the Tcl never evaluated it (if branch not taken, proc never
                called, loop body never run, after a Tcl error)
  error         Tcl error, unknown command, arguments that could not be
                interpreted, or strategies with equal precedence (IEEE 1801 5.7.9)
  unmodeled     a UPF command that upfview does not interpret (only counted)
  tcl           plain Tcl (set, if, foreach ...)

With a waveform (or pseudo waveform) the "clauses" of the statements are
active in time intervals: the switch state that matches, the PST state and
add_power_state state that hold, the isolation enable, retention save and
restore pulses, the supply port state, a declared state transition that just
happened.  ``EffectReport.active_at(t)`` / ``live_text(sid, t)`` give the
state at a time for the GUI, ``html_data()`` all of it for the report.
"""

import os
import re
from collections import Counter, OrderedDict
from dataclasses import dataclass, field

from ..upf.source import build_source_map
from ..upf.tcllist import split_tcl_list

# status -> (mark, English label, colour, Japanese label)
STATUS_INFO = OrderedDict([
  ('error', ('!', 'error', '#C0392B', 'エラー')),
  ('not_executed', ('\u2298', 'not executed', '#8C96A0', '未実行')),
  ('no_effect', ('\u2205', 'no effect', '#7F8C8D', '効果なし')),
  ('overridden', ('\u2715', 'overridden', '#A0522D', '上書き')),
  ('partial', ('\u25d0', 'partly overridden', '#D68910', '一部上書き')),
  ('applied', ('\u2713', 'in effect', '#1E8E3E', '有効')),
  ('unmodeled', ('?', 'not interpreted', '#5D6D7E', '未解釈')),
  ('tcl', ('\u00b7', 'Tcl', '#AAB7B8', 'Tcl')),
])
PROBLEM_STATUSES = ('error', 'not_executed', 'no_effect', 'overridden', 'partial')
_VAR_RE = re.compile(r'\$(?:\{([^}]+)\}|((?:::)?[A-Za-z_][A-Za-z0-9_]*(?:::[A-Za-z_][A-Za-z0-9_]*)*))')
_EXISTS_RE = re.compile(r'info\s+exists\s+(?:::)?([A-Za-z_][A-Za-z0-9_]*)')

_STATE_OPTIONS = {
  'create_power_switch': (('-on_state', 'on'), ('-off_state', 'off'), ('-on_partial_state', 'partial'),
                          ('-error_state', 'error')),
}


@dataclass
class Clause:
  """Part of a statement that is active in time intervals (a state, an enable, a pulse ...)."""
  cid: int
  sid: int
  label: str
  spans: list                 # (line, col0, col1): 1-based line, 0-based columns, end exclusive
  keys: list                  # (track key, predicate name, argument)
  intervals: list = field(default_factory=list)   # [t0, t1)
  kind: str = ''


@dataclass
class StmtEffect:
  sid: int
  status: str = 'tcl'
  runs: int = 0
  reasons: list = field(default_factory=list)
  objects: list = field(default_factory=list)     # (kind, key)
  traces: list = field(default_factory=list)      # CmdTrace indices
  clauses: list = field(default_factory=list)     # cids
  live: list = field(default_factory=list)        # (label, track key, formatter)
  ports: dict = field(default_factory=dict)       # applied / overridden / filtered / ambiguous lists
  related: list = field(default_factory=list)     # (relation, sid)
  nav: tuple = ()                                 # (kind, key) for the schematic


class EffectReport:
  tool = 'upf'

  def __init__( self, pi, plan, network, design=None, analysis=None ):
    self.pi = pi
    self.plan = plan
    self.net = network
    self.design = design
    self.analysis = analysis
    self.sm = build_source_map(pi)
    self.effects = [StmtEffect(st.sid) for st in self.sm.stmts]
    self.clauses = []
    self.touch = OrderedDict()     # (kind, key) -> [(role, sid, trace idx)]
    self.unmapped = []
    self.block_state = {}          # (sid, block index) -> executed | not_executed | unknown
    self._map_traces()
    self._not_executed()
    self._static()
    self._build_clauses()
    if( analysis is not None ):
      self._intervals()

  # ----- helpers ---------------------------------------------------------------------
  @property
  def stmts( self ):
    return self.sm.stmts

  def stmt( self, sid ):
    return self.sm.stmts[sid]

  def where( self, sid, ref_sid=None ):
    st = self.sm.stmts[sid]
    if( ref_sid is not None and self.sm.stmts[ref_sid].file==st.file ):
      return 'line %d' % st.line
    return '%s:%d' % (os.path.basename(st.file), st.line)

  def defining( self, kind, key ):
    """sid of the statement that created a UPF object (first toucher if none created it)."""
    items = self.touch.get((kind, key), [])
    for role, sid, _ in items:
      if( role=='create' ):
        return sid
    return items[0][1] if items else None

  def statements_of( self, kind, key ):
    out = []
    for _, sid, _ in self.touch.get((kind, key), []):
      if( sid not in out ):
        out.append(sid)
    return out

  def text( self, sid ):
    st = self.sm.stmts[sid]
    sf = self.sm.files[st.file]
    return sf.text[st.start:st.end]

  def headline( self, sid, width=90 ):
    """The statement on one line (control commands: their first line only), trimmed."""
    text = self.text(sid)
    if( self.sm.stmts[sid].kind=='control' ):
      text = text.split('\n', 1)[0]
    line = ' '.join(text.replace('\\\n', ' ').split())
    return line if len(line)<=width else line[:width - 3] + '...'

  # ----- trace -> statements --------------------------------------------------------------
  def _map_traces( self ):
    self.sm.reset_matching()
    for tr in self.pi.trace:
      st = self.sm.match(tr.file, tr.line, tr.name) if tr.file else None
      if( st is None ):
        self.unmapped.append(tr)
        continue
      e = self.effects[st.sid]
      e.runs += 1
      e.traces.append(tr.idx)
      for role, kind, key in tr.touched:
        self.touch.setdefault((kind, key), []).append((role, st.sid, tr.idx))
        if( (kind, key) not in e.objects ):
          e.objects.append((kind, key))

  # ----- not executed ---------------------------------------------------------------------
  def _not_executed( self ):
    sm = self.sm
    errors = {}
    for tr in self.pi.trace:
      if( tr.kind=='ERROR' and tr.file ):
        errors.setdefault(os.path.normpath(tr.file), []).append(tr.line)
    for st in sm.stmts:
      e = self.effects[st.sid]
      if( st.kind=='upf' and e.runs==0 ):
        e.status = 'not_executed'
    for st in sm.stmts:
      for bi, blk in enumerate(st.blocks):
        ds = sm.block_descendants(blk)
        has_upf = any(sm.stmts[d].kind=='upf' for d in ds)
        ran = any(self.effects[d].runs>0 for d in ds)
        if( ran ):
          self.block_state[(st.sid, bi)] = 'executed'
        elif( has_upf ):
          self.block_state[(st.sid, bi)] = 'not_executed'
        else:
          self.block_state[(st.sid, bi)] = 'unknown'
    for st in sm.stmts:
      for bi, blk in enumerate(st.blocks):
        if( self.block_state[(st.sid, bi)]!='not_executed' ):
          continue
        why = self._block_reason(st, bi)
        for d in sm.block_descendants(blk):
          ed = self.effects[d]
          ed.status = 'not_executed'
          if( not ed.reasons ):
            ed.reasons.append(why)
    for st in sm.stmts:
      e = self.effects[st.sid]
      if( e.status!='not_executed' or e.reasons ):
        continue
      errs = [ln for ln in errors.get(st.file, []) if ln and ln<st.line]
      if( errs ):
        e.reasons.append('evaluation of the file stopped at the Tcl error on line %d' % max(errs))
      elif( st.parent<0 ):
        e.reasons.append('never evaluated (the file was not run up to here)')
      else:
        e.reasons.append('never evaluated')
    for st in sm.stmts:
      if( st.kind!='control' ):
        continue
      e = self.effects[st.sid]
      if( e.status=='not_executed' ):
        continue
      states = [self.block_state[(st.sid, bi)] for bi in range(len(st.blocks))]
      if( st.blocks and all(x=='not_executed' for x in states) and st.name!='if' ):
        e.reasons.append('body never ran')
      elif( st.name=='if' and st.blocks ):
        taken = [st.blocks[bi].label for bi, x in enumerate(states) if x=='executed']
        skipped = [st.blocks[bi].label for bi, x in enumerate(states) if x=='not_executed']
        if( taken ):
          e.reasons.append('branch taken: %s' % ', '.join(taken))
        if( skipped ):
          e.reasons.append('branch not taken: %s' % ', '.join(skipped))

  def cond_vars( self, cond ):
    """'NAME = value' for the Tcl variables a condition uses (values at the end of the UPF)."""
    names = []
    for m in _VAR_RE.finditer(cond or ''):
      name = (m.group(1) or m.group(2)).lstrip(':')
      if( name not in names ):
        names.append(name)
    for m in _EXISTS_RE.finditer(cond or ''):
      if( m.group(1) not in names ):
        names.append(m.group(1))
    out = []
    for name in names:
      if( name in self.pi.tcl_vars ):
        given = ' (--upf-var)' if name in self.pi.variables else ''
        out.append('%s = %s%s' % (name, _short(str(self.pi.tcl_vars[name]), 40), given))
      else:
        out.append('%s is not set' % name)
    return out

  def _block_reason( self, st, bi ):
    blk = st.blocks[bi]
    if( st.name=='if' ):
      if( blk.label=='else' ):
        conds = []
        for b in st.blocks[:bi]:
          conds.extend(x for x in self.cond_vars(b.cond) if x not in conds)
        vals = ' (%s)' % ', '.join(conds) if conds else ''
        return 'else branch not taken: an earlier condition of the if on line %d was true%s' % (st.line, vals)
      vals = self.cond_vars(blk.cond)
      return 'branch not taken: condition %s of the if on line %d was false%s' % (
        _short(blk.cond, 60), st.line, ' (%s)' % ', '.join(vals) if vals else '')
    if( st.name=='proc' ):
      return 'proc %s is never called' % blk.label.split(' ', 1)[-1]
    if( st.name in ('foreach', 'lmap', 'for', 'while', 'dict') ):
      return 'the %s body on line %d never ran' % (st.name, st.line)
    if( st.name=='switch' ):
      return 'switch case %s on line %d not taken' % (blk.label.split(' ', 1)[-1], st.line)
    return 'never evaluated (%s on line %d)' % (st.name, st.line)

  # ----- static status --------------------------------------------------------------------
  def _static( self ):
    pi = self.pi
    self._used = self._usage()
    for st in self.sm.stmts:
      e = self.effects[st.sid]
      if( e.status=='not_executed' ):
        continue
      if( e.runs==0 ):
        e.status = 'tcl'
        continue
      traces = [pi.trace[i] for i in e.traces]
      hard = []
      soft = []
      for tr in traces:
        if( tr.kind=='ERROR' ):
          hard.append('Tcl error: %s' % (tr.args[0] if tr.args else ''))
        elif( tr.kind=='UNKNOWN' ):
          hard.append('unknown command "%s": ignored (typo, or a command of another tool?)' % tr.name)
        elif( tr.failed ):
          hard.append('arguments could not be interpreted: %s' % tr.failed)
        for sev, text in tr.messages:
          is_soft = sev in ('error', 'warning') and text not in soft and 'redefined' not in text
          if( is_soft and not text.startswith('unknown command') ):
            soft.append(text)
      cmd_traces = [tr for tr in traces if tr.kind=='CMD']
      if( hard ):
        e.status = 'error'
        e.reasons.extend(hard + soft)
        continue
      if( not cmd_traces ):
        e.status = 'error' if soft else 'tcl'
        e.reasons.extend(soft)
        continue
      if( not all(tr.modeled for tr in cmd_traces) ):
        e.status = 'unmodeled'
        e.reasons.append('upfview does not interpret %s; it ran %d time(s) but its effect is not shown' % (st.name, e.runs))
        continue
      results = []
      for kind, key in e.objects:
        results.append(self._object_status(e, kind, key))
      e.reasons[0:0] = soft
      if( not results ):
        e.status = 'error' if soft else 'applied'
      else:
        e.status = _combine(results)
    for st in self.sm.stmts:
      if( st.kind=='call' and self.effects[st.sid].status=='tcl' ):
        proc_upf = self._proc_runs(st.name)
        if( proc_upf ):
          self.effects[st.sid].reasons.append('calls proc %s (UPF commands inside it ran)' % st.name)

  def _proc_runs( self, name ):
    for st in self.sm.stmts:
      if( st.name=='proc' and st.blocks and st.blocks[0].label=='proc %s' % name ):
        return self.block_state.get((st.sid, 0))=='executed'
    return False

  def _usage( self ):
    """Supply sets / supply groups that something actually uses."""
    pi = self.pi
    net = self.net
    sets = set()
    for dom in pi.domains.values():
      sets.update(v for v in dom.supply.values() if v)
    for tbl in (pi.isolations, pi.retentions):
      for s in tbl.values():
        if( s.supply_set ):
          sets.add(s.supply_set)
    for ls in pi.level_shifters.values():
      for x in (ls.input_supply_set, ls.output_supply_set, ls.source, ls.sink):
        if( x ):
          sets.add(x)
    for iso in pi.isolations.values():
      for x in (iso.source, iso.sink):
        if( x ):
          sets.add(x)
    for sw in pi.switches.values():
      if( sw.supply_set ):
        sets.add(sw.supply_set)
    for ps in pi.power_states:
      sets.add(ps.obj)
    for tr in pi.transitions:
      sets.add(tr.obj)
    resolved = set()
    for s in sets:
      resolved.add(s)
      resolved.add(s.split('/')[-1])
    groups = set()

    def add_net( n ):
      if( not n ):
        return
      g = net.group_of_net(n)
      if( g is not None ):
        groups.add(g.gid)

    for ss in pi.supply_sets.values():
      if( ss.name in resolved ):
        for n in ss.functions.values():
          add_net(n)
    for dom in pi.domains.values():
      p, g = net.domain_nets(dom)
      add_net(p)
      add_net(g)
    for sw in pi.switches.values():
      for n in list(sw.input_ports.values()) + [sw.output_net]:
        add_net(n)
    for tbl in (pi.isolations, pi.retentions):
      for s in tbl.values():
        add_net(s.power_net)
        add_net(s.ground_net)
    for pst in pi.psts.values():
      for n in pst.supplies:
        add_net(n)
    return {'sets': resolved, 'groups': groups}

  def _later_writer( self, sid, kind, key, tidx ):
    """sid of a later statement that set the same thing (None if this one is the last)."""
    items = self.touch.get((kind, key), [])
    later = [(t, s) for role, s, t in items if t>tidx and role in ('set', 'create', 'redefine')]
    if( later ):
      return later[-1][1]
    return None

  def _object_status( self, e, kind, key ):
    pi = self.pi
    sid = e.sid
    tidx = max(t for role, s, t in self.touch.get((kind, key), [(None, sid, -1)]) if s==sid)
    roles = [role for role, s, _ in self.touch.get((kind, key), []) if s==sid]
    if( kind in ('meta', 'connection', 'handle', 'logic_port', 'power_state') ):
      if( kind=='power_state' and not e.nav ):
        e.nav = ('pnet', '')
      return 'applied'
    if( kind=='load_upf' ):
      path, scope = key
      e.reasons.append('loads %s into scope %s' % (os.path.basename(path), scope or '<top>'))
      return 'applied'
    if( kind=='transition' ):
      tr = pi.transitions[key]
      e.reasons.append('%s transition(s) of %s: %s' % ('legal' if tr.legal else 'illegal', tr.obj,
                                                      ', '.join('%s -> %s' % p for p in tr.pairs)))
      return 'applied'
    later = self._later_writer(sid, kind, key, tidx)
    if( 'redefine' in roles and kind!='pst' ):
      first = self.defining(kind, key)
      e.reasons.append('%s %s is already defined (%s); this definition is ignored'
                       % (kind.replace('_', ' '), key, self.where(first, sid) if first is not None else '?'))
      return 'no_effect'
    replaced = kind in ('domain_supply', 'port_state', 'pst_state', 'switch_map', 'iso_map', 'ret_map', 'ls_map', 'pst')
    if( replaced and later is not None and later!=sid ):
      e.reasons.append('replaced by the same setting at %s' % self.where(later, sid))
      e.related.append(('replaced by', later))
      self.effects[later].related.append(('replaces', sid))
      return 'overridden'
    if( kind=='supply_port' ):
      grp = self.net.group_of_net(key)
      e.nav = ('supply', grp.gid) if grp is not None else ('pnet', '')
      used = grp is not None and (len(grp.nets) + len(grp.ports)>1 or grp.gid in self._used['groups'])
      if( not used ):
        e.reasons.append('supply port %s is not connected to any supply net' % key)
        return 'no_effect'
      return 'applied'
    if( kind=='supply_net' ):
      grp = self.net.group_of_net(key)
      e.nav = ('supply', grp.gid) if grp is not None else ('pnet', '')
      if( grp is None or grp.gid not in self._used['groups'] ):
        e.reasons.append('supply net %s is not used by any power domain, switch, strategy or PST' % key)
        return 'no_effect'
      return 'applied'
    if( kind=='supply_set' ):
      e.nav = ('pnet', '')
      if( key not in self._used['sets'] and key.split('/')[-1] not in self._used['sets'] ):
        e.reasons.append('supply set %s is not used by any power domain, strategy or power state' % key)
        return 'no_effect'
      return 'applied'
    if( kind=='domain' ):
      return self._domain_status(e, key)
    if( kind=='domain_supply' ):
      dkey, prop = key
      dom = pi.domains.get(dkey)
      if( dom is not None ):
        ss = pi.supply_sets.get(dom.supply.get('primary', ''))
        fn = 'power' if prop=='primary_power_net' else 'ground'
        mine = getattr(dom, prop)
        if( ss is not None and ss.functions.get(fn) and ss.functions.get(fn)!=mine ):
          e.reasons.append('%s of %s comes from its primary supply set %s (%s); %s is not used'
                           % (fn, dkey, ss.name, ss.functions.get(fn), mine))
          return 'overridden'
      return 'applied'
    if( kind=='switch' ):
      sw = pi.switches.get(key)
      e.nav = ('switch', key)
      if( sw is None ):
        return 'error'
      grp = self.net.group_of_net(sw.output_net) if sw.output_net else None
      users = []
      for dom in pi.domains.values():
        g = self.net.domain_power_group(dom)
        if( g is not None and grp is not None and g.gid==grp.gid ):
          users.append(dom.name)
      if( not users ):
        e.reasons.append('output %s of switch %s is not the supply of any power domain' % (sw.output_net or '?', key))
        return 'no_effect'
      e.reasons.append('switches the supply of %s' % ', '.join(users))
      return 'applied'
    if( kind in ('iso', 'ls') ):
      return self._strategy_status(e, kind, key)
    if( kind=='ret' ):
      return self._retention_status(e, key)
    if( kind in ('iso_map', 'ls_map', 'ret_map', 'switch_map') ):
      base = kind[:-4]
      ssid = self.defining(base, key)
      if( ssid is not None ):
        e.related.append(('maps the cells of', ssid))
        st = self._object_status_cached(ssid, base, key)
        if( st in ('no_effect', 'overridden') ):
          e.reasons.append('the strategy it maps (%s) is %s' % (self.where(ssid, sid), STATUS_INFO[st][1]))
          return 'no_effect'
      return 'applied'
    if( kind=='pst' ):
      pst = pi.psts.get(key)
      e.nav = ('pnet', '')
      if( pst is not None and not pst.states ):
        e.reasons.append('no add_pst_state for %s' % key)
        return 'no_effect'
      return 'applied'
    if( kind in ('port_state', 'pst_state') ):
      return 'applied'
    return 'applied'

  def _object_status_cached( self, sid, kind, key ):
    if( not hasattr(self, '_obj_cache') ):
      self._obj_cache = {}
    ck = (sid, kind, key)
    if( ck not in self._obj_cache ):
      tmp = StmtEffect(sid)
      if( kind in ('iso', 'ls') ):
        self._obj_cache[ck] = self._strategy_status(tmp, kind, key)
      elif( kind=='ret' ):
        self._obj_cache[ck] = self._retention_status(tmp, key)
      else:
        self._obj_cache[ck] = 'applied'
    return self._obj_cache[ck]

  def _domain_status( self, e, key ):
    dom = self.pi.domains.get(key)
    if( dom is None ):
      return 'error'
    roots = dom.roots()
    e.nav = ('domain', key)
    if( not self.plan.design_loaded or self.design is None ):
      return 'applied'
    missing = [r for r in roots if self.design.find(r) is None]
    if( roots and len(missing)==len(roots) ):
      e.reasons.append('elements %s of %s are not found in the RTL' % (', '.join(r or '<top>' for r in missing), key))
      return 'no_effect'
    if( missing ):
      e.reasons.append('elements not found in the RTL: %s' % ', '.join(r or '<top>' for r in missing))
      return 'partial'
    e.reasons.append('%s covers %s' % (key, ', '.join(r or '<top>' for r in roots)))
    return 'applied'

  def _strategy_status( self, e, kind, key ):
    plan = self.plan
    e.nav = (kind, key)
    if( not plan.design_loaded ):
      e.reasons.append('RTL not loaded: the ports it covers are not checked')
      return 'applied'
    won, lost, filt = plan.decisions_of(key)
    name = key.split(':', 1)[-1]
    ports = e.ports.setdefault(key, {'applied': [], 'overridden': [], 'filtered': [], 'ambiguous': []})
    for d in won:
      ports['applied'].append(d.path)
      if( d.ambiguous ):
        ports['ambiguous'].append(d.path)
    for d in lost:
      wsid = self.defining(kind, d.winner)
      c = [x for x in d.candidates if x.key==key][0]
      ports['overridden'].append((d.path, d.winner.split(':', 1)[-1], wsid, c.reason))
      if( c.status=='tie' ):
        ports['ambiguous'].append(d.path)
      if( wsid is not None and wsid!=e.sid ):
        rel = ('overridden by', wsid)
        if( rel not in e.related ):
          e.related.append(rel)
        back = ('takes precedence over', e.sid)
        if( back not in self.effects[wsid].related ):
          self.effects[wsid].related.append(back)
    for d in filt:
      c = [x for x in d.candidates if x.key==key][0]
      ports['filtered'].append((d.path, c.reason))
    nflag = ''
    if( won ):
      dec0 = won[0]
      if( dec0.note ):
        nflag = ' (%s)' % dec0.note
    if( ports['ambiguous'] ):
      e.reasons.append('%s has the same precedence as another strategy on %s (IEEE 1801 5.7.9: error)'
                       % (name, ', '.join(sorted(set(ports['ambiguous'])))))
      return 'error'
    if( won and not lost ):
      e.reasons.append('%s applies to %d port(s)%s: %s' % (name, len(won), nflag, _list(d.path for d in won)))
      return 'applied'
    if( won and lost ):
      e.reasons.append('%s applies to %d port(s)%s: %s' % (name, len(won), nflag, _list(d.path for d in won)))
      e.reasons.append('overridden on %d port(s): %s' % (len(lost), _list('%s (by %s)' % (p, w) for p, w, _, _ in ports['overridden'])))
      return 'partial'
    if( lost ):
      e.reasons.append('every port it covers is taken by another strategy: %s'
                       % _list('%s (by %s)' % (p, w) for p, w, _, _ in ports['overridden']))
      return 'overridden'
    why = Counter(_reason_class(r) for _, r in ports['filtered'])
    if( why ):
      e.reasons.append('%s matches no port (%s)' % (name, ', '.join('%d %s' % (n, k) for k, n in why.most_common())))
    else:
      e.reasons.append('%s matches no port: the domain has no boundary port in the RTL' % name)
    return 'no_effect'

  def _retention_status( self, e, key ):
    entries = self.plan.ret_entries.get(key, [])
    ret = self.pi.retentions.get(key)
    name = key.split(':', 1)[-1]
    e.nav = ('ret', key)
    if( ret is not None and ret.no_retention ):
      live = [x for x in entries if x.status in ('applied', 'partial')]
      if( live ):
        e.reasons.append('%s: no retention for %s' % (name, _list(x.element or '<top>' for x in live)))
        return 'applied'
    if( not entries ):
      e.reasons.append('%s covers nothing (no -elements and no domain element)' % name)
      return 'no_effect'
    applied = [x for x in entries if x.status=='applied']
    partial = [x for x in entries if x.status=='partial']
    over = [x for x in entries if x.status=='overridden']
    missing = [x for x in entries if x.status=='missing']
    for x in over + partial:
      for el, by, why in x.by:
        bsid = self.defining('ret', by)
        if( bsid is not None and bsid!=e.sid and ('overridden by', bsid) not in e.related ):
          e.related.append(('overridden by', bsid))
          self.effects[bsid].related.append(('takes precedence over', e.sid))
    if( applied or partial ):
      e.reasons.append('%s retains %s' % (name, _list(x.element or '<top>' for x in applied + partial)))
    for x in partial:
      e.reasons.append('except %s' % _list('%s (%s)' % (el, why) for el, _, why in x.by))
    for x in over:
      e.reasons.append('%s is taken by %s' % (x.element or '<top>', _list(why for _, _, why in x.by)))
    if( missing ):
      e.reasons.append('not found in the RTL: %s' % _list(x.element for x in missing))
    if( (applied or partial) and not (over or missing or partial) ):
      return 'applied'
    if( applied or partial ):
      return 'partial'
    if( over ):
      return 'overridden'
    return 'no_effect'

  # ----- dynamic clauses ------------------------------------------------------------------
  def _add_clause( self, sid, label, words_span, keys, kind ):
    st = self.sm.stmts[sid]
    sf = self.sm.files[st.file]
    a, b = words_span
    spans = []
    pos = a
    while( pos<b ):
      line = sf.line_of(pos)
      ls = sf.line_starts[line - 1]
      le = sf.line_starts[line] - 1 if line<len(sf.line_starts) else len(sf.text)
      seg_end = min(b, le)
      text = sf.text[pos:seg_end]
      lead = len(text) - len(text.lstrip(' \t'))
      body = text.rstrip(' \t\r\\')
      if( body.strip() ):
        spans.append((line, pos - ls + lead, pos - ls + len(body)))
      if( seg_end>=b ):
        break
      pos = le + 1
    for c in self.clauses:
      if( c.sid==sid and c.spans==spans ):
        for k in keys:
          if( k not in c.keys ):
            c.keys.append(k)
        return c
    c = Clause(len(self.clauses), sid, label, spans, list(keys), kind=kind)
    self.clauses.append(c)
    self.effects[sid].clauses.append(c.cid)
    return c

  def _option_spans( self, st, option ):
    """(start, end, value text) of each `option value` pair in the statement source."""
    sf = self.sm.files[st.file]
    out = []
    w = st.words
    for i in range(1, len(w) - 1):
      if( sf.word_text(w[i])==option ):
        out.append((w[i].start, w[i + 1].end, sf.word_value(w[i + 1]), i))
    return out

  def _evaluated_arg( self, sid, word_index, default ):
    """Value of a source word after Tcl substitution (from the first trace), else the raw text."""
    e = self.effects[sid]
    st = self.sm.stmts[sid]
    for ti in e.traces:
      tr = self.pi.trace[ti]
      if( tr.kind=='CMD' and len(tr.args)==len(st.words) - 1 ):
        return tr.args[word_index - 1]
    return default

  def _build_clauses( self ):
    pi = self.pi
    for st in self.sm.stmts:
      e = self.effects[st.sid]
      if( st.kind!='upf' or e.runs==0 or e.status in ('not_executed', 'error', 'unmodeled') ):
        continue
      name = st.name
      objs = e.objects
      if( name=='create_power_switch' ):
        for kind, key in objs:
          if( kind!='switch' ):
            continue
          e.live.append(('switch', 'switch:' + key, 'value'))
          for opt, prefix in _STATE_OPTIONS[name]:
            for a, b, val, wi in self._option_spans(st, opt):
              items = split_tcl_list(self._evaluated_arg(st.sid, wi + 1, val))
              if( items ):
                self._add_clause(st.sid, '%s state %s' % (prefix, items[0]), (a, b),
                                 [('swclause:' + key, 'token', '%s:%s' % (prefix, items[0]))], 'switch')
      elif( name in ('set_isolation', 'set_isolation_control') ):
        for kind, key in objs:
          if( kind!='iso' or key not in pi.isolations ):
            continue
          iso = pi.isolations[key]
          if( iso.no_isolation ):
            continue
          spans = self._option_spans(st, '-isolation_signal')
          if( spans ):
            a, b, _, _ = spans[0]
            sense = self._option_spans(st, '-isolation_sense')
            if( sense and sense[0][0]>b and sf_same_line(self.sm, st, b, sense[0][0]) ):
              b = sense[0][1]
            self._add_clause(st.sid, 'isolation enable', (a, b), [('iso:' + key, 'eq', 'ACTIVE')], 'iso')
          e.live.append(('isolation', 'iso:' + key, 'iso'))
      elif( name in ('set_retention', 'set_retention_control') ):
        for kind, key in objs:
          if( kind!='ret' or key not in pi.retentions or pi.retentions[key].no_retention ):
            continue
          for opt, track, label in (('-save_signal', 'save:', 'save'), ('-restore_signal', 'restore:', 'restore')):
            for a, b, _, _ in self._option_spans(st, opt):
              self._add_clause(st.sid, label, (a, b), [(track + key, 'eq', 'ACTIVE')], 'ret')
          e.live.append(('retention', key, 'ret'))
      elif( name=='add_port_state' ):
        for kind, key in objs:
          if( kind!='port_state' ):
            continue
          port, sname = key
          grp = self.net.group_of_net(port.replace('#net', ''))
          if( grp is None ):
            continue
          sp = pi.supply_ports.get(port)
          volt = sp.states.get(sname) if sp is not None else None
          ons = [k for k, v in (sp.states.items() if sp is not None else []) if v is not None]
          for a, b, val, wi in self._option_spans(st, '-state'):
            items = split_tcl_list(self._evaluated_arg(st.sid, wi + 1, val))
            if( items and items[0]==sname ):
              pred = 'off' if volt is None else 'on'
              label = '%s %s' % (port.replace('#net', ''), sname) + (' (one of %d on states)' % len(ons) if len(ons)>1 and volt is not None else '')
              self._add_clause(st.sid, label, (a, b), [('supply:' + grp.gid, pred, '')], 'supply')
      elif( name=='add_pst_state' ):
        for kind, key in objs:
          if( kind=='pst_state' ):
            pkey, sname = key
            self._add_clause(st.sid, 'PST state %s' % sname, (st.start, st.end), [('pst:' + pkey, 'in', sname)], 'pst')
      elif( name=='create_pst' ):
        for kind, key in objs:
          if( kind=='pst' ):
            e.live.append(('PST', 'pst:' + key, 'value'))
      elif( name=='add_power_state' ):
        okeys = []
        for kind, key in objs:
          if( kind=='power_state' ):
            okey, sname = key
            if( okey not in okeys ):
              okeys.append(okey)
            for a, b, val, wi in self._option_spans(st, '-state'):
              items = split_tcl_list(self._evaluated_arg(st.sid, wi + 1, val))
              if( items and items[0]==sname ):
                self._add_clause(st.sid, '%s state %s' % (okey, sname), (a, b), [('pstate:' + okey, 'in', sname)], 'pstate')
        for okey in okeys:
          e.live.append(('state', 'pstate:' + okey, 'value'))
      elif( name in ('describe_state_transition', 'add_state_transition') ):
        for kind, key in objs:
          if( kind!='transition' ):
            continue
          tr = pi.transitions[key]
          tkey = 'pst:' + tr.obj if tr.obj in pi.psts else 'pstate:' + tr.obj
          span = (st.start, st.end)
          if( name=='add_state_transition' ):
            for a, b, val, wi in self._option_spans(st, '-transition'):
              items = split_tcl_list(self._evaluated_arg(st.sid, wi + 1, val))
              if( items and items[0]==tr.name ):
                span = (a, b)
          self._add_clause(st.sid, '%s transition %s' % ('legal' if tr.legal else 'illegal', tr.name), span,
                           [(tkey, 'transition', key)], 'transition')
      elif( name=='create_power_domain' ):
        for kind, key in objs:
          if( kind=='domain' ):
            e.live.append((key.split('/')[-1], 'domain:' + key, 'value'))
      elif( name in ('create_supply_net', 'create_supply_port') ):
        for kind, key in objs:
          if( kind in ('supply_net', 'supply_port') ):
            grp = self.net.group_of_net(key)
            if( grp is not None ):
              e.live.append((key.split('/')[-1], 'supply:' + grp.gid, 'value'))

  def _track( self, key ):
    an = self.analysis
    if( an is None ):
      return None
    return an.tracks.get(key) or an.aux.get(key)

  def _intervals( self ):
    end = self.analysis.end_time
    for c in self.clauses:
      ivs = []
      for key, pred, arg in c.keys:
        tk = self._track(key)
        if( tk is None ):
          continue
        if( pred=='transition' ):
          ivs.extend(self._transition_intervals(tk, arg, end))
          continue
        for t0, t1, v in tk.intervals(end):
          if( _pred(pred, arg, v) ):
            ivs.append((t0, max(t1, t0 + 1) if t1==t0 else t1))
      c.intervals = _merge(ivs)

  def _transition_intervals( self, tk, idx, end ):
    from .coverage import state_changes
    tr = self.pi.transitions[idx]
    out = []
    changes = state_changes(tk)
    for i, (t, a, b) in enumerate(changes):
      if( tr.matches(a, b) ):
        later = [x[0] for x in changes[i + 1:] if x[0]>t]
        out.append((t, later[0] if later else end))
    return out

  # ----- queries for the views ------------------------------------------------------------
  def active_at( self, t ):
    """Set of clause ids active at time t."""
    out = set()
    if( t is None ):
      return out
    for c in self.clauses:
      for t0, t1 in c.intervals:
        if( t0<=t<t1 or (t0==t1==t) ):
          out.add(c.cid)
          break
        if( t0>t ):
          break
    return out

  def live_text( self, sid, t ):
    e = self.effects[sid]
    if( self.analysis is None or not e.live or t is None ):
      return ''
    parts = []
    for label, key, fmt in e.live:
      if( fmt=='ret' ):
        txt = self._ret_text(key, t)
      else:
        tk = self._track(key)
        if( tk is None ):
          continue
        v = tk.value_at(t)
        if( v is None ):
          continue
        if( fmt=='iso' ):
          txt = {'ACTIVE': 'clamping', 'INACTIVE': 'pass-through', 'UNKNOWN': 'enable X'}.get(v, str(v))
        else:
          txt = str(v)
      if( txt ):
        parts.append((label, txt, '%s %s' % (label, txt) if len(e.live)>1 or fmt=='value' else txt))
    if( len(parts)>6 ):
      cnt = Counter(txt for _, txt, _ in parts)
      return '%d objects: %s' % (len(parts), ', '.join('%s %d' % kv for kv in cnt.most_common()))
    return '  '.join(p[2] for p in parts)

  def _ret_text( self, key, t ):
    def val( k ):
      tk = self._track(k)
      return tk.value_at(t) if tk is not None else None
    ret = self.pi.retentions.get(key)
    if( val('save:' + key)=='ACTIVE' ):
      return 'saving'
    if( val('restore:' + key)=='ACTIVE' ):
      return 'restoring'
    dom = val('domain:' + ret.domain) if ret is not None else None
    if( dom in ('OFF', 'RAMP_UP', 'RAMP_DOWN') ):
      return 'holding (%s %s)' % (ret.domain.split('/')[-1], dom)
    return ''

  def live_changes( self, sid ):
    """[(t, text)] whenever the inline annotation of a statement changes."""
    e = self.effects[sid]
    if( self.analysis is None or not e.live ):
      return []
    times = {0}
    for label, key, fmt in e.live:
      keys = [key]
      if( fmt=='ret' ):
        ret = self.pi.retentions.get(key)
        keys = ['save:' + key, 'restore:' + key] + (['domain:' + ret.domain] if ret is not None else [])
      for k in keys:
        tk = self._track(k)
        if( tk is not None ):
          times.update(tk.times)
    out = []
    last = None
    for t in sorted(times):
      txt = self.live_text(sid, t)
      if( txt!=last ):
        out.append((t, txt))
        last = txt
    return out

  def next_active( self, cid, t, direction=1 ):
    c = self.clauses[cid]
    if( direction>0 ):
      for t0, _ in c.intervals:
        if( t0>t ):
          return t0
      return None
    prev = [t0 for t0, _ in c.intervals if t0<t]
    return prev[-1] if prev else None

  def counts( self, kinds=('upf',) ):
    cnt = Counter()
    for st in self.sm.stmts:
      if( st.kind in kinds ):
        cnt[self.effects[st.sid].status] += 1
    return cnt

  def summary( self ):
    cnt = self.counts()
    parts = ['%d %s' % (cnt[k], STATUS_INFO[k][1]) for k in STATUS_INFO if cnt.get(k)]
    return '%d UPF statements: %s' % (sum(cnt.values()), ', '.join(parts))

  def problems( self ):
    out = []
    for st in self.sm.stmts:
      e = self.effects[st.sid]
      if( st.kind=='upf' and e.status in PROBLEM_STATUSES ):
        out.append(e)
    return out

  def stmt_for_object( self, kind, key ):
    return self.defining(kind, key)

  def files( self ):
    return list(self.sm.files.values())

  def port_rows( self ):
    """Rows of the port resolution table (only ports where at least one strategy is a candidate)."""
    rows = []
    for d in self.plan.decisions:
      ranked = [c for c in d.candidates if c.status!='filtered']
      rows.append({'kind': d.kind, 'port': d.path, 'dir': d.direction, 'domain': d.domain,
                   'winner': d.winner.split(':', 1)[-1] if d.winner else '',
                   'winner_sid': self.defining(d.kind.lower(), d.winner) if d.winner else None,
                   'rank': [c.rank_text for c in d.candidates if c.status=='won'],
                   'cell': d.cell, 'note': d.note, 'ambiguous': d.ambiguous, 'candidates': d.candidates,
                   'considered': len(ranked)})
    return rows


def sf_same_line( sm, st, a, b ):
  sf = sm.files[st.file]
  return sf.line_of(a)==sf.line_of(b)


def _pred( pred, arg, v ):
  if( v is None ):
    return False
  if( pred=='eq' ):
    return v==arg
  if( pred=='in' ):
    return arg in str(v).split('|')
  if( pred=='token' ):
    return arg in str(v).split('|')
  if( pred=='on' ):
    return v=='ON'
  if( pred=='off' ):
    return v=='OFF'
  return False


def _merge( ivs ):
  out = []
  for t0, t1 in sorted(ivs):
    if( out and t0<=out[-1][1] ):
      out[-1][1] = max(out[-1][1], t1)
    else:
      out.append([t0, t1])
  return out


def _combine( results ):
  s = set(results)
  if( s=={'applied'} ):
    return 'applied'
  if( 'error' in s ):
    return 'error'
  if( 'applied' in s or 'partial' in s ):
    return 'partial'
  if( 'overridden' in s ):
    return 'overridden'
  return 'no_effect'


def _list( items, limit=6 ):
  items = list(items)
  if( len(items)<=limit ):
    return ', '.join(items)
  return ', '.join(items[:limit]) + ' ... (+%d)' % (len(items) - limit)


def _short( text, n ):
  text = ' '.join(text.split())
  return text if len(text)<=n else text[:n - 3] + '...'


def _reason_class( reason ):
  if( reason.startswith('-applies_to') ):
    return 'by -applies_to'
  if( reason.startswith('not in -elements') ):
    return 'not in -elements'
  if( reason.startswith('excluded') ):
    return 'by -exclude_elements'
  if( reason.startswith('-source') ):
    return 'by -source'
  if( reason.startswith('-sink') ):
    return 'by -sink'
  if( reason.startswith('-diff_supply_only') ):
    return 'by -diff_supply_only'
  if( reason.startswith('-rule') ):
    return 'by -rule (no voltage step)'
  return reason


def build_effect( session ):
  """EffectReport of a loaded Session (with its waveform / pseudo waveform analysis if any)."""
  return EffectReport(session.pi, session.plan, session.network, session.design, session.analysis)
