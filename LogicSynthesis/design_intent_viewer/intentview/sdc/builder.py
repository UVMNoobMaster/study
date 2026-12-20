"""Evaluated SDC records -> SdcIntent (clocks, I/O delays, exceptions ...).

Every command gets a CmdTrace with what it touched; the statement view
(:mod:`intentview.sdc.effect`) decides from the model and the analysis whether
each statement is in effect, overridden, without effect ...

Replacement rules that the model follows (cited in the README):

* ``create_clock`` on a source that already has a clock replaces that clock
  there unless ``-add``; a clock with the same name is redefined
* ``set_input_delay`` / ``set_output_delay`` without ``-add_delay`` remove the
  delays of the port relative to other clocks / clock edges / reference pins;
  for the same (clock, edge, reference pin) only the given min / max / rise /
  fall values are replaced; if only ``-max`` or ``-min`` is given the same value
  is used for the other one
* ``set_clock_uncertainty`` / ``set_clock_latency`` / ``set_load`` ...: the last
  value wins
"""

import os
import re
from collections import OrderedDict

from ..upf.tcllist import split_tcl_list
from .model import (CaseAnalysis, Clock, ClockGroups, CmdTrace, DisableTiming, IOEntry, QueryInfo, SdcIntent,
                    TimingException)
from .objects import base_and_bit, parse_object_list, tag, untag

_ERRINFO_FILE_RE = re.compile(r'\(file "([^"]+)" line (\d+)\)')
_TIME_UNITS = {'s': 1e9, 'ms': 1e6, 'us': 1e3, 'ns': 1.0, 'ps': 1e-3, 'fs': 1e-6}

# option -> takes a value ; options listed in MULTI may repeat (list of values)
_SPECS = {
  'create_clock': ({'-name', '-period', '-waveform', '-comment'}, {'-add'}),
  'create_generated_clock': ({'-name', '-source', '-master_clock', '-divide_by', '-multiply_by', '-duty_cycle',
                              '-edges', '-edge_shift', '-comment', '-pll_output', '-pll_feedback'},
                             {'-add', '-invert', '-combinational', '-preinvert'}),
  'set_clock_groups': ({'-name', '-group', '-comment'},
                       {'-asynchronous', '-logically_exclusive', '-physically_exclusive', '-allow_paths'}),
  'set_clock_uncertainty': ({'-from', '-to', '-rise_from', '-fall_from', '-rise_to', '-fall_to'},
                            {'-setup', '-hold', '-rise', '-fall'}),
  'set_clock_latency': ({'-clock'}, {'-source', '-rise', '-fall', '-min', '-max', '-early', '-late', '-dynamic'}),
  'set_clock_transition': (set(), {'-rise', '-fall', '-min', '-max'}),
  'set_input_delay': ({'-clock', '-reference_pin'},
                      {'-clock_fall', '-level_sensitive', '-rise', '-fall', '-max', '-min', '-add_delay',
                       '-network_latency_included', '-source_latency_included'}),
  'set_false_path': ({'-from', '-to', '-through', '-rise_from', '-fall_from', '-rise_to', '-fall_to',
                      '-rise_through', '-fall_through', '-comment'}, {'-setup', '-hold', '-rise', '-fall'}),
  'set_multicycle_path': ({'-from', '-to', '-through', '-rise_from', '-fall_from', '-rise_to', '-fall_to',
                           '-rise_through', '-fall_through', '-comment'},
                          {'-setup', '-hold', '-rise', '-fall', '-start', '-end'}),
  'set_max_delay': ({'-from', '-to', '-through', '-rise_from', '-fall_from', '-rise_to', '-fall_to',
                     '-rise_through', '-fall_through', '-comment'}, {'-rise', '-fall', '-ignore_clock_latency'}),
  'set_disable_timing': ({'-from', '-to'}, set()),
  'set_load': (set(), {'-min', '-max', '-subtract_pin_load', '-pin_load', '-wire_load', '-rise', '-fall'}),
  'set_driving_cell': ({'-lib_cell', '-library', '-pin', '-from_pin', '-multiply_by', '-input_transition_rise',
                        '-input_transition_fall', '-clock'},
                       {'-rise', '-fall', '-min', '-max', '-dont_scale', '-no_design_rule', '-clock_fall'}),
  'set_input_transition': ({'-clock'}, {'-rise', '-fall', '-min', '-max', '-clock_fall'}),
  'set_units': ({'-time', '-capacitance', '-resistance', '-voltage', '-current', '-power'}, set()),
  'set_operating_conditions': ({'-library', '-analysis_type', '-max', '-min', '-max_library', '-min_library',
                                '-object_list'}, set()),
  'set_wire_load_model': ({'-name', '-library'}, {'-min', '-max'}),
  'group_path': ({'-name', '-weight', '-from', '-to', '-through', '-critical_range', '-comment'}, {'-default'}),
  'set_sense': ({'-clocks', '-type'}, {'-positive', '-negative', '-stop_propagation', '-logical_stop_propagation',
                                       '-pulse', '-non_unate', '-clock_leaf'}),
  'set_clock_gating_check': ({'-setup', '-hold'}, {'-rise', '-fall', '-high', '-low'}),
  'set_data_check': ({'-from', '-to', '-rise_from', '-fall_from', '-rise_to', '-fall_to', '-clock'},
                     {'-setup', '-hold'}),
  'set_min_pulse_width': (set(), {'-low', '-high'}),
  'set_timing_derate': (set(), {'-early', '-late', '-rise', '-fall', '-clock', '-data', '-net_delay', '-cell_delay',
                                '-cell_check', '-static', '-dynamic', '-increment'}),
}
_SPECS['set_output_delay'] = _SPECS['set_input_delay']
_SPECS['set_min_delay'] = _SPECS['set_max_delay']
_SPECS['set_clock_sense'] = _SPECS['set_sense']
_MULTI = {'-through', '-rise_through', '-fall_through', '-group'}
_PROP_COMMANDS = ('set_load', 'set_driving_cell', 'set_drive', 'set_input_transition', 'set_fanout_load',
                  'set_port_fanout_number', 'set_max_transition', 'set_max_capacitance', 'set_min_capacitance',
                  'set_max_fanout', 'set_dont_touch', 'set_dont_touch_network', 'set_ideal_network',
                  'set_ideal_latency', 'set_ideal_transition', 'set_ideal_net', 'set_resistance',
                  'set_logic_dc', 'set_logic_one', 'set_logic_zero', 'set_max_time_borrow', 'set_min_pulse_width',
                  'set_sense', 'set_clock_sense', 'set_clock_gating_check', 'set_wire_load_model', 'set_rtl_load',
                  'set_max_net_length', 'set_disable_clock_gating_check', 'set_dont_use')
