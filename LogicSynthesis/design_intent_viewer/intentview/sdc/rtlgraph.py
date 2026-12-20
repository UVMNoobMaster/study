"""RTL timing graph: registers, clocks and data dependencies read from the HDL.

The design loader (pyslang or the built-in parser) gives the hierarchy and the
port connections.  For timing, SDC also needs to know where the registers are,
which signal clocks them and what feeds them.  This module scans the module
bodies (independent of the loader) and extracts, per module:

* clocked processes  ``always_ff @( posedge clk or negedge rst_n )`` /
  ``always @( posedge clk )``: the registers (assigned variables), the clock
  signal and edge, the asynchronous controls, and per register the signals it
  reads (data and the conditions it is assigned under)
* combinational logic ``assign`` / ``always_comb`` / ``always @*`` /
  ``always_latch`` / ``wire x = ...``: the left-hand side depends on the signals
  of the right-hand side and of the enclosing conditions

Expressions are kept as small trees, so constants from ``set_case_analysis`` (or
tie-offs) can prune dead branches later: ``sel ? a : b`` and ``if( sel )``
with ``sel`` known.  Bit and part selects are folded to the whole signal.

``TimingGraph`` joins the modules through the hierarchy: every signal is a node
named like an SDC object (``u_core/rx_q``, top-level ``din``), registers are
cells ``u_core/rx_q_reg`` with pins CK / D / Q.
"""

import os
import re
from collections import OrderedDict, deque
from dataclasses import dataclass, field

from ..design.verilog import Preprocessor

_NUM_RE = re.compile(r"^(\d*)\s*'([sS]?)([bBoOdDhH])\s*([0-9a-fA-FxXzZ?_]+)$")
_BINOPS = {
  '||': 1, '&&': 2, '|': 3, '^': 4, '~^': 4, '^~': 4, '&': 5,
  '==': 6, '!=': 6, '===': 6, '!==': 6, '==?': 6, '!=?': 6,
  '<': 7, '<=': 7, '>': 7, '>=': 7, 'inside': 7,
  '<<': 8, '>>': 8, '<<<': 8, '>>>': 8, '+': 9, '-': 9, '*': 10, '/': 10, '%': 10, '**': 11,
}
_UNARY = ('!', '~', '-', '+', '&', '|', '^', '~&', '~|', '~^')
_NET_TYPES = ('wire', 'tri', 'wand', 'wor', 'uwire', 'tri0', 'tri1')
_SKIP_BLOCKS = {'function': 'endfunction', 'task': 'endtask', 'property': 'endproperty',
                'sequence': 'endsequence', 'covergroup': 'endgroup', 'clocking': 'endclocking',
                'specify': 'endspecify', 'class': 'endclass', 'checker': 'endchecker'}
_RST_NAME = re.compile(r'(rst|reset|clr|clear|preset|set_n|setn|^set$|arst|srst|por)', re.I)


def verilog_number( text ):
  """'8'h0F' -> 15, '1'b0' -> 0, '12' -> 12, x/z -> None."""
  t = text.replace('_', '')
  if( t in ("'0", "'1") ):
    return int(t[1])
  if( t.lower() in ("'x", "'z") ):
    return None
  m = _NUM_RE.match(t)
  if( m ):
    base = {'b': 2, 'o': 8, 'd': 10, 'h': 16}[m.group(3).lower()]
    digits = m.group(4)
    if( re.search(r'[xXzZ?]', digits) ):
      return None
    try:
      return int(digits, base)
    except ValueError:
      return None
  try:
    return int(float(t)) if '.' in t or 'e' in t.lower() else int(t)
  except ValueError:
    return None


#------------------------------------------------------------------------------
# expression trees
#   ('id', name) ('num', value) ('not', t) ('cmp', op, a, b) ('land', a, b)
#   ('lor', a, b) ('tern', c, a, b) ('op', [children])
#------------------------------------------------------------------------------
def ev( t, consts ):
  """Constant value of a tree (int) or None when it is not constant."""
  k = t[0]
  if( k=='num' ):
    return t[1]
  if( k=='id' ):
    return consts.get(t[1])
  if( k=='not' ):
    v = ev(t[1], consts)
    if( v is None ):
      return None
    return 1 if v==0 else 0
  if( k=='cmp' ):
    a = ev(t[2], consts)
    b = ev(t[3], consts)
    if( a is None or b is None ):
      return None
    eq = (a==b)
    return int(eq if t[1] in ('==', '===', '==?') else not eq)
  if( k=='land' ):
    a = ev(t[1], consts)
    if( a==0 ):
      return 0
    b = ev(t[2], consts)
    if( b==0 ):
      return 0
    if( a is not None and b is not None ):
      return 1
    return None
  if( k=='lor' ):
    a = ev(t[1], consts)
    if( a is not None and a!=0 ):
      return 1
    b = ev(t[2], consts)
    if( b is not None and b!=0 ):
      return 1
    if( a==0 and b==0 ):
      return 0
    return None
  if( k=='tern' ):
    c = ev(t[1], consts)
    if( c is None ):
      a = ev(t[2], consts)
      b = ev(t[3], consts)
      return a if (a is not None and a==b) else None
    return ev(t[2] if c else t[3], consts)
  return None


