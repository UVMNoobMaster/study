"""Lightweight Verilog / SystemVerilog structure parser (no dependencies).

Extracts what the power schematic needs: modules, parameters, ports
(direction / width / trailing // comment), instances with parameter
overrides and port connections, and simple ``assign a = b;`` aliases.
Behavioural code (always/initial/functions/tasks/assertions) is skipped.

Supported: `define (also with arguments), `ifdef/`ifndef/`elsif/`else,
`include, ANSI and non-ANSI port lists, interface ports, named / ordered /
.name / .* connections, generate blocks (instances are recorded under the
block label, loops are not unrolled).  Use the pyslang back-end for full
SystemVerilog elaboration.
"""

import os
import re

from .model import Conn, DesignDB, InstNode, PortInfo

_TOKEN_RE = re.compile(r'''
   (?P<nl>\n)
 | (?P<ws>[ \t\r\f\v]+)
 | (?P<lc>//[^\n]*)
 | (?P<bc>/\*.*?\*/)
 | (?P<str>"(?:\\.|[^"\\\n])*")
 | (?P<dir>`[A-Za-z_][A-Za-z0-9_$]*)
 | (?P<num>\d*\s*'[sS]?[bBoOdDhH]\s*[0-9a-fA-FxXzZ?_]+|\d[\d_]*(?:\.\d+)?(?:[eE][+-]?\d+)?|'[01xXzZ])
 | (?P<sys>\$[A-Za-z_][A-Za-z0-9_$]*)
 | (?P<id>[A-Za-z_][A-Za-z0-9_$]*|\\\S+)
 | (?P<op>::|\.\*|\*\*|<<<|>>>|<<|>>|<=|>=|==|!=|&&|\|\||->|\+:|-:|.)
''', re.VERBOSE | re.DOTALL)

DIRECTIONS = {'input': 'in', 'output': 'out', 'inout': 'inout', 'ref': 'inout'}
NET_TYPES = {'wire', 'tri', 'tri0', 'tri1', 'wand', 'wor', 'triand', 'trior', 'trireg', 'uwire',
             'supply0', 'supply1', 'var', 'interconnect'}
DATA_TYPES = {'logic': 1, 'reg': 1, 'bit': 1, 'integer': 32, 'int': 32, 'byte': 8, 'shortint': 16,
              'longint': 64, 'time': 64, 'real': 64, 'realtime': 64, 'shortreal': 32, 'string': 0}
SIGNING = {'signed', 'unsigned'}
KEYWORDS = set('''
module macromodule endmodule interface endinterface program endprogram package endpackage class endclass
input output inout ref parameter localparam defparam specparam assign always always_ff always_comb
always_latch initial final begin end generate endgenerate genvar for if else case casez casex endcase
function endfunction task endtask typedef struct union enum packed import export modport
assert assume cover property endproperty sequence endsequence covergroup endgroup clocking endclocking
specify endspecify checker endchecker fork join join_any join_none while repeat forever foreach do
default return wait disable force release deassign posedge negedge or and not unique priority unique0
automatic static const virtual bind let alias config endconfig primitive endprimitive table endtable
'''.split()) | NET_TYPES | set(DATA_TYPES) | SIGNING

_BLOCK_END = {
  'function': 'endfunction', 'task': 'endtask', 'class': 'endclass', 'covergroup': 'endgroup',
  'property': 'endproperty', 'sequence': 'endsequence', 'clocking': 'endclocking',
  'specify': 'endspecify', 'checker': 'endchecker', 'interface': 'endinterface',
  'package': 'endpackage', 'program': 'endprogram', 'primitive': 'endprimitive',
  'config': 'endconfig', 'table': 'endtable',
}


class Tok:
  __slots__ = ('kind', 'text', 'file', 'line')

  def __init__( self, kind, text, file, line ):
    self.kind = kind
    self.text = text
    self.file = file
    self.line = line

  def __repr__( self ):
    return 'Tok(%s,%r,%d)' % (self.kind, self.text, self.line)


#------------------------------------------------------------------------------
# constant expression evaluation
#------------------------------------------------------------------------------
def _clog2( v ):
  v = int(v)
  if( v<=1 ):
    return 0
  return (v - 1).bit_length()


def verilog_int( text ):
  text = text.replace('_', '').replace(' ', '')
  if( "'" in text ):
    _, rest = text.split("'", 1)
    rest = rest.lstrip('sS')
    base = rest[0].lower()
    digits = rest[1:]
    if( re.search(r'[xXzZ?]', digits) ):
      return None
    return int(digits, {'b': 2, 'o': 8, 'd': 10, 'h': 16}[base])
  if( '.' in text or 'e' in text.lower() ):
    try:
      return int(float(text))
    except ValueError:
      return None
  return int(text)


