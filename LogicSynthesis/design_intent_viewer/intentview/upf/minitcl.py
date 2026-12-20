"""MiniTcl : a small pure-Python Tcl interpreter for evaluating UPF files.

UPF (IEEE 1801) is a Tcl extension, and real UPF files use Tcl variables,
loops, procs and ``[file join ...]`` style command substitution.  When no
real Tcl interpreter is available (no ``tkinter`` and no ``tclsh``), this
module evaluates the commonly used subset of Tcl 8.6:

* full word parsing : braces, quotes, ``$var``/``${var}``/``$arr(idx)``,
  ``[cmd]`` substitution, backslash sequences, ``{*}`` expansion, comments
* control flow : if/elseif/else, foreach, for, while, switch, break,
  continue, proc, return, catch, error, eval, uplevel, upvar, global
* data : set, unset, incr, append, lappend, list, llength, lindex, lrange,
  lsearch, lsort, lassign, linsert, lreplace, lreverse, concat, join, split,
  string, format, regexp, regsub, dict, array, expr, subst
* environment : file (join/dirname/tail/exists/normalize/...), info, puts,
  source, $env(NAME)

Every command that is not built in is passed to ``command_hook`` which the
UPF layer uses to record UPF commands.
"""

import fnmatch
import math
import os
import re
import time

from .tcllist import backslash_subst, find_close_brace, join_tcl_list, split_tcl_list

_WS = ' \t\r\f\v'
_VARNAME_RE = re.compile(r'(?:::)?[A-Za-z0-9_]+(?:::[A-Za-z0-9_]+)*')
_BSNL_RE = re.compile(r'\\\n[ \t]*')


class TclError( Exception ):
  """Tcl level error (message as in Tcl)."""


class TclControl( Exception ):
  """Base of return / break / continue / exit."""


class TclReturn( TclControl ):

  def __init__( self, value='', code=0 ):
    super().__init__(value)
    self.value = value
    self.code = code


class TclBreak( TclControl ):
  pass


class TclContinue( TclControl ):
  pass


class TclExit( TclControl ):
  pass


class Word( str ):
  """String that remembers the source line where it starts."""

  def __new__( cls, value, line=0 ):
    obj = str.__new__(cls, value)
    obj.line = line
    return obj


class Frame:

  def __init__( self, level ):
    self.vars = {}
    self.links = {}
    self.level = level


def _strip_bsnl( text ):
  return _BSNL_RE.sub(' ', text)


def _to_number( value ):
  """Convert a Tcl value to int/float, or return None."""
  if( isinstance(value, bool) ):
    return int(value)
  if( isinstance(value, (int, float)) ):
    return value
  s = str(value).strip()
  if( s=='' ):
    return None
  try:
    sl = s.lower()
    is_hex = sl.startswith('0x') or sl.startswith('-0x') or sl.startswith('+0x')
    if( is_hex ):
      return int(s, 16)
    if( sl.startswith('0b') ):
      return int(s, 2)
    if( sl.startswith('0o') ):
      return int(s, 8)
    return int(s, 10)
  except ValueError:
    pass
  try:
    return float(s)
  except ValueError:
    return None


def _to_bool( value ):
  num = _to_number(value)
  if( num is not None ):
    return num!=0
  s = str(value).strip().lower()
  if( s in ('true', 'yes', 'on', 'y', 't') ):
    return True
  if( s in ('false', 'no', 'off', 'n', 'f') ):
    return False
  raise TclError('expected boolean value but got "%s"' % value)


def _fmt_value( value ):
  if( isinstance(value, bool) ):
    return '1' if value else '0'
  if( isinstance(value, float) ):
    if( value==int(value) and abs(value)<1e16 ):
      return '%d.0' % int(value)
    return repr(value)
  return str(value)


def _list_index( items, spec ):
  """Resolve a Tcl list index (0, end, end-1, 2+1)."""
  s = str(spec).strip()
  n = len(items)
  if( s.startswith('end') ):
    rest = s[3:]
    off = 0
    if( rest ):
      off = int(eval_simple_arith(rest))
    return n - 1 + off
  if( '+' in s[1:] or '-' in s[1:] ):
    return int(eval_simple_arith(s))
  return int(s)


def eval_simple_arith( text ):
  total = 0
  for m in re.finditer(r'([+-]?)\s*(\d+)', text):
    v = int(m.group(2))
    if( m.group(1)=='-' ):
      total -= v
    else:
      total += v
  return total


#------------------------------------------------------------------------------
# expr
#------------------------------------------------------------------------------
_BINARY_PREC = {
  '||': 1, '&&': 2, '|': 3, '^': 4, '&': 5,
  'in': 6, 'ni': 6, 'eq': 7, 'ne': 7, '==': 8, '!=': 8,
  '<': 9, '>': 9, '<=': 9, '>=': 9, '<<': 10, '>>': 10,
  '+': 11, '-': 11, '*': 12, '/': 12, '%': 12, '**': 14,
}
_OPS = ['**', '<<', '>>', '<=', '>=', '==', '!=', '&&', '||', '?', ':', '+', '-', '*', '/', '%',
        '<', '>', '&', '|', '^', '!', '~', '(', ')', ',']
_FUNCS = {
  'abs': abs, 'ceil': math.ceil, 'floor': math.floor, 'exp': math.exp, 'log': math.log,
  'log10': math.log10, 'sqrt': math.sqrt, 'sin': math.sin, 'cos': math.cos, 'tan': math.tan,
  'pow': math.pow, 'hypot': math.hypot, 'fmod': math.fmod, 'round': lambda x: int(math.floor(x + 0.5)),
  'int': lambda x: int(x), 'wide': lambda x: int(x), 'entier': lambda x: int(x),
  'double': lambda x: float(x), 'max': max, 'min': min, 'isqrt': lambda x: math.isqrt(int(x)),
  'bool': lambda x: 1 if x else 0,
}