def tree_ids( t, out=None ):
  out = out if out is not None else []
  k = t[0]
  if( k=='id' ):
    if( t[1] not in out ):
      out.append(t[1])
  elif( k=='num' ):
    pass
  elif( k=='not' ):
    tree_ids(t[1], out)
  elif( k=='cmp' ):
    tree_ids(t[2], out)
    tree_ids(t[3], out)
  elif( k in ('land', 'lor') ):
    tree_ids(t[1], out)
    tree_ids(t[2], out)
  elif( k=='tern' ):
    tree_ids(t[1], out)
    tree_ids(t[2], out)
    tree_ids(t[3], out)
  else:
    for c in t[1]:
      tree_ids(c, out)
  return out


def deps( t, consts, log=None ):
  """Signals a tree really depends on; branches made dead by constants are skipped.

  log : list that receives (condition tree, value) for every pruned branch
  """
  if( ev(t, consts) is not None ):
    if( log is not None and t[0]!='num' and tree_ids(t) ):
      log.append((t, ev(t, consts)))
    return set()
  k = t[0]
  if( k=='id' ):
    return {t[1]}
  if( k=='num' ):
    return set()
  if( k=='not' ):
    return deps(t[1], consts, log)
  if( k=='cmp' ):
    return deps(t[2], consts, log) | deps(t[3], consts, log)
  if( k in ('land', 'lor') ):
    out = set()
    for c in (t[1], t[2]):
      v = ev(c, consts)
      if( v is None ):
        out |= deps(c, consts, log)
      elif( log is not None and tree_ids(c) ):
        log.append((c, v))
    return out
  if( k=='tern' ):
    c = ev(t[1], consts)
    if( c is not None ):
      if( log is not None ):
        log.append((t[1], c))
      return deps(t[2] if c else t[3], consts, log)
    return deps(t[1], consts, log) | deps(t[2], consts, log) | deps(t[3], consts, log)
  out = set()
  for c in t[1]:
    out |= deps(c, consts, log)
  return out


def tree_text( t ):
  k = t[0]
  if( k=='id' ):
    return t[1]
  if( k=='num' ):
    return str(t[1]) if t[1] is not None else 'x'
  if( k=='not' ):
    return '!' + tree_text(t[1])
  if( k=='cmp' ):
    return '%s%s%s' % (tree_text(t[2]), t[1], tree_text(t[3]))
  if( k=='land' ):
    return '(%s && %s)' % (tree_text(t[1]), tree_text(t[2]))
  if( k=='lor' ):
    return '(%s || %s)' % (tree_text(t[1]), tree_text(t[2]))
  if( k=='tern' ):
    return '%s ? %s : %s' % (tree_text(t[1]), tree_text(t[2]), tree_text(t[3]))
  return 'f(%s)' % ', '.join(tree_text(c) for c in t[1])


#------------------------------------------------------------------------------
# module data
#------------------------------------------------------------------------------
@dataclass
class Assign:
  targets: list
  rhs: tuple
  conds: list = field(default_factory=list)
  line: int = 0
  kind: str = 'cont'          # cont | comb | nb | b
  reset_branch: bool = False  # assigned while the asynchronous control is asserted


@dataclass
class RegInfo:
  name: str
  clock: str = ''
  edge: str = 'rise'          # rise | fall (posedge / negedge)
  asyncs: list = field(default_factory=list)
  assigns: list = field(default_factory=list)
  file: str = ''
  line: int = 0

  def data_deps( self, consts, log=None ):
    """Signals that feed the D input (data + enable conditions), constants applied."""
    out = set()
    for a in self.assigns:
      if( a.reset_branch ):
        continue
      dead = False
      live_conds = []
      for c in a.conds:
        v = ev(c, consts)
        if( v is None ):
          live_conds.append(c)
        else:
          if( log is not None and tree_ids(c) ):
            log.append((c, v))
          if( v==0 ):
            dead = True
            break
      if( dead ):
        continue
      out |= deps(a.rhs, consts, log)
      for c in live_conds:
        out |= deps(c, consts, log)
    out.difference_update(self.asyncs)
    return out