class ConstEval:
  """Evaluate a constant integer expression given as tokens or text."""

  _PREC = [('?',), ('||',), ('&&',), ('|',), ('^',), ('&',), ('==', '!='), ('<', '>', '<=', '>='),
           ('<<', '>>', '<<<', '>>>'), ('+', '-'), ('*', '/', '%'), ('**',)]

  def __init__( self, params ):
    self.params = params

  def eval_text( self, text ):
    toks = [Tok(m.lastgroup, m.group(m.lastgroup), '', 0) for m in _TOKEN_RE.finditer(text)
            if m.lastgroup not in ('ws', 'nl', 'lc', 'bc')]
    return self.eval_tokens(toks)

  def eval_tokens( self, toks ):
    self.toks = toks
    self.pos = 0
    try:
      value = self._level(0)
      if( self.pos!=len(self.toks) ):
        return None
      return value
    except (ValueError, TypeError, ZeroDivisionError, IndexError, KeyError, OverflowError):
      return None

  def _peek( self ):
    return self.toks[self.pos].text if self.pos<len(self.toks) else None

  def _level( self, lvl ):
    if( lvl>=len(self._PREC) ):
      return self._unary()
    if( self._PREC[lvl]==('?',) ):
      cond = self._level(lvl + 1)
      if( self._peek()=='?' ):
        self.pos += 1
        a = self._level(0)
        if( self._peek()!=':' ):
          raise ValueError('ternary')
        self.pos += 1
        b = self._level(0)
        return a if cond else b
      return cond
    left = self._level(lvl + 1)
    while( self._peek() in self._PREC[lvl] ):
      op = self._peek()
      self.pos += 1
      right = self._level(lvl + 1)
      left = self._apply(op, left, right)
    return left

  def _apply( self, op, a, b ):
    if( a is None or b is None ):
      raise ValueError('unknown operand')
    table = {
      '||': lambda: int(bool(a) or bool(b)), '&&': lambda: int(bool(a) and bool(b)),
      '|': lambda: a | b, '^': lambda: a ^ b, '&': lambda: a & b,
      '==': lambda: int(a==b), '!=': lambda: int(a!=b), '<': lambda: int(a<b), '>': lambda: int(a>b),
      '<=': lambda: int(a<=b), '>=': lambda: int(a>=b), '<<': lambda: a << b, '>>': lambda: a >> b,
      '<<<': lambda: a << b, '>>>': lambda: a >> b, '+': lambda: a + b, '-': lambda: a - b,
      '*': lambda: a * b, '/': lambda: a // b, '%': lambda: a % b, '**': lambda: a ** b,
    }
    return table[op]()

  def _unary( self ):
    t = self._peek()
    if( t in ('-', '+', '!', '~') ):
      self.pos += 1
      v = self._unary()
      if( v is None ):
        raise ValueError('unknown')
      return {'-': -v, '+': v, '!': int(not v), '~': ~v}[t]
    return self._primary()

  def _primary( self ):
    tok = self.toks[self.pos]
    self.pos += 1
    if( tok.text=='(' ):
      v = self._level(0)
      if( self._peek()!=')' ):
        raise ValueError(')')
      self.pos += 1
      return v
    if( tok.kind=='num' ):
      return verilog_int(tok.text)
    if( tok.kind=='sys' ):
      if( self._peek()!='(' ):
        raise ValueError('sysfunc')
      self.pos += 1
      v = self._level(0)
      if( self._peek()!=')' ):
        raise ValueError(')')
      self.pos += 1
      if( tok.text=='$clog2' ):
        return _clog2(v)
      raise ValueError('unsupported system function')
    if( tok.kind=='id' ):
      name = tok.text
      while( self._peek()=='::' ):
        self.pos += 2
        name = self.toks[self.pos - 1].text
      if( name in self.params and self.params[name] is not None ):
        return self.params[name]
      raise ValueError('unknown identifier %s' % name)
    if( tok.kind=='op' and tok.text=='{' ):
      raise ValueError('concat')
    raise ValueError('unexpected %s' % tok.text)


