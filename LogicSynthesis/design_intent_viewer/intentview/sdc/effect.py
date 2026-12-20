"""Which SDC statements are in effect (same statuses and view as the UPF statement panel).

  applied       the command constrains what it says
  partial       it applies, but other statements take part of it over (a false
                path that is redundant on some checks because the clocks are
                already asynchronous, an input delay that a later command
                replaced on some ports, an exception that loses some paths to a
                higher-precedence one)
  overridden    everything it would constrain is decided by something else
                (clock groups, a more specific / later exception, a later
                command that replaced the value, a clock that was redefined)
  no_effect     it ran, but nothing matches it (query matched no object, no
                timing path between the objects, a clock that reaches nothing)
  not_executed  the Tcl never evaluated it (if branch not taken, proc never called)
  error         Tcl error, unknown command, arguments that could not be interpreted
  unmodeled     a command sdcview records but does not analyse
  tcl           plain Tcl (set, if, foreach ...)
"""

import os
from collections import Counter, OrderedDict

from ..power.effect import STATUS_INFO, EffectReport, StmtEffect, _combine, _list  # noqa: F401
from ..upf.source import build_source_map
from .clocks import fmt_ns
from .objects import untag
from .tcleval import SDC_COMMANDS

_REASON_LIMIT = 30