@dataclass
class ModuleGraph:
  name: str
  file: str = ''
  line: int = 0
  regs: OrderedDict = field(default_factory=OrderedDict)    # name -> RegInfo
  comb: OrderedDict = field(default_factory=OrderedDict)    # name -> [Assign]
  messages: list = field(default_factory=list)

  def comb_deps( self, name, consts, log=None ):
    out = set()
    for a in self.comb.get(name, []):
      dead = False
      live = []
      for c in a.conds:
        v = ev(c, consts)
        if( v is None ):
          live.append(c)
        elif( v==0 ):
          dead = True
          break
        elif( log is not None and tree_ids(c) ):
          log.append((c, v))
      if( dead ):
        continue
      out |= deps(a.rhs, consts, log)
      for c in live:
        out |= deps(c, consts, log)
    return out

  def const_value( self, name, consts ):
    """Value of a combinational signal when it is constant (single continuous assign)."""
    items = self.comb.get(name, [])
    if( len(items)!=1 or items[0].conds or items[0].kind!='cont' ):
      return None
    return ev(items[0].rhs, consts)


#------------------------------------------------------------------------------
# parser
#------------------------------------------------------------------------------
class _Scanner:

  def __init__( self, toks, file ):
    self.toks = toks
    self.i = 0
    self.file = file
    self.mg = None

  # ----- token helpers ---------------------------------------------------------------
  def peek( self, k=0 ):
    j = self.i + k
    return self.toks[j] if j<len(self.toks) else None

  def text( self, k=0 ):
    t = self.peek(k)
    return t.text if t is not None else ''

  def take( self ):
    t = self.toks[self.i]
    self.i += 1
    return t

  def accept( self, text ):
    if( self.text()==text ):
      self.i += 1
      return True
    return False

  def skip_balanced( self ):
    """Skip a (...) / [...] / {...} group starting at the current token."""
    pairs = {'(': ')', '[': ']', '{': '}'}
    open_t = self.text()
    if( open_t not in pairs ):
      return
    depth = 0
    while( self.i<len(self.toks) ):
      t = self.take().text
      if( t in pairs ):
        depth += 1
      elif( t in pairs.values() ):
        depth -= 1
        if( depth==0 ):
          return

  def skip_to_semicolon( self ):
    depth = 0
    while( self.i<len(self.toks) ):
      t = self.take().text
      if( t in ('(', '[', '{') ):
        depth += 1
      elif( t in (')', ']', '}') ):
        depth -= 1
      elif( t==';' and depth<=0 ):
        return
      elif( t in ('endmodule', 'end') and depth<=0 ):
        self.i -= 1
        return

  def skip_to( self, word ):
    while( self.i<len(self.toks) and self.text()!=word ):
      if( self.text()=='endmodule' ):
        return
      self.i += 1
    if( self.text()==word ):
      self.i += 1

  # ----- modules -----------------------------------------------------------------------
  def modules( self ):
    out = OrderedDict()
    n = len(self.toks)
    while( self.i<n ):
      t = self.take()
      if( t.text not in ('module', 'macromodule') ):
        continue
      while( self.text() in ('automatic', 'static') ):
        self.i += 1
      name_tok = self.peek()
      if( name_tok is None or name_tok.kind!='id' ):
        continue
      self.i += 1
      mg = ModuleGraph(name_tok.text, name_tok.file, name_tok.line)
      self.mg = mg
      self._header()
      try:
        self._items()
      except (IndexError, RecursionError) as exc:
        mg.messages.append('%s: RTL scan stopped (%s)' % (mg.name, exc.__class__.__name__))
        self.skip_to('endmodule')
      out[mg.name] = mg
    return out

  def _header( self ):
    depth = 0
    while( self.i<len(self.toks) ):
      t = self.take().text
      if( t in ('(', '[', '{') ):
        depth += 1
      elif( t in (')', ']', '}') ):
        depth -= 1
      elif( t==';' and depth==0 ):
        return

  def _items( self ):
    while( self.i<len(self.toks) ):
      t = self.peek()
      w = t.text
      if( w=='endmodule' ):
        self.i += 1
        return
      if( w in ('always_ff', 'always', 'always_comb', 'always_latch') ):
        self.i += 1
        self._always(w, t.line)
      elif( w=='assign' ):
        self.i += 1
        self._assign(t.line)
      elif( w in _NET_TYPES ):
        self._net_decl()
      elif( w in _SKIP_BLOCKS ):
        self.i += 1
        self.skip_to(_SKIP_BLOCKS[w])
      elif( w in ('initial', 'final') ):
        self.i += 1
        self._statement([], [], None)
      elif( w in ('generate', 'endgenerate', 'begin', 'end', 'else', 'genvar') ):
        self.i += 1
        if( w=='genvar' ):
          self.skip_to_semicolon()
        elif( self.text()==':' ):
          self.i += 2
      elif( w in ('if', 'for', 'case') ):
        # generate constructs: skip the header, keep the items inside
        self.i += 1
        if( self.text()=='(' ):
          self.skip_balanced()
        if( w=='case' ):
          self.skip_to('endcase')
      elif( w in ('endcase',) ):
        self.i += 1
      elif( w in ('assert', 'assume', 'cover', 'restrict') ):
        self.i += 1
        self.skip_to_semicolon()
      elif( w in ('`', ';') ):
        self.i += 1
      else:
        self.skip_to_semicolon()

  # ----- declarations / assigns -------------------------------------------------------------
  def _net_decl( self ):
    start = self.i
    self.i += 1
    while( self.text() in ('logic', 'signed', 'unsigned', 'reg', 'bit') or self.text()=='[' ):
      if( self.text()=='[' ):
        self.skip_balanced()
      else:
        self.i += 1
    if( self.text()=='#' ):
      self.i += 1
      if( self.text()=='(' ):
        self.skip_balanced()
      else:
        self.i += 1
    while( self.i<len(self.toks) ):
      t = self.peek()
      if( t.kind!='id' ):
        break
      name = t.text
      line = t.line
      self.i += 1
      while( self.text()=='[' ):
        self.skip_balanced()
      if( self.text()=='=' ):
        self.i += 1
        rhs = self._expr()
        self.mg.comb.setdefault(name, []).append(Assign([name], rhs, [], line, 'cont'))
      if( self.text()==',' ):
        self.i += 1
        continue
      break
    if( self.i==start + 1 or self.text()!=';' ):
      self.skip_to_semicolon()
    else:
      self.i += 1

  def _assign( self, line ):
    if( self.text()=='#' ):
      self.i += 1
      if( self.text()=='(' ):
        self.skip_balanced()
      else:
        self.i += 1
    while( self.i<len(self.toks) ):
      targets = self._lhs()
      if( not self.accept('=') ):
        self.skip_to_semicolon()
        return
      rhs = self._expr()
      for tg in targets:
        self.mg.comb.setdefault(tg, []).append(Assign(targets, rhs, [], line, 'cont'))
      if( self.accept(',') ):
        continue
      break
    if( not self.accept(';') ):
      self.skip_to_semicolon()

  # ----- processes ------------------------------------------------------------------------
  def _always( self, kw, line ):
    events = None
    if( kw in ('always', 'always_ff') ):
      if( self.accept('@') ):
        if( self.accept('*') ):
          events = []
        elif( self.text()=='(' ):
          events = self._events()
      else:
        events = []
    if( events is None ):
      events = []
    edged = [(e, s) for e, s in events if e in ('posedge', 'negedge')]
    out = []
    first_if = []
    self._statement([], out, first_if)
    if( edged and kw!='always_comb' ):
      self._clocked(edged, out, first_if, line)
    else:
      for a in out:
        a.kind = 'comb'
        for tg in a.targets:
          self.mg.comb.setdefault(tg, []).append(a)

  def _events( self ):
    self.i += 1
    events = []
    edge = ''
    depth = 0
    while( self.i<len(self.toks) ):
      t = self.take()
      w = t.text
      if( w=='(' ):
        depth += 1
        continue
      if( w==')' ):
        if( depth==0 ):
          break
        depth -= 1
        continue
      if( w in ('posedge', 'negedge', 'edge') ):
        edge = w
      elif( w in ('or', ',') ):
        edge = ''
      elif( t.kind=='id' ):
        events.append((edge, w))
        edge = ''
      elif( w=='*' ):
        pass
    return events

  def _clocked( self, edged, assigns, first_if, line ):
    names = [s for _, s in edged]
    asyncs = []
    if( len(edged)>1 ):
      tested = tree_ids(first_if[0][0]) if first_if else []
      asyncs = [s for s in names if s in tested]
      if( not asyncs ):
        asyncs = [s for s in names if _RST_NAME.search(s)]
      if( len(asyncs)==len(names) ):
        asyncs = asyncs[1:]
    clocks = [(e, s) for e, s in edged if s not in asyncs]
    edge, clk = clocks[0] if clocks else edged[0]
    reset_cond = first_if[0][0] if (first_if and asyncs) else None
    for a in assigns:
      a.kind = 'nb' if a.kind=='nb' else 'b'
      if( reset_cond is not None and a.conds and a.conds[0] is reset_cond ):
        a.reset_branch = True
      elif( reset_cond is not None and a.conds and a.conds[0][0]=='not' and a.conds[0][1] is reset_cond ):
        a.conds = a.conds[1:]
      for tg in a.targets:
        reg = self.mg.regs.get(tg)
        if( reg is None ):
          reg = RegInfo(tg, clk, 'fall' if edge=='negedge' else 'rise', list(asyncs), [], self.file, a.line or line)
          self.mg.regs[tg] = reg
        reg.assigns.append(a)

  # ----- statements -------------------------------------------------------------------------
  def _statement( self, conds, out, first_if ):
    """Parse one statement; assignments go to out with their condition stack."""
    if( self.i>=len(self.toks) ):
      return
    t = self.peek()
    w = t.text
    while( w in ('unique', 'priority', 'unique0') ):
      self.i += 1
      t = self.peek()
      w = t.text
    if( w=='begin' ):
      self.i += 1
      if( self.text()==':' ):
        self.i += 2
      while( self.i<len(self.toks) and self.text() not in ('end', 'endmodule') ):
        before = self.i
        self._statement(conds, out, first_if)
        if( self.i==before ):
          self.i += 1
      if( self.accept('end') and self.text()==':' ):
        self.i += 2
      return
    if( w=='fork' ):
      self.i += 1
      while( self.i<len(self.toks) and self.text() not in ('join', 'join_any', 'join_none', 'endmodule') ):
        before = self.i
        self._statement(conds, out, first_if)
        if( self.i==before ):
          self.i += 1
      self.i += 1
      return
    if( w=='if' ):
      self.i += 1
      cond = self._paren_expr()
      if( first_if is not None and not first_if and not conds ):
        first_if.append((cond,))
      self._statement(conds + [cond], out, None if first_if is None else ['taken'])
      if( self.accept('else') ):
        self._statement(conds + [('not', cond)], out, None if first_if is None else ['taken'])
      return
    if( w in ('case', 'casez', 'casex', 'randcase') ):
      self.i += 1
      sel = self._paren_expr() if self.text()=='(' else ('num', None)
      if( self.text() in ('inside', 'matches') ):
        self.i += 1
      while( self.i<len(self.toks) and self.text() not in ('endcase', 'endmodule') ):
        if( self.accept('default') ):
          self.accept(':')
          self._statement(conds + [('op', [sel])], out, None if first_if is None else ['taken'])
          continue
        items = []
        while( self.i<len(self.toks) ):
          items.append(self._expr())
          if( not self.accept(',') ):
            break
        if( not self.accept(':') ):
          self.skip_to_semicolon()
          continue
        cond = None
        for it in items:
          c = ('cmp', '==', sel, it)
          cond = c if cond is None else ('lor', cond, c)
        self._statement(conds + [cond if cond is not None else ('op', [sel])], out,
                        None if first_if is None else ['taken'])
      self.accept('endcase')
      return
    if( w in ('for', 'while', 'repeat', 'foreach') ):
      self.i += 1
      hdr = []
      if( self.text()=='(' ):
        start = self.i
        self.skip_balanced()
        for tk in self.toks[start:self.i]:
          if( tk.kind=='id' ):
            hdr.append(('id', tk.text))
      extra = [('op', hdr)] if (hdr and w!='for') else []
      self._statement(conds + extra, out, None if first_if is None else ['taken'])
      return
    if( w in ('forever', 'do') ):
      self.i += 1
      self._statement(conds, out, None if first_if is None else ['taken'])
      if( w=='do' and self.accept('while') ):
        self.skip_to_semicolon()
      return
    if( w=='@' or w=='#' ):
      self.i += 1
      if( self.text()=='(' ):
        self.skip_balanced()
      else:
        self.i += 1
      if( self.text()!=';' ):
        self._statement(conds, out, first_if)
      else:
        self.i += 1
      return
    if( w in ('wait',) ):
      self.i += 1
      if( self.text()=='(' ):
        self.skip_balanced()
      self._statement(conds, out, first_if)
      return
    if( w==';' ):
      self.i += 1
      return
    if( t.kind in ('sys',) or w in ('disable', 'return', 'break', 'continue', 'assert', 'assume', 'cover',
                                     'force', 'release', 'deassign', '->', 'void') ):
      self.skip_to_semicolon()
      return
    if( w in ('logic', 'reg', 'bit', 'int', 'integer', 'automatic', 'var') ):
      self.skip_to_semicolon()
      return
    if( t.kind=='id' or w=='{' ):
      start = self.i
      targets = self._lhs()
      op = self.text()
      if( op in ('<=', '=') ):
        self.i += 1
        if( self.text()=='#' ):
          self.i += 1
          if( self.text()=='(' ):
            self.skip_balanced()
          else:
            self.i += 1
        rhs = self._expr()
        self.accept(';')
        out.append(Assign(targets, rhs, list(conds), t.line, 'nb' if op=='<=' else 'b'))
        return
      compound = op in ('+', '-', '|', '&', '^', '*', '/', '%', '<<', '>>') and self.text(1)=='='
      if( compound or (op in ('+', '-') and self.text(1)==op) ):
        self.i += 2
        rhs = ('op', [('id', x) for x in targets] + ([self._expr()] if compound else []))
        self.accept(';')
        out.append(Assign(targets, rhs, list(conds), t.line, 'b'))
        return
      self.i = start
      self.skip_to_semicolon()
      return
    self.skip_to_semicolon()

  # ----- expressions -------------------------------------------------------------------------
  def _paren_expr( self ):
    if( not self.accept('(') ):
      return self._expr()
    e = self._expr()
    while( self.i<len(self.toks) and self.text()!=')' ):
      self.i += 1
    self.accept(')')
    return e

  def _lhs( self ):
    if( self.text()=='{' ):
      self.i += 1
      out = []
      while( self.i<len(self.toks) and self.text()!='}' ):
        if( self.text()==',' ):
          self.i += 1
          continue
        out.extend(self._lhs())
      self.accept('}')
      return out
    t = self.take()
    name = t.text
    while( self.text() in ('[', '.') ):
      if( self.text()=='[' ):
        self.skip_balanced()
      else:
        self.i += 2
    return [name]

  def _expr( self ):
    c = self._binary(1)
    if( self.accept('?') ):
      a = self._expr()
      self.accept(':')
      b = self._expr()
      return ('tern', c, a, b)
    return c

  def _binary( self, min_prec ):
    left = self._unary()
    while( True ):
      op = self.text()
      if( op=='~' and self.text(1)=='^' ):
        op = '~^'
      prec = _BINOPS.get(op)
      if( prec is None or prec<min_prec ):
        return left
      self.i += 2 if op=='~^' else 1
      if( op=='inside' ):
        right = ('op', [])
        if( self.text()=='{' ):
          start = self.i
          self.skip_balanced()
          right = ('op', [('id', tk.text) for tk in self.toks[start:self.i] if tk.kind=='id'])
        left = ('op', [left, right])
        continue
      right = self._binary(prec + 1)
      if( op in ('==', '!=', '===', '!==', '==?', '!=?') ):
        left = ('cmp', op, left, right)
      elif( op=='&&' ):
        left = ('land', left, right)
      elif( op=='||' ):
        left = ('lor', left, right)
      else:
        left = ('op', [left, right])

  def _unary( self ):
    w = self.text()
    if( w in ('~',) and self.text(1) in ('&', '|', '^') ):
      self.i += 2
      return ('op', [self._unary()])
    if( w in _UNARY ):
      self.i += 1
      inner = self._unary()
      if( w in ('!', '~') ):
        return ('not', inner)
      return ('op', [inner])
    return self._primary()

  def _primary( self ):
    t = self.peek()
    if( t is None ):
      return ('num', None)
    w = t.text
    if( w=='(' ):
      self.i += 1
      e = self._expr()
      if( self.text()==':' ):
        # min:typ:max
        while( self.i<len(self.toks) and self.text()!=')' ):
          self.i += 1
      self.accept(')')
      return self._selects(e)
    if( w=='{' ):
      self.i += 1
      items = []
      while( self.i<len(self.toks) and self.text()!='}' ):
        if( self.text()==',' ):
          self.i += 1
          continue
        before = self.i
        e = self._expr()
        if( self.text()=='{' ):
          # replication {N{...}}
          self.i += 1
          inner = []
          while( self.i<len(self.toks) and self.text()!='}' ):
            if( self.text()==',' ):
              self.i += 1
              continue
            inner.append(self._expr())
          self.accept('}')
          items.append(('op', inner))
        else:
          items.append(e)
        if( self.i==before ):
          self.i += 1
      self.accept('}')
      return self._selects(('op', items))
    if( t.kind=='num' ):
      self.i += 1
      if( self.text()=="'" and self.text(1)=='(' ):
        self.i += 1
        return self._primary()
      return ('num', verilog_number(w))
    if( t.kind=='str' ):
      self.i += 1
      return ('num', None)
    if( t.kind=='sys' or (t.kind=='id' and self.text(1)=='(' and w not in ('posedge', 'negedge')) ):
      self.i += 1
      args = []
      if( self.text()=='(' ):
        self.i += 1
        while( self.i<len(self.toks) and self.text()!=')' ):
          if( self.text()==',' ):
            self.i += 1
            continue
          before = self.i
          args.append(self._expr())
          if( self.i==before ):
            self.i += 1
        self.accept(')')
      if( t.kind=='sys' and w in ('$signed', '$unsigned') and len(args)==1 ):
        return args[0]
      if( t.kind=='sys' and w in ('$bits', '$clog2', '$size', '$high', '$low', '$left', '$right') ):
        return ('num', None)
      return ('op', args)
    if( t.kind=='id' ):
      self.i += 1
      name = w
      if( self.text()=='::' ):
        self.i += 2
        return ('num', None)
      if( self.text()=="'" and self.text(1)=='(' ):
        # type'(expr) cast
        self.i += 1
        return self._primary()
      while( self.text()=='.' and self.peek(1) is not None and self.peek(1).kind=='id' ):
        self.i += 2
      return self._selects(('id', name))
    if( w=="'" and self.text(1) in ('{',) ):
      self.i += 1
      return self._primary()
    self.i += 1
    return ('num', None)

  def _selects( self, base ):
    idx = []
    while( self.text()=='[' ):
      self.i += 1
      while( self.i<len(self.toks) and self.text()!=']' ):
        if( self.text() in (':', '+:', '-:') ):
          self.i += 1
          continue
        before = self.i
        idx.append(self._expr())
        if( self.i==before ):
          self.i += 1
      self.accept(']')
    if( not idx ):
      return base
    if( all(x[0]=='num' for x in idx) ):
      return base
    return ('op', [base] + idx)


