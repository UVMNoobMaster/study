"""Infer where synthesis inserts power management cells from the UPF.

For every power domain root instance the boundary ports are examined:

* isolation cells     : set_isolation (applies_to / elements / exclude /
                        source / sink / diff_supply_only / no_isolation),
                        location self -> inside, parent -> outside,
                        fanout -> at each receiver
* level shifters      : set_level_shifter (rule against the nominal voltages
                        from add_port_state)
* retention registers : set_retention (badge on the instance)
* power switches      : create_power_switch (badge on the domain roots)

When several strategies of a domain cover the same port, the precedence of
IEEE 1801-2018 5.7.4 decides: first the granularity of the element list
(part of a port > port > instance > whole domain), then the options
(-no_isolation / -no_shift > -source and -sink > -source or -sink > none).
A tie after both steps is ambiguous (5.7.9).  Every port keeps the full
decision (``CellPlan.decisions``) so the UPF view can tell which statement is
in effect and which ones are overridden.  The filters -applies_to,
-exclude_elements, -source / -sink, -diff_supply_only and, for level
shifters, -rule / -threshold decide whether a strategy is a candidate at all.

Static checks report crossings from a switchable domain without isolation,
voltage crossings without level shifter and control signals generated in a
switchable domain.
"""

from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Optional



@dataclass
class CellInfo:
  kind: str
  strategy: str
  name: str
  domain: str
  inst_path: str
  port: str
  direction: str
  placement: str
  location: str
  clamp: str = ''
  signal: str = ''
  sense: str = ''
  lib_cells: list = field(default_factory=list)
  supply: str = ''
  rule: str = ''
  v_from: Optional[float] = None
  v_to: Optional[float] = None
  note: str = ''
  overridden: list = field(default_factory=list)

  @property
  def label( self ):
    if( self.kind=='ISO' ):
      return 'ISO%s' % (self.clamp if self.clamp in ('0', '1') else ('L' if self.clamp=='latch' else ''))
    return 'LS'


@dataclass
class BadgeInfo:
  kind: str
  name: str
  domain: str
  inst_path: str
  detail: dict = field(default_factory=dict)


@dataclass
class StaticIssue:
  code: str
  severity: str
  message: str
  objects: list = field(default_factory=list)


GRANULARITY_TEXT = {4: 'part of a port', 3: 'port', 2: 'instance', 1: 'domain'}


@dataclass
class Candidate:
  """One strategy considered for one port (or retention element)."""
  key: str
  name: str
  rank: tuple = (0, 0)
  rank_text: str = ''
  status: str = ''       # won | lost | tie | filtered
  reason: str = ''


@dataclass
class PortDecision:
  """Which isolation / level-shifter strategy applies to a domain boundary port, and why."""
  kind: str              # ISO | LS
  inst: str
  port: str
  direction: str
  domain: str
  candidates: list = field(default_factory=list)
  winner: str = ''
  ambiguous: bool = False
  cell: bool = False
  note: str = ''

  @property
  def path( self ):
    return '%s/%s' % (self.inst, self.port) if self.inst else self.port


@dataclass
class RetEntry:
  """One element covered by a retention strategy (instance, register or the whole domain)."""
  key: str
  element: str
  granularity: int
  status: str = 'applied'    # applied | partial | overridden | missing
  by: list = field(default_factory=list)   # (element, strategy key, reason)


class CellPlan:

  def __init__( self ):
    self.domain_of = {}
    self.roots = OrderedDict()
    self.port_cells = OrderedDict()
    self.badges = OrderedDict()
    self.issues = []
    self.crossings = []
    self.decisions = []                 # PortDecision for every boundary port that a strategy could cover
    self.ret_entries = OrderedDict()    # retention strategy key -> [RetEntry]
    self.design_loaded = False

  def decisions_of( self, key ):
    """(applied, overridden, filtered) PortDecision lists of a strategy key."""
    if( getattr(self, '_dec_index', None) is None or self._dec_count!=len(self.decisions) ):
      index = {}
      for d in self.decisions:
        for c in d.candidates:
          won, lost, filt = index.setdefault(c.key, ([], [], []))
          if( c.status=='won' ):
            won.append(d)
          elif( c.status in ('lost', 'tie') ):
            lost.append(d)
          else:
            filt.append(d)
      self._dec_index = index
      self._dec_count = len(self.decisions)
    won, lost, filt = self._dec_index.get(key, ([], [], []))
    return list(won), list(lost), list(filt)

  def cells_at( self, inst_path, port ):
    return self.port_cells.get((inst_path, port), [])