class _ExprParser:
  """Pratt parser for Tcl expr; leaves are evaluated lazily."""

  def __init__( self, interp, text, line ):
    self.interp = interp
    self.text = text
    self.line = line
    self.toks = self._tokenize(text)
    self.pos = 0

  def _tokenize( self, s ):
    toks = []
    i = 0
    n = len(s)
    while( i<n ):
      c = s[i]
      if( c in ' \t\r\n\f\v' ):
        i += 1
        continue
      if( c=='\\' and i+1<n and s[i + 1]=='\n' ):
        i += 2
        continue
      if( c=='$' ):
        value, j = self.interp._parse_var_ref(s, i, self.line)
        toks.append(('val', value))
        i = j
        continue
      if( c=='[' ):
        end = self.interp._find_close_bracket(s, i)
        toks.append(('cmd', s[i + 1:end]))
        i = end + 1
        continue
      if( c=='{' ):
        end = find_close_brace(s, i)
        if( end<0 ):
          raise TclError('missing close-brace in expression')
        toks.append(('val', s[i + 1:end]))
        i = end + 1
        continue
      if( c=='"' ):
        value, j, _ = self.interp._subst(s, i + 1, '"', self.line)
        toks.append(('val', value))
        i = j + 1
        continue
      m = re.match(r'(0[xX][0-9a-fA-F]+|0[bB][01]+|\d+\.\d*(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?|\d+(?:[eE][+-]?\d+)?)', s[i:])
      if( m ):
        toks.append(('num', _to_number(m.group(1))))
        i += len(m.group(1))
        continue
      m = re.match(r'[A-Za-z_][A-Za-z0-9_:]*', s[i:])
      if( m ):
        word = m.group(0)
        j = i + len(word)
        if( word in ('eq', 'ne', 'in', 'ni') ):
          toks.append(('op', word))
        elif( j<n and s[j]=='(' ):
          toks.append(('func', word))
        else:
          toks.append(('val', word))
        i = j
        continue
      matched = False
      for op in _OPS:
        if( s.startswith(op, i) ):
          toks.append(('op', op))
          i += len(op)
          matched = True
          break
      if( not matched ):
        raise TclError('invalid character "%s" in expression "%s"' % (c, s))
    return toks

  def peek( self ):
    if( self.pos<len(self.toks) ):
      return self.toks[self.pos]
    return (None, None)

  def take( self ):
    tok = self.peek()
    self.pos += 1
    return tok

  def parse( self ):
    node = self.parse_ternary()
    if( self.pos<len(self.toks) ):
      raise TclError('syntax error in expression "%s"' % self.text)
    return node

  def parse_ternary( self ):
    cond = self.parse_binary(1)
    kind, val = self.peek()
    if( kind=='op' and val=='?' ):
      self.take()
      a = self.parse_ternary()
      kind2, val2 = self.take()
      if( kind2!='op' or val2!=':' ):
        raise TclError('missing ":" in ternary expression')
      b = self.parse_ternary()
      return ('?:', cond, a, b)
    return cond

  def parse_binary( self, min_prec ):
    left = self.parse_unary()
    while( True ):
      kind, op = self.peek()
      if( kind!='op' or op not in _BINARY_PREC ):
        break
      prec = _BINARY_PREC[op]
      if( prec<min_prec ):
        break
      self.take()
      if( op=='**' ):
        right = self.parse_binary(prec)
      else:
        right = self.parse_binary(prec + 1)
      left = ('bin', op, left, right)
    return left

  def parse_unary( self ):
    kind, val = self.peek()
    if( kind=='op' and val in ('-', '+', '!', '~') ):
      self.take()
      operand = self.parse_unary()
      return ('un', val, operand)
    return self.parse_power()

  def parse_power( self ):
    base = self.parse_primary()
    kind, val = self.peek()
    if( kind=='op' and val=='**' ):
      self.take()
      exp = self.parse_unary()
      return ('bin', '**', base, exp)
    return base

  def parse_primary( self ):
    kind, val = self.take()
    if( kind=='num' ):
      return ('lit', val)
    if( kind=='val' ):
      return ('lit', val)
    if( kind=='cmd' ):
      return ('cmd', val)
    if( kind=='func' ):
      self.take()
      args = []
      k2, v2 = self.peek()
      if( not (k2=='op' and v2==')') ):
        while( True ):
          args.append(self.parse_ternary())
          k3, v3 = self.take()
          if( k3=='op' and v3==')' ):
            break
          if( not (k3=='op' and v3==',') ):
            raise TclError('bad argument list in function "%s"' % val)
      else:
        self.take()
      return ('func', val, args)
    if( kind=='op' and val=='(' ):
      node = self.parse_ternary()
      k2, v2 = self.take()
      if( not (k2=='op' and v2==')') ):
        raise TclError('missing ")" in expression')
      return node
    raise TclError('syntax error in expression "%s"' % self.text)

  def evaluate( self, node ):
    t = node[0]
    if( t=='lit' ):
      return node[1]
    if( t=='cmd' ):
      return self.interp.eval(node[1], self.line)
    if( t=='un' ):
      v = self.evaluate(node[2])
      op = node[1]
      if( op=='!' ):
        return 0 if _to_bool(v) else 1
      num = _to_number(v)
      if( num is None ):
        raise TclError('can\'t use non-numeric string "%s" as operand of "%s"' % (v, op))
      if( op=='-' ):
        return -num
      if( op=='~' ):
        return ~int(num)
      return num
    if( t=='?:' ):
      if( _to_bool(self.evaluate(node[1])) ):
        return self.evaluate(node[2])
      return self.evaluate(node[3])
    if( t=='func' ):
      name = node[1]
      args = [self.evaluate(a) for a in node[2]]
      if( name not in _FUNCS ):
        raise TclError('unknown math function "%s"' % name)
      nums = [_to_number(a) for a in args]
      return _FUNCS[name](*nums)
    if( t=='bin' ):
      op = node[1]
      if( op=='&&' ):
        if( not _to_bool(self.evaluate(node[2])) ):
          return 0
        return 1 if _to_bool(self.evaluate(node[3])) else 0
      if( op=='||' ):
        if( _to_bool(self.evaluate(node[2])) ):
          return 1
        return 1 if _to_bool(self.evaluate(node[3])) else 0
      a = self.evaluate(node[2])
      b = self.evaluate(node[3])
      return self._binop(op, a, b)
    raise TclError('bad expression node')

  def _binop( self, op, a, b ):
    if( op=='eq' ):
      return 1 if str(a)==str(b) else 0
    if( op=='ne' ):
      return 1 if str(a)!=str(b) else 0
    if( op=='in' ):
      return 1 if str(a) in split_tcl_list(str(b)) else 0
    if( op=='ni' ):
      return 0 if str(a) in split_tcl_list(str(b)) else 1
    na = _to_number(a)
    nb = _to_number(b)
    is_cmp = op in ('==', '!=', '<', '>', '<=', '>=')
    if( is_cmp and (na is None or nb is None) ):
      sa = str(a)
      sb = str(b)
      table = {'==': sa==sb, '!=': sa!=sb, '<': sa<sb, '>': sa>sb, '<=': sa<=sb, '>=': sa>=sb}
      return 1 if table[op] else 0
    if( na is None or nb is None ):
      raise TclError('can\'t use non-numeric string as operand of "%s"' % op)
    if( op=='+' ):
      return na + nb
    if( op=='-' ):
      return na - nb
    if( op=='*' ):
      return na * nb
    if( op=='/' ):
      if( nb==0 ):
        raise TclError('divide by zero')
      if( isinstance(na, int) and isinstance(nb, int) ):
        return na // nb
      return na / nb
    if( op=='%' ):
      return int(na) % int(nb)
    if( op=='**' ):
      return na ** nb
    if( op=='<<' ):
      return int(na) << int(nb)
    if( op=='>>' ):
      return int(na) >> int(nb)
    if( op=='&' ):
      return int(na) & int(nb)
    if( op=='|' ):
      return int(na) | int(nb)
    if( op=='^' ):
      return int(na) ^ int(nb)
    table = {'==': na==nb, '!=': na!=nb, '<': na<nb, '>': na>nb, '<=': na<=nb, '>=': na>=nb}
    return 1 if table[op] else 0


