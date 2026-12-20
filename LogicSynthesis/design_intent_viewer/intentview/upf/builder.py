"""Build a :class:`PowerIntent` from evaluated UPF records."""

import os
import re
from collections import OrderedDict

from .backends import evaluate_upf
from .model import (CmdTrace, IsolationStrategy, LevelShifterStrategy, PowerDomain, PowerIntent,
                    PowerStateDef, PowerSwitch, Pst, RetentionStrategy, SourceLoc, StateTransition,
                    SupplyNet, SupplyPort, SupplySet, SwitchState, UpfMessage)
from .tcllist import split_tcl_list

_NUM_RE = re.compile(r'^[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?$')
_ERRINFO_FILE_RE = re.compile(r'\(file "([^"]+)" line (\d+)\)')


def _is_number( text ):
  return _NUM_RE.match(text.strip()) is not None


def parse_args( args, flags=(), multi=(), values=() ):
  """Split UPF arguments into (positional list, option dict).

  flags  : options without a value
  multi  : options that may repeat (value list)
  values : options that always take a value even if it starts with '-'
  """
  pos = []
  opts = OrderedDict()
  i = 0
  n = len(args)
  while( i<n ):
    a = args[i]
    is_opt = a.startswith('-') and len(a)>1 and (not _is_number(a)) and ' ' not in a
    if( not is_opt ):
      pos.append(a)
      i += 1
      continue
    if( a in flags ):
      opts[a] = True
      i += 1
      continue
    has_value = i+1<n
    if( has_value and a not in values ):
      nxt = args[i + 1]
      looks_opt = nxt.startswith('-') and len(nxt)>1 and (not _is_number(nxt)) and ' ' not in nxt
      if( looks_opt ):
        has_value = False
    if( not has_value ):
      opts[a] = True
      i += 1
      continue
    if( a in multi ):
      opts.setdefault(a, []).append(args[i + 1])
    else:
      opts[a] = args[i + 1]
    i += 2
  return pos, opts


def norm_path( path ):
  """Normalise a '/' separated design path ('.' and '..' components)."""
  out = []
  for part in path.split('/'):
    if( part in ('', '.') ):
      continue
    if( part=='..' ):
      if( out ):
        out.pop()
      continue
    out.append(part)
  return '/'.join(out)


def join_path( scope, ref ):
  ref = ref.strip()
  if( ref in ('.', '') ):
    return scope
  if( ref.startswith('/') ):
    return norm_path(ref)
  if( not scope ):
    return norm_path(ref)
  return norm_path(scope + '/' + ref)


def _parse_voltage( text ):
  text = text.strip()
  if( text.lower()=='off' ):
    return None
  items = split_tcl_list(text)
  nums = [float(x) for x in items if _is_number(x)]
  if( not nums ):
    return None
  if( len(nums)>=3 ):
    return nums[1]
  return nums[0]


class _Frame:

  def __init__( self, base ):
    self.base = base
    self.cur = base


