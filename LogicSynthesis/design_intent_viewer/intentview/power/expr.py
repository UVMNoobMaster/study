"""Boolean expressions used by UPF (SystemVerilog-like syntax).

Used for power switch ``-on_state``/``-off_state`` functions, ``-ack_port``
expressions and ``add_power_state -logic_expr / -supply_expr``.

Values are tagged tuples so that comparisons can mix kinds:

* ('logic', int | None)        logic value, None = X/Z/unknown
* ('state', frozenset | None)  active power state names of an object
* ('supply', str | None)       FULL_ON / OFF / PARTIAL_ON / UNDETERMINED
* ('name', str)                bare word that did not resolve (state name)
"""

import re

_TOKEN_RE = re.compile(r'''
   (?P<ws>\s+|\\\n)
 | (?P<num>(?:\d+)?'[sS]?[bBoOdDhH][0-9a-fA-FxXzZ_?]+ | \d+\.\d+ | \d+)
 | (?P<op>===|!==|==|!=|&&|\|\||[!~&|^(),{}])
 | (?P<id>\\\S+|[A-Za-z_$][A-Za-z0-9_$./:]*(?:\[[^\]]*\])*(?:[./][A-Za-z0-9_$]+(?:\[[^\]]*\])*)*)
''', re.VERBOSE)

LOGIC = 'logic'
STATE = 'state'
SUPPLY = 'supply'
NAME = 'name'

ON_WORDS = {'FULL_ON', 'ON'}
OFF_WORDS = {'OFF'}


def parse_verilog_number( text ):
  """'1'b0' -> 0, 'h3 -> 3, 10 -> 10; X/Z digits -> None."""
  text = text.replace('_', '')
  if( "'" not in text ):
    try:
      if( '.' in text ):
        return float(text)
      return int(text)
    except ValueError:
      return None
  _, rest = text.split("'", 1)
  rest = rest.lstrip('sS')
  base = rest[0].lower()
  digits = rest[1:]
  if( re.search(r'[xXzZ?]', digits) ):
    return None
  radix = {'b': 2, 'o': 8, 'd': 10, 'h': 16}[base]
  try:
    return int(digits, radix)
  except ValueError:
    return None


class ExprError( Exception ):
  pass


def tokenize( text ):
  toks = []
  pos = 0
  while( pos<len(text) ):
    m = _TOKEN_RE.match(text, pos)
    if( m is None ):
      raise ExprError('unexpected character %r in "%s"' % (text[pos], text))
    pos = m.end()
    if( m.lastgroup=='ws' ):
      continue
    toks.append((m.lastgroup, m.group(m.lastgroup)))
  return toks