_DESIGN_COMMANDS = ('set_operating_conditions', 'set_wire_load_mode', 'set_wire_load_min_block_size',
                    'set_wire_load_selection_group', 'set_max_area', 'set_max_dynamic_power',
                    'set_max_leakage_power', 'set_timing_derate', 'set_hierarchy_separator', 'set_voltage',
                    'set_level_shifter_strategy', 'set_level_shifter_threshold', 'create_voltage_area',
                    'group_path', 'set_data_check', 'set_clock_exclusivity', 'set_min_porosity',
                    'set_input_delay_mode', 'set_design_rule', 'set_annotated_delay', 'set_annotated_check',
                    'set_annotated_transition', 'reset_path')


def _is_number( text ):
  try:
    float(text)
    return True
  except (TypeError, ValueError):
    return False


def parse_args( name, args ):
  """(options {opt: value | [values]}, flags set, positionals, unknown options)."""
  values, flags = _SPECS.get(name, (set(), set()))
  opts = OrderedDict()
  fl = set()
  pos = []
  unknown = []
  i = 0
  while( i<len(args) ):
    a = args[i]
    if( a.startswith('-') and len(a)>1 and not _is_number(a) and ' ' not in a.strip() ):
      if( a in values or a in _MULTI ):
        v = args[i + 1] if i+1<len(args) else ''
        if( a in _MULTI ):
          opts.setdefault(a, []).append(v)
        else:
          opts[a] = v
        i += 2
        continue
      if( a in flags or a in ('-quiet', '-verbose') ):
        fl.add(a)
      else:
        unknown.append(a)
        fl.add(a)
      i += 1
      continue
    pos.append(a)
    i += 1
  return opts, fl, pos, unknown


