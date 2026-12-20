"""SDC design objects (ports, cells, pins, nets) built from the RTL, and the query engine.

Object names follow the netlist conventions SDC writers use:

  port   din                    top-level port (bus ports are one object; din[3] is a bit)
  cell   u_core                 hierarchical instance
  cell   u_core/rx_q_reg        register inferred from the RTL (variable rx_q)
  pin    u_core/din             pin of a hierarchical instance
  pin    u_core/rx_q_reg/CK     register pins CK (clock), D (data), Q (output)
  net    u_core/mac_acc         net (signal) inside an instance; top-level nets have no prefix
  clock  CLK_SYS                defined by create_clock / create_generated_clock

Queries return lists of tagged strings ``port:din``, ``pin:u_core/din`` ...  so
that later commands know what kind of object they got.  Matching is the same
in the Tcl prelude (``tcl_matcher``) and in Python (``ObjectDB.query``):

* ``*`` and ``?`` are the only wildcards and they do not cross the hierarchy
  separator ``/``; brackets are literal (``din[3]`` is the bit 3 of din)
* ``-hierarchical``: the pattern may match at any level (``*/clk``)
* ``-regexp`` / ``-nocase`` / ``-filter`` / ``-of_objects`` / ``-quiet``
* a trailing bit select (``[3]``, ``[7:4]``, ``[*]``) selects bits of a bus
"""

import re
from collections import OrderedDict

from ..upf.tcllist import join_tcl_list, split_tcl_list

REG_PINS = (('CK', 'in', 'clock'), ('D', 'in', 'data'), ('Q', 'out', 'output'))
OBJ_KINDS = ('port', 'pin', 'cell', 'net', 'clock', 'lib_cell', 'design')
_BITSEL_RE = re.compile(r'^(.*)\[([^\[\]]*)\]$')
_FILTER_TERM_RE = re.compile(r'([A-Za-z_][A-Za-z0-9_]*)\s*(==|!=|=~|!~|<=|>=|<|>)\s*("[^"]*"|[^\s&|()]+)')


def tag( kind, name ):
  return '%s:%s' % (kind, name)


def untag( item ):
  """'port:din' -> ('port', 'din'); a plain name -> ('', name)."""
  if( ':' in item ):
    k, n = item.split(':', 1)
    if( k in OBJ_KINDS ):
      return k, n
  return '', item


def base_and_bit( name ):
  """'din[3]' -> ('din', 3); 'din' -> ('din', None)."""
  m = _BITSEL_RE.match(name)
  if( m and re.fullmatch(r'\d+', m.group(2).strip()) ):
    return m.group(1), int(m.group(2))
  return name, None


def _esc( text ):
  return ''.join(c if (c.isalnum() or c=='_') else '\\' + c for c in text)


def pat2re( pat, hier=False, regexp=False, prefix='' ):
  """Object name pattern -> anchored regular expression (same rules as the Tcl prelude)."""
  if( regexp ):
    core = pat
  else:
    out = []
    for c in pat:
      if( c=='*' ):
        out.append('[^/]*')
      elif( c=='?' ):
        out.append('[^/]')
      else:
        out.append(_esc(c))
    core = ''.join(out)
  return '^' + _esc(prefix) + ('(?:[^/]+/)*' if hier else '') + core + '$'


def anyglob2re( pat ):
  """Glob of -filter =~ : * and ? match any character (also /)."""
  out = []
  for c in pat:
    if( c=='*' ):
      out.append('.*')
    elif( c=='?' ):
      out.append('.')
    else:
      out.append(_esc(c))
  return '^' + ''.join(out) + '$'


def glob_match( pat, text ):
  return re.match(pat2re(pat), text) is not None