#------------------------------------------------------------------------------
# interpreter
#------------------------------------------------------------------------------
class MiniTcl:
  """Small Tcl interpreter.

  command_hook(name, args, file, line) -> str | None
      called for commands that are not Tcl built-ins; None means "unknown".
  puts_hook(text) : receives text written with puts to stdout/stderr.
  path_resolver(path) -> str : resolves relative paths for source.
  """

  def __init__( self, command_hook=None, puts_hook=None, path_resolver=None ):
    self.global_frame = Frame(0)
    self.global_frame.vars['env'] = dict(os.environ)
    self.global_frame.vars['tcl_version'] = '8.6'
    self.global_frame.vars['tcl_platform'] = {'os': os.name, 'platform': 'unix' if os.name=='posix' else os.name}
    self.frame = self.global_frame
    self.frame_stack = [self.global_frame]
    self.procs = {}
    self.proc_files = {}
    self.script_stack = []
    self.file_stack = []           # file of the code being evaluated (sourced file or a proc body's file)
    self.cur_line = 0
    self.command_hook = command_hook
    self.puts_hook = puts_hook
    self.path_resolver = path_resolver
    self.renamed = {}
    self.builtins = {}
    for name in dir(self):
      if( name.startswith('_cmd_') ):
        self.builtins[name[5:]] = getattr(self, name)

  # ----- script / file evaluation -----------------------------------------
  @property
  def current_script( self ):
    if( self.script_stack ):
      return self.script_stack[-1]
    return ''

  @property
  def current_frame_file( self ):
    """File of the command being evaluated, like info frame: a proc body reports the file it was defined in."""
    if( self.file_stack ):
      return self.file_stack[-1]
    return self.current_script

  def eval_file( self, path ):
    with open(path, 'r', encoding='utf-8', errors='replace') as fh:
      text = fh.read()
    self.script_stack.append(path)
    self.file_stack.append(path)
    try:
      return self.eval(text, 1)
    except TclReturn as ret:
      return ret.value
    finally:
      self.script_stack.pop()
      self.file_stack.pop()

  def eval( self, script, line=1 ):
    result = ''
    pos = 0
    cur = line if line else 1
    n = len(script)
    while( pos<n ):
      words, pos, cmd_line, cur = self._parse_command(script, pos, cur)
      if( words ):
        result = self._invoke(words, cmd_line)
    return result

  # ----- parsing ------------------------------------------------------------
  def _parse_command( self, s, pos, line ):
    n = len(s)
    while( pos<n ):
      c = s[pos]
      if( c=='\n' ):
        line += 1
        pos += 1
      elif( c in _WS or c==';' ):
        pos += 1
      elif( c=='\\' and pos+1<n and s[pos + 1]=='\n' ):
        line += 1
        pos += 2
      else:
        break
    if( pos>=n ):
      return [], pos, line, line
    if( s[pos]=='#' ):
      while( pos<n and s[pos]!='\n' ):
        if( s[pos]=='\\' and pos+1<n ):
          if( s[pos + 1]=='\n' ):
            line += 1
          pos += 2
          continue
        pos += 1
      return [], pos, line, line
    cmd_line = line
    words = []
    while( pos<n ):
      while( pos<n and s[pos] in _WS ):
        pos += 1
      if( pos+1<n and s[pos]=='\\' and s[pos + 1]=='\n' ):
        line += 1
        pos += 2
        continue
      if( pos>=n or s[pos] in '\n;' ):
        break
      expand = False
      is_expand = s.startswith('{*}', pos) and pos+3<n and s[pos + 3] not in ' \t\r\n;'
      if( is_expand ):
        expand = True
        pos += 3
      word, pos, line = self._parse_word(s, pos, line)
      if( expand ):
        words.extend(Word(x, word.line) for x in split_tcl_list(_strip_bsnl(word)))
      else:
        words.append(word)
    return words, pos, cmd_line, line

  def _parse_word( self, s, pos, line ):
    n = len(s)
    c = s[pos]
    if( c=='{' ):
      end = find_close_brace(s, pos)
      if( end<0 ):
        raise TclError('missing close-brace (line %d)' % line)
      content = s[pos + 1:end]
      word = Word(content, line)
      line += content.count('\n')
      pos = end + 1
      if( pos<n and s[pos] not in ' \t\r\n;' ):
        raise TclError('extra characters after close-brace (line %d)' % line)
      return word, pos, line
    if( c=='"' ):
      start = line
      value, pos, line = self._subst(s, pos + 1, '"', line)
      pos += 1
      if( pos<n and s[pos] not in ' \t\r\n;' ):
        raise TclError('extra characters after close-quote (line %d)' % line)
      return Word(value, start), pos, line
    start = line
    value, pos, line = self._subst(s, pos, None, line)
    return Word(value, start), pos, line

  def _subst( self, s, pos, stop, line ):
    """Substitute $, [] and backslashes; stop at `stop` or (bare) whitespace."""
    out = []
    n = len(s)
    bare = stop is None
    while( pos<n ):
      c = s[pos]
      if( bare and c in ' \t\r\n;' ):
        break
      if( (not bare) and c==stop ):
        break
      if( c=='\\' ):
        if( pos+1<n and s[pos + 1]=='\n' ):
          if( bare ):
            break
          line += 1
        dec, pos = backslash_subst(s, pos)
        out.append(dec)
        continue
      if( c=='$' ):
        value, pos = self._parse_var_ref(s, pos, line)
        out.append(value)
        continue
      if( c=='[' ):
        end = self._find_close_bracket(s, pos)
        inner = s[pos + 1:end]
        out.append(self.eval(inner, line))
        line += inner.count('\n')
        pos = end + 1
        continue
      if( c=='\n' ):
        line += 1
      out.append(c)
      pos += 1
    return ''.join(out), pos, line

  def _find_close_bracket( self, s, pos ):
    depth = 0
    i = pos
    n = len(s)
    while( i<n ):
      c = s[i]
      if( c=='\\' ):
        i += 2
        continue
      if( c=='[' ):
        depth += 1
      elif( c==']' ):
        depth -= 1
        if( depth==0 ):
          return i
      elif( c=='{' ):
        prev = s[i - 1] if i>0 else ' '
        if( prev in ' \t\r\n[;' ):
          end = find_close_brace(s, i)
          if( end>0 ):
            i = end + 1
            continue
      elif( c=='"' ):
        prev = s[i - 1] if i>0 else ' '
        if( prev in ' \t\r\n[;' ):
          j = i + 1
          while( j<n and s[j]!='"' ):
            if( s[j]=='\\' ):
              j += 1
            j += 1
          i = j + 1
          continue
      i += 1
    raise TclError('missing close-bracket')

  def _parse_var_ref( self, s, pos, line ):
    n = len(s)
    j = pos + 1
    if( j<n and s[j]=='{' ):
      end = s.find('}', j)
      if( end<0 ):
        raise TclError('missing close-brace for variable name')
      return self.get_var(s[j + 1:end]), end + 1
    m = _VARNAME_RE.match(s, j)
    if( not m ):
      return '$', j
    name = m.group(0)
    j = m.end()
    if( j<n and s[j]=='(' ):
      idx, j, _ = self._subst(s, j + 1, ')', line)
      return self.get_var(name, idx), j + 1
    return self.get_var(name), j

  # ----- variables ------------------------------------------------------------
  def _resolve_var( self, name ):
    if( name.startswith('::') ):
      return self.global_frame, name.lstrip(':')
    frame = self.frame
    seen = 0
    while( name in frame.links and seen<16 ):
      frame, name = frame.links[name]
      seen += 1
    return frame, name

  def get_var( self, name, index=None ):
    frame, name = self._resolve_var(name)
    if( name not in frame.vars ):
      if( index is not None ):
        raise TclError('can\'t read "%s(%s)": no such variable' % (name, index))
      raise TclError('can\'t read "%s": no such variable' % name)
    value = frame.vars[name]
    if( index is not None ):
      if( not isinstance(value, dict) ):
        raise TclError('can\'t read "%s(%s)": variable isn\'t array' % (name, index))
      if( index not in value ):
        raise TclError('can\'t read "%s(%s)": no such element in array' % (name, index))
      return _fmt_value(value[index])
    if( isinstance(value, dict) ):
      raise TclError('can\'t read "%s": variable is array' % name)
    return _fmt_value(value)

  def set_var( self, name, value, index=None ):
    m = re.match(r'^([^()]+)\((.*)\)$', name)
    if( index is None and m ):
      name = m.group(1)
      index = m.group(2)
    frame, name = self._resolve_var(name)
    if( index is not None ):
      arr = frame.vars.get(name)
      if( not isinstance(arr, dict) ):
        arr = {}
        frame.vars[name] = arr
      arr[index] = value
      return value
    frame.vars[name] = value
    return value

  def var_exists( self, name ):
    m = re.match(r'^([^()]+)\((.*)\)$', name)
    index = None
    if( m ):
      name = m.group(1)
      index = m.group(2)
    frame, name = self._resolve_var(name)
    if( name not in frame.vars ):
      return False
    if( index is None ):
      return True
    value = frame.vars[name]
    return isinstance(value, dict) and index in value

  def _split_varname( self, name ):
    m = re.match(r'^([^()]+)\((.*)\)$', name)
    if( m ):
      return m.group(1), m.group(2)
    return name, None

  def read_var( self, name ):
    base, idx = self._split_varname(name)
    return self.get_var(base, idx)

  # ----- invocation ----------------------------------------------------------
  def _invoke( self, words, line ):
    name = str(words[0])
    args = words[1:]
    self.cur_line = line
    if( name.startswith('::') ):
      name = name[2:]
    if( name in self.procs ):
      return self._call_proc(name, args)
    if( name in self.renamed ):
      name = self.renamed[name]
    if( name in self.builtins ):
      return self.builtins[name](args)
    if( self.command_hook is not None ):
      res = self.command_hook(name, [_strip_bsnl(str(a)) for a in args], self.current_frame_file, line)
      if( res is not None ):
        return res
    raise TclError('invalid command name "%s"' % name)

  def _call_proc( self, name, args ):
    params, body = self.procs[name]
    frame = Frame(len(self.frame_stack))
    i = 0
    for idx, p in enumerate(params):
      pname = p[0]
      if( pname=='args' and idx==len(params) - 1 ):
        frame.vars['args'] = join_tcl_list([str(a) for a in args[i:]])
        i = len(args)
        break
      if( i<len(args) ):
        frame.vars[pname] = str(args[i])
        i += 1
      elif( len(p)>1 ):
        frame.vars[pname] = p[1]
      else:
        raise TclError('wrong # args: should be "%s %s"' % (name, ' '.join(x[0] for x in params)))
    if( i<len(args) ):
      raise TclError('wrong # args: should be "%s %s"' % (name, ' '.join(x[0] for x in params)))
    self.frame_stack.append(frame)
    saved = self.frame
    self.frame = frame
    self.file_stack.append(self.proc_files.get(name) or self.current_frame_file)
    try:
      return self.eval(body, getattr(body, 'line', 1))
    except TclReturn as ret:
      return ret.value
    finally:
      self.frame = saved
      self.frame_stack.pop()
      self.file_stack.pop()

  def eval_in_frame( self, frame, script, line ):
    saved = self.frame
    self.frame = frame
    try:
      return self.eval(script, line)
    finally:
      self.frame = saved

  def _body_line( self, word ):
    return getattr(word, 'line', self.cur_line)

  def _expr( self, text, line=None ):
    parser = _ExprParser(self, str(text), line if line is not None else self.cur_line)
    tree = parser.parse()
    return parser.evaluate(tree)

  # ----- built-in commands -----------------------------------------------------
  def _cmd_set( self, args ):
    if( len(args)==1 ):
      return self.read_var(str(args[0]))
    if( len(args)!=2 ):
      raise TclError('wrong # args: should be "set varName ?newValue?"')
    self.set_var(str(args[0]), str(args[1]))
    return str(args[1])

  def _cmd_unset( self, args ):
    for a in args:
      a = str(a)
      if( a in ('-nocomplain', '--') ):
        continue
      base, idx = self._split_varname(a)
      frame, base = self._resolve_var(base)
      if( base in frame.vars ):
        if( idx is None ):
          del frame.vars[base]
        elif( isinstance(frame.vars[base], dict) ):
          frame.vars[base].pop(idx, None)
    return ''

  def _cmd_incr( self, args ):
    name = str(args[0])
    step = int(_to_number(args[1])) if len(args)>1 else 1
    cur = 0
    if( self.var_exists(name) ):
      cur = int(_to_number(self.read_var(name)) or 0)
    value = str(cur + step)
    self.set_var(name, value)
    return value

  def _cmd_append( self, args ):
    name = str(args[0])
    cur = self.read_var(name) if self.var_exists(name) else ''
    value = cur + ''.join(str(a) for a in args[1:])
    self.set_var(name, value)
    return value

  def _cmd_lappend( self, args ):
    name = str(args[0])
    cur = self.read_var(name) if self.var_exists(name) else ''
    items = split_tcl_list(cur) + [str(a) for a in args[1:]]
    value = join_tcl_list(items)
    self.set_var(name, value)
    return value

  def _cmd_list( self, args ):
    return join_tcl_list([str(a) for a in args])

  def _cmd_llength( self, args ):
    return str(len(split_tcl_list(str(args[0]))))

  def _cmd_lindex( self, args ):
    value = str(args[0])
    indices = []
    for a in args[1:]:
      sub = split_tcl_list(str(a))
      indices.extend(sub if sub else [])
    for idx in indices:
      items = split_tcl_list(value)
      k = _list_index(items, idx)
      if( k<0 or k>=len(items) ):
        return ''
      value = items[k]
    return value

  def _cmd_lrange( self, args ):
    items = split_tcl_list(str(args[0]))
    a = max(0, _list_index(items, args[1]))
    b = min(len(items) - 1, _list_index(items, args[2]))
    if( b<a ):
      return ''
    return join_tcl_list(items[a:b + 1])

  def _cmd_linsert( self, args ):
    items = split_tcl_list(str(args[0]))
    k = _list_index(items, args[1])
    if( str(args[1]).startswith('end') ):
      k += 1
    k = max(0, min(len(items), k))
    items[k:k] = [str(a) for a in args[2:]]
    return join_tcl_list(items)

  def _cmd_lreplace( self, args ):
    items = split_tcl_list(str(args[0]))
    a = max(0, _list_index(items, args[1]))
    b = _list_index(items, args[2])
    items[a:b + 1] = [str(x) for x in args[3:]]
    return join_tcl_list(items)

  def _cmd_lreverse( self, args ):
    return join_tcl_list(list(reversed(split_tcl_list(str(args[0])))))

  def _cmd_lrepeat( self, args ):
    count = int(_to_number(args[0]))
    return join_tcl_list([str(a) for a in args[1:]] * count)

  def _cmd_lassign( self, args ):
    items = split_tcl_list(str(args[0]))
    names = [str(a) for a in args[1:]]
    for i, name in enumerate(names):
      self.set_var(name, items[i] if i<len(items) else '')
    return join_tcl_list(items[len(names):])

  def _cmd_lsearch( self, args ):
    opts = []
    rest = [str(a) for a in args]
    while( len(rest)>2 and rest[0].startswith('-') ):
      opts.append(rest.pop(0))
    items = split_tcl_list(rest[0])
    pattern = rest[1]
    mode = 'glob'
    if( '-exact' in opts ):
      mode = 'exact'
    elif( '-regexp' in opts ):
      mode = 'regexp'
    hits = []
    for i, it in enumerate(items):
      if( mode=='exact' ):
        ok = it==pattern
      elif( mode=='regexp' ):
        ok = re.search(pattern, it) is not None
      else:
        ok = fnmatch.fnmatchcase(it, pattern)
      if( '-not' in opts ):
        ok = not ok
      if( ok ):
        hits.append(i)
    if( '-all' in opts ):
      if( '-inline' in opts ):
        return join_tcl_list([items[i] for i in hits])
      return join_tcl_list([str(i) for i in hits])
    if( '-inline' in opts ):
      return items[hits[0]] if hits else ''
    return str(hits[0]) if hits else '-1'

  def _cmd_lsort( self, args ):
    opts = [str(a) for a in args[:-1]]
    items = split_tcl_list(str(args[-1]))
    key = None
    if( '-integer' in opts or '-real' in opts ):
      key = lambda x: _to_number(x) or 0
    elif( '-dictionary' in opts or '-nocase' in opts ):
      key = lambda x: x.lower()
    items = sorted(items, key=key, reverse='-decreasing' in opts)
    if( '-unique' in opts ):
      seen = []
      for it in items:
        if( it not in seen ):
          seen.append(it)
      items = seen
    return join_tcl_list(items)

  def _cmd_lmap( self, args ):
    return self._foreach_impl(args, collect=True)

  def _cmd_concat( self, args ):
    parts = [str(a).strip() for a in args]
    return ' '.join(p for p in parts if p)

  def _cmd_join( self, args ):
    sep = str(args[1]) if len(args)>1 else ' '
    return sep.join(split_tcl_list(str(args[0])))

  def _cmd_split( self, args ):
    text = str(args[0])
    chars = str(args[1]) if len(args)>1 else ' \t\n\r'
    if( chars=='' ):
      return join_tcl_list(list(text))
    parts = re.split('[' + re.escape(chars) + ']', text)
    return join_tcl_list(parts)

  def _cmd_expr( self, args ):
    text = ' '.join(str(a) for a in args)
    return _fmt_value(self._expr(text, self._body_line(args[0]) if args else None))

  def _cmd_if( self, args ):
    args = list(args)
    i = 0
    while( i<len(args) ):
      cond = args[i]
      i += 1
      if( i<len(args) and str(args[i])=='then' ):
        i += 1
      body = args[i]
      i += 1
      if( _to_bool(self._expr(cond, self._body_line(cond))) ):
        return self.eval(str(body), self._body_line(body))
      if( i>=len(args) ):
        return ''
      kw = str(args[i])
      if( kw=='elseif' ):
        i += 1
        continue
      if( kw=='else' ):
        body = args[i + 1]
        return self.eval(str(body), self._body_line(body))
      return self.eval(str(args[i]), self._body_line(args[i]))
    return ''

  def _foreach_impl( self, args, collect ):
    body = args[-1]
    pairs = []
    for k in range(0, len(args) - 1, 2):
      names = split_tcl_list(str(args[k]))
      values = split_tcl_list(str(args[k + 1]))
      pairs.append((names, values))
    iters = 0
    for names, values in pairs:
      if( names ):
        iters = max(iters, (len(values) + len(names) - 1) // len(names))
    result = []
    for it in range(iters):
      for names, values in pairs:
        for j, name in enumerate(names):
          k = it * len(names) + j
          self.set_var(name, values[k] if k<len(values) else '')
      try:
        r = self.eval(str(body), self._body_line(body))
        if( collect ):
          result.append(r)
      except TclBreak:
        break
      except TclContinue:
        continue
    if( collect ):
      return join_tcl_list(result)
    return ''

  def _cmd_foreach( self, args ):
    return self._foreach_impl(args, collect=False)

  def _cmd_while( self, args ):
    cond, body = args[0], args[1]
    guard = 0
    while( _to_bool(self._expr(cond, self._body_line(cond))) ):
      guard += 1
      if( guard>1000000 ):
        raise TclError('while loop limit exceeded')
      try:
        self.eval(str(body), self._body_line(body))
      except TclBreak:
        break
      except TclContinue:
        continue
    return ''

  def _cmd_for( self, args ):
    start, cond, nxt, body = args
    self.eval(str(start), self._body_line(start))
    guard = 0
    while( _to_bool(self._expr(cond, self._body_line(cond))) ):
      guard += 1
      if( guard>1000000 ):
        raise TclError('for loop limit exceeded')
      try:
        self.eval(str(body), self._body_line(body))
      except TclBreak:
        break
      except TclContinue:
        pass
      self.eval(str(nxt), self._body_line(nxt))
    return ''

  def _cmd_switch( self, args ):
    args = list(args)
    mode = 'exact'
    while( args and str(args[0]).startswith('-') ):
      opt = str(args.pop(0))
      if( opt=='--' ):
        break
      if( opt in ('-exact', '-glob', '-regexp') ):
        mode = opt[1:]
    value = str(args[0])
    if( len(args)==2 ):
      body_word = args[1]
      items = split_tcl_list(str(body_word))
      pairs = [(items[k], items[k + 1] if k+1<len(items) else '-') for k in range(0, len(items), 2)]
      line = self._body_line(body_word)
    else:
      pairs = [(str(args[k]), args[k + 1]) for k in range(1, len(args) - 1, 2)]
      line = self.cur_line
    matched = False
    for pat, body in pairs:
      if( not matched ):
        if( pat=='default' ):
          matched = True
        elif( mode=='glob' ):
          matched = fnmatch.fnmatchcase(value, pat)
        elif( mode=='regexp' ):
          matched = re.search(pat, value) is not None
        else:
          matched = value==pat
      if( matched and str(body)!='-' ):
        return self.eval(str(body), self._body_line(body) if hasattr(body, 'line') else line)
    return ''

  def _cmd_break( self, args ):
    raise TclBreak()

  def _cmd_continue( self, args ):
    raise TclContinue()

  def _cmd_exit( self, args ):
    raise TclExit()

  def _cmd_proc( self, args ):
    name = str(args[0]).lstrip(':')
    params = []
    for p in split_tcl_list(str(args[1])):
      parts = split_tcl_list(p)
      params.append(parts if parts else [p])
    body = args[2]
    self.procs[name] = (params, body if isinstance(body, Word) else Word(str(body), self.cur_line))
    self.proc_files[name] = self.current_frame_file
    return ''

  def _cmd_return( self, args ):
    args = [str(a) for a in args]
    code = 0
    while( len(args)>=2 and args[0].startswith('-') ):
      if( args[0]=='-code' ):
        code = args[1]
      args = args[2:]
    raise TclReturn(args[0] if args else '', code)

  def _cmd_error( self, args ):
    raise TclError(str(args[0]) if args else '')

  def _cmd_catch( self, args ):
    script = args[0]
    code = 0
    result = ''
    try:
      result = self.eval(str(script), self._body_line(script))
    except TclError as exc:
      code = 1
      result = str(exc)
    except TclReturn as ret:
      code = 2
      result = ret.value
    except TclBreak:
      code = 3
    except TclContinue:
      code = 4
    if( len(args)>1 ):
      self.set_var(str(args[1]), result)
    if( len(args)>2 ):
      self.set_var(str(args[2]), join_tcl_list(['-code', str(code), '-errorinfo', result]))
    return str(code)

  def _cmd_eval( self, args ):
    script = ' '.join(str(a) for a in args)
    return self.eval(script, self._body_line(args[0]) if args else self.cur_line)

  def _level_frame( self, spec ):
    spec = str(spec)
    if( spec.startswith('#') ):
      lvl = int(spec[1:])
      return self.frame_stack[max(0, min(lvl, len(self.frame_stack) - 1))]
    up = int(spec)
    cur = self.frame_stack.index(self.frame) if self.frame in self.frame_stack else len(self.frame_stack) - 1
    return self.frame_stack[max(0, cur - up)]

  def _cmd_uplevel( self, args ):
    args = list(args)
    level = '1'
    is_level = len(args)>1 and re.match(r'^#?\d+$', str(args[0])) is not None
    if( is_level ):
      level = str(args.pop(0))
    frame = self._level_frame(level)
    script = ' '.join(str(a) for a in args)
    return self.eval_in_frame(frame, script, self._body_line(args[0]) if args else self.cur_line)

  def _cmd_upvar( self, args ):
    args = [str(a) for a in args]
    level = '1'
    if( len(args)%2==1 ):
      level = args.pop(0)
    frame = self._level_frame(level)
    for k in range(0, len(args), 2):
      self.frame.links[args[k + 1]] = (frame, args[k])
    return ''

  def _cmd_global( self, args ):
    if( self.frame is self.global_frame ):
      return ''
    for a in args:
      name = str(a).lstrip(':')
      self.frame.links[name] = (self.global_frame, name)
    return ''

  def _cmd_variable( self, args ):
    args = [str(a) for a in args]
    for k in range(0, len(args), 2):
      name = args[k].split('::')[-1]
      if( self.frame is not self.global_frame ):
        self.frame.links[name] = (self.global_frame, name)
      if( k+1<len(args) ):
        self.global_frame.vars[name] = args[k + 1]
    return ''

  def _cmd_namespace( self, args ):
    sub = str(args[0])
    if( sub=='eval' ):
      body = args[2] if len(args)>2 else ''
      return self.eval_in_frame(self.global_frame, str(body), self._body_line(body))
    if( sub=='current' ):
      return '::'
    if( sub=='qualifiers' ):
      text = str(args[1])
      return text.rsplit('::', 1)[0] if '::' in text else ''
    if( sub=='tail' ):
      return str(args[1]).split('::')[-1]
    if( sub=='exists' ):
      return '1'
    return ''

  def _cmd_package( self, args ):
    return ''

  def _cmd_rename( self, args ):
    old = str(args[0]).lstrip(':')
    new = str(args[1]).lstrip(':') if len(args)>1 else ''
    if( old in self.procs ):
      body = self.procs.pop(old)
      if( new ):
        self.procs[new] = body
    elif( old in self.builtins and new ):
      self.renamed[new] = old
    return ''

  def _cmd_info( self, args ):
    sub = str(args[0]) if args else ''
    if( sub=='exists' ):
      return '1' if self.var_exists(str(args[1])) else '0'
    if( sub=='script' ):
      return self.current_script
    if( sub=='commands' or sub=='procs' ):
      names = list(self.procs.keys())
      if( sub=='commands' ):
        names += list(self.builtins.keys())
      if( len(args)>1 ):
        names = [x for x in names if fnmatch.fnmatchcase(x, str(args[1]))]
      return join_tcl_list(sorted(names))
    if( sub=='level' ):
      return str(self.frame_stack.index(self.frame) if self.frame in self.frame_stack else 0)
    if( sub in ('patchlevel', 'tclversion') ):
      return '8.6'
    if( sub=='vars' or sub=='locals' or sub=='globals' ):
      frame = self.global_frame if sub=='globals' else self.frame
      return join_tcl_list(sorted(frame.vars.keys()))
    if( sub=='body' ):
      return str(self.procs.get(str(args[1]), (None, ''))[1])
    if( sub=='args' ):
      params = self.procs.get(str(args[1]), ([], ''))[0]
      return join_tcl_list([p[0] for p in params])
    if( sub=='hostname' ):
      return os.uname().nodename if hasattr(os, 'uname') else ''
    if( sub=='frame' ):
      return join_tcl_list(['type', 'source', 'line', str(self.cur_line), 'file', self.current_frame_file])
    return ''

  def _cmd_puts( self, args ):
    args = [str(a) for a in args]
    newline = True
    if( args and args[0]=='-nonewline' ):
      newline = False
      args = args[1:]
    text = args[-1] if args else ''
    if( self.puts_hook is not None ):
      self.puts_hook(text + ('\n' if newline else ''))
    return ''

  def _cmd_source( self, args ):
    path = str(args[-1])
    if( self.path_resolver is not None ):
      path = self.path_resolver(path, self.current_script)
    if( not os.path.isfile(path) ):
      raise TclError('couldn\'t read file "%s": no such file or directory' % path)
    return self.eval_file(path)

  def _cmd_file( self, args ):
    sub = str(args[0])
    rest = [str(a) for a in args[1:]]
    if( sub=='join' ):
      parts = []
      for r in rest:
        parts.extend(split_tcl_list(r) if ' ' in r.strip() else [r])
      return os.path.join(*parts) if parts else ''
    if( sub=='dirname' ):
      d = os.path.dirname(rest[0])
      return d if d else '.'
    if( sub=='tail' ):
      return os.path.basename(rest[0].rstrip('/'))
    if( sub=='rootname' ):
      return os.path.splitext(rest[0])[0]
    if( sub=='extension' ):
      return os.path.splitext(rest[0])[1]
    if( sub=='exists' ):
      return '1' if os.path.exists(rest[0]) else '0'
    if( sub=='isfile' ):
      return '1' if os.path.isfile(rest[0]) else '0'
    if( sub=='isdirectory' ):
      return '1' if os.path.isdir(rest[0]) else '0'
    if( sub=='normalize' ):
      return os.path.normpath(os.path.abspath(rest[0]))
    if( sub=='pathtype' ):
      return 'absolute' if os.path.isabs(rest[0]) else 'relative'
    if( sub=='split' ):
      return join_tcl_list([p for p in rest[0].split('/') if p] if not rest[0].startswith('/') else ['/'] + [p for p in rest[0].split('/') if p])
    if( sub=='readable' ):
      return '1' if os.access(rest[0], os.R_OK) else '0'
    return ''

  def _cmd_string( self, args ):
    sub = str(args[0])
    rest = [str(a) for a in args[1:]]
    nocase = '-nocase' in rest
    rest = [r for r in rest if r not in ('-nocase', '-strict')]
    if( sub=='length' ):
      return str(len(rest[0]))
    if( sub=='tolower' ):
      return rest[0].lower()
    if( sub=='toupper' ):
      return rest[0].upper()
    if( sub=='totitle' ):
      return rest[0][:1].upper() + rest[0][1:].lower()
    if( sub in ('trim', 'trimleft', 'trimright') ):
      chars = rest[1] if len(rest)>1 else None
      fn = {'trim': str.strip, 'trimleft': str.lstrip, 'trimright': str.rstrip}[sub]
      return fn(rest[0], chars)
    if( sub=='equal' ):
      a, b = rest[-2], rest[-1]
      if( nocase ):
        a, b = a.lower(), b.lower()
      return '1' if a==b else '0'
    if( sub=='compare' ):
      a, b = rest[-2], rest[-1]
      if( nocase ):
        a, b = a.lower(), b.lower()
      return str((a>b) - (a<b))
    if( sub=='match' ):
      pat, text = rest[-2], rest[-1]
      if( nocase ):
        pat, text = pat.lower(), text.lower()
      return '1' if fnmatch.fnmatchcase(text, pat) else '0'
    if( sub=='first' ):
      return str(rest[1].find(rest[0]))
    if( sub=='last' ):
      return str(rest[1].rfind(rest[0]))
    if( sub=='index' ):
      k = _list_index(list(rest[0]), rest[1])
      return rest[0][k] if 0<=k<len(rest[0]) else ''
    if( sub=='range' ):
      chars = list(rest[0])
      a = max(0, _list_index(chars, rest[1]))
      b = _list_index(chars, rest[2])
      return rest[0][a:b + 1]
    if( sub=='repeat' ):
      return rest[0] * int(rest[1])
    if( sub=='reverse' ):
      return rest[0][::-1]
    if( sub=='cat' ):
      return ''.join(rest)
    if( sub=='map' ):
      mapping = split_tcl_list(rest[0])
      text = rest[1]
      pairs = [(mapping[k], mapping[k + 1]) for k in range(0, len(mapping) - 1, 2)]
      out = []
      i = 0
      while( i<len(text) ):
        for src, dst in pairs:
          if( src and text.startswith(src, i) ):
            out.append(dst)
            i += len(src)
            break
        else:
          out.append(text[i])
          i += 1
      return ''.join(out)
    if( sub=='is' ):
      cls = rest[0]
      text = rest[-1]
      tests = {
        'integer': lambda t: re.match(r'^\s*[+-]?(0x[0-9a-fA-F]+|\d+)\s*$', t) is not None,
        'double': lambda t: _to_number(t) is not None,
        'alpha': str.isalpha, 'digit': str.isdigit, 'alnum': str.isalnum, 'space': str.isspace,
        'upper': str.isupper, 'lower': str.islower,
        'boolean': lambda t: t.lower() in ('0', '1', 'true', 'false', 'yes', 'no', 'on', 'off'),
      }
      fn = tests.get(cls)
      return '1' if fn is not None and fn(text) else '0'
    if( sub=='replace' ):
      chars = list(rest[0])
      a = _list_index(chars, rest[1])
      b = _list_index(chars, rest[2])
      new = rest[3] if len(rest)>3 else ''
      return rest[0][:a] + new + rest[0][b + 1:]
    raise TclError('unknown or ambiguous subcommand "string %s"' % sub)

  def _cmd_format( self, args ):
    fmt = str(args[0])
    vals = []
    specs = re.findall(r'%[-+ #0]*\d*(?:\.\d+)?([a-zA-Z%])', fmt)
    k = 1
    for conv in specs:
      if( conv=='%' ):
        continue
      v = str(args[k]) if k<len(args) else ''
      k += 1
      if( conv in 'dixXobuc' ):
        num = _to_number(v)
        vals.append(int(num) if num is not None else 0)
      elif( conv in 'feEgG' ):
        num = _to_number(v)
        vals.append(float(num) if num is not None else 0.0)
      else:
        vals.append(v)
    fmt = re.sub(r'%([-+ #0]*\d*(?:\.\d+)?)u', r'%\1d', fmt)
    try:
      return fmt % tuple(vals)
    except (TypeError, ValueError) as exc:
      raise TclError('bad format "%s": %s' % (fmt, exc))

  def _cmd_regexp( self, args ):
    args = [str(a) for a in args]
    flags = 0
    opts = []
    while( args and args[0].startswith('-') ):
      opt = args.pop(0)
      if( opt=='--' ):
        break
      opts.append(opt)
      if( opt=='-nocase' ):
        flags |= re.IGNORECASE
    pat, text = args[0], args[1]
    var_names = args[2:]
    if( '-all' in opts and '-inline' in opts ):
      return join_tcl_list([m.group(0) for m in re.finditer(pat, text, flags)])
    if( '-all' in opts ):
      return str(len(re.findall(pat, text, flags)))
    m = re.search(pat, text, flags)
    if( '-inline' in opts ):
      if( not m ):
        return ''
      return join_tcl_list([m.group(0)] + [g or '' for g in m.groups()])
    if( m ):
      for i, name in enumerate(var_names):
        self.set_var(name, m.group(i) if i<=len(m.groups()) and m.group(i) is not None else '')
      return '1'
    return '0'

  def _cmd_regsub( self, args ):
    args = [str(a) for a in args]
    flags = 0
    count = 1
    while( args and args[0].startswith('-') ):
      opt = args.pop(0)
      if( opt=='--' ):
        break
      if( opt=='-all' ):
        count = 0
      if( opt=='-nocase' ):
        flags |= re.IGNORECASE
    pat, text, spec = args[0], args[1], args[2]
    py_spec = spec.replace('\\&', '\x00').replace('&', r'\g<0>').replace('\x00', '&')
    result, n = re.subn(pat, py_spec, text, count=count, flags=flags)
    if( len(args)>3 ):
      self.set_var(args[3], result)
      return str(n)
    return result

  def _cmd_subst( self, args ):
    text = str(args[-1])
    value, _, _ = self._subst(text, 0, '\x00', self.cur_line)
    return value

  def _cmd_array( self, args ):
    sub = str(args[0])
    name = str(args[1]) if len(args)>1 else ''
    frame, base = self._resolve_var(name)
    arr = frame.vars.get(base)
    if( sub=='set' ):
      items = split_tcl_list(str(args[2]))
      if( not isinstance(arr, dict) ):
        arr = {}
        frame.vars[base] = arr
      for k in range(0, len(items) - 1, 2):
        arr[items[k]] = items[k + 1]
      return ''
    if( not isinstance(arr, dict) ):
      arr = {}
    if( sub=='exists' ):
      return '1' if isinstance(frame.vars.get(base), dict) else '0'
    if( sub=='names' ):
      keys = list(arr.keys())
      if( len(args)>2 ):
        keys = [k for k in keys if fnmatch.fnmatchcase(k, str(args[2]))]
      return join_tcl_list(keys)
    if( sub=='get' ):
      out = []
      for k, v in arr.items():
        if( len(args)<=2 or fnmatch.fnmatchcase(k, str(args[2])) ):
          out.extend([k, _fmt_value(v)])
      return join_tcl_list(out)
    if( sub=='size' ):
      return str(len(arr))
    if( sub=='unset' ):
      frame.vars.pop(base, None)
      return ''
    return ''

  def _cmd_dict( self, args ):
    sub = str(args[0])

    def to_dict( text ):
      items = split_tcl_list(text)
      return {items[k]: items[k + 1] for k in range(0, len(items) - 1, 2)}

    def from_dict( d ):
      out = []
      for k, v in d.items():
        out.extend([k, v])
      return join_tcl_list(out)

    if( sub=='create' ):
      return join_tcl_list([str(a) for a in args[1:]])
    if( sub=='get' ):
      d = to_dict(str(args[1]))
      if( len(args)==2 ):
        return from_dict(d)
      value = str(args[1])
      for key in args[2:]:
        d = to_dict(value)
        if( str(key) not in d ):
          raise TclError('key "%s" not known in dictionary' % key)
        value = d[str(key)]
      return value
    if( sub=='exists' ):
      d = to_dict(str(args[1]))
      return '1' if str(args[2]) in d else '0'
    if( sub=='keys' ):
      return join_tcl_list(list(to_dict(str(args[1])).keys()))
    if( sub=='values' ):
      return join_tcl_list(list(to_dict(str(args[1])).values()))
    if( sub=='size' ):
      return str(len(to_dict(str(args[1]))))
    if( sub=='set' ):
      name = str(args[1])
      d = to_dict(self.read_var(name)) if self.var_exists(name) else {}
      d[str(args[2])] = str(args[3])
      value = from_dict(d)
      self.set_var(name, value)
      return value
    if( sub=='unset' ):
      name = str(args[1])
      d = to_dict(self.read_var(name)) if self.var_exists(name) else {}
      d.pop(str(args[2]), None)
      value = from_dict(d)
      self.set_var(name, value)
      return value
    if( sub=='for' ):
      kv = split_tcl_list(str(args[1]))
      d = to_dict(str(args[2]))
      body = args[3]
      for k, v in d.items():
        self.set_var(kv[0], k)
        self.set_var(kv[1], v)
        try:
          self.eval(str(body), self._body_line(body))
        except TclBreak:
          break
        except TclContinue:
          continue
      return ''
    raise TclError('unsupported dict subcommand "%s"' % sub)

  def _cmd_clock( self, args ):
    sub = str(args[0]) if args else 'seconds'
    if( sub=='seconds' ):
      return str(int(time.time()))
    if( sub=='milliseconds' ):
      return str(int(time.time() * 1000))
    if( sub=='format' ):
      return time.strftime('%a %b %d %H:%M:%S %Y', time.localtime(int(_to_number(args[1]) or 0)))
    return ''

  def _cmd_after( self, args ):
    return ''