def _parent( path ):
  if( not path ):
    return None
  return path.rsplit('/', 1)[0] if '/' in path else ''


class _Uf:

  def __init__( self ):
    self.p = {}

  def find( self, x ):
    self.p.setdefault(x, x)
    while( self.p[x]!=x ):
      self.p[x] = self.p[self.p[x]]
      x = self.p[x]
    return x

  def union( self, a, b ):
    ra = self.find(a)
    rb = self.find(b)
    if( ra!=rb ):
      self.p[rb] = ra


class ScopeNets:
  """Connectivity of the children of one scope instance."""

  def __init__( self, scope ):
    self.scope = scope
    self.uf = _Uf()
    for a, b in scope.aliases:
      self.uf.union(a, b)
    self.endpoints = OrderedDict()
    for p in scope.ports:
      self._add(p.name, ('scope', scope.path, p.name, p.direction))
    for child in scope.children:
      for p in child.ports:
        conn = child.conns.get(p.name)
        if( conn is None ):
          continue
        for net in conn.nets:
          self._add(net, ('child', child.path, p.name, p.direction))

  def _add( self, net, ep ):
    root = self.uf.find(net)
    self.endpoints.setdefault(root, [])
    if( ep not in self.endpoints[root] ):
      self.endpoints[root].append(ep)

  def net_of( self, child, port ):
    conn = child.conns.get(port)
    if( conn is None or not conn.nets ):
      return []
    return [self.uf.find(n) for n in conn.nets]

  def peers( self, child, port ):
    eps = []
    for root in self.net_of(child, port):
      for ep in self.endpoints.get(root, []):
        if( not (ep[0]=='child' and ep[1]==child.path and ep[2]==port) ):
          eps.append(ep)
    return eps