class UpfBuilder:
  """Turns UpfRecord objects into a PowerIntent."""

  def __init__( self ):
    self.pi = PowerIntent()
    self.frames = [_Frame('')]
    self.loc = SourceLoc()
    self.tr = None           # CmdTrace of the command being interpreted
    self.last_cmd = None

  # ----- scope helpers -------------------------------------------------------
  @property
  def cur( self ):
    return self.frames[-1].cur

  def qualify( self, name ):
    return join_path(self.cur, name)

  def _lookup( self, table, ref ):
    if( ref in ('', None) ):
      return None
    ref = ref.strip()
    if( ref.startswith('/') ):
      key = norm_path(ref)
      return key if key in table else None
    scope = self.cur
    while( True ):
      key = join_path(scope, ref)
      if( key in table ):
        return key
      if( not scope ):
        break
      scope = scope.rsplit('/', 1)[0] if '/' in scope else ''
    return None

  def msg( self, severity, text ):
    self.pi.messages.append(UpfMessage(severity, text, SourceLoc(self.loc.file, self.loc.line)))
    if( self.tr is not None ):
      self.tr.messages.append((severity, text))

  def touch( self, role, kind, key ):
    """Note what the current command did (create / update / set / use) for the statement view."""
    if( self.tr is not None ):
      self.tr.touch(role, kind, key)

  def _new_trace( self, rec ):
    path = os.path.normpath(rec.file) if rec.file else ''
    tr = CmdTrace(len(self.pi.trace), rec.kind, rec.name, path, rec.line, list(rec.args), self.cur)
    self.pi.trace.append(tr)
    return tr

  # ----- object helpers --------------------------------------------------------
  def net_ref( self, ref, create=True ):
    """Resolve a supply net reference (net, port or supply set function)."""
    if( not ref ):
      return ''
    key = self._lookup(self.pi.supply_nets, ref)
    if( key ):
      return key
    if( '.' in ref ):
      fn = self.supply_function(ref)
      if( fn ):
        return fn
    pkey = self._lookup(self.pi.supply_ports, ref)
    if( pkey ):
      return pkey
    if( not create ):
      return ''
    key = self.qualify(ref)
    self.pi.supply_nets[key] = SupplyNet(key, self.cur, implicit=True, loc=SourceLoc(self.loc.file, self.loc.line))
    return key

  def domain_ref( self, ref ):
    if( not ref ):
      return ''
    key = self._lookup(self.pi.domains, ref)
    if( key is None ):
      self.msg('warning', 'unknown power domain "%s"' % ref)
      key = self.qualify(ref)
    return key

  def supply_set_ref( self, ref, create=True ):
    """Resolve a supply set reference (set name, domain handle, domain name)."""
    if( not ref ):
      return ''
    key = self._lookup(self.pi.supply_sets, ref)
    if( key ):
      return key
    if( '.' in ref ):
      dom_ref, handle = ref.rsplit('.', 1)
      dkey = self._lookup(self.pi.domains, dom_ref)
      if( dkey ):
        return self.domain_handle(dkey, handle, create)
    dkey = self._lookup(self.pi.domains, ref)
    if( dkey ):
      return self.domain_handle(dkey, 'primary', create)
    if( not create ):
      return ''
    key = self.qualify(ref)
    self.pi.supply_sets[key] = SupplySet(key, self.cur, implicit=True, loc=SourceLoc(self.loc.file, self.loc.line))
    return key

  def domain_handle( self, dkey, handle, create=True ):
    dom = self.pi.domains[dkey]
    if( handle in dom.supply and dom.supply[handle] ):
      return dom.supply[handle]
    name = '%s.%s' % (dkey, handle)
    if( name not in self.pi.supply_sets and create ):
      self.pi.supply_sets[name] = SupplySet(name, dom.scope, implicit=True, loc=SourceLoc(self.loc.file, self.loc.line))
    dom.supply[handle] = name
    return name

  def supply_function( self, ref ):
    """'SS.power' or 'PD.primary.power' -> net name ('' if unknown)."""
    if( '.' not in ref ):
      return ''
    base, fn = ref.rsplit('.', 1)
    ss = self.supply_set_ref(base, create=False)
    if( ss and ss in self.pi.supply_sets ):
      return self.pi.supply_sets[ss].functions.get(fn, '')
    return ''

  def port_ref( self, ref, create=True ):
    key = self._lookup(self.pi.supply_ports, ref)
    if( key ):
      return key
    if( not create ):
      return ''
    key = self.qualify(ref)
    self.pi.supply_ports[key] = SupplyPort(key, self.cur, direction='', loc=SourceLoc(self.loc.file, self.loc.line))
    return key

  def connect( self, net, port ):
    self.pi.connections.append((net, port))
    if( net in self.pi.supply_nets and port not in self.pi.supply_nets[net].ports ):
      self.pi.supply_nets[net].ports.append(port)

  # ----- main loop --------------------------------------------------------------
  def build( self, records, top_file='', backend='', variables=None ):
    self.pi.top_file = top_file
    self.pi.backend = backend
    self.pi.variables = dict(variables or {})
    if( top_file ):
      self.pi.files.append(top_file)
    for rec in records:
      self.loc = SourceLoc(rec.file, rec.line)
      self.tr = None
      if( rec.kind=='PUSH' ):
        base = join_path(self.cur, rec.name)
        if( self.last_cmd is not None and self.last_cmd.name=='load_upf' and rec.args ):
          self.last_cmd.touch('create', 'load_upf', (os.path.normpath(rec.args[0]), base))
        self.frames.append(_Frame(base))
        if( rec.args and os.path.normpath(rec.args[0]) not in self.pi.files ):
          self.pi.files.append(os.path.normpath(rec.args[0]))
      elif( rec.kind=='POP' ):
        if( len(self.frames)>1 ):
          self.frames.pop()
      elif( rec.kind=='CMD' ):
        self.tr = self._new_trace(rec)
        self.last_cmd = self.tr
        self.pi.command_count[rec.name] += 1
        handler = getattr(self, '_c_' + rec.name, None)
        if( handler is None ):
          self.pi.ignored[rec.name] += 1
          self.tr.modeled = False
          continue
        try:
          handler(list(rec.args))
        except Exception as exc:  # keep going, report the command
          self.tr.failed = str(exc)
          self.msg('error', '%s: could not interpret arguments (%s)' % (rec.name, exc))
      elif( rec.kind=='UNKNOWN' ):
        self.tr = self._new_trace(rec)
        self.tr.modeled = False
        self.msg('warning', 'unknown command "%s" ignored' % rec.name)
      elif( rec.kind=='ERROR' ):
        detail = rec.args[0] if rec.args else ''
        info = rec.args[1] if len(rec.args)>1 else ''
        m = _ERRINFO_FILE_RE.search(info or '')
        if( (not rec.line) and m ):
          self.loc = SourceLoc(m.group(1), int(m.group(2)))
          rec = type(rec)(rec.kind, rec.name, m.group(1), int(m.group(2)), rec.args)
        self.tr = self._new_trace(rec)
        self.msg('error', 'Tcl error: %s' % detail)
      elif( rec.kind=='PUTS' ):
        self.tr = self._new_trace(rec)
        self.msg('info', 'puts: %s' % (rec.args[0] if rec.args else ''))
      elif( rec.kind=='VARS' ):
        for i in range(0, len(rec.args) - 1, 2):
          self.pi.tcl_vars[rec.args[i]] = rec.args[i + 1]
    self.tr = None
    self._finalize()
    return self.pi

  def _finalize( self ):
    for dom in self.pi.domains.values():
      if( 'primary' not in dom.supply ):
        self.loc = dom.loc
        name = '%s.primary' % dom.name
        if( name not in self.pi.supply_sets ):
          self.pi.supply_sets[name] = SupplySet(name, dom.scope, implicit=True, loc=dom.loc)
        dom.supply['primary'] = name
      prim = self.pi.supply_sets.get(dom.supply['primary'])
      if( prim is not None ):
        if( dom.primary_power_net and 'power' not in prim.functions ):
          prim.functions['power'] = dom.primary_power_net
        if( dom.primary_ground_net and 'ground' not in prim.functions ):
          prim.functions['ground'] = dom.primary_ground_net
    for key, iso in self.pi.isolations.items():
      if( iso.domain not in self.pi.domains ):
        self.pi.messages.append(UpfMessage('warning', 'isolation %s refers to unknown domain %s' % (iso.name, iso.domain), iso.loc))

  # ----- command handlers ------------------------------------------------------------
  def _c_upf_version( self, args ):
    self.pi.upf_version = args[0] if args else ''
    self.touch('set', 'meta', 'upf_version')

  def _c_set_design_top( self, args ):
    self.pi.design_top = args[0] if args else ''
    self.touch('set', 'meta', 'design_top')

  def _c_load_upf( self, args ):
    self.touch('use', 'meta', 'load_upf')

  def _c_set_scope( self, args ):
    target = args[0] if args else '.'
    frame = self.frames[-1]
    self.touch('set', 'meta', 'scope')
    if( target in ('', '.') ):
      return
    if( target=='/' ):
      frame.cur = frame.base
      return
    if( target.startswith('/') ):
      frame.cur = join_path(frame.base, target.lstrip('/'))
      return
    new = join_path(frame.cur, target)
    if( frame.base and not (new==frame.base or new.startswith(frame.base + '/')) ):
      self.msg('warning', 'set_scope %s leaves the load_upf scope' % target)
    frame.cur = new

  def _c_create_supply_port( self, args ):
    pos, opts = parse_args(args, flags=('-update',))
    name = pos[0]
    key = self.qualify(name)
    port = self.pi.supply_ports.get(key) or SupplyPort(key, self.cur, loc=SourceLoc(self.loc.file, self.loc.line))
    port.direction = opts.get('-direction', port.direction or 'in')
    if( '-domain' in opts ):
      port.domain = self.domain_ref(opts['-domain'])
    self.touch('update' if key in self.pi.supply_ports else 'create', 'supply_port', key)
    self.pi.supply_ports[key] = port

  def _c_create_supply_net( self, args ):
    pos, opts = parse_args(args, flags=('-reuse', '-update'))
    key = self.qualify(pos[0])
    if( key in self.pi.supply_nets and not self.pi.supply_nets[key].implicit ):
      if( '-reuse' not in opts ):
        self.msg('warning', 'supply net %s redefined' % key)
        self.touch('redefine', 'supply_net', key)
      else:
        self.touch('use', 'supply_net', key)
      return
    self.touch('create', 'supply_net', key)
    net = SupplyNet(key, self.cur, loc=SourceLoc(self.loc.file, self.loc.line))
    if( '-domain' in opts ):
      net.domain = self.domain_ref(opts['-domain'])
    old = self.pi.supply_nets.get(key)
    if( old is not None ):
      net.ports = old.ports
    self.pi.supply_nets[key] = net

  def _c_connect_supply_net( self, args ):
    pos, opts = parse_args(args, flags=('-transitive',))
    net = self.net_ref(pos[0])
    for p in split_tcl_list(opts.get('-ports', '')) + split_tcl_list(opts.get('-pins', '')):
      port = self.port_ref(p)
      self.connect(net, port)
      self.touch('create', 'connection', (net, port))

  def _c_create_supply_set( self, args ):
    pos, opts = parse_args(args, flags=('-update',), multi=('-function',))
    name = pos[0]
    if( '.' in name ):
      key = self.supply_set_ref(name)
    else:
      key = self.qualify(name)
    ss = self.pi.supply_sets.get(key)
    if( ss is None ):
      ss = SupplySet(key, self.cur, loc=SourceLoc(self.loc.file, self.loc.line))
      self.pi.supply_sets[key] = ss
      self.touch('create', 'supply_set', key)
    else:
      self.touch('create' if ss.implicit else 'update', 'supply_set', key)
      ss.implicit = False
    for fv in opts.get('-function', []):
      items = split_tcl_list(fv)
      if( not items ):
        continue
      func = items[0]
      net = self.net_ref(items[1]) if len(items)>1 else self.net_ref('%s.%s' % (name, func))
      ss.functions[func] = net

  def _c_associate_supply_set( self, args ):
    pos, opts = parse_args(args)
    if( not pos or '-handle' not in opts ):
      return
    ss = self.supply_set_ref(pos[0])
    handle = opts['-handle']
    if( '.' in handle ):
      dom_ref, hname = handle.rsplit('.', 1)
      dkey = self._lookup(self.pi.domains, dom_ref)
      if( dkey ):
        self.pi.domains[dkey].supply[hname] = ss
        self.touch('set', 'handle', '%s.%s' % (dkey, hname))
        self.touch('use', 'supply_set', ss)
      else:
        self.msg('warning', 'associate_supply_set: unknown power domain "%s"' % dom_ref)

  def _c_create_power_domain( self, args ):
    pos, opts = parse_args(args, flags=('-include_scope', '-update', '-atomic'), multi=('-supply',))
    name = pos[0]
    if( '-scope' in opts ):
      scope = join_path(self.cur, opts['-scope'])
    else:
      scope = self.cur
    key = join_path(scope, name)
    dom = self.pi.domains.get(key)
    self.touch('update' if dom is not None else 'create', 'domain', key)
    if( dom is None ):
      dom = PowerDomain(key, scope, loc=SourceLoc(self.loc.file, self.loc.line))
      self.pi.domains[key] = dom
    elements = split_tcl_list(opts.get('-elements', ''))
    for e in elements:
      if( e=='.' ):
        dom.include_scope = True
      else:
        path = join_path(scope, e)
        if( path not in dom.elements ):
          dom.elements.append(path)
    if( opts.get('-include_scope') ):
      dom.include_scope = True
    for e in split_tcl_list(opts.get('-exclude_elements', '')):
      dom.exclude_elements.append(join_path(scope, e))
    is_bare = (not elements) and (not opts.get('-include_scope')) and (not opts.get('-update'))
    if( is_bare ):
      dom.include_scope = True
    for sv in opts.get('-supply', []):
      items = split_tcl_list(sv)
      if( not items ):
        continue
      handle = items[0]
      if( len(items)>1 ):
        dom.supply[handle] = self.supply_set_ref(items[1])
      else:
        self.domain_handle(key, handle)

  def _c_set_domain_supply_net( self, args ):
    pos, opts = parse_args(args)
    dkey = self.domain_ref(pos[0])
    dom = self.pi.domains.get(dkey)
    if( dom is None ):
      return
    if( '-primary_power_net' in opts ):
      dom.primary_power_net = self.net_ref(opts['-primary_power_net'])
      self.touch('set', 'domain_supply', (dkey, 'primary_power_net'))
    if( '-primary_ground_net' in opts ):
      dom.primary_ground_net = self.net_ref(opts['-primary_ground_net'])
      self.touch('set', 'domain_supply', (dkey, 'primary_ground_net'))

  def _c_create_power_switch( self, args ):
    multi = ('-input_supply_port', '-control_port', '-on_state', '-off_state', '-on_partial_state',
             '-ack_port', '-ack_delay', '-error_state')
    pos, opts = parse_args(args, flags=('-update',), multi=multi)
    key = self.qualify(pos[0])
    self.touch('update' if key in self.pi.switches else 'create', 'switch', key)
    sw = self.pi.switches.get(key) or PowerSwitch(key, self.cur, loc=SourceLoc(self.loc.file, self.loc.line))
    self.pi.switches[key] = sw
    if( '-domain' in opts ):
      sw.domain = self.domain_ref(opts['-domain'])
    if( '-supply_set' in opts ):
      sw.supply_set = self.supply_set_ref(opts['-supply_set'])
    if( '-output_supply_port' in opts ):
      items = split_tcl_list(opts['-output_supply_port'])
      sw.output_port = items[0]
      pkey = '%s/%s' % (key, items[0])
      self.pi.supply_ports[pkey] = SupplyPort(pkey, self.cur, direction='out', owner_switch=key,
                                              loc=SourceLoc(self.loc.file, self.loc.line))
      if( len(items)>1 ):
        sw.output_net = self.net_ref(items[1])
        self.connect(sw.output_net, pkey)
    for v in opts.get('-input_supply_port', []):
      items = split_tcl_list(v)
      pkey = '%s/%s' % (key, items[0])
      self.pi.supply_ports[pkey] = SupplyPort(pkey, self.cur, direction='in', owner_switch=key,
                                              loc=SourceLoc(self.loc.file, self.loc.line))
      net = self.net_ref(items[1]) if len(items)>1 else ''
      sw.input_ports[items[0]] = net
      if( net ):
        self.connect(net, pkey)
    for v in opts.get('-control_port', []):
      items = split_tcl_list(v)
      sw.control_ports[items[0]] = join_path(self.cur, items[1]) if len(items)>1 else join_path(self.cur, items[0])
    for v in opts.get('-ack_port', []):
      items = split_tcl_list(v)
      net = join_path(self.cur, items[1]) if len(items)>1 else join_path(self.cur, items[0])
      expr = items[2] if len(items)>2 else ''
      sw.ack_ports.append((items[0], net, expr))
    for v in opts.get('-ack_delay', []):
      items = split_tcl_list(v)
      if( len(items)>1 ):
        sw.ack_delays[items[0]] = items[1]
    for v in opts.get('-on_state', []):
      items = split_tcl_list(v)
      if( len(items)>=3 ):
        sw.on_states.append(SwitchState(items[0], items[1], items[2]))
      elif( len(items)==2 ):
        sw.on_states.append(SwitchState(items[0], '', items[1]))
    for v in opts.get('-on_partial_state', []):
      items = split_tcl_list(v)
      if( len(items)>=3 ):
        sw.partial_states.append(SwitchState(items[0], items[1], items[2]))
    for v in opts.get('-off_state', []):
      items = split_tcl_list(v)
      if( len(items)>=2 ):
        sw.off_states.append(SwitchState(items[0], '', items[1]))
    for v in opts.get('-error_state', []):
      items = split_tcl_list(v)
      if( len(items)>=2 ):
        sw.error_states.append(SwitchState(items[0], '', items[1]))

  def _c_map_power_switch( self, args ):
    pos, opts = parse_args(args)
    key = self._lookup(self.pi.switches, pos[0])
    if( key ):
      self.pi.switches[key].lib_cells = split_tcl_list(opts.get('-lib_cells', ''))
      self.touch('set', 'switch_map', key)
    else:
      self.msg('warning', 'map_power_switch: unknown power switch %s' % pos[0])

  # --- strategies ---------------------------------------------------------------
  def _strategy_key( self, opts, name ):
    dkey = self.domain_ref(opts.get('-domain', ''))
    return dkey, '%s:%s' % (dkey, name)

  def _elements( self, opts, key ):
    return [join_path(self.cur, e) for e in split_tcl_list(opts.get(key, ''))]

  def _c_set_isolation( self, args ):
    flags = ('-no_isolation', '-force_isolation', '-update', '-transitive')
    pos, opts = parse_args(args, flags=flags)
    name = pos[0]
    dkey, key = self._strategy_key(opts, name)
    iso = self.pi.isolations.get(key)
    self.touch('update' if iso is not None else 'create', 'iso', key)
    if( iso is None ):
      iso = IsolationStrategy(name, dkey, self.cur, loc=SourceLoc(self.loc.file, self.loc.line))
      self.pi.isolations[key] = iso
    self._apply_iso_opts(iso, opts)

  def _merge_elements( self, old, opts, key ):
    """-elements / -exclude_elements: replace, or add to the list with -update."""
    new = self._elements(opts, key)
    if( not opts.get('-update') ):
      return new
    out = list(old)
    for e in new:
      if( e not in out ):
        out.append(e)
    return out

  def _apply_iso_opts( self, iso, opts ):
    if( '-elements' in opts ):
      iso.elements = self._merge_elements(iso.elements, opts, '-elements')
    if( '-exclude_elements' in opts ):
      iso.exclude_elements = self._merge_elements(iso.exclude_elements, opts, '-exclude_elements')
    if( '-applies_to' in opts ):
      iso.applies_to = opts['-applies_to']
      iso.applies_to_given = True
    if( '-clamp_value' in opts ):
      iso.clamp_value = opts['-clamp_value']
    if( '-isolation_signal' in opts ):
      iso.signals = [join_path(self.cur, s) for s in split_tcl_list(opts['-isolation_signal'])]
    if( '-isolation_sense' in opts ):
      iso.senses = split_tcl_list(opts['-isolation_sense'])
    if( '-location' in opts ):
      iso.location = opts['-location']
      iso.location_given = True
    if( '-isolation_power_net' in opts ):
      iso.power_net = self.net_ref(opts['-isolation_power_net'])
    if( '-isolation_ground_net' in opts ):
      iso.ground_net = self.net_ref(opts['-isolation_ground_net'])
    if( '-isolation_supply_set' in opts ):
      iso.supply_set = self.supply_set_ref(opts['-isolation_supply_set'])
    if( '-source' in opts ):
      iso.source = opts['-source']
    if( '-sink' in opts ):
      iso.sink = opts['-sink']
    if( '-diff_supply_only' in opts ):
      iso.diff_supply_only = str(opts['-diff_supply_only']).lower() in ('true', '1', 'yes')
    if( opts.get('-no_isolation') ):
      iso.no_isolation = True

  def _c_set_isolation_control( self, args ):
    pos, opts = parse_args(args)
    name = pos[0]
    dkey, key = self._strategy_key(opts, name)
    iso = self.pi.isolations.get(key)
    self.touch('update' if iso is not None else 'create', 'iso', key)
    if( iso is None ):
      iso = IsolationStrategy(name, dkey, self.cur, loc=SourceLoc(self.loc.file, self.loc.line))
      self.pi.isolations[key] = iso
    self._apply_iso_opts(iso, opts)

  def _split_signal( self, value ):
    items = split_tcl_list(value)
    if( not items ):
      return '', 'high'
    sig = join_path(self.cur, items[0])
    sense = items[1] if len(items)>1 else 'high'
    return sig, sense

  def _c_set_retention( self, args ):
    pos, opts = parse_args(args, flags=('-no_retention', '-update', '-use_retention_as_primary'))
    name = pos[0]
    dkey, key = self._strategy_key(opts, name)
    ret = self.pi.retentions.get(key)
    self.touch('update' if ret is not None else 'create', 'ret', key)
    if( ret is None ):
      ret = RetentionStrategy(name, dkey, self.cur, loc=SourceLoc(self.loc.file, self.loc.line))
      self.pi.retentions[key] = ret
    self._apply_ret_opts(ret, opts)

  def _apply_ret_opts( self, ret, opts ):
    if( '-elements' in opts ):
      ret.elements = self._merge_elements(ret.elements, opts, '-elements')
    if( '-exclude_elements' in opts ):
      ret.exclude_elements = self._merge_elements(ret.exclude_elements, opts, '-exclude_elements')
    if( '-save_signal' in opts ):
      ret.save_signal, ret.save_sense = self._split_signal(opts['-save_signal'])
    if( '-restore_signal' in opts ):
      ret.restore_signal, ret.restore_sense = self._split_signal(opts['-restore_signal'])
    if( '-retention_power_net' in opts ):
      ret.power_net = self.net_ref(opts['-retention_power_net'])
    if( '-retention_ground_net' in opts ):
      ret.ground_net = self.net_ref(opts['-retention_ground_net'])
    if( '-retention_supply_set' in opts ):
      ret.supply_set = self.supply_set_ref(opts['-retention_supply_set'])
    if( opts.get('-no_retention') ):
      ret.no_retention = True

  def _c_set_retention_control( self, args ):
    pos, opts = parse_args(args)
    name = pos[0]
    dkey, key = self._strategy_key(opts, name)
    ret = self.pi.retentions.get(key)
    self.touch('update' if ret is not None else 'create', 'ret', key)
    if( ret is None ):
      ret = RetentionStrategy(name, dkey, self.cur, loc=SourceLoc(self.loc.file, self.loc.line))
      self.pi.retentions[key] = ret
    self._apply_ret_opts(ret, opts)

  def _c_set_level_shifter( self, args ):
    pos, opts = parse_args(args, flags=('-no_shift', '-force_shift', '-update'))
    name = pos[0]
    dkey, key = self._strategy_key(opts, name)
    ls = self.pi.level_shifters.get(key)
    self.touch('update' if ls is not None else 'create', 'ls', key)
    if( ls is None ):
      ls = LevelShifterStrategy(name, dkey, self.cur, loc=SourceLoc(self.loc.file, self.loc.line))
      self.pi.level_shifters[key] = ls
    if( '-elements' in opts ):
      ls.elements = self._merge_elements(ls.elements, opts, '-elements')
    if( '-exclude_elements' in opts ):
      ls.exclude_elements = self._merge_elements(ls.exclude_elements, opts, '-exclude_elements')
    if( '-applies_to' in opts ):
      ls.applies_to = opts['-applies_to']
    if( '-rule' in opts ):
      ls.rule = opts['-rule']
    if( '-location' in opts ):
      ls.location = opts['-location']
    if( '-threshold' in opts and _is_number(str(opts['-threshold'])) ):
      ls.threshold = float(opts['-threshold'])
    if( opts.get('-no_shift') ):
      ls.no_shift = True
    if( opts.get('-force_shift') ):
      ls.force_shift = True
    for k, attr in (('-source', 'source'), ('-sink', 'sink'),
                    ('-input_supply_set', 'input_supply_set'), ('-output_supply_set', 'output_supply_set')):
      if( k in opts ):
        setattr(ls, attr, opts[k])

  def _map_cells( self, table, args, kind ):
    pos, opts = parse_args(args)
    name = pos[0]
    dkey, key = self._strategy_key(opts, name)
    obj = table.get(key)
    if( obj is None ):
      self.msg('warning', 'mapping for unknown strategy %s in %s' % (name, dkey))
      return
    obj.lib_cells = split_tcl_list(opts.get('-lib_cells', ''))
    self.touch('set', kind + '_map', key)

  def _c_map_isolation_cell( self, args ):
    self._map_cells(self.pi.isolations, args, 'iso')

  def _c_map_retention_cell( self, args ):
    self._map_cells(self.pi.retentions, args, 'ret')

  def _c_map_level_shifter_cell( self, args ):
    self._map_cells(self.pi.level_shifters, args, 'ls')

  def _c_use_interface_cell( self, args ):
    pos, opts = parse_args(args, flags=('-force_function',))
    dkey = self.domain_ref(opts.get('-domain', ''))
    cells = split_tcl_list(opts.get('-lib_cells', ''))
    for strat in split_tcl_list(opts.get('-strategy', '')):
      key = '%s:%s' % (dkey, strat)
      found = False
      for table, kind in ((self.pi.isolations, 'iso'), (self.pi.level_shifters, 'ls')):
        if( key in table ):
          found = True
          self.touch('update', kind + '_map', key)
          for c in cells:
            if( c not in table[key].lib_cells ):
              table[key].lib_cells.append(c)
      if( not found ):
        self.msg('warning', 'use_interface_cell: unknown strategy %s in %s' % (strat, dkey))

  # --- power states ---------------------------------------------------------------
  def _c_add_port_state( self, args ):
    pos, opts = parse_args(args, multi=('-state',))
    key = self._lookup(self.pi.supply_ports, pos[0])
    if( key is None ):
      nkey = self._lookup(self.pi.supply_nets, pos[0])
      if( nkey is not None ):
        key = nkey + '#net'
        if( key not in self.pi.supply_ports ):
          self.pi.supply_ports[key] = SupplyPort(key, self.cur, direction='', loc=SourceLoc(self.loc.file, self.loc.line))
          self.connect(nkey, key)
      else:
        key = self.port_ref(pos[0])
    port = self.pi.supply_ports[key]
    for v in opts.get('-state', []):
      items = split_tcl_list(v)
      if( not items ):
        continue
      port.states[items[0]] = _parse_voltage(' '.join(items[1:])) if len(items)>1 else None
      self.touch('set', 'port_state', (key, items[0]))

  def _c_create_pst( self, args ):
    pos, opts = parse_args(args)
    key = self.qualify(pos[0])
    supplies = []
    for s in split_tcl_list(opts.get('-supplies', '')):
      net = self._lookup(self.pi.supply_nets, s)
      if( net is None ):
        net = self._lookup(self.pi.supply_ports, s)
      if( net is None ):
        net = self.net_ref(s)
      supplies.append(net)
    self.touch('redefine' if key in self.pi.psts else 'create', 'pst', key)
    self.pi.psts[key] = Pst(key, self.cur, supplies, loc=SourceLoc(self.loc.file, self.loc.line))

  def _c_add_pst_state( self, args ):
    pos, opts = parse_args(args)
    pkey = self._lookup(self.pi.psts, opts.get('-pst', ''))
    if( pkey is None ):
      self.msg('warning', 'add_pst_state %s: unknown PST %s' % (pos[0], opts.get('-pst', '')))
      return
    pst = self.pi.psts[pkey]
    states = split_tcl_list(opts.get('-state', ''))
    if( len(states)!=len(pst.supplies) ):
      self.msg('warning', 'add_pst_state %s: %d states for %d supplies' % (pos[0], len(states), len(pst.supplies)))
    pst.states[pos[0]] = states
    self.touch('set', 'pst_state', (pkey, pos[0]))

  def _c_add_power_state( self, args ):
    merged = []
    i = 0
    while( i<len(args) ):
      a = args[i]
      is_split_form = a=='-state' and i+2<len(args) and ' ' not in args[i + 1].strip() \
        and args[i + 2].strip().startswith('-')
      if( is_split_form ):
        merged.extend(['-state', args[i + 1].strip() + ' ' + args[i + 2]])
        i += 3
        continue
      merged.append(a)
      i += 1
    flags = ('-supply', '-domain', '-group', '-model', '-instance', '-update', '-complete')
    pos, opts = parse_args(merged, flags=flags, multi=('-state',))
    if( not pos ):
      return
    obj = pos[0]
    kind = 'unknown'
    okey = obj
    if( opts.get('-supply') or '.' in obj or self._lookup(self.pi.supply_sets, obj) ):
      okey = self.supply_set_ref(obj)
      kind = 'supply'
    elif( opts.get('-domain') or self._lookup(self.pi.domains, obj) ):
      okey = self.domain_ref(obj)
      kind = 'domain'
    else:
      okey = self.qualify(obj)
    for sv in opts.get('-state', []):
      items = split_tcl_list(sv)
      if( not items ):
        continue
      sname = items[0]
      _, sopts = parse_args(items[1:], flags=('-legal', '-illegal'))
      existing = None
      for ps in self.pi.power_states:
        if( ps.obj==okey and ps.name==sname ):
          existing = ps
      self.touch('update' if existing is not None else 'create', 'power_state', (okey, sname))
      if( existing is None ):
        existing = PowerStateDef(okey, kind, sname, self.cur, loc=SourceLoc(self.loc.file, self.loc.line))
        self.pi.power_states.append(existing)
      if( '-supply_expr' in sopts ):
        existing.supply_expr = _and_expr(existing.supply_expr, sopts['-supply_expr'])
      if( '-logic_expr' in sopts ):
        existing.logic_expr = _and_expr(existing.logic_expr, sopts['-logic_expr'])
      if( '-simstate' in sopts ):
        existing.simstate = sopts['-simstate']
      if( sopts.get('-illegal') ):
        existing.legal = False

  # --- power state transitions ---------------------------------------------------------
  def _state_object_ref( self, obj ):
    """Object that owns power states: PST, domain, supply set (or domain handle)."""
    obj = (obj or '').strip()
    if( not obj ):
      return ''
    pk = self._lookup(self.pi.psts, obj)
    if( pk ):
      return pk
    known = set(ps.obj for ps in self.pi.power_states)
    for table in (self.pi.domains, self.pi.supply_sets):
      key = self._lookup(table, obj)
      if( key and key in known ):
        return key
    key = self._lookup(self.pi.domains, obj) or self._lookup(self.pi.supply_sets, obj)
    if( key ):
      return key
    if( '.' in obj ):
      ss = self.supply_set_ref(obj, create=False)
      if( ss ):
        return ss
    return self.qualify(obj)

  def _transition_pairs( self, opts ):
    pairs = []
    frm = split_tcl_list(opts['-from']) if isinstance(opts.get('-from'), str) else []
    to = split_tcl_list(opts['-to']) if isinstance(opts.get('-to'), str) else []
    if( frm or to ):
      for f in (frm or ['*']):
        for t in (to or ['*']):
          pairs.append((f, t))
    if( isinstance(opts.get('-paired'), str) ):
      for item in split_tcl_list(opts['-paired']):
        parts = split_tcl_list(item)
        if( len(parts)>=2 ):
          pairs.append((parts[0], parts[1]))
    return pairs

  def _c_describe_state_transition( self, args ):
    pos, opts = parse_args(args, flags=('-legal', '-illegal'))
    name = pos[0] if pos else 'transition'
    obj = self._state_object_ref(opts.get('-object', '') if isinstance(opts.get('-object'), str) else '')
    pairs = self._transition_pairs(opts)
    if( not obj or not pairs ):
      self.msg('warning', 'describe_state_transition %s: needs -object and -from/-to or -paired' % name)
      return
    self.touch('create', 'transition', len(self.pi.transitions))
    self.pi.transitions.append(StateTransition(name, obj, pairs, not opts.get('-illegal'),
                                               SourceLoc(self.loc.file, self.loc.line)))

  def _c_add_state_transition( self, args ):
    pos, opts = parse_args(args, flags=('-update', '-complete'), multi=('-transition',))
    obj = self._state_object_ref(pos[0]) if pos else ''
    for tv in opts.get('-transition', []):
      items = split_tcl_list(tv)
      if( not items ):
        continue
      _, topts = parse_args(items[1:], flags=('-legal', '-illegal'))
      pairs = self._transition_pairs(topts)
      if( not obj or not pairs ):
        self.msg('warning', 'add_state_transition %s: needs an object and -from/-to or -paired' % items[0])
        continue
      self.touch('create', 'transition', len(self.pi.transitions))
      self.pi.transitions.append(StateTransition(items[0], obj, pairs, not topts.get('-illegal'),
                                                 SourceLoc(self.loc.file, self.loc.line)))

  def _c_create_logic_port( self, args ):
    pos, opts = parse_args(args)
    key = self.qualify(pos[0])
    self.pi.logic_ports[key] = opts.get('-direction', 'in')
    self.touch('create', 'logic_port', key)


def _and_expr( old, new ):
  if( not old ):
    return new
  return '(%s) && (%s)' % (old, new)


def load_upf( path, backend='auto', search_path=None, variables=None ):
  """Evaluate and build the power intent of a UPF file."""
  records, used = evaluate_upf(path, backend=backend, search_path=search_path, variables=variables)
  builder = UpfBuilder()
  return builder.build(records, os.path.abspath(path), used, variables)