#------------------------------------------------------------------------------
# preprocessing + tokenizing
#------------------------------------------------------------------------------
class Preprocessor:

  def __init__( self, defines=None, incdirs=None ):
    self.defines = {}
    for k, v in (defines or {}).items():
      self.defines[k] = ([], str(v) if v is not None else '')
    self.incdirs = list(incdirs or [])
    self.comments = {}
    self.messages = []
    self._depth = 0

  def tokenize_file( self, path ):
    with open(path, 'r', encoding='utf-8', errors='replace') as fh:
      text = fh.read()
    return self.tokenize_text(text, path)

  def tokenize_text( self, text, path, line0=1 ):
    lines = text.split('\n')
    active = []
    out = []
    buf = []
    buf_line = line0
    i = 0

    def is_active():
      return all(a[0] for a in active)

    def flush():
      if( buf ):
        out.extend(self._lex(''.join(buf), path, buf_line))
        buf.clear()

    while( i<len(lines) ):
      line = lines[i]
      lineno = line0 + i
      stripped = line.strip()
      m = re.match(r'`(ifdef|ifndef|elsif|else|endif|define|undef|include|timescale|default_nettype|'
                   r'resetall|celldefine|endcelldefine|pragma|line|begin_keywords|end_keywords|'
                   r'unconnected_drive|nounconnected_drive|protect|endprotect)\b', stripped)
      if( m is None ):
        if( is_active() ):
          if( not buf ):
            buf_line = lineno
          buf.append(line + '\n')
        else:
          if( not buf ):
            buf_line = lineno
          buf.append('\n')
        i += 1
        continue
      flush()
      d = m.group(1)
      rest = stripped[m.end():].strip()
      rest = re.split(r'//', rest, maxsplit=1)[0].strip()
      if( d in ('ifdef', 'ifndef') ):
        name = rest.split()[0] if rest else ''
        cond = (name in self.defines) if d=='ifdef' else (name not in self.defines)
        active.append([cond, cond])
      elif( d=='elsif' ):
        name = rest.split()[0] if rest else ''
        if( active ):
          take = (not active[-1][1]) and (name in self.defines)
          active[-1][0] = take
          active[-1][1] = active[-1][1] or take
      elif( d=='else' ):
        if( active ):
          active[-1][0] = not active[-1][1]
          active[-1][1] = True
      elif( d=='endif' ):
        if( active ):
          active.pop()
      elif( is_active() ):
        if( d=='define' ):
          body_lines = [stripped[m.end():]]
          while( body_lines[-1].rstrip().endswith('\\') and i+1<len(lines) ):
            body_lines[-1] = body_lines[-1].rstrip()[:-1]
            i += 1
            body_lines.append(lines[i])
          self._define(' '.join(body_lines))
        elif( d=='undef' ):
          self.defines.pop(rest.split()[0] if rest else '', None)
        elif( d=='include' ):
          fm = re.match(r'["<]([^">]+)[">]', rest)
          if( fm ):
            inc = self._find_include(fm.group(1), path)
            if( inc and self._depth<32 ):
              self._depth += 1
              out.extend(self.tokenize_file(inc))
              self._depth -= 1
            else:
              self.messages.append('include not found: %s (%s:%d)' % (fm.group(1), path, lineno))
      buf_line = lineno + 1
      i += 1
    flush()
    return self._expand(out)

  def _define( self, text ):
    m = re.match(r'\s*([A-Za-z_][A-Za-z0-9_$]*)(\(([^)]*)\))?\s*(.*)$', text, re.S)
    if( not m ):
      return
    params = [p.strip().split('=')[0].strip() for p in m.group(3).split(',')] if m.group(2) else []
    body = re.split(r'//', m.group(4), maxsplit=1)[0].strip()
    self.defines[m.group(1)] = (params, body)

  def _find_include( self, name, current ):
    for d in [os.path.dirname(current)] + self.incdirs + [os.getcwd()]:
      cand = os.path.join(d, name)
      if( os.path.isfile(cand) ):
        return cand
    return None

  def _lex( self, text, path, line ):
    toks = []
    for m in _TOKEN_RE.finditer(text):
      kind = m.lastgroup
      val = m.group(kind)
      if( kind=='nl' ):
        line += 1
        continue
      if( kind=='ws' ):
        continue
      if( kind=='lc' ):
        self.comments[(path, line)] = val[2:].strip()
        continue
      if( kind=='bc' ):
        line += val.count('\n')
        continue
      if( kind=='num' ):
        line += val.count('\n')
      toks.append(Tok(kind, val, path, line))
    return toks

  def _expand( self, toks, depth=0 ):
    out = []
    i = 0
    while( i<len(toks) ):
      tok = toks[i]
      if( tok.kind!='dir' ):
        out.append(tok)
        i += 1
        continue
      name = tok.text[1:]
      if( name not in self.defines ):
        if( name not in ('__FILE__', '__LINE__') ):
          self.messages.append('undefined macro `%s (%s:%d)' % (name, tok.file, tok.line))
        i += 1
        continue
      params, body = self.defines[name]
      i += 1
      if( params and i<len(toks) and toks[i].text=='(' ):
        args = []
        cur = []
        depth_p = 0
        i += 1
        while( i<len(toks) ):
          t = toks[i]
          if( t.text in ('(', '[', '{') ):
            depth_p += 1
          elif( t.text in (')', ']', '}') ):
            if( depth_p==0 and t.text==')' ):
              args.append(cur)
              i += 1
              break
            depth_p -= 1
          elif( t.text==',' and depth_p==0 ):
            args.append(cur)
            cur = []
            i += 1
            continue
          cur.append(t)
          i += 1
        text = body
        for p, a in zip(params, args):
          text = re.sub(r'\b%s\b' % re.escape(p), ' '.join(x.text for x in a), text)
      else:
        text = body
      if( depth<16 ):
        sub = self._lex(text, tok.file, tok.line)
        out.extend(self._expand(sub, depth + 1))
    return out