def plan_cells( pi, network, design=None ):
  plan = CellPlan()
  root_dom = OrderedDict()
  for dom in pi.domains.values():
    roots = dom.roots()
    plan.roots[dom.name] = roots
    for r in roots:
      root_dom[r] = dom.name
  excluded = set()
  for dom in pi.domains.values():
    excluded.update(dom.exclude_elements)

  def dom_of( path ):
    p = path
    while( p is not None ):
      if( p in root_dom and p not in excluded ):
        return root_dom[p]
      p = _parent(p)
    return ''

  plan.dom_of = dom_of
  if( design is not None and design.top is not None ):
    for node in design.top.walk():
      plan.domain_of[node.path] = dom_of(node.path)
  else:
    for r in root_dom:
      plan.domain_of[r] = root_dom[r]

  power_group = {}
  for dom in pi.domains.values():
    grp = network.domain_power_group(dom)
    power_group[dom.name] = grp.gid if grp is not None else ''

  def voltage( dname ):
    dom = pi.domains.get(dname)
    return network.domain_voltage(dom) if dom is not None else None

  def switchable( dname ):
    dom = pi.domains.get(dname)
    return network.domain_switchable(dom) if dom is not None else False

  def primary_ss( dname ):
    dom = pi.domains.get(dname)
    return dom.supply.get('primary', '') if dom is not None else ''

  def supply_matches( spec, dname ):
    if( not spec ):
      return True
    if( not dname ):
      return False
    prim = primary_ss(dname)
    cands = {prim, dname, dname + '.primary', dname.split('/')[-1], dname.split('/')[-1] + '.primary'}
    spec_l = spec.strip()
    if( spec_l in cands ):
      return True
    if( spec_l.endswith('.primary') and spec_l[:-8].split('/')[-1]==dname.split('/')[-1] ):
      return True
    return prim.split('/')[-1]==spec_l.split('/')[-1]

  _pst_cache = {}

  def can_be_on_while_off( d_off, d_on ):
    """True if some legal state has d_off's supply OFF and d_on's supply ON."""
    key = (d_off, d_on)
    if( key in _pst_cache ):
      return _pst_cache[key]
    g_off = power_group.get(d_off, '')
    g_on = power_group.get(d_on, '')
    result = None
    for pst in pi.psts.values():
      idx_off = idx_on = None
      for i, s in enumerate(pst.supplies):
        grp = network.group_of_net(s)
        if( grp is None ):
          continue
        if( grp.gid==g_off ):
          idx_off = i
        if( grp.gid==g_on ):
          idx_on = i
      if( idx_off is None ):
        continue
      grp_off = network.groups.get(g_off)
      grp_on = network.groups.get(g_on)
      found = False
      for states in pst.states.values():
        s_off = states[idx_off] if idx_off<len(states) else '*'
        off_ok = s_off=='*' or (grp_off is not None and grp_off.states.get(s_off, 0) is None) or s_off.upper()=='OFF'
        if( idx_on is None ):
          on_ok = True
        else:
          s_on = states[idx_on] if idx_on<len(states) else '*'
          on_ok = s_on=='*' or (grp_on is not None and grp_on.states.get(s_on, None) is not None) \
            or s_on.upper() in ('ON', 'FULL_ON')
        if( off_ok and on_ok ):
          found = True
          break
      result = found
      break
    if( result is None ):
      result = switchable(d_off) and g_off!=g_on
    _pst_cache[key] = result
    return result

  scope_cache = {}

  def scope_nets( node ):
    if( node.path not in scope_cache ):
      scope_cache[node.path] = ScopeNets(node)
    return scope_cache[node.path]

  isos_by_dom = OrderedDict()
  lss_by_dom = OrderedDict()
  for iso in pi.isolations.values():
    isos_by_dom.setdefault(iso.domain, []).append(iso)
  for ls in pi.level_shifters.values():
    lss_by_dom.setdefault(ls.domain, []).append(ls)

  def element_match( elements, inst_path, port ):
    """IEEE 1801-2018 5.7.4 granularity: 4 = part of the port (bit / slice), 3 = port,
    2 = instance, 1 = no -elements (whole domain), 0 = not covered."""
    if( not elements ):
      return 1
    best = 0
    full = inst_path + ('/' if inst_path else '') + port
    for e in elements:
      if( e==full ):
        best = max(best, 3)
      elif( e.startswith(full + '[') ):
        best = max(best, 4)
      elif( e==inst_path ):
        best = max(best, 2)
    return best

  def option_rank( strat, no_flag, flag_text ):
    if( no_flag ):
      return 3, flag_text
    if( strat.source and strat.sink ):
      return 2, '-source and -sink'
    if( strat.source or strat.sink ):
      return 1, '-source' if strat.source else '-sink'
    return 0, ''

  def decide( dec, ranked, label ):
    """Pick the winner among (rank, strategy, candidate); mark lost / tie."""
    if( not ranked ):
      return None
    best_rank = max(r for r, _, _ in ranked)
    best = [(st, c) for r, st, c in ranked if r==best_rank]
    winner, wc = best[-1]
    for r, st, c in ranked:
      if( st is winner ):
        c.status = 'won'
        c.reason = 'highest precedence (%s)' % c.rank_text if len(ranked)>1 else 'only candidate'
      elif( r==best_rank ):
        c.status = 'tie'
        c.reason = 'same precedence as %s (%s); %s is used' % (winner.name, c.rank_text, winner.name)
      else:
        c.status = 'lost'
        c.reason = '%s wins: %s beats %s' % (winner.name, wc.rank_text, c.rank_text)
    dec.winner = winner.key
    if( len(best)>1 ):
      dec.ambiguous = True
      wc.reason = 'same precedence as %s (%s); the last one is used' % (
        ', '.join(st.name for st, _ in best if st is not winner), wc.rank_text)
      plan.issues.append(StaticIssue('STRATEGY_AMBIGUOUS', 'error',
                                     '%s: %s strategies %s have the same precedence (%s); IEEE 1801 5.7.9 makes '
                                     'this an error, upfview uses %s' % (dec.path, label,
                                                                        ', '.join(st.name for st, _ in best),
                                                                        wc.rank_text, winner.name),
                                     [st.key for st, _ in best] + [dec.path]))
    return winner

  def rank_text( gran, opt_text ):
    text = GRANULARITY_TEXT.get(gran, '?')
    return text + (' + ' + opt_text if opt_text else '')

  def dir_match( applies, direction ):
    if( applies in ('', 'both') ):
      return direction in ('in', 'out', 'inout')
    if( applies=='outputs' ):
      return direction in ('out', 'inout')
    if( applies=='inputs' ):
      return direction in ('in', 'inout')
    return True

  def placement_of( location ):
    loc = (location or 'self').lower()
    if( loc=='parent' ):
      return 'outside', ''
    if( loc=='fanout' ):
      return 'fanout', ''
    if( loc in ('automatic', 'other') ):
      return 'outside', 'location %s (tool dependent)' % loc
    return 'inside', ''

  if( design is None or design.top is None ):
    _retention_entries(pi, plan, None)
    _badges(pi, network, plan, None)
    return plan
  plan.design_loaded = True

  pending = []
  for dname, roots in plan.roots.items():
    dom = pi.domains[dname]
    for rpath in roots:
      node = design.find(rpath)
      if( node is None ):
        plan.issues.append(StaticIssue('ELEMENT_NOT_FOUND', 'warning',
                                       'domain %s element %s not found in the RTL' % (dname, rpath or '<top>'), [dname]))
        continue
      if( node.parent is None ):
        continue
      sn = scope_nets(node.parent)
      for port in node.ports:
        direction = port.direction
        peers = sn.peers(node, port.name)
        drivers = []
        receivers = []
        for kind, path, pname, pdir in peers:
          pdom = dom_of(path) if kind=='child' else dom_of(node.parent.path)
          if( kind=='child' ):
            is_drv = pdir in ('out', 'inout')
            is_rcv = pdir in ('in', 'inout', '?')
          else:
            is_drv = pdir in ('in', 'inout')
            is_rcv = pdir in ('out', 'inout', '?')
          if( is_drv ):
            drivers.append((pdom, path, pname))
          if( is_rcv ):
            receivers.append((pdom, path, pname))
        if( not peers ):
          drivers.append((dom_of(node.parent.path), node.parent.path, ''))
          receivers.append((dom_of(node.parent.path), node.parent.path, ''))
        conn = node.conns.get(port.name)
        if( conn is not None and conn.const ):
          drivers = []
          receivers = []
        if( direction=='out' ):
          src_dom = dname
          dst_doms = [d for d, _, _ in receivers] or [dom_of(node.parent.path)]
        elif( direction=='in' ):
          src_dom = drivers[0][0] if drivers else dom_of(node.parent.path)
          dst_doms = [dname]
        else:
          src_dom = dname
          dst_doms = [d for d, _, _ in receivers] or [dom_of(node.parent.path)]
        other_doms = sorted(set(d for d, _, _ in drivers + receivers if d and d!=dname))
        isos = isos_by_dom.get(dname, [])
        if( isos ):
          dec = PortDecision('ISO', rpath, port.name, direction, dname)
          plan.decisions.append(dec)
          ranked = []
          for iso in isos:
            cand = Candidate(iso.key, iso.name)
            dec.candidates.append(cand)
            em = element_match(iso.elements, rpath, port.name)
            reason = ''
            if( not dir_match(iso.applies_to, direction) ):
              reason = '-applies_to %s (the port is an %s)' % (iso.applies_to, 'input' if direction=='in' else 'output')
            elif( em==0 ):
              reason = 'not in -elements'
            elif( element_match(iso.exclude_elements, rpath, port.name) in (2, 3, 4) ):
              reason = 'excluded by -exclude_elements'
            elif( iso.source and not supply_matches(iso.source, src_dom) ):
              reason = '-source %s does not match the driver (%s)' % (iso.source, src_dom or '?')
            elif( iso.sink and not any(supply_matches(iso.sink, d) for d in dst_doms) ):
              reason = '-sink %s does not match the receiver (%s)' % (iso.sink, ', '.join(d or '?' for d in dst_doms))
            elif( iso.diff_supply_only and all(power_group.get(d, '')==power_group.get(src_dom, '') for d in dst_doms) ):
              reason = '-diff_supply_only TRUE: driver and receiver have the same supply'
            if( reason ):
              cand.status = 'filtered'
              cand.reason = reason
              continue
            orank, otext = option_rank(iso, iso.no_isolation, '-no_isolation')
            cand.rank = (em, orank)
            cand.rank_text = rank_text(em, otext)
            ranked.append((cand.rank, iso, cand))
          best = decide(dec, ranked, 'isolation')
          if( best is not None and best.no_isolation ):
            dec.note = '-no_isolation: no isolation cell'
          elif( best is not None ):
            dec.cell = True
            placement, note = placement_of(best.location)
            supply = best.supply_set or best.power_net or dom.supply.get('default_isolation', '')
            others = [c.name for c in dec.candidates if c.status in ('lost', 'tie')]
            info = CellInfo('ISO', best.key, best.name, dname, rpath, port.name, direction, placement,
                            best.location, best.clamp_value, best.signal, best.sense, list(best.lib_cells),
                            supply, note=note, overridden=others)
            plan.port_cells.setdefault((rpath, port.name), []).append(info)
        v_src = voltage(src_dom) if src_dom else None
        lss = lss_by_dom.get(dname, [])
        if( lss ):
          dec = PortDecision('LS', rpath, port.name, direction, dname)
          plan.decisions.append(dec)
          ranked = []
          vinfo = {}
          for ls in lss:
            cand = Candidate(ls.key, ls.name)
            dec.candidates.append(cand)
            em = element_match(ls.elements, rpath, port.name)
            reason = ''
            v_dst = None
            note = ''
            if( not dir_match(ls.applies_to, direction) ):
              reason = '-applies_to %s (the port is an %s)' % (ls.applies_to, 'input' if direction=='in' else 'output')
            elif( em==0 ):
              reason = 'not in -elements'
            elif( element_match(ls.exclude_elements, rpath, port.name) in (2, 3, 4) ):
              reason = 'excluded by -exclude_elements'
            elif( ls.source and not supply_matches(ls.source, src_dom) ):
              reason = '-source %s does not match the driver (%s)' % (ls.source, src_dom or '?')
            elif( ls.sink and not any(supply_matches(ls.sink, d) for d in dst_doms) ):
              reason = '-sink %s does not match the receiver (%s)' % (ls.sink, ', '.join(d or '?' for d in dst_doms))
            elif( not ls.no_shift ):
              v_dsts = [voltage(d) for d in dst_doms if d]
              need = ls.force_shift
              thr = ls.threshold or 0.0
              for vd in v_dsts:
                if( v_src is None or vd is None ):
                  need = True
                  note = 'voltage unknown'
                  continue
                if( ls.rule=='low_to_high' and vd-v_src>thr ):
                  need = True
                  v_dst = vd
                elif( ls.rule=='high_to_low' and v_src-vd>thr ):
                  need = True
                  v_dst = vd
                elif( ls.rule in ('both', '') and abs(vd - v_src)>thr ):
                  need = True
                  v_dst = vd
              if( not need ):
                vtxt = ', '.join('%.2fV' % v for v in v_dsts if v is not None) or '?'
                reason = '-rule %s: no such voltage step (%s -> %s)' % (
                  ls.rule or 'both', '%.2fV' % v_src if v_src is not None else '?', vtxt)
            if( reason ):
              cand.status = 'filtered'
              cand.reason = reason
              continue
            orank, otext = option_rank(ls, ls.no_shift, '-no_shift')
            cand.rank = (em, orank)
            cand.rank_text = rank_text(em, otext)
            ranked.append((cand.rank, ls, cand))
            vinfo[ls.key] = (v_dst, note)
          best = decide(dec, ranked, 'level shifter')
          if( best is not None and best.no_shift ):
            dec.note = '-no_shift: no level shifter'
          elif( best is not None ):
            dec.cell = True
            v_dst, note = vinfo.get(best.key, (None, ''))
            placement, pnote = placement_of(best.location)
            info = CellInfo('LS', best.key, best.name, dname, rpath, port.name, direction, placement, best.location,
                            lib_cells=list(best.lib_cells), rule=best.rule, v_from=v_src, v_to=v_dst,
                            note=(note + ' ' + pnote).strip(),
                            overridden=[c.name for c in dec.candidates if c.status in ('lost', 'tie')])
            plan.port_cells.setdefault((rpath, port.name), []).append(info)
        pending.append((rpath, port.name, direction, dname, src_dom, list(dst_doms), list(drivers),
                        list(receivers), conn is not None and conn.const))
        plan.crossings.append({
          'inst': rpath, 'module': node.module, 'port': port.name, 'dir': direction,
          'width': port.width, 'comment': port.comment, 'domain': dname,
          'peers': other_doms, 'net': ', '.join(conn.nets) if conn is not None else '',
          'cells': plan.port_cells.get((rpath, port.name), []),
        })
  _fanout(plan, design, scope_nets)
  _crossing_checks(plan, pending, voltage, can_be_on_while_off)
  _retention_entries(pi, plan, design)
  _badges(pi, network, plan, design)
  _control_checks(pi, network, plan, design, dom_of, switchable)
  return plan