class SdcBuilder:

  def __init__( self, db ):
    self.db = db
    self.si = SdcIntent()
    self.tr = None
    self.scope = ''

  # ----- helpers ----------------------------------------------------------------------------
  def msg( self, sev, text, code='' ):
    tr = self.tr
    self.si.msg(sev, text, tr.file if tr else '', tr.line if tr else 0, code)
    if( tr is not None ):
      tr.messages.append((sev, text))

  def touch( self, role, kind, key ):
    if( self.tr is not None ):
      self.tr.touch(role, kind, key)

  def ns( self, text, what='value' ):
    try:
      return float(text) * self.si.time_scale
    except (TypeError, ValueError):
      raise ValueError('%s "%s" is not a number' % (what, text))

  def resolve( self, text, kinds, what='object' ):
    """Tagged objects for an argument (queries give tagged names; plain names are looked up)."""
    out = []
    for w in parse_object_list(text):
      k, n = untag(w)
      if( k ):
        if( k not in kinds and k!='lib_cell' ):
          self.msg('warning', '%s %s is not a valid %s here (expects %s)' % (k, n, what, '/'.join(kinds)),
                   'SDC_OBJECT_KIND')
          continue
        out.append(w)
        continue
      hit = self._lookup(n, kinds)
      if( not hit ):
        self.msg('warning', '%s "%s" not found in the design' % (what, n), 'SDC_OBJECT_NOT_FOUND')
        self.si.queries.append(QueryInfo(len(self.si.trace) - 1, '(name)', '/'.join(kinds), [n], 0, [n], False,
                                         self.tr.file if self.tr else '', self.tr.line if self.tr else 0))
      out.extend(hit)
    return out

  def _lookup( self, name, kinds ):
    scope = self.scope
    if( self.db is not None and self.db.unchecked ):
      k = [x for x in kinds if x!='clock']
      if( 'clock' in kinds and self.si.clock(name) is not None ):
        return [tag('clock', name)]
      return [tag(k[0], name)] if k else []
    for k in kinds:
      if( k=='clock' ):
        if( any(ch in name for ch in '*?') ):
          rx = re.compile('^' + re.escape(name).replace('\\*', '.*').replace('\\?', '.') + '$')
          hits = [c for c, ck in self.si.clocks.items() if ck.alive and rx.match(c)]
        else:
          hits = [name] if self.si.clock(name) is not None else []
        if( hits ):
          return [tag('clock', h) for h in hits]
        continue
      hits = self.db.match(k, name, False, False, False, scope) if self.db is not None else []
      if( hits ):
        return [tag(k, h) for h in hits]
    return []

  def clock_names( self, text ):
    out = []
    for w in parse_object_list(text):
      k, n = untag(w)
      if( k and k!='clock' ):
        self.msg('warning', '%s %s is not a clock' % (k, n), 'SDC_OBJECT_KIND')
        continue
      if( not k ):
        hits = self._lookup(n, ('clock',))
        if( not hits ):
          self.msg('warning', 'clock "%s" is not defined (yet)' % n, 'SDC_CLOCK_NOT_FOUND')
          self.si.queries.append(QueryInfo(len(self.si.trace) - 1, '(clock)', 'clock', [n], 0, [n], False,
                                           self.tr.file if self.tr else '', self.tr.line if self.tr else 0))
          continue
        out.extend(untag(h)[1] for h in hits)
        continue
      if( self.si.clock(n) is None ):
        self.msg('warning', 'clock %s is not defined' % n, 'SDC_CLOCK_NOT_FOUND')
        continue
      out.append(n)
    return out

  # ----- records -------------------------------------------------------------------------------
  def build( self, records, files, backend, variables=None ):
    si = self.si
    si.files = [os.path.normpath(os.path.abspath(f)) for f in files]
    si.backend = backend
    si.variables = dict(variables or {})
    si.top = self.db.top if self.db is not None else ''
    pending = []
    busidx_seen = set()
    for rec in records:
      self.scope = rec.scope or ''
      if( rec.kind=='VARS' ):
        it = iter(rec.args)
        si.tcl_vars = OrderedDict(zip(it, it))
        continue
      if( rec.kind=='QUERY' ):
        kind = rec.args[0] if rec.args else ''
        pats = split_tcl_list(rec.args[1]) if len(rec.args)>1 else []
        try:
          count = int(rec.args[2]) if len(rec.args)>2 else 0
        except ValueError:
          count = 0
        unmatched = split_tcl_list(rec.args[3]) if len(rec.args)>3 else []
        quiet = len(rec.args)>4 and rec.args[4]=='1'
        q = QueryInfo(-1, rec.name, kind, pats, count, unmatched, quiet, os.path.normpath(rec.file) if rec.file else '',
                      rec.line)
        si.queries.append(q)
        pending.append(q)
        if( unmatched and not quiet ):
          si.msg('warning', '%s: no %s matched %s' % (rec.name, kind, ', '.join(unmatched)), q.file, q.line,
                 'SDC_NO_MATCH')
        continue
      if( rec.kind=='SCOPE' ):
        si.scopes.append((rec.file, rec.line, rec.args[0] if rec.args else ''))
        continue
      if( rec.kind=='BUSIDX' ):
        f = os.path.normpath(rec.file) if rec.file else ''
        if( (f, rec.line, rec.name) not in busidx_seen ):
          busidx_seen.add((f, rec.line, rec.name))
          si.msg('info', '[%s] without braces is read as a bus index (natural bus naming, as Vivado / Quartus do); '
                 'plain Tcl fails with invalid command name "%s" - braces such as {<name>[%s]} work everywhere'
                 % (rec.name, rec.name, rec.name), f, rec.line, 'SDC_BUS_INDEX_UNBRACED')
        continue
      tr = CmdTrace(len(si.trace), rec.kind, rec.name, os.path.normpath(rec.file) if rec.file else '', rec.line,
                    list(rec.args), rec.scope or '')
      if( rec.kind=='ERROR' and rec.line==0 and len(rec.args)>1 ):
        m = _ERRINFO_FILE_RE.findall(rec.args[1])
        if( m ):
          tr.file = os.path.normpath(m[-1][0])
          tr.line = int(m[-1][1])
      si.trace.append(tr)
      self.tr = tr
      for q in pending:
        if( q.file==tr.file and q.line>=tr.line ):
          q.idx = tr.idx
      pending = []
      if( rec.kind=='ERROR' ):
        si.msg('error', 'Tcl error: %s' % (rec.args[0] if rec.args else ''), tr.file, tr.line, 'SDC_TCL_ERROR')
        continue
      if( rec.kind=='PUTS' ):
        continue
      if( rec.kind=='UNKNOWN' ):
        if( rec.name in ('all_fanin', 'all_fanout') ):
          tr.modeled = False
          si.msg('info', '%s is not evaluated by sdcview (returns an empty collection)' % rec.name, tr.file, tr.line,
                 'SDC_NOT_EVALUATED')
        else:
          si.msg('error', 'unknown command "%s"' % rec.name, tr.file, tr.line, 'SDC_UNKNOWN_COMMAND')
        continue
      handler = getattr(self, '_c_' + rec.name, None)
      try:
        if( handler is not None ):
          handler(list(rec.args))
        elif( rec.name in _PROP_COMMANDS ):
          self._prop(rec.name, list(rec.args))
        elif( rec.name in _DESIGN_COMMANDS ):
          self._design(rec.name, list(rec.args))
        else:
          tr.modeled = False
      except (ValueError, IndexError, KeyError) as exc:
        tr.failed = str(exc)
        si.msg('error', '%s: %s' % (rec.name, exc), tr.file, tr.line, 'SDC_BAD_ARGS')
    self.tr = None
    return si

  # ----- clocks ---------------------------------------------------------------------------------
  def _waveform( self, text, period ):
    vals = [self.ns(x, 'waveform edge') for x in split_tcl_list(text)]
    if( len(vals)<2 or len(vals)%2 ):
      raise ValueError('-waveform needs an even number of edges')
    if( any(b<a for a, b in zip(vals, vals[1:])) ):
      raise ValueError('-waveform edges must increase')
    if( vals[-1] - vals[0]>period + 1e-9 ):
      raise ValueError('-waveform spans more than one period')
    return vals

  def _define_clock( self, ck, srcs ):
    si = self.si
    old = si.clocks.get(ck.name)
    if( old is not None and old.alive ):
      old.removed_by = ck.idx
      self.msg('info', 'clock %s is redefined (previous definition at line %d is replaced)'
               % (ck.name, si.trace[old.idx].line if old.idx>=0 else 0))
      self.touch('redefine', 'clock', ck.name)
    if( not ck.add ):
      for other in list(si.clocks.values()):
        if( not other.alive or other.name==ck.name ):
          continue
        taken = [s for s in other.sources if s in srcs]
        if( not taken ):
          continue
        for s in taken:
          other.lost_sources[s] = ck.idx
        if( all(s in other.lost_sources for s in other.sources) ):
          other.removed_by = ck.idx
          self.msg('warning', 'clock %s on %s is replaced by %s (no -add)' % (other.name, ', '.join(
            untag(s)[1] for s in taken), ck.name), 'SDC_CLOCK_REPLACED')
        else:
          self.msg('warning', 'clock %s loses source %s to %s (no -add)' % (other.name, ', '.join(
            untag(s)[1] for s in taken), ck.name), 'SDC_CLOCK_REPLACED')
    si.clocks[ck.name] = ck
    si.clock_history.append(ck)
    self.touch('create', 'clock', ck.name)
    for s in srcs:
      self.touch('use', untag(s)[0] or 'object', untag(s)[1])

  def _c_create_clock( self, args ):
    opts, fl, pos, unknown = parse_args('create_clock', args)
    if( '-period' not in opts ):
      raise ValueError('-period is missing')
    period = self.ns(opts['-period'], 'period')
    if( period<=0 ):
      raise ValueError('period must be positive')
    srcs = []
    for p in pos:
      srcs.extend(self.resolve(p, ('port', 'pin', 'net'), 'clock source'))
    name = opts.get('-name', '')
    if( not name ):
      if( not srcs ):
        raise ValueError('a virtual clock needs -name')
      name = untag(srcs[0])[1]
    wf = self._waveform(opts['-waveform'], period) if '-waveform' in opts else [0.0, period / 2.0]
    ck = Clock(name, period, wf, srcs, '-add' in fl, comment=opts.get('-comment', ''), idx=self.tr.idx)
    self._define_clock(ck, srcs)

  def _c_create_generated_clock( self, args ):
    opts, fl, pos, unknown = parse_args('create_generated_clock', args)
    srcs = []
    for p in pos:
      srcs.extend(self.resolve(p, ('port', 'pin', 'net'), 'generated clock target'))
    if( '-source' not in opts ):
      raise ValueError('-source is missing')
    master_src = self.resolve(opts['-source'], ('port', 'pin', 'net'), 'master clock source')
    name = opts.get('-name', '') or (untag(srcs[0])[1] if srcs else '')
    if( not name ):
      raise ValueError('generated clock without name and target')
    ck = Clock(name, None, [], srcs, '-add' in fl, generated=True, master_source=master_src[0] if master_src else '',
               master_clock=untag(opts['-master_clock'])[1] if '-master_clock' in opts else '',
               invert='-invert' in fl, combinational='-combinational' in fl, comment=opts.get('-comment', ''),
               idx=self.tr.idx)
    if( '-divide_by' in opts ):
      ck.divide_by = int(float(opts['-divide_by']))
    if( '-multiply_by' in opts ):
      ck.multiply_by = int(float(opts['-multiply_by']))
    if( '-duty_cycle' in opts ):
      ck.duty_cycle = float(opts['-duty_cycle'])
    if( '-edges' in opts ):
      ck.edges = [int(x) for x in split_tcl_list(opts['-edges'])]
      if( len(ck.edges)<3 or len(ck.edges)%2==0 ):
        raise ValueError('-edges needs an odd number (>= 3) of edges')
    if( '-edge_shift' in opts ):
      ck.edge_shift = [self.ns(x, 'edge shift') for x in split_tcl_list(opts['-edge_shift'])]
      if( ck.divide_by or ck.multiply_by or ck.invert ):
        raise ValueError('-edge_shift cannot be combined with -divide_by / -multiply_by / -invert')
    n_modes = sum(1 for x in (ck.divide_by, ck.multiply_by, ck.edges) if x)
    if( n_modes>1 ):
      raise ValueError('use only one of -divide_by, -multiply_by, -edges')
    if( not n_modes and not ck.combinational ):
      ck.divide_by = 1
    if( ck.master_clock and ck.master_clock not in self.si.clocks ):
      self.msg('warning', '-master_clock %s is not defined' % ck.master_clock, 'SDC_CLOCK_NOT_FOUND')
    self._define_clock(ck, srcs)
    for s in master_src:
      self.touch('use', untag(s)[0] or 'object', untag(s)[1])

  def _c_remove_clock( self, args ):
    names = []
    for a in args:
      if( a=='-all' ):
        names = [c.name for c in self.si.live_clocks()]
        break
      names.extend(self.clock_names(a))
    for n in names:
      ck = self.si.clock(n)
      if( ck is not None ):
        ck.removed_by = self.tr.idx
        self.touch('set', 'clock', n)

  _c_remove_generated_clock = _c_remove_clock

  def _c_set_clock_groups( self, args ):
    opts, fl, pos, unknown = parse_args('set_clock_groups', args)
    kinds = [k for k in ('-asynchronous', '-logically_exclusive', '-physically_exclusive') if k in fl]
    if( len(kinds)!=1 ):
      raise ValueError('give exactly one of -asynchronous, -logically_exclusive, -physically_exclusive')
    groups = []
    for g in opts.get('-group', []):
      names = self.clock_names(g)
      if( names ):
        groups.append(names)
    if( not groups ):
      raise ValueError('no -group with a defined clock')
    name = opts.get('-name', '') or 'clock_groups_%d' % (len(self.si.groups) + 1)
    cg = ClockGroups(name, kinds[0][1:], groups, self.tr.idx, '-allow_paths' in fl)
    self.si.groups.append(cg)
    self.touch('create', 'clock_groups', len(self.si.groups) - 1)
    for g in groups:
      for c in g:
        self.touch('use', 'clock', c)

  def _clock_targets( self, text ):
    """Objects of set_clock_uncertainty / latency / transition: clocks (or pins / ports)."""
    clocks = []
    others = []
    for w in parse_object_list(text):
      k, n = untag(w)
      if( k=='clock' or (not k and self.si.clock(n) is not None) ):
        if( self.si.clock(n) is None ):
          self.msg('warning', 'clock %s is not defined' % n, 'SDC_CLOCK_NOT_FOUND')
        else:
          clocks.append(n)
      elif( k ):
        others.append(w)
      else:
        others.extend(self.resolve(n, ('port', 'pin', 'net'), 'object'))
    return clocks, others

  def _c_set_clock_uncertainty( self, args ):
    opts, fl, pos, unknown = parse_args('set_clock_uncertainty', args)
    if( not pos ):
      raise ValueError('value is missing')
    val = self.ns(pos[0], 'uncertainty')
    checks = [c for c in ('setup', 'hold') if '-' + c in fl] or ['setup', 'hold']
    if( any(k in opts for k in ('-from', '-to', '-rise_from', '-fall_from', '-rise_to', '-fall_to')) ):
      frm = self.clock_names(opts.get('-from') or opts.get('-rise_from') or opts.get('-fall_from') or '')
      to = self.clock_names(opts.get('-to') or opts.get('-rise_to') or opts.get('-fall_to') or '')
      for a in frm:
        for b in to:
          key = ('inter', a, b)
          self.si.props.setdefault(('clock_pair', '%s>%s' % (a, b)), OrderedDict())
          for c in checks:
            self.si.props[('clock_pair', '%s>%s' % (a, b))]['uncertainty ' + c] = ('%g' % val, self.tr.idx)
          self.touch('set', 'clock_pair', key)
      return
    clocks, others = self._clock_targets(' '.join(pos[1:]))
    for n in clocks:
      ck = self.si.clocks[n]
      for c in checks:
        ck.uncertainty[c] = (val, self.tr.idx)
        self.touch('set', 'clock_prop', (n, 'uncertainty ' + c))
    for o in others:
      self._set_prop(o, 'uncertainty', '%g' % val)

  def _c_set_clock_latency( self, args ):
    opts, fl, pos, unknown = parse_args('set_clock_latency', args)
    if( not pos ):
      raise ValueError('value is missing')
    val = self.ns(pos[0], 'latency')
    kind = 'source' if '-source' in fl else 'network'
    clocks, others = self._clock_targets(' '.join(pos[1:]))
    sub = '/'.join(x[1:] for x in ('-min', '-max', '-early', '-late', '-rise', '-fall') if x in fl)
    for n in clocks:
      ck = self.si.clocks[n]
      key = kind + ((' ' + sub) if sub else '')
      ck.latency[key] = (val, self.tr.idx)
      self.touch('set', 'clock_prop', (n, 'latency ' + key))
    for o in others:
      self._set_prop(o, '%s latency' % kind, '%g' % val)

  def _c_set_clock_transition( self, args ):
    opts, fl, pos, unknown = parse_args('set_clock_transition', args)
    if( not pos ):
      raise ValueError('value is missing')
    val = self.ns(pos[0], 'transition')
    clocks, others = self._clock_targets(' '.join(pos[1:]))
    for n in clocks:
      self.si.clocks[n].transition = (val, self.tr.idx)
      self.touch('set', 'clock_prop', (n, 'transition'))

  def _c_set_propagated_clock( self, args ):
    clocks, others = self._clock_targets(' '.join(args))
    for n in clocks:
      self.si.clocks[n].propagated = self.tr.idx
      self.touch('set', 'clock_prop', (n, 'propagated'))
    for o in others:
      self._set_prop(o, 'propagated clock', 'true')

  # ----- I/O delays --------------------------------------------------------------------------------
  def _io_delay( self, kind, args ):
    name = 'set_%s_delay' % kind
    opts, fl, pos, unknown = parse_args(name, args)
    if( len(pos)<2 ):
      raise ValueError('needs a delay value and ports')
    val = self.ns(pos[0], 'delay')
    clock = ''
    if( '-clock' in opts ):
      cl = self.clock_names(opts['-clock'])
      if( not cl ):
        raise ValueError('-clock %s is not a defined clock' % untag(opts['-clock'])[1])
      clock = cl[0]
    ref = ''
    if( '-reference_pin' in opts ):
      refs = self.resolve(opts['-reference_pin'], ('pin', 'port'), 'reference pin')
      ref = untag(refs[0])[1] if refs else ''
    ports = []
    for p in pos[1:]:
      ports.extend(self.resolve(p, ('port', 'pin'), 'port'))
    if( not ports ):
      self.msg('warning', '%s: no port given (nothing is constrained)' % name, 'SDC_EMPTY_OBJECTS')
      return
    minmax = [m for m in ('max', 'min') if '-' + m in fl] or ['max', 'min']
    rfs = [r for r in ('rise', 'fall') if '-' + r in fl] or ['rise', 'fall']
    add = '-add_delay' in fl
    for p in ports:
      k, pname = untag(p)
      if( k=='port' ):
        d = self.db.info('port', pname) if self.db is not None else None
        want = 'out' if kind=='input' else 'in'
        if( d is not None and d.get('direction')==want ):
          self.msg('warning', '%s on %s port %s' % (name, d.get('direction'), pname), 'SDC_IO_DIRECTION')
      entries = self.si.io.setdefault(pname, [])
      key = (clock, '-clock_fall' in fl, ref)
      if( not add ):
        for e in entries:
          if( e.kind==kind and e.removed_by is None and e.key!=key ):
            e.removed_by = self.tr.idx
      ent = None
      for e in entries:
        if( e.kind==kind and e.removed_by is None and e.key==key ):
          ent = e
      if( ent is None ):
        ent = IOEntry(pname, kind, clock, '-clock_fall' in fl, ref)
        entries.append(ent)
      for m in minmax:
        for r in rfs:
          ent.slots[(m, r)] = (val, self.tr.idx)
      if( len(minmax)==1 ):
        other = 'min' if minmax[0]=='max' else 'max'
        for r in rfs:
          if( (other, r) not in ent.slots ):
            ent.slots[(other, r)] = (val, self.tr.idx)
      ent.idxs.append(self.tr.idx)
      ent.network_latency_included = ent.network_latency_included or '-network_latency_included' in fl
      ent.source_latency_included = ent.source_latency_included or '-source_latency_included' in fl
      self.touch('set', 'io', (pname, kind))
    if( clock ):
      self.touch('use', 'clock', clock)

  def _c_set_input_delay( self, args ):
    self._io_delay('input', args)

  def _c_set_output_delay( self, args ):
    self._io_delay('output', args)

  # ----- exceptions ---------------------------------------------------------------------------------
  def _exception( self, kind, args, name ):
    opts, fl, pos, unknown = parse_args(name, args)
    ex = TimingException(kind, self.tr.idx, comment=opts.get('-comment', ''))
    ex.options = sorted(fl)
    kinds = ('clock', 'port', 'pin', 'cell', 'net')
    if( kind in ('multicycle', 'max_delay', 'min_delay') ):
      if( not pos ):
        raise ValueError('value is missing')
      ex.value = float(pos[0]) if kind=='multicycle' else self.ns(pos[0], 'delay')
      pos = pos[1:]
      if( kind=='multicycle' and (ex.value<0 or ex.value!=int(ex.value)) ):
        raise ValueError('multiplier must be a non-negative integer')
    if( pos ):
      raise ValueError('unexpected argument(s) %s' % ' '.join(pos))
    for opt, edge, attr in (('-from', '', 'froms'), ('-rise_from', 'rise', 'froms'), ('-fall_from', 'fall', 'froms'),
                            ('-to', '', 'tos'), ('-rise_to', 'rise', 'tos'), ('-fall_to', 'fall', 'tos')):
      if( opt in opts ):
        objs = self.resolve(opts[opt], kinds, opt[1:].replace('_', ' ') + ' object')
        getattr(ex, attr).extend(objs)
        if( edge ):
          if( attr=='froms' ):
            ex.from_edge = edge
          else:
            ex.to_edge = edge
        if( not objs ):
          ex.options.append('empty ' + opt)
    for opt in ('-through', '-rise_through', '-fall_through'):
      for v in opts.get(opt, []):
        objs = self.resolve(v, ('pin', 'net', 'cell', 'port'), 'through object')
        ex.throughs.append(objs)
        if( not objs ):
          ex.options.append('empty ' + opt)
    if( kind=='multicycle' ):
      ex.setup = '-setup' in fl or '-hold' not in fl
      ex.hold = '-hold' in fl
      ex.start = '-start' in fl
      ex.end = '-end' in fl
    elif( kind=='false_path' ):
      if( '-setup' in fl or '-hold' in fl ):
        ex.setup = '-setup' in fl
        ex.hold = '-hold' in fl
    elif( kind=='max_delay' ):
      ex.setup, ex.hold = True, False
    else:
      ex.setup, ex.hold = False, True
    ex.rise = '-rise' in fl
    ex.fall = '-fall' in fl
    self.si.exceptions.append(ex)
    self.touch('create', 'exception', len(self.si.exceptions) - 1)
    for o in ex.froms + ex.tos + [x for t in ex.throughs for x in t]:
      k, n = untag(o)
      self.touch('use', k or 'object', n)

  def _c_set_false_path( self, args ):
    self._exception('false_path', args, 'set_false_path')

  def _c_set_multicycle_path( self, args ):
    self._exception('multicycle', args, 'set_multicycle_path')

  def _c_set_max_delay( self, args ):
    self._exception('max_delay', args, 'set_max_delay')

  def _c_set_min_delay( self, args ):
    self._exception('min_delay', args, 'set_min_delay')

  def _c_set_case_analysis( self, args ):
    if( len(args)<2 ):
      raise ValueError('needs a value and objects')
    val = args[0].strip()
    norm = {'0': '0', '1': '1', 'zero': '0', 'one': '1', 'rise': 'rising', 'rising': 'rising', 'fall': 'falling',
            'falling': 'falling'}.get(val.lower())
    if( norm is None ):
      raise ValueError('case value must be 0, 1, rising or falling')
    objs = []
    for a in args[1:]:
      objs.extend(self.resolve(a, ('port', 'pin', 'net'), 'case analysis object'))
    if( not objs ):
      self.msg('warning', 'set_case_analysis: no object given (nothing is set)', 'SDC_EMPTY_OBJECTS')
      return
    ca = CaseAnalysis(norm, objs, self.tr.idx)
    self.si.cases.append(ca)
    self.touch('create', 'case', len(self.si.cases) - 1)
    for o in objs:
      self.touch('use', untag(o)[0], untag(o)[1])

  def _c_set_disable_timing( self, args ):
    opts, fl, pos, unknown = parse_args('set_disable_timing', args)
    objs = []
    for p in pos:
      objs.extend(self.resolve(p, ('cell', 'pin', 'port', 'net'), 'object'))
    dt = DisableTiming(objs, opts.get('-from', ''), opts.get('-to', ''), self.tr.idx)
    self.si.disables.append(dt)
    self.touch('create', 'disable', len(self.si.disables) - 1)

  # ----- properties --------------------------------------------------------------------------------------
  def _set_prop( self, obj, prop, text ):
    k, n = untag(obj)
    self.si.props.setdefault((k or 'object', n), OrderedDict())[prop] = (text, self.tr.idx)
    self.touch('set', 'prop', ((k or 'object', n), prop))

  def _prop( self, name, args ):
    opts, fl, pos, unknown = parse_args(name, args)
    if( name in ('set_driving_cell',) ):
      value = opts.get('-lib_cell', '') or opts.get('-pin', '')
      objs_text = pos
    elif( name in ('set_logic_dc', 'set_logic_one', 'set_logic_zero', 'set_dont_touch_network', 'set_ideal_network',
                   'set_ideal_net', 'set_propagated_clock', 'set_disable_clock_gating_check') ):
      value = 'true'
      objs_text = pos
    elif( name=='set_dont_touch' or name=='set_dont_use' ):
      value = pos[1] if len(pos)>1 else 'true'
      objs_text = pos[:1]
    elif( name in ('set_sense', 'set_clock_sense') ):
      value = ' '.join(sorted(fl)) or 'positive'
      objs_text = pos
    elif( name=='set_wire_load_model' ):
      value = opts.get('-name', '')
      objs_text = pos
    else:
      if( not pos ):
        raise ValueError('value is missing')
      value = pos[0]
      objs_text = pos[1:]
    label = name[4:] if name.startswith('set_') else name
    if( fl - {'-quiet', '-verbose'} ):
      label += ' ' + ' '.join(sorted(x[1:] for x in fl - {'-quiet', '-verbose'}))
    objs = []
    for p in objs_text:
      objs.extend(self.resolve(p, ('port', 'pin', 'cell', 'net', 'clock'), 'object'))
    if( not objs and objs_text ):
      self.msg('warning', '%s: no object (nothing is set)' % name, 'SDC_EMPTY_OBJECTS')
    if( not objs_text ):
      self._design(name, args)
      return
    for o in objs:
      self._set_prop(o, label, str(value))

  def _design( self, name, args ):
    self.si.design_props[name] = (' '.join(args), self.tr.idx)
    self.touch('set', 'design', name)

  def _c_set_units( self, args ):
    opts, fl, pos, unknown = parse_args('set_units', args)
    if( '-time' in opts ):
      m = re.match(r'^\s*([\d.]*)\s*([a-zA-Z]+)\s*$', opts['-time'])
      if( not m or m.group(2).lower() not in _TIME_UNITS ):
        raise ValueError('time unit %s not understood' % opts['-time'])
      mult = float(m.group(1)) if m.group(1) else 1.0
      self.si.time_scale = mult * _TIME_UNITS[m.group(2).lower()]
    self._design('set_units', args)

  def _c_current_design( self, args ):
    if( args and self.db is not None and args[0]!=self.db.top ):
      self.msg('warning', 'current_design %s, but the RTL top is %s' % (args[0], self.db.top), 'SDC_DESIGN')
    self.touch('set', 'design', 'current_design')


def build_sdc( records, files, backend, db, variables=None ):
  return SdcBuilder(db).build(records, files, backend, variables)