#------------------------------------------------------------------------------
# module structure
#------------------------------------------------------------------------------
class PortDecl:

  def __init__( self, name, direction, dims, dtype, line, file, comment='' ):
    self.name = name
    self.direction = direction
    self.dims = dims
    self.dtype = dtype
    self.line = line
    self.file = file
    self.comment = comment


class InstDecl:

  def __init__( self, module, name, line, file ):
    self.module = module
    self.name = name
    self.line = line
    self.file = file
    self.param_named = []
    self.param_ordered = []
    self.conns_named = []
    self.conns_ordered = []
    self.wildcard = False
    self.generate = False


class ModuleDef:

  def __init__( self, name, file, line ):
    self.name = name
    self.file = file
    self.line = line
    self.params = []          # (name, tokens, is_local)
    self.ports = []           # PortDecl (ordered)
    self.ansi = True
    self.instances = []
    self.nets = {}            # name -> dims tokens
    self.assigns = []         # (lhs tokens, rhs tokens)


class _Parser:

  def __init__( self, toks, comments ):
    self.toks = toks
    self.comments = comments
    self.pos = 0
    self.modules = {}

  def peek( self, k=0 ):
    j = self.pos + k
    return self.toks[j] if j<len(self.toks) else None

  def text( self, k=0 ):
    t = self.peek(k)
    return t.text if t is not None else None

  def take( self ):
    t = self.peek()
    self.pos += 1
    return t

  def skip_balanced( self ):
    """At an opening bracket: skip to after its matching close."""
    pairs = {'(': ')', '[': ']', '{': '}'}
    open_t = self.text()
    if( open_t not in pairs ):
      return []
    depth = 0
    start = self.pos
    while( self.pos<len(self.toks) ):
      t = self.text()
      if( t in pairs ):
        depth += 1
      elif( t in (')', ']', '}') ):
        depth -= 1
        if( depth==0 ):
          self.pos += 1
          return self.toks[start + 1:self.pos - 1]
      self.pos += 1
    return self.toks[start + 1:]

  def skip_to_semicolon( self ):
    while( self.pos<len(self.toks) ):
      t = self.text()
      if( t in ('(', '[', '{') ):
        self.skip_balanced()
        continue
      self.pos += 1
      if( t==';' ):
        return

  def skip_until_keyword( self, start_kw, end_kw ):
    depth = 0
    while( self.pos<len(self.toks) ):
      t = self.text()
      self.pos += 1
      if( t==start_kw ):
        depth += 1
      elif( t==end_kw ):
        depth -= 1
        if( depth<=0 ):
          if( self.text()==':' ):
            self.pos += 2
          return

  def skip_statement( self ):
    t = self.text()
    if( t is None ):
      return
    if( t=='begin' ):
      self.skip_until_keyword('begin', 'end')
      return
    if( t in ('fork',) ):
      depth = 0
      while( self.pos<len(self.toks) ):
        x = self.text()
        self.pos += 1
        if( x=='fork' ):
          depth += 1
        elif( x in ('join', 'join_any', 'join_none') ):
          depth -= 1
          if( depth==0 ):
            return
      return
    if( t in ('case', 'casez', 'casex', 'randcase') ):
      depth = 0
      while( self.pos<len(self.toks) ):
        x = self.text()
        self.pos += 1
        if( x in ('case', 'casez', 'casex', 'randcase') ):
          depth += 1
        elif( x=='endcase' ):
          depth -= 1
          if( depth==0 ):
            return
      return
    if( t=='if' ):
      self.pos += 1
      if( self.text()=='(' ):
        self.skip_balanced()
      self.skip_statement()
      if( self.text()=='else' ):
        self.pos += 1
        self.skip_statement()
      return
    if( t in ('for', 'while', 'repeat', 'foreach', 'forever', 'do') ):
      self.pos += 1
      if( self.text()=='(' ):
        self.skip_balanced()
      self.skip_statement()
      if( t=='do' and self.text()=='while' ):
        self.skip_to_semicolon()
      return
    if( t in ('@', '#') ):
      self.pos += 1
      if( self.text() in ('(',) ):
        self.skip_balanced()
      elif( self.text()=='*' ):
        self.pos += 1
      else:
        self.pos += 1
      self.skip_statement()
      return
    if( t in ('unique', 'priority', 'unique0') ):
      self.pos += 1
      self.skip_statement()
      return
    self.skip_to_semicolon()

  # ----- top level ---------------------------------------------------------------
  def parse( self ):
    while( self.pos<len(self.toks) ):
      t = self.text()
      if( t in ('module', 'macromodule') ):
        self.parse_module()
      elif( t in _BLOCK_END ):
        self.pos += 1
        self.skip_until_keyword_simple(_BLOCK_END[t])
      else:
        self.pos += 1
    return self.modules

  def skip_until_keyword_simple( self, end_kw ):
    while( self.pos<len(self.toks) ):
      if( self.text()==end_kw ):
        self.pos += 1
        return
      self.pos += 1

  def parse_module( self ):
    kw = self.take()
    while( self.text() in ('automatic', 'static') ):
      self.pos += 1
    name_tok = self.take()
    mod = ModuleDef(name_tok.text, name_tok.file, name_tok.line)
    while( self.text()=='import' ):
      self.skip_to_semicolon()
    if( self.text()=='#' ):
      self.pos += 1
      self.parse_param_list(mod, self.skip_balanced())
    if( self.text()=='(' ):
      self.parse_port_list(mod, self.skip_balanced())
    if( self.text()==';' ):
      self.pos += 1
    self.parse_items(mod, ('endmodule',), [])
    if( self.text()=='endmodule' ):
      self.pos += 1
      if( self.text()==':' ):
        self.pos += 2
    self.modules[mod.name] = mod
    _ = kw

  def _split_commas( self, toks ):
    items = []
    cur = []
    depth = 0
    for t in toks:
      if( t.text in ('(', '[', '{') ):
        depth += 1
      elif( t.text in (')', ']', '}') ):
        depth -= 1
      if( t.text==',' and depth==0 ):
        items.append(cur)
        cur = []
        continue
      cur.append(t)
    if( cur ):
      items.append(cur)
    return items

  def parse_param_list( self, mod, toks ):
    is_local = False
    for item in self._split_commas(toks):
      texts = [t.text for t in item]
      if( 'parameter' in texts ):
        is_local = False
      if( 'localparam' in texts ):
        is_local = True
      if( 'type' in texts ):
        continue
      if( '=' in texts ):
        k = texts.index('=')
        name = texts[k - 1] if k>0 else ''
        while( k-1>0 and texts[k - 1]==']' ):
          k -= 1
        mod.params.append((name, item[texts.index('=') + 1:], is_local))
      elif( item and item[-1].kind=='id' ):
        mod.params.append((item[-1].text, [], is_local))

  def _parse_decl_items( self, items, direction, default_dtype, default_dims, mod, out_ports ):
    """Parse 'input logic [7:0] a, b' style comma separated declarations."""
    cur_dir = direction
    cur_dtype = default_dtype
    cur_dims = default_dims
    for item in items:
      if( not item ):
        continue
      texts = [t.text for t in item]
      k = 0
      new_dir = None
      dtype = None
      dims = []
      iface = None
      if( texts[0] in DIRECTIONS ):
        new_dir = DIRECTIONS[texts[0]]
        k = 1
      while( k<len(item) and (texts[k] in NET_TYPES or texts[k] in SIGNING) ):
        if( texts[k] in NET_TYPES and dtype is None ):
          dtype = texts[k]
        k += 1
      if( k<len(item) and texts[k] in DATA_TYPES ):
        dtype = texts[k]
        k += 1
      while( k<len(item) and texts[k] in SIGNING ):
        k += 1
      name_idx = None
      j = k
      while( j<len(item) ):
        if( item[j].text=='[' ):
          depth = 0
          start = j
          while( j<len(item) ):
            if( item[j].text=='[' ):
              depth += 1
            elif( item[j].text==']' ):
              depth -= 1
              if( depth==0 ):
                break
            j += 1
          if( name_idx is None ):
            dims.append(item[start + 1:j])
          j += 1
          continue
        if( item[j].text=='=' ):
          break
        if( item[j].kind=='id' ):
          if( name_idx is not None ):
            break
          is_type_like = j+1<len(item) and (item[j + 1].kind=='id' or item[j + 1].text in ('.', '::'))
          is_iface = j+2<len(item) and item[j + 1].text=='.' and item[j + 2].kind=='id'
          if( is_iface and new_dir is None and dtype is None ):
            iface = item[j].text + '.' + item[j + 2].text
            j += 3
            continue
          if( item[j].text not in KEYWORDS and is_type_like ):
            if( item[j + 1].text=='::' ):
              dtype = item[j].text + '::' + (item[j + 2].text if j+2<len(item) else '')
              j += 3
              continue
            dtype = item[j].text
            j += 1
            continue
          name_idx = j
        j += 1
      if( name_idx is None ):
        continue
      name_tok = item[name_idx]
      if( new_dir is not None ):
        cur_dir = new_dir
        cur_dtype = dtype
        cur_dims = dims
      elif( dtype is not None or dims ):
        cur_dtype = dtype if dtype is not None else cur_dtype
        cur_dims = dims
      if( iface is not None ):
        decl = PortDecl(name_tok.text, 'iface', [], iface, name_tok.line, name_tok.file)
      else:
        decl = PortDecl(name_tok.text, cur_dir, cur_dims, cur_dtype, name_tok.line, name_tok.file)
      decl.comment = self.comments.get((name_tok.file, name_tok.line), '')
      out_ports.append(decl)
    return out_ports

  def parse_port_list( self, mod, toks ):
    if( not toks ):
      return
    items = self._split_commas(toks)
    texts = [t.text for t in toks]
    has_dir = any(t in DIRECTIONS for t in texts)
    looks_iface = any(len(it)>=3 and it[0].kind=='id' and it[1].text=='.' and it[2].kind=='id'
                      and it[0].text not in KEYWORDS for it in items)
    if( has_dir or looks_iface ):
      mod.ansi = True
      self._parse_decl_items(items, '?', None, [], mod, mod.ports)
    else:
      mod.ansi = False
      for it in items:
        names = [t for t in it if t.kind=='id']
        if( names ):
          tok = names[-1] if it[0].text!='.' else names[0]
          decl = PortDecl(tok.text, '?', [], None, tok.line, tok.file)
          decl.comment = self.comments.get((tok.file, tok.line), '')
          mod.ports.append(decl)

  # ----- module items --------------------------------------------------------------
  def parse_items( self, mod, stops, gen_prefix ):
    while( self.pos<len(self.toks) ):
      t = self.text()
      tok = self.peek()
      if( t in stops ):
        return
      if( t in ('generate', 'endgenerate', ';') ):
        self.pos += 1
        continue
      if( t=='begin' ):
        self.pos += 1
        label = None
        if( self.text()==':' ):
          self.pos += 1
          label = self.take().text
        prefix = gen_prefix + ([label] if label else [])
        self.parse_items(mod, ('end',), prefix)
        if( self.text()=='end' ):
          self.pos += 1
          if( self.text()==':' ):
            self.pos += 2
        continue
      if( t in ('for', 'if', 'case') and gen_prefix is not None ):
        self.pos += 1
        if( self.text()=='(' ):
          self.skip_balanced()
        if( t=='case' ):
          self.skip_until_case_end()
          continue
        if( self.text()=='begin' ):
          self.pos += 1
          label = 'genblk'
          if( self.text()==':' ):
            self.pos += 1
            label = self.take().text
          if( t=='for' ):
            label = label + '[*]'
          self.parse_items(mod, ('end',), gen_prefix + [label])
          if( self.text()=='end' ):
            self.pos += 1
            if( self.text()==':' ):
              self.pos += 2
        if( self.text()=='else' ):
          self.pos += 1
        continue
      if( t=='else' ):
        self.pos += 1
        continue
      if( t in DIRECTIONS ):
        self.parse_body_port_decl(mod)
        continue
      if( t in ('parameter', 'localparam') ):
        self.pos += 1
        start = self.pos
        self.skip_to_semicolon()
        self.parse_param_list(mod, [Tok('id', t, '', 0)] + self.toks[start:self.pos - 1])
        continue
      if( t in NET_TYPES or t in DATA_TYPES ):
        start = self.pos
        self.skip_to_semicolon()
        decl_items = self._split_commas(self.toks[start:self.pos - 1])
        tmp = []
        self._parse_decl_items(decl_items, 'net', None, [], mod, tmp)
        for d in tmp:
          mod.nets[d.name] = d.dims
        continue
      if( t=='assign' ):
        self.pos += 1
        start = self.pos
        self.skip_to_semicolon()
        body = self.toks[start:self.pos - 1]
        for part in self._split_commas(body):
          texts = [x.text for x in part]
          if( '=' in texts ):
            k = texts.index('=')
            mod.assigns.append((part[:k], part[k + 1:]))
        continue
      if( t in ('always', 'always_ff', 'always_comb', 'always_latch', 'initial', 'final') ):
        self.pos += 1
        self.skip_statement()
        continue
      if( t in _BLOCK_END ):
        self.pos += 1
        self.skip_until_keyword_simple(_BLOCK_END[t])
        continue
      if( t in ('assert', 'assume', 'cover', 'restrict') ):
        self.pos += 1
        self.skip_to_semicolon()
        if( self.text()=='else' ):
          self.pos += 1
          self.skip_statement()
        continue
      if( t in ('typedef', 'genvar', 'defparam', 'import', 'export', 'bind', 'alias', 'default', 'let',
                'modport', 'specparam') ):
        self.skip_to_semicolon()
        continue
      if( tok.kind=='id' and t not in KEYWORDS and self._looks_like_instance() ):
        self.parse_instance(mod, gen_prefix)
        continue
      if( tok.kind=='id' and t not in KEYWORDS ):
        start = self.pos
        self.skip_to_semicolon()
        decl = self.toks[start:self.pos - 1]
        names = [x.text for x in decl if x.kind=='id']
        if( len(names)>=2 ):
          mod.nets[names[-1]] = []
        continue
      self.pos += 1

  def skip_until_case_end( self ):
    depth = 1
    while( self.pos<len(self.toks) ):
      t = self.text()
      self.pos += 1
      if( t in ('case', 'casez', 'casex') ):
        depth += 1
      elif( t=='endcase' ):
        depth -= 1
        if( depth==0 ):
          return

  def _looks_like_instance( self ):
    j = 1
    if( self.text(j)=='#' ):
      return True
    if( self.peek(j) is None or self.peek(j).kind!='id' ):
      return False
    j += 1
    while( self.text(j)=='[' ):
      depth = 0
      while( self.peek(j) is not None ):
        if( self.text(j)=='[' ):
          depth += 1
        elif( self.text(j)==']' ):
          depth -= 1
          if( depth==0 ):
            break
        j += 1
      j += 1
    return self.text(j)=='('

  def parse_body_port_decl( self, mod ):
    start = self.pos
    self.skip_to_semicolon()
    items = self._split_commas(self.toks[start:self.pos - 1])
    tmp = []
    self._parse_decl_items(items, '?', None, [], mod, tmp)
    for d in tmp:
      existing = [p for p in mod.ports if p.name==d.name]
      if( existing ):
        p = existing[0]
        p.direction = d.direction
        p.dims = d.dims
        p.dtype = d.dtype
        if( d.comment ):
          p.comment = d.comment
        p.line = d.line
      else:
        mod.ports.append(d)

  def parse_instance( self, mod, gen_prefix ):
    mtok = self.take()
    params_named = []
    params_ordered = []
    if( self.text()=='#' ):
      self.pos += 1
      if( self.text()=='(' ):
        body = self.skip_balanced()
        for item in self._split_commas(body):
          if( item and item[0].text=='.' and len(item)>=2 ):
            inner = item[3:-1] if len(item)>=4 else []
            params_named.append((item[1].text, inner))
          elif( item ):
            params_ordered.append(item)
      else:
        self.pos += 1
    while( self.pos<len(self.toks) ):
      ntok = self.take()
      if( ntok is None or ntok.kind!='id' ):
        break
      while( self.text()=='[' ):
        self.skip_balanced()
      inst = InstDecl(mtok.text, ntok.text, ntok.line, ntok.file)
      if( gen_prefix ):
        inst.name = '/'.join(gen_prefix + [ntok.text])
        inst.generate = True
      inst.param_named = params_named
      inst.param_ordered = params_ordered
      if( self.text()=='(' ):
        body = self.skip_balanced()
        for item in self._split_commas(body):
          if( not item ):
            inst.conns_ordered.append([])
            continue
          if( item[0].text=='.*' ):
            inst.wildcard = True
          elif( item[0].text=='.' and len(item)>=2 ):
            if( len(item)>=3 and item[2].text=='(' ):
              inst.conns_named.append((item[1].text, item[3:-1], item[1]))
            else:
              inst.conns_named.append((item[1].text, None, item[1]))
          else:
            inst.conns_ordered.append(item)
      mod.instances.append(inst)
      if( self.text()==',' ):
        self.pos += 1
        continue
      break
    if( self.text()==';' ):
      self.pos += 1