def _has_cell( plan, path, port, kind ):
  return any(c.kind==kind for c in plan.port_cells.get((path, port), []))


def _crossing_checks( plan, pending, voltage, can_be_on_while_off ):
  for rpath, port, direction, dname, src_dom, dst_doms, drivers, receivers, is_const in pending:
    if( is_const ):
      continue
    if( direction=='out' ):
      risky = []
      for d, path, pname in receivers or [(dd, '', '') for dd in dst_doms]:
        if( d and d!=dname and can_be_on_while_off(dname, d) ):
          if( not (path and _has_cell(plan, path, pname, 'ISO')) ):
            risky.append(d)
      if( risky and not _has_cell(plan, rpath, port, 'ISO') ):
        plan.issues.append(StaticIssue('MISSING_ISOLATION', 'warning',
                                       '%s/%s: %s can be off while %s is on, but no isolation strategy applies'
                                       % (rpath, port, dname, ', '.join(sorted(set(risky)))), [dname, rpath]))
      for d, path, pname in receivers or [(dd, '', '') for dd in dst_doms]:
        vs = voltage(dname)
        vd = voltage(d) if d else None
        is_cross = d and d!=dname and vs is not None and vd is not None and abs(vs - vd)>1e-9
        has_ls = _has_cell(plan, rpath, port, 'LS') or (path and _has_cell(plan, path, pname, 'LS'))
        if( is_cross and not has_ls ):
          plan.issues.append(StaticIssue('MISSING_LEVEL_SHIFTER', 'warning',
                                         '%s/%s: %.2fV (%s) -> %.2fV (%s) without level shifter'
                                         % (rpath, port, vs, dname, vd, d), [dname, rpath]))
    elif( direction=='in' and src_dom and src_dom!=dname ):
      vs = voltage(src_dom)
      vd = voltage(dname)
      is_cross = vs is not None and vd is not None and abs(vs - vd)>1e-9
      has_ls = _has_cell(plan, rpath, port, 'LS') or any(_has_cell(plan, p, n, 'LS') for _, p, n in drivers)
      if( is_cross and not has_ls ):
        plan.issues.append(StaticIssue('MISSING_LEVEL_SHIFTER', 'warning',
                                       '%s/%s: %.2fV (%s) -> %.2fV (%s) without level shifter'
                                       % (rpath, port, vs, src_dom, vd, dname), [dname, rpath]))