class SdcEffectReport( EffectReport ):
  tool = 'sdc'

  def __init__( self, session ):
    self.session = session
    self.si = session.si
    self.an = session.analysis
    self.pi = self.si                    # trace / tcl_vars / variables / files for the shared code
    self.plan = None
    self.net = None
    self.design = session.design
    self.analysis = None                 # no time-dependent clauses for SDC
    self.sm = build_source_map(self.si, SDC_COMMANDS)
    self.effects = [StmtEffect(st.sid) for st in self.sm.stmts]
    self.clauses = []
    self.touch = OrderedDict()
    self.unmapped = []
    self.block_state = {}
    self.paths_of = {}                   # sid -> [(PathTiming, check, role)]
    self._map_traces()
    self._not_executed()
    self._static()
    self._queries()

  # ----- statuses -----------------------------------------------------------------------------
  def _static( self ):
    si = self.si
    for st in self.sm.stmts:
      e = self.effects[st.sid]
      if( e.status=='not_executed' ):
        continue
      if( e.runs==0 ):
        e.status = 'tcl'
        continue
      traces = [si.trace[i] for i in e.traces]
      hard = []
      soft = []
      for tr in traces:
        if( tr.kind=='ERROR' ):
          hard.append('Tcl error: %s' % (tr.args[0] if tr.args else ''))
        elif( tr.kind=='UNKNOWN' and tr.modeled ):
          hard.append('unknown command "%s": ignored (typo, or a command of another tool?)' % tr.name)
        elif( tr.failed ):
          hard.append('arguments could not be interpreted: %s' % tr.failed)
        for sev, text in tr.messages:
          if( sev in ('error', 'warning') and text not in soft ):
            soft.append(text)
      if( hard ):
        e.status = 'error'
        e.reasons.extend(hard + soft)
        continue
      cmd = [tr for tr in traces if tr.kind in ('CMD', 'UNKNOWN')]
      if( not cmd ):
        e.status = 'tcl'
        continue
      if( not all(tr.modeled for tr in cmd) ):
        e.status = 'unmodeled'
        e.reasons.append('sdcview records %s but does not analyse it (ran %d time(s))' % (st.name, e.runs))
        continue
      results = []
      for tr in cmd:
        results.append(self._trace_status(e, tr))
      e.reasons[0:0] = soft
      e.status = _combine(results) if results else 'applied'
      if( len(e.reasons)>_REASON_LIMIT ):
        e.reasons = e.reasons[:_REASON_LIMIT] + ['... (+%d more)' % (len(e.reasons) - _REASON_LIMIT)]

  def _sid_of_trace( self, idx ):
    for st_sid, eff in enumerate(self.effects):
      if( idx in eff.traces ):
        return st_sid
    return None

  def _relate( self, e, rel, idx, back ):
    sid = self._sid_of_trace(idx)
    if( sid is None or sid==e.sid ):
      return
    if( (rel, sid) not in e.related ):
      e.related.append((rel, sid))
    other = self.effects[sid]
    if( (back, e.sid) not in other.related ):
      other.related.append((back, e.sid))

  def _trace_status( self, e, tr ):
    name = tr.name
    if( name in ('create_clock', 'create_generated_clock') ):
      return self._clock_status(e, tr)
    if( name in ('remove_clock', 'remove_generated_clock') ):
      e.reasons.append('removes clock(s)')
      return 'applied'
    if( name=='set_clock_groups' ):
      return self._group_status(e, tr)
    if( name in ('set_clock_uncertainty', 'set_clock_latency', 'set_clock_transition', 'set_propagated_clock') ):
      return self._prop_status(e, tr, 'clock_prop')
    if( name in ('set_input_delay', 'set_output_delay') ):
      return self._io_status(e, tr)
    if( name in ('set_false_path', 'set_multicycle_path', 'set_max_delay', 'set_min_delay') ):
      return self._exception_status(e, tr)
    if( name=='set_case_analysis' ):
      return self._case_status(e, tr)
    if( name=='set_disable_timing' ):
      e.reasons.append('recorded; sdcview does not remove timing arcs for set_disable_timing')
      return 'applied'
    if( name=='current_design' ):
      return 'applied'
    keys = [k for role, k_kind, k in tr.touched if k_kind=='prop']
    if( keys ):
      return self._prop_status(e, tr, 'prop')
    if( any(k_kind=='design' for _, k_kind, _ in tr.touched) ):
      e.reasons.append('design setting (%s)' % name)
      return 'applied'
    if( not tr.touched ):
      e.reasons.append('no object was given or matched, nothing is set')
      return 'no_effect'
    return 'applied'

  def _clock_status( self, e, tr ):
    si = self.si
    an = self.an
    ck = next((c for c in si.clock_history if c.idx==tr.idx), None)
    if( ck is None ):
      e.reasons.append('no clock was created')
      return 'no_effect'
    e.nav = ('clock', ck.name)
    e.objects.append(('clock', ck.name))
    desc = '%s: %s, period %s, waveform {%s}' % (ck.name, ck.describe(), fmt_ns(ck.period),
                                                 ' '.join('%g' % w for w in ck.waveform))
    if( ck.removed_by is not None ):
      e.reasons.append('%s; redefined / replaced by %s' % (desc, an.where(ck.removed_by)))
      self._relate(e, 'replaced by', ck.removed_by, 'replaces')
      return 'overridden'
    if( ck.derive_error ):
      e.reasons.append('%s: %s' % (ck.name, ck.derive_error))
      return 'error'
    e.reasons.append(desc)
    if( ck.lost_sources ):
      for s, idx in ck.lost_sources.items():
        e.reasons.append('source %s is taken by the clock defined at %s (no -add)' % (untag(s)[1], an.where(idx)))
        self._relate(e, 'source taken by', idx, 'takes a source of')
    regs = an.clock_regs.get(ck.name, [])
    used_io = sorted(set(p for p, ents in si.io.items() for x in ents if x.removed_by is None and x.clock==ck.name))
    if( regs ):
      e.reasons.append('clocks %d register(s): %s' % (len(regs), _list([an.graph.regs[r].cell for r in regs], 5)))
    if( used_io ):
      e.reasons.append('reference of the I/O delays of %s' % _list(used_io, 6))
    if( ck.uncertainty or ck.latency or ck.transition ):
      parts = ['uncertainty %s %s' % (k, fmt_ns(v[0])) for k, v in ck.uncertainty.items()]
      parts += ['%s latency %s' % (k, fmt_ns(v[0])) for k, v in ck.latency.items()]
      if( ck.transition ):
        parts.append('transition %s' % fmt_ns(ck.transition[0]))
      e.reasons.append('; '.join(parts))
    if( not regs and not used_io ):
      e.reasons.append('reaches no register and is not used by an I/O delay')
      return 'no_effect' if not ck.virtual else 'applied'
    if( ck.lost_sources ):
      return 'partial'
    return 'applied'

  def _group_status( self, e, tr ):
    an = self.an
    gi = next((i for i, g in enumerate(self.si.groups) if g.idx==tr.idx), None)
    if( gi is None ):
      return 'no_effect'
    g = self.si.groups[gi]
    e.nav = ('group', str(gi))
    eff = an.group_effect[gi]
    pairs = Counter((pt.lclk, pt.cclk) for pt, c in eff if c=='setup')
    e.reasons.append('%s groups: %s' % (g.kind, ' | '.join('{%s}' % ' '.join(x) for x in g.groups)))
    self.paths_of.setdefault(e.sid, []).extend((pt, c, 'decides') for pt, c in eff)
    if( not eff ):
      e.reasons.append('no timing path between clocks of different groups in the RTL')
      return 'no_effect'
    e.reasons.append('cuts %d path(s): %s' % (sum(pairs.values()), ', '.join('%s -> %s (%d)' % (a, b, n)
                                                                             for (a, b), n in pairs.items())))
    over = Counter()
    for pt, c in eff:
      for i in (getattr(pt, c).overridden or []):
        over[i] += 1
    for i, n in over.items():
      ex = self.si.exceptions[i]
      if( ex.kind=='false_path' ):
        e.reasons.append('makes %s at %s redundant on %d check(s) (both cut the path)' % (ex.label(), an.where(ex.idx), n))
        self._relate(e, 'makes redundant', ex.idx, 'redundant with')
      else:
        e.reasons.append('takes precedence over %s at %s on %d check(s)' % (ex.label(), an.where(ex.idx), n))
        self._relate(e, 'overrides', ex.idx, 'overridden by')
    return 'applied'

  def _prop_status( self, e, tr, kind ):
    results = []
    for role, k_kind, key in tr.touched:
      if( k_kind!=kind ):
        continue
      later = self._later_writer(e.sid, k_kind, key, tr.idx)
      obj, prop = key
      label = '%s of %s' % (prop, obj if isinstance(obj, str) else obj[1])
      if( kind=='clock_prop' ):
        ck = self.si.clocks.get(obj)
        val = None
        if( ck is not None ):
          if( prop.startswith('uncertainty ') ):
            val = ck.uncertainty.get(prop.split(' ', 1)[1])
          elif( prop.startswith('latency ') ):
            val = ck.latency.get(prop.split(' ', 1)[1])
          elif( prop=='transition' ):
            val = ck.transition
        if( val is not None and val[1]==tr.idx ):
          e.reasons.append('%s %s on %s' % (prop, fmt_ns(val[0]), obj))
        elif( prop=='propagated' ):
          e.reasons.append('%s uses propagated (computed) clock latency' % obj)
      if( later is not None and later!=e.sid ):
        e.reasons.append('%s: replaced by %s' % (label, self.where(later, e.sid)))
        e.related.append(('replaced by', later))
        self.effects[later].related.append(('replaces', e.sid))
        results.append('overridden')
      else:
        results.append('applied')
      if( kind=='clock_prop' and not e.nav ):
        e.nav = ('clock', obj)
    if( not results ):
      e.reasons.append('no object matched, nothing is set')
      return 'no_effect'
    applied = [r for r in results if r=='applied']
    if( applied and kind=='prop' ):
      e.reasons.insert(0, 'sets %s on %d object(s)' % (tr.name[4:], len(applied)))
    return _combine(results)

  def _io_status( self, e, tr ):
    si = self.si
    an = self.an
    kind = 'input' if tr.name=='set_input_delay' else 'output'
    ports = [key[0] for role, k, key in tr.touched if k=='io']
    if( not ports ):
      e.reasons.append('no port matched, nothing is constrained')
      return 'no_effect'
    applied, over = [], []
    for p in ports:
      ents = [x for x in si.io.get(p, []) if x.kind==kind and tr.idx in x.idxs]
      live = False
      for x in ents:
        if( x.removed_by is not None ):
          over.append((p, 'removed by %s (no -add_delay, other clock / edge)' % an.where(x.removed_by), x.removed_by))
          continue
        mine = [k for k, (v, i) in x.slots.items() if i==tr.idx]
        if( mine ):
          live = True
        else:
          last = max(i for v, i in x.slots.values())
          over.append((p, 'values replaced by %s' % an.where(last), last))
      if( live ):
        applied.append(p)
    if( applied ):
      ent = None
      for x in si.io.get(applied[0], []):
        if( x.kind==kind and x.removed_by is None and tr.idx in x.idxs ):
          ent = x
      e.reasons.append('%s delay %s on %s' % (kind, ent.text() if ent else '', _list(applied, 8)))
      e.nav = ('io', applied[0])
    seen = set()
    for p, why, idx in over:
      e.reasons.append('%s: %s' % (p, why))
      if( idx not in seen ):
        seen.add(idx)
        self._relate(e, 'replaced by', idx, 'replaces')
    if( applied and over ):
      return 'partial'
    if( over ):
      return 'overridden'
    return 'applied'

  def _exception_status( self, e, tr ):
    si = self.si
    an = self.an
    xi = next((i for i, x in enumerate(si.exceptions) if x.idx==tr.idx), None)
    if( xi is None ):
      e.reasons.append('no exception was created')
      return 'no_effect'
    ex = si.exceptions[xi]
    e.nav = ('exception', str(xi))
    eff = an.exc_effect[xi]
    res = an.exc_res[xi]
    for msg in res['invalid']:
      e.reasons.append(msg)
    won = eff['won']
    lost_all = eff['lost']
    self.paths_of.setdefault(e.sid, []).extend([(pt, c, 'decides') for pt, c in won] +
                                               [(pt, c, 'overridden') for pt, c, _ in lost_all])
    # a false path that loses to clock groups / another false path changes nothing (the path is cut anyway);
    # multicycle / max / min delays are written for data paths: losing reset (recovery) paths to a false path
    # does not make them partial
    redundant = []
    lost = []
    for pt, c, who in lost_all:
      winner_cuts = who and (who[0]=='group' or si.exceptions[who[1]].kind=='false_path')
      if( ex.kind=='false_path' and winner_cuts ):
        redundant.append((pt, c, who))
      elif( ex.kind!='false_path' and pt.path.check=='async' and winner_cuts ):
        redundant.append((pt, c, who))
      else:
        lost.append((pt, c, who))
    if( not won and redundant and not lost ):
      lost = redundant
      redundant = []
    if( not won and not lost ):
      if( eff['matched'] ):
        e.reasons.append('matches %d path(s), but only unconstrained ones (no clock on one side)' % eff['matched'])
      else:
        e.reasons.append('no timing path matches -from / -through / -to')
      return 'no_effect'
    if( won ):
      starts = sorted(set(an.describe_point(pt.path.start) for pt, c in won))
      ends = sorted(set(an.describe_point(pt.path.end) for pt, c in won))
      checks = Counter(c for pt, c in won)
      what = {'false_path': 'cuts', 'multicycle': 'sets the multicycle on', 'max_delay': 'sets the max delay on',
              'min_delay': 'sets the min delay on'}[ex.kind]
      e.reasons.append('%s %s: %s -> %s' % (what, ', '.join('%d %s check(s)' % (n, c) for c, n in checks.items()),
                                           _list(starts, 4), _list(ends, 4)))
      rels = sorted(set((c, getattr(pt, c).rel) for pt, c in won if getattr(pt, c).rel is not None))
      if( rels and ex.kind=='multicycle' ):
        e.reasons.append('relationship: %s' % ', '.join('%s %s' % (c, fmt_ns(r)) for c, r in rels[:4]))
    by = OrderedDict()
    for pt, c, who in lost:
      by.setdefault(who, []).append((pt, c))
    for who, items in by.items():
      if( ex.kind=='false_path' and who and (who[0]=='group' or si.exceptions[who[1]].kind=='false_path') and not won ):
        pass
      if( who and who[0]=='group' ):
        g = si.groups[who[1]]
        label = 'set_clock_groups -%s %s (%s)' % (g.kind, g.name, an.where(g.idx))
        idx = g.idx
      elif( who and who[0]=='exception' ):
        w = si.exceptions[who[1]]
        pt0 = items[0][0]
        s_lose = an._match(ex, res, pt0)
        s_win = an._match(w, an.exc_res[who[1]], pt0)
        label = '%s at %s (%s)' % (w.label(), an.where(w.idx), _why_wins(ex, w, s_lose, s_win))
        idx = w.idx
      else:
        label = 'another constraint'
        idx = None
      pairs = sorted(set('%s -> %s' % (an.describe_point(pt.path.start), an.describe_point(pt.path.end))
                         for pt, c in items))
      e.reasons.append('overridden on %d check(s) by %s: %s' % (len(items), label, _list(pairs, 3)))
      if( idx is not None ):
        self._relate(e, 'overridden by', idx, 'overrides')
    if( redundant ):
      by_r = OrderedDict()
      for pt, c, who in redundant:
        by_r.setdefault(who, []).append(pt)
      for who, pts in by_r.items():
        if( who[0]=='group' ):
          label = 'set_clock_groups %s (%s)' % (si.groups[who[1]].name, an.where(si.groups[who[1]].idx))
        else:
          label = '%s at %s' % (si.exceptions[who[1]].label(), an.where(si.exceptions[who[1]].idx))
        what = 'already cut by' if ex.kind=='false_path' else 'reset (recovery) paths cut by'
        e.reasons.append('%d check(s) %s %s: %s' % (len(pts), what, label, _list(sorted(set(
          '%s -> %s' % (an.describe_point(pt.path.start), an.describe_point(pt.path.end)) for pt in pts)), 3)))
    if( won and lost ):
      return 'partial'
    if( lost ):
      return 'overridden'
    return 'applied'

  def _case_status( self, e, tr ):
    si = self.si
    an = self.an
    ci = next((i for i, c in enumerate(si.cases) if c.idx==tr.idx), None)
    if( ci is None ):
      e.reasons.append('nothing was set')
      return 'no_effect'
    ca = si.cases[ci]
    e.nav = ('case', str(ci))
    nodes = an.case_origin.get(ci, [])
    objs = [untag(o)[1] for o in ca.objects]
    if( ca.value not in ('0', '1') ):
      e.reasons.append('%s on %s: sdcview only propagates constant 0 / 1' % (ca.value, _list(objs, 4)))
      return 'applied'
    later = [x for x in si.cases[ci + 1:] if set(x.objects) & set(ca.objects)]
    if( not nodes and later ):
      e.reasons.append('replaced by set_case_analysis at %s' % an.where(later[-1].idx))
      self._relate(e, 'replaced by', later[-1].idx, 'replaces')
      return 'overridden'
    prop = [n for n in nodes if n not in objs]
    e.reasons.append('%s = %s%s' % (_list(objs, 4), ca.value, '; propagates to %s' % _list(prop, 6) if prop else ''))
    dis = [(p, cs) for p, cs in an.disabled if ci in cs]
    if( dis ):
      e.reasons.append('disables %d path(s): %s' % (len(dis), _list(['%s -> %s' % (an.describe_point(p.start),
                                                                                   an.describe_point(p.end))
                                                                     for p, _ in dis], 4)))
    return 'applied'

  # ----- queries ---------------------------------------------------------------------------------------
  def _queries( self ):
    for q in self.si.queries:
      if( not q.unmatched or not q.file ):
        continue
      st = self.sm.enclosing(q.file, q.line) if q.file in self.sm.files else None
      if( st is None ):
        continue
      e = self.effects[st.sid]
      text = '%s %s matched nothing' % (q.name, ' '.join(q.unmatched))
      if( text not in e.reasons ):
        e.reasons.insert(0, text)
      if( e.status=='tcl' ):
        e.status = 'no_effect' if not q.quiet else e.status
    for e in self.effects:
      if( any(r.endswith('matched nothing') for r in e.reasons) ):
        e.reasons = [r for r in e.reasons if not (r.startswith('no port matched') or r.startswith('no object matched')
                                                  or 'given (nothing is' in r or 'no object (nothing is set)' in r)]

  # ----- report helpers ------------------------------------------------------------------------------------
  def summary( self ):
    cnt = self.counts()
    parts = ['%d %s' % (cnt[k], STATUS_INFO[k][1]) for k in STATUS_INFO if cnt.get(k)]
    return '%d SDC statements: %s' % (sum(cnt.values()), ', '.join(parts))

  def port_rows( self ):
    return []

  def path_rows( self, sid ):
    """Rows (start, end, clocks, check, status, detail, role) of the paths a statement decides / loses."""
    out = []
    for pt, c, role in self.paths_of.get(sid, []):
      d = getattr(pt, c)
      out.append({'start': self.an.describe_point(pt.path.start), 'end': self.an.describe_point(pt.path.end),
                  'clocks': '%s -> %s' % (pt.lclk or '-', pt.cclk or '-'), 'check': c, 'status': d.status,
                  'detail': d.detail, 'role': role, 'timing': pt})
    return out


def score_text( score ):
  """Specificity score -> '-from object + -to clock' (see analysis._match)."""
  if( not score ):
    return 'no -from / -to / -through'
  parts = []
  for bit, text in ((16, '-from object'), (8, '-to object'), (4, '-through'), (2, '-from clock'), (1, '-to clock')):
    if( score & bit ):
      parts.append(text)
  return ' + '.join(parts)


def _why_wins( loser, winner, s_lose=None, s_win=None ):
  order = {'false_path': 0, 'max_delay': 1, 'min_delay': 1, 'multicycle': 2}
  if( order[winner.kind]<order[loser.kind] ):
    return '%s has precedence over %s' % (winner.kind.replace('_', ' '), loser.kind.replace('_', ' '))
  if( order[winner.kind]==order[loser.kind] ):
    if( s_lose is not None and s_win is not None and s_win!=s_lose ):
      return 'more specific: %s beats %s' % (score_text(s_win), score_text(s_lose))
    return 'same specificity (%s), defined later' % score_text(s_win)
  return 'precedence'