#------------------------------------------------------------------------------
# elaboration
#------------------------------------------------------------------------------
def _expr_nets( toks, known ):
  """Identifiers of an expression that name nets (not parameters)."""
  nets = []
  i = 0
  while( i<len(toks) ):
    t = toks[i]
    if( t.kind=='id' and t.text not in KEYWORDS ):
      nxt = toks[i + 1].text if i+1<len(toks) else ''
      if( nxt=='::' ):
        i += 3
        continue
      if( t.text not in known and t.text not in nets ):
        nets.append(t.text)
      while( i+1<len(toks) and toks[i + 1].text=='.' and i+2<len(toks) ):
        i += 2
    if( t.text=='[' ):
      depth = 0
      while( i<len(toks) ):
        if( toks[i].text=='[' ):
          depth += 1
        elif( toks[i].text==']' ):
          depth -= 1
          if( depth==0 ):
            break
        i += 1
    i += 1
  return nets


class Elaborator:

  def __init__( self, modules, messages ):
    self.modules = modules
    self.messages = messages

  def eval_params( self, mod, overrides, ordered ):
    params = {}
    ce = ConstEval(params)
    k = 0
    for name, toks, is_local in mod.params:
      value = ce.eval_tokens(toks) if toks else None
      if( not is_local ):
        if( name in overrides ):
          value = overrides[name]
        elif( k<len(ordered) ):
          value = ordered[k]
        k += 1
      params[name] = value
    return params

  def width_of( self, dims, dtype, params ):
    base = DATA_TYPES.get(dtype, 1) if dtype is not None and dtype not in NET_TYPES else 1
    if( dtype is not None and dtype not in DATA_TYPES and dtype not in NET_TYPES ):
      if( not dims ):
        return None, None, None
    width = base if base else 1
    msb = lsb = None
    ce = ConstEval(params)
    for dim in dims:
      texts = [t.text for t in dim]
      if( ':' in texts ):
        k = texts.index(':')
        a = ce.eval_tokens(dim[:k])
        b = ce.eval_tokens(dim[k + 1:])
        if( a is None or b is None ):
          return None, None, None
        if( msb is None ):
          msb, lsb = a, b
        width *= abs(a - b) + 1
      else:
        n = ce.eval_tokens(dim)
        if( n is None ):
          return None, None, None
        width *= n
    return width, msb, lsb

  def build( self, mod_name, inst_name, path, overrides, ordered, parent, depth ):
    mod = self.modules.get(mod_name)
    node = InstNode(inst_name, mod_name, path, parent=parent)
    if( mod is None ):
      node.black_box = True
      return node
    node.file = mod.file
    node.line = mod.line
    params = self.eval_params(mod, overrides, ordered)
    for p in mod.ports:
      width, msb, lsb = self.width_of(p.dims, p.dtype, params)
      node.ports.append(PortInfo(p.name, p.direction, width, msb, lsb, p.comment, p.dtype or '', p.line))
    for name, dims in mod.nets.items():
      width, _, _ = self.width_of(dims, None, params)
      node.nets[name] = width
    known_params = set(params)
    for lhs, rhs in mod.assigns:
      ln = _expr_nets(lhs, known_params)
      rn = _expr_nets(rhs, known_params)
      is_simple = len(ln)==1 and len(rn)==1 and all(t.kind in ('id',) or t.text in ('[', ']', ':') or t.kind=='num' for t in rhs)
      if( is_simple ):
        node.aliases.append((ln[0], rn[0]))
    if( depth>64 ):
      self.messages.append('hierarchy too deep at %s' % path)
      return node
    ce = ConstEval(params)
    for inst in mod.instances:
      ov = {}
      for pname, toks in inst.param_named:
        ov[pname] = ce.eval_tokens(toks)
      od = [ce.eval_tokens(toks) for toks in inst.param_ordered]
      cpath = inst.name if not path else path + '/' + inst.name
      child = self.build(inst.module, inst.name, cpath, ov, od, node, depth + 1)
      child.line = inst.line
      child.file = inst.file
      child.generate = inst.generate
      self.connect(child, inst, known_params, node)
      node.children.append(child)
    return node

  def connect( self, child, inst, known, parent ):
    names_done = set()
    for pname, toks, tok in inst.conns_named:
      if( toks is None ):
        child.conns[pname] = Conn(pname, pname, [pname], False)
      else:
        nets = _expr_nets(toks, known)
        text = ' '.join(t.text for t in toks)
        child.conns[pname] = Conn(pname, text, nets, bool(toks) and not nets)
      names_done.add(pname)
    port_names = [p.name for p in child.ports]
    for k, toks in enumerate(inst.conns_ordered):
      pname = port_names[k] if k<len(port_names) else 'p%d' % k
      nets = _expr_nets(toks, known)
      child.conns[pname] = Conn(pname, ' '.join(t.text for t in toks), nets, bool(toks) and not nets)
      names_done.add(pname)
    if( inst.wildcard ):
      for pname in port_names:
        if( pname not in names_done ):
          child.conns[pname] = Conn(pname, pname, [pname], False)
    if( child.black_box ):
      for pname in child.conns:
        child.ports.append(PortInfo(pname, '?', None))


def load_builtin( files, top=None, defines=None, incdirs=None ):
  pp = Preprocessor(defines, incdirs)
  modules = {}
  messages = []
  for f in files:
    try:
      toks = pp.tokenize_file(f)
    except OSError as exc:
      messages.append('cannot read %s: %s' % (f, exc))
      continue
    parser = _Parser(toks, pp.comments)
    modules.update(parser.parse())
  messages.extend(pp.messages)
  db = DesignDB(backend='builtin', files=list(files), messages=messages)
  if( not modules ):
    return db
  instantiated = set()
  for m in modules.values():
    for inst in m.instances:
      instantiated.add(inst.module)
  if( top is None ):
    roots = [m for m in modules if m not in instantiated] or list(modules)
    elab_probe = Elaborator(modules, [])

    def size( name ):
      node = elab_probe.build(name, name, '', {}, [], None, 0)
      return sum(1 for _ in node.walk())

    roots.sort(key=lambda n: (-size(n), n))
    top = roots[0]
  if( top not in modules ):
    messages.append('top module %s not found' % top)
    return db
  elab = Elaborator(modules, messages)
  db.top = elab.build(top, top, '', {}, [], None, 0)
  db.reindex()
  return db