def _fanout( plan, design, scope_nets ):
  """location fanout: duplicate the cell at each receiving input."""
  extra = []
  for (path, port), cells in plan.port_cells.items():
    for c in cells:
      if( c.placement!='fanout' ):
        continue
      node = design.find(path)
      if( node is None or node.parent is None ):
        continue
      for kind, ppath, pname, pdir in scope_nets(node.parent).peers(node, port):
        if( kind=='child' and pdir in ('in', 'inout') ):
          extra.append(((ppath, pname), CellInfo(c.kind, c.strategy, c.name, c.domain, ppath, pname, pdir,
                                                 'fanout_load', c.location, c.clamp, c.signal, c.sense,
                                                 list(c.lib_cells), c.supply, c.rule, c.v_from, c.v_to,
                                                 'fanout of %s/%s' % (path, port))))
  for key, info in extra:
    plan.port_cells.setdefault(key, []).append(info)


def _is_within( path, root ):
  return root=='' or path==root or path.startswith(root + '/')


def _retention_entries( pi, plan, design ):
  """Retention precedence (IEEE 1801-2018 5.7.3): the most specific element wins.

  A strategy naming an instance or register takes it away from a strategy that
  covers it only through an enclosing instance or the whole domain; on the
  same element a register beats an instance, an instance beats the domain, and
  -no_retention beats the rest.  Equal precedence on the same element is a tie.
  """
  by_dom = OrderedDict()
  for ret in pi.retentions.values():
    by_dom.setdefault(ret.domain, []).append(ret)
  for dname, rets in by_dom.items():
    entries = []
    for ret in rets:
      plan.ret_entries[ret.key] = []
      if( ret.elements ):
        for e in ret.elements:
          gran = 2
          missing = False
          if( design is not None and design.find(e) is None ):
            parent = e.rsplit('/', 1)[0] if '/' in e else ''
            node = design.find(parent)
            base = e.rsplit('/', 1)[-1].split('[')[0]
            if( node is not None and (base in node.nets or node.port(base) is not None) ):
              gran = 3
            else:
              missing = True
          ent = RetEntry(ret.key, e, gran)
          if( missing ):
            ent.status = 'missing'
          plan.ret_entries[ret.key].append(ent)
          entries.append((ent, ret))
      else:
        for r in plan.roots.get(dname, []):
          ent = RetEntry(ret.key, r, 1)
          plan.ret_entries[ret.key].append(ent)
          entries.append((ent, ret))
    for ent, ret in entries:
      if( ent.status=='missing' ):
        continue
      for other, oret in entries:
        if( oret is ret or other.status=='missing' ):
          continue
        mine = (ent.granularity, 1 if ret.no_retention else 0)
        theirs = (other.granularity, 1 if oret.no_retention else 0)
        if( other.element==ent.element ):
          if( theirs>mine ):
            ent.status = 'overridden'
            ent.by.append((other.element, oret.key, '%s (%s) beats %s' % (oret.name, _ret_text(theirs), _ret_text(mine))))
          elif( theirs==mine ):
            later = list(pi.retentions.keys()).index(oret.key)>list(pi.retentions.keys()).index(ret.key)
            if( later ):
              ent.status = 'overridden'
            ent.by.append((other.element, oret.key, 'same precedence as %s (%s)' % (oret.name, _ret_text(mine))))
            if( later ):
              plan.issues.append(StaticIssue('STRATEGY_AMBIGUOUS', 'error',
                                             '%s: retention strategies %s and %s have the same precedence (%s); '
                                             'IEEE 1801 5.7.9 makes this an error, upfview uses %s'
                                             % (ent.element or '<top>', ret.name, oret.name, _ret_text(mine), oret.name),
                                             [ret.key, oret.key]))
        elif( _is_within(other.element, ent.element) and other.element!=ent.element ):
          if( ent.status=='applied' ):
            ent.status = 'partial'
          ent.by.append((other.element, oret.key, '%s names %s explicitly' % (oret.name, other.element)))


