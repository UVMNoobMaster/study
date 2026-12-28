"""rtlsch_tcl : a reader of Tcl for UPF, SDC and flow files.

It runs the Tcl as far as it decides which files are read. The page has its own
one (src/tcl.js), which also knows the commands of UPF and SDC."""
import glob
import os
import re

TCL_ESCAPE = {"n": "\n", "t": "\t", "r": "\r", "a": "\a", "b": "\b", "f": "\f", "v": "\v"}
TCL_LIMIT = 300000  # commands, so that an endless loop ends
RE_INT = re.compile(r"[+-]?(\d+|0[xX][0-9a-fA-F]+|0[bB][01]+|0[oO][0-7]+)$")
RE_FLOAT = re.compile(r"[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$")
RE_NAME = re.compile(r"(?:::)?\w+(?:::\w+)*")
RE_ENV = re.compile(r"\benv\((\w+)\)")
RE_SKIP = re.compile(r"[\s\\]*")
TCL_TRUTH = {"true": True, "yes": True, "on": True, "false": False, "no": False, "off": False}
# operators from weak to strong
TCL_LEVELS = (("||",), ("&&",), ("|",), ("^",), ("&",), ("==", "!=", "eq", "ne", "in", "ni"), ("<=", ">=", "<", ">"), ("<<", ">>"), ("+", "-"), ("*", "/", "%"), ("**",))


class TclError(Exception):
  """A command that cannot be carried out."""


class TclJump(Exception):
  """return, break, continue, or the end of everything (limit)."""

  def __init__(self, kind, value=""):
    super().__init__(kind)
    self.kind = kind
    self.value = value


def tcl_braces(text, i):
  """Position after the brace that closes the one at position i."""
  depth = 0
  while( i<len(text) ):
    if( text[i]=="\\" ):
      i += 1
    elif( text[i] in "{}" ):
      depth += 1 if text[i]=="{" else -1
      if( depth==0 ):
        return i+1
    i += 1
  raise TclError("missing close-brace")


def tcl_quotes(text, i):
  """Position after the quote that closes the one at position i."""
  i += 1
  while( i<len(text) ):
    if( text[i]=='"' ):
      return i+1
    if( text[i]=="[" ):
      i = tcl_brackets(text, i)
    else:
      i += 2 if text[i]=="\\" else 1
  raise TclError("missing quote")


def tcl_brackets(text, i):
  """Position after the bracket that closes the one at position i."""
  i += 1
  while( i<len(text) ):
    starts = text[i-1].isspace() or text[i-1] in "[;"
    if( text[i]=="]" ):
      return i+1
    if( text[i]=="[" ):
      i = tcl_brackets(text, i)
    elif( text[i]=="{" and starts ):
      i = tcl_braces(text, i)
    elif( text[i]=='"' and starts ):
      i = tcl_quotes(text, i)
    else:
      i += 2 if text[i]=="\\" else 1
  raise TclError("missing close-bracket")


def tcl_plain(text):
  """Text without the backslashes of a list element."""
  return re.sub(r"\\(.)", lambda m: TCL_ESCAPE.get(m.group(1), m.group(1)), text, flags=re.S)


def tcl_list(text):
  """Elements of a Tcl list."""
  out = []
  i = 0
  n = len(text)
  while( True ):
    while( i<n and text[i].isspace() ):
      i += 1
    if( i>=n ):
      return out
    j = i
    if( text[i]=="{" ):
      j = tcl_braces(text, i)
      out.append(text[i+1:j-1])
    elif( text[i]=='"' ):
      j += 1
      while( j<n and text[j]!='"' ):
        j += 2 if text[j]=="\\" else 1
      out.append(tcl_plain(text[i+1:j]))
      j += 1
    else:
      while( j<n and not text[j].isspace() ):
        j += 2 if text[j]=="\\" else 1
      out.append(tcl_plain(text[i:j]))
    i = j


def tcl_join(items):
  """A Tcl list of texts."""
  out = []
  for item in items:
    if( item=="" ):
      out.append("{}")
    elif( not re.search(r"[\s{}\"\\$\[\];]", item) ):
      out.append(item)
    else:
      try:
        whole = tcl_braces("{"+item+"}", 0)==len(item)+2
      except TclError:
        whole = False
      out.append("{"+item+"}" if whole else re.sub(r"([\s{}\"\\$\[\];])", r"\\\1", item))
  return " ".join(out)