class ObjectDB:
  """All objects of the elaborated design, with the netlist style names above."""

  def __init__( self, design=None, graph=None ):
    self.design = design
    self.top = design.top.module if design is not None and design.top is not None else ''
    self.objs = {k: OrderedDict() for k in ('port', 'pin', 'cell', 'net')}
    self.pin_cell = {}            # pin -> owner cell
    self.pin_nets = {}            # hierarchical pin -> [parent nets]
    self.net_pins = {}            # net -> [pins]
    self.reg_clock_path = {}      # register cell -> nodes on its clock path (for all_registers -clock)
    self.unchecked = design is None or design.top is None   # no RTL: names are taken as they are written
    if( not self.unchecked ):
      self._build(design, graph)

  def _add( self, kind, name, **attrs ):
    attrs.setdefault('width', 1)
    attrs.setdefault('msb', None)
    attrs.setdefault('lsb', None)
    self.objs[kind][name] = attrs

  def _build( self, d, graph ):
    top = d.top
    for p in top.ports:
      self._add('port', p.name, direction=p.direction, width=p.width or 1, msb=p.msb, lsb=p.lsb)
    for node in top.walk():
      path = node.path
      if( path ):
        self._add('cell', path, ref=node.module, hier=True, width=1)
        for p in node.ports:
          pin = path + '/' + p.name
          self._add('pin', pin, direction=p.direction, width=p.width or 1, msb=p.msb, lsb=p.lsb, cls='hier')
          self.pin_cell[pin] = path
          conn = node.conns.get(p.name)
          parent = node.parent.path if node.parent is not None else ''
          if( conn is not None and conn.nets ):
            nets = [(parent + '/' + n) if parent else n for n in conn.nets]
            self.pin_nets[pin] = nets
            for n in nets:
              self.net_pins.setdefault(n, []).append(pin)
      names = list(node.nets.keys())
      for p in node.ports:
        if( p.name not in node.nets ):
          names.append(p.name)
      for n in names:
        full = (path + '/' + n) if path else n
        w = node.nets.get(n)
        if( w is None ):
          prt = node.port(n)
          w = prt.width if prt is not None else 1
        self._add('net', full, width=w or 1)
    if( graph is not None ):
      fanin = self._clock_fanin(graph)
      for key, reg in graph.regs.items():
        cell = reg.cell
        self._add('cell', cell, ref='REG', hier=False, width=reg.width or 1, reg=key,
                  edge=reg.info.edge)
        for pname, direction, role in REG_PINS:
          pin = cell + '/' + pname
          self._add('pin', pin, direction=direction, width=reg.width if pname!='CK' else 1, cls=role, reg=key)
          self.pin_cell[pin] = cell
        self.reg_clock_path[cell] = sorted(self._clock_path(graph, reg.clock_node, fanin))

  @staticmethod
  def _clock_fanin( graph ):
    fanin = {}
    for dst, srcs in graph.port_edges.items():
      fanin.setdefault(dst, set()).update(srcs)
    for path, mg in graph.inst_module.items():
      if( mg is None ):
        continue
      for name, items in mg.comb.items():
        node = (path + '/' + name) if path else name
        for a in items:
          for c in _ids(a.rhs):
            fanin.setdefault(node, set()).add((path + '/' + c) if path else c)
    return fanin

  @staticmethod
  def _clock_path( graph, start, fanin ):
    seen = {start}
    work = [start]
    while( work ):
      n = work.pop()
      for s in fanin.get(n, ()):
        if( s not in seen and s not in graph.regs ):
          seen.add(s)
          work.append(s)
    return seen

  # ----- attributes ------------------------------------------------------------------
  def info( self, kind, name ):
    base, bit = base_and_bit(name)
    d = self.objs.get(kind, {}).get(name)
    if( d is None and bit is not None ):
      d = self.objs.get(kind, {}).get(base)
    return d

  def exists( self, kind, name ):
    return self.info(kind, name) is not None

  def attribute( self, kind, name, attr, clocks=None ):
    d = self.info(kind, name) or {}
    leaf = name.rsplit('/', 1)[-1]
    if( attr in ('name',) ):
      return leaf if kind in ('pin', 'cell', 'net') else name
    if( attr in ('full_name',) ):
      return name
    if( attr=='object_class' ):
      return kind
    if( attr in ('direction', 'pin_direction', 'port_direction') ):
      return d.get('direction', '')
    if( attr=='ref_name' ):
      return d.get('ref', '')
    if( attr=='is_hierarchical' ):
      return 'true' if d.get('hier') else 'false'
    if( attr in ('is_sequential', 'is_register') ):
      return 'true' if d.get('ref')=='REG' else 'false'
    if( attr=='is_clock_pin' ):
      return 'true' if d.get('cls')=='clock' else 'false'
    if( attr=='is_data_pin' ):
      return 'true' if d.get('cls')=='data' else 'false'
    if( attr in ('width', 'bus_width') ):
      return str(d.get('width', 1))
    if( kind=='clock' and clocks is not None ):
      c = clocks.get(name, {})
      if( attr=='period' ):
        return c.get('period', '')
      if( attr=='is_generated' ):
        return 'true' if c.get('generated') else 'false'
      if( attr=='sources' ):
        return join_tcl_list(c.get('sources', []))
    return ''

  # ----- matching -----------------------------------------------------------------------
  def _bits( self, kind, name, sel ):
    d = self.objs[kind][name]
    w = d.get('width') or 1
    msb = d.get('msb')
    lsb = d.get('lsb')
    if( msb is None or lsb is None ):
      msb, lsb = w - 1, 0
    lo, hi = min(msb, lsb), max(msb, lsb)
    sel = sel.strip()
    if( sel=='*' ):
      return [name] if w>1 else []
    m = re.fullmatch(r'(\d+)\s*:\s*(\d+)', sel)
    if( m ):
      a, b = int(m.group(1)), int(m.group(2))
      if( w<=1 ):
        return []
      if( {a, b}=={lo, hi} ):
        return [name]
      return ['%s[%d]' % (name, i) for i in range(max(min(a, b), lo), min(max(a, b), hi) + 1)]
    if( re.fullmatch(r'\d+', sel) ):
      i = int(sel)
      return ['%s[%d]' % (name, i)] if (w>1 and lo<=i<=hi) else []
    if( w<=1 ):
      return []
    return ['%s[%d]' % (name, i) for i in range(lo, hi + 1) if glob_match(sel, str(i))]

  def match( self, kind, pattern, hier=False, regexp=False, nocase=False, scope='' ):
    """Names of `kind` objects that match one pattern (scope = current instance)."""
    names = self.objs.get(kind, {})
    sel = None
    pat = pattern
    if( not regexp ):
      m = _BITSEL_RE.match(pattern)
      if( m and kind in ('port', 'pin', 'net', 'cell') ):
        pat, sel = m.group(1), m.group(2)
      pat = re.sub(r'\[[^\[\]]*\]/', '/', pat)
    prefix = scope + '/' if (scope and kind!='port') else ''
    rx = re.compile(pat2re(pat, hier and not regexp, regexp, prefix), re.I if nocase else 0)
    out = []
    for n in names:
      if( rx.match(n) ):
        if( sel is None ):
          out.append(n)
        else:
          out.extend(self._bits(kind, n, sel))
    return out

  def query( self, kind, patterns, hier=False, regexp=False, nocase=False, scope='', of_objects=None,
             filter_expr='', clocks=None ):
    """Tagged objects for get_ports / get_pins / get_cells / get_nets; returns (items, unmatched)."""
    items = []
    unmatched = []
    if( self.unchecked ):
      return [tag(kind, p) for p in patterns], []
    if( of_objects is not None ):
      names = self.of_objects(kind, of_objects)
      items = [tag(kind, n) for n in names]
    elif( not patterns ):
      if( kind=='port' ):
        items = [tag('port', n) for n in self.objs['port']]
      else:
        pre = scope + '/' if scope else ''
        for n in self.objs[kind]:
          rest = n[len(pre):] if n.startswith(pre) else None
          if( rest is None ):
            continue
          if( hier or '/' not in rest ):
            items.append(tag(kind, n))
    else:
      for p in patterns:
        hits = self.match(kind, p, hier, regexp, nocase, scope)
        if( not hits ):
          unmatched.append(p)
        for h in hits:
          t = tag(kind, h)
          if( t not in items ):
            items.append(t)
    if( filter_expr ):
      items = [it for it in items if self.filter_ok(it, filter_expr, clocks)]
    return items, unmatched

  def of_objects( self, kind, objs ):
    out = []

    def add( n ):
      if( n not in out ):
        out.append(n)

    for item in objs:
      k, n = untag(item)
      base, _ = base_and_bit(n)
      if( kind=='pin' ):
        if( k=='cell' ):
          for pin, cell in self.pin_cell.items():
            if( cell==base ):
              add(pin)
        elif( k=='net' ):
          for pin in self.net_pins.get(base, []):
            add(pin)
      elif( kind=='cell' ):
        if( k=='pin' ):
          cell = self.pin_cell.get(base)
          if( cell ):
            add(cell)
      elif( kind=='net' ):
        if( k=='pin' ):
          for nn in self.pin_nets.get(base, []):
            add(nn)
        elif( k=='port' ):
          if( base in self.objs['net'] ):
            add(base)
      elif( kind=='port' ):
        if( k=='net' and base in self.objs['port'] ):
          add(base)
    return out

  def filter_ok( self, item, expr, clocks=None ):
    k, n = untag(item)
    return _FilterParser(expr, lambda attr: self.attribute(k, n, attr, clocks)).parse()

  # ----- Tcl export -------------------------------------------------------------------------
  def tcl_data( self ):
    """Tcl commands that load the object tables into ::sdcview (prelude data)."""
    lines = []
    for kind in ('port', 'pin', 'cell', 'net'):
      lines.append('set ::sdcview::names(%s) %s' % (kind, _tcl_list(list(self.objs[kind].keys()))))
      attrs = []
      for n, d in self.objs[kind].items():
        msb = d.get('msb')
        lsb = d.get('lsb')
        w = d.get('width') or 1
        if( msb is None or lsb is None ):
          msb, lsb = w - 1, 0
        attrs.extend([n, join_tcl_list([str(w), str(msb), str(lsb), d.get('direction', ''), d.get('ref', ''),
                                        '1' if d.get('hier') else '0', d.get('cls', '')])])
      lines.append('array set ::sdcview::attr_%s %s' % (kind, _tcl_list(attrs)))
    pc = []
    for pin, cell in self.pin_cell.items():
      pc.extend([pin, cell])
    lines.append('array set ::sdcview::pin_cell %s' % _tcl_list(pc))
    pn = []
    for pin, nets in self.pin_nets.items():
      pn.extend([pin, join_tcl_list(nets)])
    lines.append('array set ::sdcview::pin_nets %s' % _tcl_list(pn))
    np_ = []
    for net, pins in self.net_pins.items():
      np_.extend([net, join_tcl_list(pins)])
    lines.append('array set ::sdcview::net_pins %s' % _tcl_list(np_))
    rc = []
    for cell, nodes in self.reg_clock_path.items():
      rc.extend([cell, join_tcl_list(nodes)])
    lines.append('array set ::sdcview::reg_clock_path %s' % _tcl_list(rc))
    lines.append('set ::sdcview::top %s' % join_tcl_list([self.top]))
    lines.append('set ::sdcview::unchecked %d' % (1 if self.unchecked else 0))
    return '\n'.join(lines) + '\n'