def scan_modules( files, defines=None, incdirs=None ):
  """{module name: ModuleGraph} for all modules defined in the files."""
  out = OrderedDict()
  messages = []
  pre = Preprocessor(defines, incdirs)
  for f in files:
    if( not os.path.isfile(f) ):
      continue
    try:
      toks = pre.tokenize_file(f)
    except OSError as exc:
      messages.append('cannot read %s: %s' % (f, exc))
      continue
    sc = _Scanner(toks, f)
    for name, mg in sc.modules().items():
      out.setdefault(name, mg)
      messages.extend(mg.messages)
  return out, messages


#------------------------------------------------------------------------------
# hierarchical graph
#------------------------------------------------------------------------------
def join( path, name ):
  return '%s/%s' % (path, name) if path else name


def split_node( node ):
  if( '/' in node ):
    p, n = node.rsplit('/', 1)
    return p, n
  return '', node


@dataclass
class Register:
  """One inferred register (a cell named <var>_reg in SDC terms)."""
  key: str                 # u_core/rx_q  (the variable)
  inst: str                # u_core
  info: RegInfo = None
  width: int = 1

  @property
  def cell( self ):
    return self.key + '_reg'

  @property
  def clock_node( self ):
    return join(self.inst, self.info.clock)


class TimingGraph:
  """Signals of the whole hierarchy joined through the port connections."""

  def __init__( self, design, modules ):
    self.design = design
    self.modules = modules
    self.regs = OrderedDict()        # node -> Register
    self.inst_module = {}            # inst path -> ModuleGraph or None
    self.port_edges = {}             # node -> set(nodes) structural fanin (port connections)
    self.top_inputs = []
    self.top_outputs = []
    self.top_inouts = []
    self.tie_consts = {}             # node -> value (port tied to a constant in the instantiation)
    self.widths = {}
    self.missing = []                # modules without a definition found by the scanner
    self._build()

  def _build( self ):
    d = self.design
    for node in d.top.walk():
      mg = self.modules.get(node.module)
      self.inst_module[node.path] = mg
      if( mg is None and not node.black_box ):
        self.missing.append(node.module)
      for net, w in node.nets.items():
        self.widths[join(node.path, net)] = w
      for p in node.ports:
        self.widths[join(node.path, p.name)] = p.width
      if( mg is not None ):
        for name, info in mg.regs.items():
          key = join(node.path, name)
          self.regs[key] = Register(key, node.path, info, self.widths.get(key) or node.nets.get(name) or 1)
      for child in node.children:
        for p in child.ports:
          conn = child.conns.get(p.name)
          if( conn is None ):
            continue
          cn = join(child.path, p.name)
          if( conn.const ):
            v = verilog_number(conn.text.strip()) if conn.text else None
            if( v is not None ):
              self.tie_consts[cn] = v
            continue
          for n in conn.nets:
            pn = join(node.path, n)
            if( p.direction in ('in', '?', 'iface') ):
              self.port_edges.setdefault(cn, set()).add(pn)
            elif( p.direction=='out' ):
              self.port_edges.setdefault(pn, set()).add(cn)
            else:
              self.port_edges.setdefault(cn, set()).add(pn)
              self.port_edges.setdefault(pn, set()).add(cn)
      for a, b in node.aliases:
        if( mg is not None and (a in mg.comb or b in mg.comb or a in mg.regs) ):
          continue
        self.port_edges.setdefault(join(node.path, a), set()).add(join(node.path, b))
    for p in d.top.ports:
      if( p.direction=='in' ):
        self.top_inputs.append(p.name)
      elif( p.direction=='out' ):
        self.top_outputs.append(p.name)
      else:
        self.top_inouts.append(p.name)

  # ----- constants ------------------------------------------------------------------------
  def local_consts( self, consts, inst ):
    pre = inst + '/' if inst else ''
    out = {}
    for node, v in consts.items():
      if( inst ):
        if( node.startswith(pre) and '/' not in node[len(pre):] ):
          out[node[len(pre):]] = v
      elif( '/' not in node ):
        out[node] = v
    return out

  def propagate_consts( self, seeds ):
    """Constant propagation from case analysis seeds {node: value} and tie-offs.

    Returns {node: (value, origin)} where origin is the seed node it came from.
    Constants cross port connections and continuous assigns, not registers.
    """
    vals = {}
    for n, v in self.tie_consts.items():
      vals[n] = (v, 'tie:' + n)
    for n, v in seeds.items():
      vals[n] = (v, n)
    fanout = {}
    for dst, srcs in self.port_edges.items():
      for s in srcs:
        fanout.setdefault(s, set()).add(dst)
    by_inst = {}
    for path, mg in self.inst_module.items():
      if( mg is None ):
        continue
      for name, items in mg.comb.items():
        for a in items:
          for idn in tree_ids(a.rhs):
            by_inst.setdefault(join(path, idn), set()).add((path, name))
    work = deque(vals.keys())
    guard = 0
    while( work and guard<200000 ):
      guard += 1
      n = work.popleft()
      v, origin = vals[n]
      for dst in fanout.get(n, ()):
        if( dst not in vals and len(self.port_edges.get(dst, ()))==1 ):
          vals[dst] = (v, origin)
          work.append(dst)
      for path, name in by_inst.get(n, ()):
        tgt = join(path, name)
        if( tgt in vals or tgt in self.regs ):
          continue
        mg = self.inst_module[path]
        local = {k: val[0] for k, val in self._local_vals(vals, path).items()}
        cv = mg.const_value(name, local)
        if( cv is not None ):
          vals[tgt] = (cv, origin)
          work.append(tgt)
    return vals

  def _local_vals( self, vals, inst ):
    pre = inst + '/' if inst else ''
    out = {}
    for node, v in vals.items():
      if( inst ):
        if( node.startswith(pre) and '/' not in node[len(pre):] ):
          out[node[len(pre):]] = v
      elif( '/' not in node ):
        out[node] = v
    return out

  # ----- fanin -------------------------------------------------------------------------------
  def build_fanin( self, consts=None ):
    """{node: set(nodes)} combinational + structural fanin, and data fanin of registers.

    consts : {node: value}; dead branches are pruned.  Returns (fanin, reg_fanin, prune_log)
    prune_log : list of (inst, condition text, value, line, ids)
    """
    consts = consts or {}
    fanin = {}
    reg_fanin = {}
    prune = []
    for dst, srcs in self.port_edges.items():
      fanin.setdefault(dst, set()).update(srcs)
    for path, mg in self.inst_module.items():
      if( mg is None ):
        continue
      local = self.local_consts(consts, path)
      for name in mg.comb:
        log = []
        ds = mg.comb_deps(name, local, log)
        fanin.setdefault(join(path, name), set()).update(join(path, x) for x in ds)
        for cond, v in log:
          prune.append((path, tree_text(cond), v, mg.comb[name][0].line, tree_ids(cond)))
      for name, info in mg.regs.items():
        log = []
        ds = info.data_deps(local, log)
        reg_fanin[join(path, name)] = set(join(path, x) for x in ds)
        for cond, v in log:
          prune.append((path, tree_text(cond), v, info.line, tree_ids(cond)))
    for n in consts:
      fanin[n] = set()
    return fanin, reg_fanin, prune

  def async_fanin( self, key ):
    reg = self.regs[key]
    return set(join(reg.inst, a) for a in reg.info.asyncs)