def tcl_number(text):
  """int or float for a text that is a number, else None."""
  text = text.strip()
  if( RE_INT.match(text) ):
    return int(text, 10) if re.match(r"[+-]?\d+$", text) else int(text, 0)
  return float(text) if RE_FLOAT.match(text) else None


def tcl_text(value):
  """Text of a value of an expression."""
  return str(int(value)) if isinstance(value, bool) else str(value)


def tcl_like(pattern):
  """Pattern of 'string match' as a regular expression."""
  out = re.sub(r"\\(.)|(\*)|(\?)|(\[[^\]]*\])|(.)", lambda m: ".*" if m.group(2) else ( "." if m.group(3) else ( m.group(4) or re.escape(m.group(1) or m.group(5)) ) ), pattern, flags=re.S)
  return re.compile(out+r"\Z", re.S)


class Tcl:
  """Runs the Tcl of UPF and SDC files as far as it decides which files they
  read: variables, lists, conditions, loops, procedures and file names. The
  commands of the tools, and all that would act on the computer, do nothing
  and return nothing."""

  def __init__(self, read, find):
    self.read = read  # read(name): run the file of that name
    self.find = find  # find(name): path of a file or folder, or None
    self.globals = {"env": dict(os.environ)}
    self.frames = [(self.globals, {})]
    self.procs = {}
    self.reading = []
    self.unset = set()  # environment variables that were used without a value
    self.count = 0

  # ---- text of a file ----
  def file(self, path, text):
    """Run a file. An error ends one command, not the file."""
    i = 0
    self.reading.append(path)
    try:
      while( i<len(text) ):
        words, i = self.command(text, i)
        try:
          self.step(words)
        except TclError:
          pass
        except TclJump as jump:
          if( jump.kind=="limit" ):
            raise
          if( jump.kind=="return" ):
            break
    except TclError:
      pass
    finally:
      self.reading.pop()

  @staticmethod
  def command(text, i):
    """Words of the next command from position i on, and the position after
    it. A word is (text, to be substituted, a list of words)."""
    n = len(text)
    words = []
    while( i<n ):
      c = text[i]
      if( text.startswith("\\\n", i) ):
        i += 2
      elif( c in "\n;" ):
        i += 1
        if( words ):
          break
      elif( c.isspace() ):
        i += 1
      elif( c=="#" and not words ):
        while( i<n and text[i]!="\n" ):
          i += 2 if text[i]=="\\" else 1
      else:
        many = text.startswith("{*}", i) and i+3<n and not text[i+3].isspace()
        i += 3 if many else 0
        a = i
        if( text[i]=="{" ):
          i = tcl_braces(text, i)
          words.append((re.sub(r"\\\n[ \t]*", " ", text[a+1:i-1]), False, many))
        elif( text[i]=='"' ):
          i = tcl_quotes(text, i)
          words.append((text[a+1:i-1], True, many))
        else:
          i = Tcl.bare(text, i)
          words.append((text[a:i], True, many))
    return words, i

  @staticmethod
  def bare(text, i):
    """Position after a word without braces or quotes around it."""
    n = len(text)
    while( i<n ):
      ends = text[i].isspace() or text[i]==";" or text.startswith("\\\n", i)
      if( ends ):
        return i
      if( text[i]=="[" ):
        i = tcl_brackets(text, i)
      elif( text.startswith("${", i) ):
        i = text.find("}", i)+1 or n
      else:
        i += 2 if text[i]=="\\" else 1
    return n

  def step(self, words):
    """Carry out one command and return its result."""
    args = []
    if( not words ):
      return ""
    self.count += 1
    if( self.count>TCL_LIMIT ):
      raise TclJump("limit")
    for text, active, many in words:
      value = self.subst(text) if active else text
      args += tcl_list(value) if many else [value]
    name = re.sub(r"^::", "", args[0]) if args else ""
    if( name in self.procs ):
      return self.call(name, args[1:])
    todo = getattr(self, "do_"+name, None)
    if( todo is None ):
      return ""
    try:
      return tcl_text(todo(args[1:]) or "")
    except (IndexError, ValueError, TypeError, ZeroDivisionError, OverflowError, re.error) as err:
      raise TclError(str(err)) from None

  def run(self, text):
    """Carry out a script and return the result of its last command."""
    out = ""
    i = 0
    while( i<len(text) ):
      words, i = self.command(text, i)
      if( words ):
        out = self.step(words)
    return out

  def call(self, name, args):
    names, body = self.procs[name]
    own = {}
    if( len(self.frames)>60 ):
      raise TclError("too many nested calls")
    for k, item in enumerate(names):
      item = tcl_list(item)
      if( item[0]=="args" and k==len(names)-1 ):
        own["args"] = tcl_join(args[k:])
      elif( k<len(args) ):
        own[item[0]] = args[k]
      elif( len(item)>1 ):
        own[item[0]] = item[1]
      else:
        raise TclError("wrong # args")
    self.frames.append((own, {}))
    try:
      return self.run(body)
    except TclJump as jump:
      if( jump.kind!="return" ):
        raise
      return jump.value
    finally:
      self.frames.pop()

  # ---- variables ----
  def home(self, name):
    """Table and key of a variable, and its index: name, ::name, name(index)"""
    m = re.match(r"([^(]*)\((.*)\)$", name, re.S)
    base, index = m.groups() if m else (name, None)
    if( base.startswith("::") ):
      return self.globals, base[2:], index
    table, links = self.frames[-1]
    table, base = links.get(base, (table, base))
    return table, base, index

  def look(self, name):
    """Value of a variable, None without one."""
    table, key, index = self.home(name)
    value = table.get(key)
    if( index is not None ):
      value = value.get(index) if isinstance(value, dict) else None
    return value if isinstance(value, str) else None

  def get(self, name):
    value = self.look(name)
    if( value is None ):
      self.unset.update(RE_ENV.findall(name))
      raise TclError("can't read "+name)
    return value

  def put(self, name, value):
    table, key, index = self.home(name)
    if( index is None ):
      table[key] = value
    else:
      if( not isinstance(table.get(key), dict) ):
        table[key] = {}
      table[key][index] = value
    return value

  def variable(self, text, i):
    """Value of $name, ${name} or $name(index) at position i, and the position
    after it."""
    if( text.startswith("${", i) ):
      j = text.find("}", i)
      if( j<0 ):
        raise TclError("missing close-brace")
      return self.get(text[i+2:j]), j+1
    m = RE_NAME.match(text, i+1)
    if( not m ):
      return "$", i+1
    j = m.end()
    if( text[j:j+1]!="(" ):
      return self.get(m.group(0)), j
    depth = 0
    for k in range(j, len(text)):
      depth += {"(": 1, ")": -1}.get(text[k], 0)
      if( depth==0 ):
        return self.get(m.group(0)+"("+self.subst(text[j+1:k])+")"), k+1
    raise TclError("missing )")

  def subst(self, text):
    """Text with its variables, commands and backslashes replaced."""
    out = []
    i = 0
    n = len(text)
    if( not re.search(r"[\\$\[]", text) ):
      return text
    while( i<n ):
      if( text.startswith("\\\n", i) ):
        out.append(" ")
        i += 2
        while( i<n and text[i] in " \t" ):
          i += 1
      elif( text[i]=="\\" ):
        out.append(TCL_ESCAPE.get(text[i+1:i+2], text[i+1:i+2] or "\\"))
        i += 2
      elif( text[i]=="$" ):
        value, i = self.variable(text, i)
        out.append(value)
      elif( text[i]=="[" ):
        j = tcl_brackets(text, i)
        out.append(self.run(text[i+1:j-1]))
        i = j
      else:
        out.append(text[i])
        i += 1
    return "".join(out)

  # ---- expressions ----
  def expr(self, text):
    """Value of an expression: int, float, bool or str. A side of && || ?:
    that does not count is read but not computed (live is False)."""
    at = 0

    def skip():
      nonlocal at
      at = RE_SKIP.match(text, at).end()

    def take(options):
      nonlocal at
      skip()
      for op in options:
        after = text[at+len(op):at+len(op)+1]
        longer = after.isalnum() if op.isalpha() else ( op in "|&*<>" and after==op ) or ( op in "<>" and after=="=" )
        if( text.startswith(op, at) and not longer ):
          at += len(op)
          return op
      return ""

    def num(value):
      number = tcl_number(value) if isinstance(value, str) else value
      if( number is None ):
        raise TclError("not a number: "+str(value))
      return number

    def choice(live):
      a = level(0, live)
      if( not take(("?",)) ):
        return a
      yes = live and self.truth(a)
      b = choice(live and yes)
      take((":",))
      c = choice(live and not yes)
      return b if yes else c

    def level(k, live):
      if( k==len(TCL_LEVELS) ):
        return unary(live)
      a = level(k+1, live)
      op = take(TCL_LEVELS[k])
      while( op ):
        if( op in ("&&", "||") ):
          known = live and self.truth(a)==( op=="||" )
          b = level(k+1, live and not known)
          a = ( op=="||" if known else self.truth(b) ) if live else 0
        else:
          b = level(k if op=="**" else k+1, live)
          a = compute(op, a, b) if live else 0
        op = take(TCL_LEVELS[k])
      return a

    def compute(op, a, b):
      if( op in ("eq", "ne") ):
        return ( tcl_text(a)==tcl_text(b) )==( op=="eq" )
      if( op in ("in", "ni") ):
        return ( tcl_text(a) in tcl_list(tcl_text(b)) )==( op=="in" )
      if( op in ("==", "!=", "<", ">", "<=", ">=") ):
        x, y = [tcl_number(v) if isinstance(v, str) else v for v in (a, b)]
        if( x is None or y is None ):
          x, y = tcl_text(a), tcl_text(b)
        return {"==": x==y, "!=": x!=y, "<": x<y, ">": x>y, "<=": x<=y, ">=": x>=y}[op]
      x, y = num(a), num(b)
      whole = isinstance(x, int) and isinstance(y, int)
      if( op in ("|", "^", "&", "<<", ">>") ):
        return {"|": lambda: x|y, "^": lambda: x^y, "&": lambda: x&y, "<<": lambda: x<<min(y, 999), ">>": lambda: x>>y}[op]()
      if( op=="**" and y>999 ):
        raise TclError("too large")
      return {"+": lambda: x+y, "-": lambda: x-y, "*": lambda: x*y, "/": lambda: x//y if whole else x/y, "%": lambda: x%y, "**": lambda: x**y}[op]()

    def unary(live):
      op = take(("!", "~", "-", "+"))
      if( not op ):
        return primary(live)
      a = unary(live)
      if( not live ):
        return 0
      return not self.truth(a) if op=="!" else {"~": lambda: ~num(a), "-": lambda: -num(a), "+": lambda: num(a)}[op]()

    def primary(live):
      nonlocal at
      skip()
      c = text[at:at+1]
      a = at
      if( c=="(" ):
        at += 1
        value = choice(live)
        if( not take((")",)) ):
          raise TclError("missing )")
        return value
      if( c=="$" ):
        if( live ):
          value, at = self.variable(text, at)
          return value
        at = Tcl.bare(text, at) if text.startswith("${", at) else RE_NAME.match(text, at+1).end()
        if( text[at:at+1]=="(" ):
          at = text.index(")", at)+1
        return 0
      if( c=="[" ):
        at = tcl_brackets(text, at)
        return self.run(text[a+1:at-1]) if live else 0
      if( c=='"' ):
        at = tcl_quotes(text, at)
        return self.subst(text[a+1:at-1]) if live else 0
      if( c=="{" ):
        at = tcl_braces(text, at)
        return text[a+1:at-1]
      m = re.compile(r"0[xX][0-9a-fA-F]+|0[bB][01]+|(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?|\w+").match(text, at)
      if( not m ):
        raise TclError("syntax error in expression")
      at = m.end()
      word = m.group(0)
      if( tcl_number(word) is not None ):
        return tcl_number(word)
      if( take(("(",)) ):
        args = [choice(live)]
        while( take((",",)) ):
          args.append(choice(live))
        take((")",))
        return function(word, [num(v) for v in args]) if live else 0
      if( word.lower() not in TCL_TRUTH ):
        raise TclError("invalid bareword "+word)
      return word

    def function(name, args):
      table = {"int": int, "entier": int, "wide": int, "double": float, "round": lambda v: int(v+( 0.5 if v>=0 else -0.5 )), "abs": abs, "min": min, "max": max, "bool": bool}
      if( name not in table ):
        raise TclError("unknown function "+name)
      return table[name](*args) if len(args)>1 or name not in ("min", "max") else args[0]

    value = choice(True)
    skip()
    if( at<len(text) ):
      raise TclError("syntax error in expression")
    return value

  @staticmethod
  def truth(value):
    number = tcl_number(value) if isinstance(value, str) else value
    if( number is None ):
      word = value.strip().lower()
      if( word not in TCL_TRUTH ):
        raise TclError("expected boolean value but got "+value)
      return TCL_TRUTH[word]
    return number!=0

  # ---- commands: variables and lists ----
  def do_set(self, a):
    return self.put(a[0], a[1]) if len(a)>1 else self.get(a[0])

  def do_unset(self, a):
    for name in a:
      table, key, index = self.home(name)
      if( index is None ):
        table.pop(key, None)
      elif( isinstance(table.get(key), dict) ):
        table[key].pop(index, None)

  def do_append(self, a):
    return self.put(a[0], ( self.look(a[0]) or "" )+"".join(a[1:]))

  def do_lappend(self, a):
    return self.put(a[0], " ".join(t for t in (self.look(a[0]) or "", tcl_join(a[1:])) if t))

  def do_incr(self, a):
    return self.put(a[0], str(int(self.look(a[0]) or "0")+int(a[1] if len(a)>1 else "1")))

  def do_list(self, a):
    return tcl_join(a)

  def do_concat(self, a):
    return " ".join(t.strip() for t in a if t.strip())

  def do_llength(self, a):
    return str(len(tcl_list(a[0])))

  @staticmethod
  def place(text, size):
    """Position in a list or text: 3, end, end-1"""
    m = re.match(r"(end|-?\d+)(?:([+-])(\d+))?$", text)
    base = size-1 if m.group(1)=="end" else int(m.group(1))
    return base+int(( m.group(2) or "+" )+( m.group(3) or "0" ))

  def span(self, items, first, last):
    a = max(0, self.place(first, len(items)))
    b = min(len(items)-1, self.place(last, len(items)))
    return items[a:b+1]

  def do_lindex(self, a):
    out = a[0]
    for index in ( tcl_list(" ".join(a[1:])) ):
      items = tcl_list(out)
      k = self.place(index, len(items))
      out = items[k] if 0<=k<len(items) else ""
    return out

  def do_lrange(self, a):
    return tcl_join(self.span(tcl_list(a[0]), a[1], a[2]))

  def do_lreverse(self, a):
    return tcl_join(reversed(tcl_list(a[0])))

  def do_lassign(self, a):
    items = tcl_list(a[0])
    for k, name in enumerate(a[1:]):
      self.put(name, items[k] if k<len(items) else "")
    return tcl_join(items[len(a)-1:])

  def do_lsort(self, a):
    items = tcl_list(a[-1])
    number = "-integer" in a or "-real" in a
    items.sort(key=( lambda t: tcl_number(t) or 0 ) if number else ( lambda t: [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", t)] if "-dictionary" in a else t ), reverse="-decreasing" in a)
    return tcl_join(dict.fromkeys(items) if "-unique" in a else items)

  def do_lsearch(self, a):
    items = tcl_list(a[-2])
    fits = re.compile(a[-1]).search if "-regexp" in a else ( a[-1].__eq__ if "-exact" in a else tcl_like(a[-1]).match )
    hits = [k for k, t in enumerate(items) if bool(fits(t))!=( "-not" in a )]
    if( "-inline" in a ):
      return tcl_join([items[k] for k in hits]) if "-all" in a else ( items[hits[0]] if hits else "" )
    return " ".join(str(k) for k in hits) if "-all" in a else str(hits[0] if hits else -1)

  def do_join(self, a):
    return ( a[1] if len(a)>1 else " " ).join(tcl_list(a[0]))

  def do_split(self, a):
    marks = a[1] if len(a)>1 else " \t\n\r"
    return tcl_join(re.split("["+re.escape(marks)+"]", a[0]) if marks else list(a[0])) if a[0] else ""

  def do_array(self, a):
    table, key, _ = self.home(a[1])
    own = table.get(key) if isinstance(table.get(key), dict) else None
    names = [n for n in own or {} if tcl_like(a[2]).match(n)] if len(a)>2 and a[0]!="set" else list(own or {})
    if( a[0]=="set" ):
      items = tcl_list(a[2])
      for name, value in zip(items[::2], items[1::2]):
        self.put(a[1]+"("+name+")", value)
      return ""
    if( a[0]=="unset" ):
      for name in names:
        del own[name]
      return ""
    return {"exists": str(int(own is not None)), "size": str(len(names)), "names": tcl_join(names), "get": tcl_join([t for n in names for t in (n, own[n])])}.get(a[0], "")

  def do_dict(self, a):
    if( a[0] in ("set", "create", "exists", "get", "keys", "values", "for") ):
      if( a[0]=="create" ):
        return tcl_join(a[1:])
      if( a[0]=="set" ):
        items = tcl_list(self.look(a[1]) or "")
        table = dict(zip(items[::2], items[1::2]))
        table[a[2]] = a[3]
        return self.put(a[1], tcl_join([t for q in table.items() for t in q]))
      items = tcl_list(a[2] if a[0]=="for" else a[1])
      table = dict(zip(items[::2], items[1::2]))
      if( a[0]=="for" ):
        return self.do_foreach([a[1], a[2], a[3]])
      if( a[0]=="exists" ):
        return str(int(a[2] in table))
      if( a[0]=="get" ):
        return table[a[2]] if len(a)>2 and a[2] in table else ( tcl_join(items) if len(a)<3 else self.get("") )
      return tcl_join(table if a[0]=="keys" else table.values())
    return ""

  # ---- commands: control ----
  def do_expr(self, a):
    return tcl_text(self.expr(" ".join(a)))

  def do_if(self, a):
    i = 0
    while( i<len(a) ):
      if( a[i]=="else" ):
        return self.run(a[i+1])
      if( a[i]=="elseif" ):
        i += 1
      elif( i ):
        return self.run(a[i])
      yes = self.truth(self.expr(a[i]))
      i += 2 if a[i+1]=="then" else 1
      if( yes ):
        return self.run(a[i])
      i += 1
    return ""

  def again(self, body):
    """One round of a loop. False when it ends the loop."""
    self.count += 1
    if( self.count>TCL_LIMIT ):
      raise TclJump("limit")
    try:
      self.run(body)
    except TclJump as jump:
      if( jump.kind not in ("break", "continue") ):
        raise
      return jump.kind=="continue"
    return True

  def do_while(self, a):
    while( self.truth(self.expr(a[0])) and self.again(a[1]) ):
      pass

  def do_for(self, a):
    self.run(a[0])
    while( self.truth(self.expr(a[1])) and self.again(a[3]) ):
      self.run(a[2])

  def do_foreach(self, a):
    lists = [(tcl_list(a[k]), tcl_list(a[k+1])) for k in range(0, len(a)-1, 2)]
    rounds = max(-(-len(items)//len(names)) for names, items in lists)
    for r in range(rounds):
      for names, items in lists:
        for k, name in enumerate(names):
          at = r*len(names)+k
          self.put(name, items[at] if at<len(items) else "")
      if( not self.again(a[-1]) ):
        break

  def do_switch(self, a):
    kind = "-exact"
    while( a[0].startswith("-") and len(a)>2 ):
      kind = a[0] if a[0]!="--" else kind
      a = a[1:]
    pairs = tcl_list(a[1]) if len(a)==2 else a[1:]
    for k in range(0, len(pairs)-1, 2):
      fits = {"-glob": lambda p: tcl_like(p).match(a[0]), "-regexp": lambda p: re.search(p, a[0])}.get(kind, lambda p: p==a[0])
      chosen = ( pairs[k]=="default" and k==len(pairs)-2 ) or fits(pairs[k])
      if( chosen ):
        while( pairs[k+1]=="-" and k+3<len(pairs) ):
          k += 2
        return self.run(pairs[k+1])
    return ""

  def do_break(self, a):
    raise TclJump("break")

  def do_continue(self, a):
    raise TclJump("continue")

  def do_return(self, a):
    raise TclJump("return", a[-1] if a and not ( len(a)%2==0 and a[-2].startswith("-") ) else "")

  def do_exit(self, a):
    raise TclJump("return")

  def do_error(self, a):
    raise TclError(a[0])

  def do_catch(self, a):
    out = ""
    code = 0
    try:
      out = self.run(a[0])
    except TclError as err:
      out = str(err)
      code = 1
    except TclJump as jump:
      if( jump.kind=="limit" ):
        raise
      out = jump.value
      code = {"return": 2, "break": 3, "continue": 4}[jump.kind]
    if( len(a)>1 ):
      self.put(a[1], out)
    return str(code)

  def do_proc(self, a):
    self.procs[re.sub(r"^::", "", a[0])] = (tcl_list(a[1]), a[2])

  def do_eval(self, a):
    return self.run(self.do_concat(a) if len(a)>1 else a[0])

  def do_uplevel(self, a):
    count = re.match(r"#?\d+$", a[0])
    saved = self.frames
    self.frames = saved[:1] if a[0].startswith("#") else saved[:max(1, len(saved)-int(a[0] if count else 1))]
    try:
      return self.do_eval(a[1:] if count else a)
    finally:
      self.frames = saved

  def do_namespace(self, a):
    return self.run(a[2]) if a[0]=="eval" else ""

  def do_global(self, a):
    if( len(self.frames)>1 ):
      for name in a:
        self.frames[-1][1][name] = (self.globals, re.sub(r"^::", "", name))

  def do_variable(self, a):
    self.do_global(a[:1])
    if( len(a)>1 ):
      self.globals[a[0]] = a[1]

  def do_upvar(self, a):
    count = re.match(r"#?\d+$", a[0]) and len(a)%2
    up = self.frames[0 if a[0].startswith("#") else max(0, len(self.frames)-1-int(a[0] if count else 1))]
    a = a[1:] if count else a
    for far, near in zip(a[::2], a[1::2]):
      self.frames[-1][1][near] = up[1].get(far, (up[0], far))

  # ---- commands: texts ----
  def do_string(self, a):
    text = a[-1]
    if( a[0] in ("equal", "compare") ):
      x, y = [t.lower() for t in a[-2:]] if "-nocase" in a else a[-2:]
      return str(int(x==y) if a[0]=="equal" else ( x>y )-( x<y ))
    if( a[0]=="match" ):
      x, y = [t.lower() for t in a[-2:]] if "-nocase" in a else a[-2:]
      return str(int(bool(tcl_like(x).match(y))))
    if( a[0] in ("first", "last") ):
      return str(a[2].find(a[1]) if a[0]=="first" else a[2].rfind(a[1]))
    if( a[0]=="index" ):
      return "".join(self.span(a[1], a[2], a[2]))
    if( a[0]=="range" ):
      return "".join(self.span(a[1], a[2], a[3]))
    if( a[0]=="map" ):
      pairs = tcl_list(a[-2])
      table = dict(reversed(list(zip(pairs[::2], pairs[1::2]))))
      return re.sub("|".join(re.escape(t) for t in pairs[::2] if t), lambda m: table[m.group(0)], text) if any(pairs[::2]) else text
    if( a[0]=="repeat" ):
      return a[1]*min(int(a[2]), 10000)
    if( a[0]=="is" ):
      number = tcl_number(text)
      return str(int({"integer": isinstance(number, int), "double": number is not None, "alpha": text.isalpha(), "digit": text.isdigit(), "alnum": text.isalnum(), "boolean": text.lower() in TCL_TRUTH or text in ("0", "1")}.get(a[1], False)))
    if( a[0] in ("trim", "trimleft", "trimright") ):
      marks = a[2] if len(a)>2 else None
      return {"trim": a[1].strip, "trimleft": a[1].lstrip, "trimright": a[1].rstrip}[a[0]](marks)
    return {"length": lambda: str(len(text)), "tolower": text.lower, "toupper": text.upper, "totitle": text.capitalize, "reverse": lambda: text[::-1], "cat": lambda: "".join(a[1:])}[a[0]]()

  def do_format(self, a):
    values = iter(a[1:])

    def one(m):
      kind = m.group(0)[-1]
      if( kind=="%" ):
        return "%"
      value = next(values, "")
      number = tcl_number(value)
      return m.group(0) % ( value if kind=="s" else ( float(number) if kind in "feEgG" else int(number) ) )
    return re.sub(r"%[-+ 0#]*\d*(?:\.\d+)?[%sdiouxXfeEgGc]", one, a[0])

  @staticmethod
  def pattern(a):
    """Options of regexp and regsub, and the other arguments."""
    options = []
    while( a and a[0].startswith("-") ):
      options.append(a[0])
      a = a[1:]
      if( options[-1]=="--" ):
        break
    return options, a

  def do_regexp(self, a):
    options, a = self.pattern(a)
    m = re.compile(a[0], re.I if "-nocase" in options else 0).search(a[1])
    found = [m.group(0)]+[g or "" for g in m.groups()] if m else []
    if( "-inline" in options ):
      return tcl_join(found)
    for k, name in enumerate(a[2:] if m else []):
      self.put(name, found[k] if k<len(found) else "")
    return str(int(bool(m)))

  def do_regsub(self, a):
    options, a = self.pattern(a)

    def by(m):
      return re.sub(r"\\(\d)|&", lambda q: ( m.group(int(q.group(1))) or "" ) if q.group(1) else m.group(0), a[2])
    out, count = re.compile(a[0], re.I if "-nocase" in options else 0).subn(by, a[1], count=0 if "-all" in options else 1)
    if( len(a)>3 ):
      self.put(a[3], out)
      return str(count)
    return out

  # ---- commands: files and information ----
  def do_info(self, a):
    if( a[0]=="exists" ):
      table, key, index = self.home(a[1])
      return str(int(self.look(a[1]) is not None or ( index is None and isinstance(table.get(key), dict) )))
    if( a[0]=="script" ):
      return self.reading[-1] if self.reading else ""
    if( a[0] in ("commands", "procs") ):
      own = [n[3:] for n in dir(self) if n.startswith("do_")] if a[0]=="commands" else []
      fits = tcl_like(re.sub(r"^::", "", a[1]) if len(a)>1 else "*")
      return tcl_join([n for n in list(self.procs)+own if fits.match(n)])
    return "8.6" if a[0]=="tclversion" else ""

  def do_file(self, a):
    path = a[1] if len(a)>1 else ""
    if( a[0]=="join" ):
      return os.path.join(*a[1:])
    if( a[0] in ("exists", "isfile", "isdirectory", "readable") ):
      hit = self.find(path)
      return str(int(hit is not None and {"isfile": os.path.isfile, "isdirectory": os.path.isdir}.get(a[0], os.path.exists)(hit)))
    return {
      "dirname": lambda: os.path.dirname(path.rstrip("/")) or ( "/" if path.startswith("/") else "." )
     ,"tail": lambda: os.path.basename(path.rstrip("/"))
     ,"rootname": lambda: os.path.splitext(path)[0]
     ,"extension": lambda: os.path.splitext(path)[1]
     ,"normalize": lambda: os.path.abspath(path)
     ,"nativename": lambda: path
     ,"split": lambda: tcl_join(( ["/"] if path.startswith("/") else [] )+[t for t in path.split("/") if t])
    }.get(a[0], lambda: "")()

  def do_glob(self, a):
    folder = ""
    tails = "-tails" in a
    while( a and a[0].startswith("-") ):
      word = a[0]
      a = a[1:]
      if( word=="--" ):
        break
      if( word in ("-directory", "-dir", "-path", "-types") ):
        folder = a[0] if word in ("-directory", "-dir") else folder
        a = a[1:]
    out = []
    for item in a:
      for base in ( [folder] if folder else [os.path.dirname(self.reading[-1]), os.getcwd()] ):
        hits = sorted(glob.glob(os.path.join(base, item)))
        out += [os.path.relpath(p, folder) if tails and folder else p for p in hits if p not in out]
        if( hits ):
          break
    return tcl_join(out)

  def do_pwd(self, a):
    return os.getcwd()

  def do_load_upf(self, a):
    names = []
    k = 0
    while( k<len(a) ):
      if( a[k].startswith("-") ):
        k += 1 if a[k]=="-hide_globals" else 2
      else:
        names.append(a[k])
        k += 1
    self.read(names[0] if names else "")
    return "1"

  def do_load_upf_protected(self, a):
    """The variables of the loaded file stay in it."""
    was = {k: dict(v) if isinstance(v, dict) else v for k, v in self.globals.items()}
    try:
      return self.do_load_upf(a)
    finally:
      self.globals.clear()
      self.globals.update(was)

  def do_source(self, a):
    names = [t for t in a if not t.startswith("-") and t!="utf-8"]
    self.read(names[-1] if names else "")

  do_read_sdc = do_source
  do_read_upf = do_source