def _tcl_list( items ):
  return '[list %s]' % join_tcl_list(items) if items else '{}'


def _ids( t, out=None ):
  from .rtlgraph import tree_ids
  return tree_ids(t, out)


class _FilterParser:
  """-filter expressions: attr == value, !=, =~ (glob), !~, <, >, joined by &&, ||, !, ( )."""

  def __init__( self, text, getter ):
    self.toks = re.findall(r'&&|\|\||[()!]|[A-Za-z_][A-Za-z0-9_]*\s*(?:==|!=|=~|!~|<=|>=|<|>)\s*(?:"[^"]*"|[^\s&|()]+)'
                           r'|\S+', text)
    self.i = 0
    self.get = getter

  def parse( self ):
    if( not self.toks ):
      return True
    try:
      return bool(self._or())
    except (IndexError, ValueError):
      return False

  def _or( self ):
    v = self._and()
    while( self.i<len(self.toks) and self.toks[self.i]=='||' ):
      self.i += 1
      r = self._and()
      v = v or r
    return v

  def _and( self ):
    v = self._not()
    while( self.i<len(self.toks) and self.toks[self.i]=='&&' ):
      self.i += 1
      r = self._not()
      v = v and r
    return v

  def _not( self ):
    if( self.toks[self.i]=='!' ):
      self.i += 1
      return not self._not()
    if( self.toks[self.i]=='(' ):
      self.i += 1
      v = self._or()
      if( self.i<len(self.toks) and self.toks[self.i]==')' ):
        self.i += 1
      return v
    tok = self.toks[self.i]
    self.i += 1
    m = _FILTER_TERM_RE.fullmatch(tok)
    if( not m ):
      return False
    attr, op, val = m.group(1), m.group(2), m.group(3)
    if( val.startswith('"') ):
      val = val[1:-1]
    return filter_compare(self.get(attr), op, val)


def filter_compare( have, op, val ):
  have = '' if have is None else str(have)
  if( op=='==' ):
    return have==val
  if( op=='!=' ):
    return have!=val
  if( op=='=~' ):
    return re.match(anyglob2re(val), have) is not None
  if( op=='!~' ):
    return re.match(anyglob2re(val), have) is None
  try:
    a = float(have)
    b = float(val)
  except ValueError:
    return False
  return {'<': a<b, '>': a>b, '<=': a<=b, '>=': a>=b}[op]


def parse_object_list( text ):
  """Words of an object argument: a Tcl list of tagged / plain names (nested lists flattened)."""
  out = []
  try:
    words = split_tcl_list(text)
  except Exception:
    words = text.split()
  for w in words:
    s = w.strip()
    if( s=='' ):
      continue
    if( any(ch in s for ch in ' \t\n') ):
      out.extend(parse_object_list(s))
    else:
      out.append(s)
  return out