def _ret_text( rank ):
  gran, no_ret = rank
  text = {3: 'register', 2: 'instance', 1: 'domain'}.get(gran, '?')
  return text + (' + -no_retention' if no_ret else '')


def _badges( pi, network, plan, design ):
  for ret in pi.retentions.values():
    if( ret.no_retention ):
      continue
    if( ret.key in plan.ret_entries ):
      targets = [e.element for e in plan.ret_entries[ret.key] if e.status in ('applied', 'partial')]
    else:
      targets = ret.elements or plan.roots.get(ret.domain, [])
    for t in targets:
      plan.badges.setdefault(t, []).append(BadgeInfo('RET', ret.name, ret.domain, t, {
        'save': '%s (%s)' % (ret.save_signal, ret.save_sense) if ret.save_signal else '',
        'restore': '%s (%s)' % (ret.restore_signal, ret.restore_sense) if ret.restore_signal else '',
        'supply': ret.supply_set or ret.power_net, 'lib_cells': ', '.join(ret.lib_cells), 'key': ret.key}))
  for sw in pi.switches.values():
    dom = pi.domains.get(sw.domain)
    targets = plan.roots.get(sw.domain, []) if dom is not None else []
    for t in targets:
      plan.badges.setdefault(t, []).append(BadgeInfo('PSW', sw.short_name, sw.domain, t, {
        'control': ', '.join('%s=%s' % kv for kv in sw.control_ports.items()),
        'input': ', '.join('%s=%s' % kv for kv in sw.input_ports.items()),
        'output': '%s=%s' % (sw.output_port, sw.output_net),
        'ack': ', '.join('%s=%s' % (p, n) for p, n, _ in sw.ack_ports),
        'lib_cells': ', '.join(sw.lib_cells), 'key': sw.name}))