class Expr:
  """Parsed boolean expression; evaluate(resolver) -> ('logic', 0/1/None)."""

  _PREC = [('||',), ('&&',), ('|',), ('^',), ('&',), ('==', '!=', '===', '!==')]

  def __init__( self, text ):
    self.text = text
    self.toks = tokenize(text)
    self.pos = 0
    self.tree = self._parse_level(0) if self.toks else ('lit', (LOGIC, 1))
    if( self.pos!=len(self.toks) ):
      raise ExprError('trailing tokens in "%s"' % text)

  # ----- parser ---------------------------------------------------------------
  def _peek( self ):
    return self.toks[self.pos] if self.pos<len(self.toks) else (None, None)

  def _parse_level( self, level ):
    if( level>=len(self._PREC) ):
      return self._parse_unary()
    left = self._parse_level(level + 1)
    while( True ):
      kind, val = self._peek()
      if( kind!='op' or val not in self._PREC[level] ):
        return left
      self.pos += 1
      right = self._parse_level(level + 1)
      left = ('bin', val, left, right)

  def _parse_unary( self ):
    kind, val = self._peek()
    if( kind=='op' and val in ('!', '~') ):
      self.pos += 1
      return ('not', self._parse_unary())
    return self._parse_primary()

  def _parse_primary( self ):
    kind, val = self._peek()
    if( kind is None ):
      raise ExprError('unexpected end of "%s"' % self.text)
    self.pos += 1
    if( kind=='num' ):
      return ('lit', (LOGIC, parse_verilog_number(val)))
    if( kind=='id' ):
      return ('id', val)
    if( kind=='op' and val=='(' ):
      node = self._parse_level(0)
      k2, v2 = self._peek()
      if( v2!=')' ):
        raise ExprError('missing ")" in "%s"' % self.text)
      self.pos += 1
      return node
    if( kind=='op' and val=='{' ):
      words = []
      while( True ):
        k2, v2 = self._peek()
        if( k2 is None ):
          raise ExprError('missing "}" in "%s"' % self.text)
        self.pos += 1
        if( v2=='}' ):
          break
        if( v2!=',' ):
          words.append(v2)
      return ('lit', (NAME, words[0] if words else ''))
    raise ExprError('unexpected token "%s" in "%s"' % (val, self.text))

  def identifiers( self ):
    out = []

    def walk( node ):
      if( node[0]=='id' ):
        out.append(node[1])
      elif( node[0]=='not' ):
        walk(node[1])
      elif( node[0]=='bin' ):
        walk(node[2])
        walk(node[3])

    walk(self.tree)
    return out

  # ----- evaluation -------------------------------------------------------------
  def evaluate( self, resolver ):
    return self._eval(self.tree, resolver)

  def truth( self, resolver ):
    """True / False / None (unknown)."""
    kind, val = self.evaluate(resolver)
    return _truth((kind, val))

  def _eval( self, node, resolver ):
    t = node[0]
    if( t=='lit' ):
      return node[1]
    if( t=='id' ):
      return resolver(node[1])
    if( t=='not' ):
      v = _truth(self._eval(node[1], resolver))
      if( v is None ):
        return (LOGIC, None)
      return (LOGIC, 0 if v else 1)
    op = node[1]
    if( op=='&&' ):
      a = _truth(self._eval(node[2], resolver))
      if( a is False ):
        return (LOGIC, 0)
      b = _truth(self._eval(node[3], resolver))
      if( b is False ):
        return (LOGIC, 0)
      if( a is None or b is None ):
        return (LOGIC, None)
      return (LOGIC, 1)
    if( op=='||' ):
      a = _truth(self._eval(node[2], resolver))
      if( a is True ):
        return (LOGIC, 1)
      b = _truth(self._eval(node[3], resolver))
      if( b is True ):
        return (LOGIC, 1)
      if( a is None or b is None ):
        return (LOGIC, None)
      return (LOGIC, 0)
    a = self._eval(node[2], resolver)
    b = self._eval(node[3], resolver)
    if( op in ('==', '===') ):
      return _equal(a, b)
    if( op in ('!=', '!==') ):
      eq = _equal(a, b)[1]
      return (LOGIC, None if eq is None else 1 - eq)
    av = _as_int(a)
    bv = _as_int(b)
    if( av is None or bv is None ):
      return (LOGIC, None)
    if( op=='&' ):
      return (LOGIC, av & bv)
    if( op=='|' ):
      return (LOGIC, av | bv)
    return (LOGIC, av ^ bv)


def _as_int( val ):
  kind, v = val
  if( kind==LOGIC ):
    return v if isinstance(v, int) else None
  t = _truth(val)
  if( t is None ):
    return None
  return 1 if t else 0


def _truth( val ):
  kind, v = val
  if( kind==LOGIC ):
    if( v is None ):
      return None
    return v!=0
  if( kind==SUPPLY ):
    if( v is None or v=='UNDETERMINED' ):
      return None
    return v in ('FULL_ON', 'PARTIAL_ON')
  if( kind==STATE ):
    if( v is None ):
      return None
    return len(v)>0
  return None


def _equal( a, b ):
  if( a[0]==NAME and b[0]!=NAME ):
    a, b = b, a
  ka, va = a
  kb, vb = b
  if( ka==LOGIC and kb==LOGIC ):
    if( va is None or vb is None ):
      return (LOGIC, None)
    return (LOGIC, 1 if va==vb else 0)
  if( ka==STATE ):
    name = vb if kb==NAME else None
    if( va is None ):
      return (LOGIC, None)
    if( name is None ):
      return (LOGIC, None)
    return (LOGIC, 1 if name in va else 0)
  if( ka==SUPPLY ):
    if( va is None ):
      return (LOGIC, None)
    if( kb==NAME ):
      want = vb.upper()
      if( want in ON_WORDS ):
        return (LOGIC, 1 if va=='FULL_ON' else 0)
      if( want in OFF_WORDS ):
        return (LOGIC, 1 if va=='OFF' else 0)
      return (LOGIC, 1 if va==want else 0)
    if( kb==SUPPLY ):
      return (LOGIC, 1 if va==vb else 0)
    return (LOGIC, None)
  if( ka==NAME and kb==NAME ):
    return (LOGIC, 1 if va==vb else 0)
  if( ka==LOGIC and kb==NAME ):
    return (LOGIC, None)
  return (LOGIC, None)


_CACHE = {}


def compile_expr( text ):
  """Parse with caching; returns Expr or raises ExprError."""
  key = text.strip()
  if( key not in _CACHE ):
    _CACHE[key] = Expr(key)
  return _CACHE[key]