def _signal_source_domain( design, path, dom_of ):
  parts = path.split('[')[0].split('/')
  inst_parts = parts[:-1]
  sig = parts[-1]
  inst_path = '/'.join(inst_parts)
  node = design.find(inst_path) if design is not None else None
  while( node is None and inst_parts ):
    inst_parts = inst_parts[:-1]
    inst_path = '/'.join(inst_parts)
    node = design.find(inst_path) if design is not None else None
  if( node is None ):
    return dom_of(inst_path), inst_path
  port = node.port(sig)
  if( port is not None and port.direction=='in' and node.parent is not None ):
    return dom_of(node.parent.path), node.parent.path
  return dom_of(node.path), node.path


def _control_checks( pi, network, plan, design, dom_of, switchable ):
  checks = []
  for iso in pi.isolations.values():
    for sig in iso.signals:
      checks.append((sig, 'isolation %s' % iso.name, iso.domain))
  for ret in pi.retentions.values():
    for sig in (ret.save_signal, ret.restore_signal):
      if( sig ):
        checks.append((sig, 'retention %s' % ret.name, ret.domain))
  for sw in pi.switches.values():
    for sig in sw.control_ports.values():
      checks.append((sig, 'switch %s control' % sw.short_name, sw.domain))
  for sig, usage, dname in checks:
    src, where = _signal_source_domain(design, sig, dom_of)
    if( src and src==dname ):
      plan.issues.append(StaticIssue('CONTROL_FROM_CONTROLLED_DOMAIN', 'error',
                                     '%s (%s) is generated inside %s, which it controls' % (sig, usage, dname),
                                     [sig, dname]))
    elif( src and switchable(src) ):
      plan.issues.append(StaticIssue('CONTROL_FROM_SWITCHABLE_DOMAIN', 'warning',
                                     '%s (%s) comes from switchable domain %s' % (sig, usage, src), [sig, src]))
    if( design is not None ):
      parts = sig.split('[')[0].split('/')
      node = design.find('/'.join(parts[:-1]))
      known = node is not None and (node.port(parts[-1]) is not None or parts[-1] in node.nets)
      if( node is None or not known ):
        plan.issues.append(StaticIssue('CONTROL_NOT_IN_RTL', 'warning',
                                       '%s (%s) not found in the RTL' % (sig, usage), [sig]))
