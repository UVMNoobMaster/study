#!/usr/bin/env python3
"""rtlsch_uvm : a UVM testbench as a hierarchy that rtlsch can draw.

Nothing is simulated. slang reads the classes and answers what a name means. A
small interpreter then follows the code that builds a testbench: the initial
blocks that use the UVM, the constructors, and the build, connect,
end_of_elaboration and start_of_simulation phases of every test. Calls into the
UVM library are answered here: factory, uvm_config_db, ports and phases. What the
constructors of FIFOs, sequencers and similar library components create is read
from the library itself.

A value that only a simulation can tell is UNKNOWN. A branch that depends on one
is followed both ways, and what it creates is marked as uncertain.
"""
import json
import os
import re

from pyslang import ast

SK = ast.SymbolKind

# packages of the UVM library
LIBRARY = ("uvm_pkg", "cdns_uvm_pkg", "cdns_uvmapi", "questa_uvm_pkg", "ovm_pkg")
# folders of the library whose code is followed, because it creates components
FOLLOW = ("comps", "tlm1", "tlm2")
FOLLOW_FILES = ("uvm_sequencer", "uvm_push_sequencer", "uvm_reg_predictor", "uvm_pool", "uvm_queue")
# verification IP: names of vendors, and names or folders that say so
RE_VIP = re.compile(r"^(cdn|denali|svt_|mvc_|apci_|aucie|avery_|qvip_|snps_|synopsys_|truechip)", re.I)
RE_VIP_PART = re.compile(r"(^|_)vip(_|$)", re.I)
RE_USES = re.compile(r"\b(uvm_\w+|run_test)\b|\w\s*::\s*\w")
RE_FIELD = re.compile(r"`uvm_field_(\w+)\s*\(\s*(\w+)")

BUILD = "build_phase"
AFTER_BUILD = ("connect_phase", "end_of_elaboration_phase", "start_of_simulation_phase")
OLD_NAMES = {"build_phase": "build", "connect_phase": "connect", "end_of_elaboration_phase": "end_of_elaboration", "start_of_simulation_phase": "start_of_simulation", "run_phase": "run"}
RUN_PHASES = (
  "run_phase", "pre_reset_phase", "reset_phase", "post_reset_phase", "pre_configure_phase", "configure_phase"
 ,"post_configure_phase", "pre_main_phase", "main_phase", "post_main_phase", "pre_shutdown_phase", "shutdown_phase"
 ,"post_shutdown_phase"
)

STEPS = 4000000       # calls and turns of loops in one test
DEPTH = 120           # nested calls
TURNS = 20000         # turns of one loop while the testbench is built
TURNS_RUN = 64        # turns of one loop while sequences are followed
NEXT, BREAK, CONTINUE, RETURN = 0, 1, 2, 3
SLIPS = (TypeError, ValueError, KeyError, AttributeError, IndexError, ZeroDivisionError, OverflowError, RuntimeError)


class Budget(Exception):
  """The code needs more steps than it may take."""


# ---------------------------------------------------------------------------
# values
# ---------------------------------------------------------------------------
class Unknown:
  """What only a simulation can tell."""
  __slots__ = ()

  def __bool__(self):
    return False

  def __repr__(self):
    return "?"


U = Unknown()


class Enum(int):
  """Value of an enumeration that knows its name."""

  def __new__(cls, value, name="", names=None):
    self = int.__new__(cls, value)
    self.name = name
    self.names = names or {}
    return self


class Struct(dict):
  """Value of a structure."""


class Pattern:
  """'{...}, which gets its meaning from the type of the target."""
  __slots__ = ("items", "keys", "other")

  def __init__(self, items, keys, other):
    self.items = items
    self.keys = keys
    self.other = other


class Obj:
  """An object of a class. v holds its variables: {symbol: value}"""
  __slots__ = ("cls", "v", "name", "site")

  def __init__(self, cls, name=""):
    self.cls = cls
    self.v = {}
    self.name = name
    self.site = None


class Comp(Obj):
  """A component of the hierarchy, or one of its ports."""
  __slots__ = ("up", "kids", "full", "port", "least", "links", "over", "maybe", "runs", "notes", "fields")

  def __init__(self, cls, name=""):
    super().__init__(cls, name)
    self.up = None
    self.kids = {}
    self.full = name
    self.port = ""
    self.least = 0
    self.links = []
    self.over = None
    self.maybe = False
    self.runs = []
    self.notes = []
    self.fields = {}


class Ghost(Comp):
  """An object of a class whose source is missing, or something inside of it."""
  __slots__ = ("tname",)

  def __init__(self, tname, name="", up=None):
    super().__init__(None, name)
    self.tname = tname
    self.up = up


class TypeRef:
  """What T::get_type() gives."""
  __slots__ = ("info", "tname")

  def __init__(self, info, tname=""):
    self.info = info
    self.tname = tname or (info.shown if info is not None else "")


class Iface:
  """An interface instance."""
  __slots__ = ("path", "sym", "modport")

  def __init__(self, path, sym, modport=""):
    self.path = path
    self.sym = sym
    self.modport = modport

  @property
  def body(self):
    """What the interface holds, None when its source is missing"""
    return getattr(self.sym, "body", None)

  @property
  def type(self):
    """Name of its definition"""
    if( self.sym is None ):
      return "interface"
    return self.sym.definition.name if self.body is not None else self.sym.definitionName


class Slot:
  """A local variable. A static one keeps its value between calls."""
  __slots__ = ("name", "ty", "static")

  def __init__(self, name, ty, static=False):
    self.name = name
    self.ty = ty
    self.static = static


class Frame:
  """Variables of one call."""
  __slots__ = ("this", "v", "ret", "last", "fn", "scope")

  def __init__(self, this, fn=None, scope=""):
    self.this = this
    self.v = {}
    self.ret = U
    self.last = 0
    self.fn = fn
    self.scope = scope


def copy(val):
  """Arrays and structures are assigned by value."""
  if( type(val) is list ):
    return [copy(x) for x in val]
  if( type(val) in (dict, Struct) ):
    return type(val)((k, copy(x)) for k, x in val.items())
  return val


def truth(val):
  """True, False, or None when nobody knows."""
  if( val is U or isinstance(val, Ghost) ):
    return None
  if( val is None ):
    return False
  if( isinstance(val, (Obj, Iface, TypeRef)) ):
    return True
  return bool(val)


def plain_int(val):
  """Python number of a slang integer."""
  if( isinstance(val, int) ):
    return val
  try:
    return U if val.hasUnknown else int(val)
  except SLIPS:
    return U


def nodes(items):
  """The parts of a list without its commas."""
  return [x for x in items if type(x).__name__!="Token"] if items is not None else []


def text_of(node):
  """Source text without comments and line breaks."""
  if( node is None ):
    return ""
  out = re.sub(r"/\*.*?\*/|//[^\n]*", " ", str(node), flags=re.S)
  return re.sub(r"\s+", " ", out).strip()


def neat(name):
  """32'd32 -> 32 in the name of a type."""
  return re.sub(r"\b\d+'s?d(\d+)", r"\1", name)


def without_params(path):
  """pkg::name#(int,other#(4))::type_id -> pkg::name::type_id"""
  out = ""
  depth = 0
  for ch in path.replace("#(", "("):
    if( ch=="(" ):
      depth += 1
    if( depth==0 ):
      out += ch
    if( ch==")" ):
      depth -= 1
  return out


def glob_match(pattern, text):
  """Scopes of uvm_config_db: * ? + , or /a regular expression/"""
  is_regex = len(pattern)>2 and pattern[0]=="/" and pattern[-1]=="/"
  if( is_regex ):
    try:
      return re.search(pattern[1:-1], text) is not None
    except re.error:
      return False
  want = "".join({"*": ".*", "?": ".", "+": ".+"}.get(ch, re.escape(ch)) for ch in pattern)
  return re.fullmatch(want, text, re.S) is not None


def leads_to(pattern, start):
  """Can a scope mean something whose path begins like this?"""
  return any(glob_match(pattern[:k], start) for k in range(1, len(pattern)))


# ---------------------------------------------------------------------------
# types and classes
# ---------------------------------------------------------------------------
class Ty:
  """Type of a variable, as far as it matters here.
  k: int str real class vif list fixed dict struct other"""
  __slots__ = ("k", "w", "s", "el", "lo", "n", "down", "names", "sym", "fields", "tname")

  def __init__(self, k, w=0, s=False):
    self.k = k
    self.w = w
    self.s = s
    self.el = None
    self.lo = 0
    self.n = 0
    self.down = False
    self.names = None
    self.sym = None
    self.fields = None
    self.tname = ""


INT = Ty("int", 32, True)
STR = Ty("str")
REAL = Ty("real")
OTHER = Ty("other")
KEYWORDS = {
  "BitType": (1, False), "LogicType": (1, False), "RegType": (1, False), "ByteType": (8, True), "ShortIntType": (16, True)
 ,"IntType": (32, True), "LongIntType": (64, True), "IntegerType": (32, True), "TimeType": (64, False)
}


class Info:
  """What is known about a class."""

  def __init__(self, ip, sym):
    self.sym = sym
    self.name = sym.name
    self.path = without_params(sym.hierarchicalPath)
    self.shown = self.name+self.params(ip, sym)
    self.lib = self.path.split("::")[0] in LIBRARY
    self.members = {}
    base = sym.baseClass
    self.base = ip.info(base) if base is not None and base.canonicalType.kind==SK.ClassType else None
    self.hole = ""
    if( base is not None and self.base is None ):
      self.hole = ip.base_text(sym)
    elif( self.base is not None ):
      self.hole = self.base.hole
    self.chain = [self]+(self.base.chain if self.base is not None else [])
    self.names = {q.name for q in self.chain if q.lib}
    self.kind = self.guess(ip)
    self.ctor = None
    found = self.find("new")
    is_own = found is not None and without_params(found.hierarchicalPath)==self.path+"::new" and found.syntax is not None
    if( is_own ):
      self.ctor = found

  @staticmethod
  def params(ip, sym):
    """#(what the parameters of a class stand for)"""
    out = []
    for m in sym if sym.genericClass is not None else []:
      if( m.kind==SK.Parameter and m.isPortParam ):
        out.append(neat(str(m.value)))
      elif( m.kind==SK.TypeParameter and m.isPortParam ):
        out.append(ip.type_text(m.targetType.type))
    return "#("+", ".join(out)+")" if out else ""

  def guess(self, ip):
    """comp, port, seq, object or plain"""
    for name, kind in (("uvm_port_base", "port"), ("uvm_component", "comp"), ("uvm_sequence_base", "seq"), ("uvm_object", "object")):
      if( name in self.names ):
        return kind
    if( self.hole ):
      # the base class has no source: its registration macro tells what it is
      reg = self.find("type_id")
      text = str(reg.targetType.type) if reg is not None and reg.kind==SK.TypeAlias else ""
      if( "component_registry" in text ):
        return "comp"
      return "seq" if "object_registry" in text and self.find("body") is not None else "object"
    return "plain"

  def find(self, name):
    if( name not in self.members ):
      sym = self.sym.find(name)
      while( sym is not None and sym.kind==SK.TransparentMember ):
        sym = sym.wrapped
      self.members[name] = sym
    return self.members[name]

  def own(self):
    """The nearest class of the chain that is not part of the library."""
    return next((q for q in self.chain if not q.lib), None)


class Fn:
  """A function or task, compiled when it is called for the first time."""
  __slots__ = ("sub", "name", "owner", "lib", "native", "follow", "static", "virtual", "args", "body", "result", "info", "supers")

  def __init__(self, ip, sub):
    self.sub = sub
    self.name = sub.name
    parts = without_params(sub.hierarchicalPath).split("::")
    self.owner = parts[-2] if len(parts)>2 or parts[0] not in LIBRARY else ""
    self.lib = parts[0] in LIBRARY
    self.native = None
    if( self.lib ):
      self.native = getattr(ip.lib, (self.owner or "pkg")+"__"+self.name, None) or getattr(ip.lib, "any__"+self.name, None)
    self.follow = not self.lib or ip.follows(sub)
    self.static = False
    self.virtual = False
    self.args = None
    self.body = None
    self.result = None
    self.info = None
    self.supers = False
    if( sub.kind==SK.Subroutine ):
      this = sub.thisVar
      self.static = this is None
      self.virtual = bool(sub.isVirtual)
      if( this is not None and this.type.canonicalType.kind==SK.ClassType ):
        self.info = ip.info(this.type)


class Call:
  """The arguments of one call. They are read when somebody asks for them."""
  __slots__ = ("fr", "args", "names", "node", "sub")

  def __init__(self, fr, args=(), names=None, node=None, sub=None):
    self.fr = fr
    self.args = args
    self.names = names or {}
    self.node = node
    self.sub = sub

  def pair(self, k, name=""):
    if( k<len(self.args) and self.args[k] is not None ):
      return self.args[k]
    return self.names.get(name)

  def val(self, k, name="", other=U):
    pair = self.pair(k, name)
    return other if pair is None else pair[0](self.fr)

  def put(self, k, name, value):
    pair = self.pair(k, name)
    if( pair is not None and pair[1] is not None ):
      pair[1]()(self.fr, value)

  def has(self, k, name=""):
    return self.pair(k, name) is not None


def fixed(*values):
  """Arguments that are values already."""
  return [((lambda v: lambda fr: v)(v), None) for v in values]


# ---------------------------------------------------------------------------
# from syntax to Python functions
# ---------------------------------------------------------------------------
def nothing(fr):
  return U


def equal(a, b):
  """1, 0, or UNKNOWN."""
  is_unsure = a is U or b is U or isinstance(a, Ghost)!=isinstance(b, Ghost) and a is not None and b is not None
  if( is_unsure ):
    return U
  if( isinstance(a, Iface) and isinstance(b, Iface) ):
    return int(a.path==b.path)
  if( isinstance(a, TypeRef) and isinstance(b, TypeRef) ):
    return int(a.tname==b.tname)
  is_handle = isinstance(a, (Obj, Iface, TypeRef)) or isinstance(b, (Obj, Iface, TypeRef)) or a is None or b is None
  if( is_handle ):
    return int(a is b)
  if( isinstance(a, str)!=isinstance(b, str) ):
    return int(as_text(a)==as_text(b))
  return int(a==b)


def as_text(val):
  """Bytes of a number as a string."""
  if( isinstance(val, int) ):
    out = ""
    val = max(int(val), 0)
    while( val ):
      out = chr(val&255)+out
      val >>= 8
    return out
  return val


def as_number(val):
  if( isinstance(val, str) ):
    out = 0
    for ch in val:
      out = out<<8|ord(ch)&255
    return out
  return val


def divide(a, b):
  if( isinstance(a, float) or isinstance(b, float) ):
    return a/b
  out = abs(a)//abs(b)
  return out if (a<0)==(b<0) else -out


BINARY = {
  "+": lambda a, b: a+b
 ,"-": lambda a, b: a-b
 ,"*": lambda a, b: a*b
 ,"/": divide
 ,"%": lambda a, b: a-b*divide(a, b)
 ,"**": lambda a, b: a**b if b<=4096 else U
 ,"<": lambda a, b: int(a<b)
 ,"<=": lambda a, b: int(a<=b)
 ,">": lambda a, b: int(a>b)
 ,">=": lambda a, b: int(a>=b)
 ,"&": lambda a, b: a&b
 ,"|": lambda a, b: a|b
 ,"^": lambda a, b: a^b
 ,"~^": lambda a, b: ~(a^b)
 ,"^~": lambda a, b: ~(a^b)
 ,"<<": lambda a, b: a<<b if b<=8192 else U
 ,"<<<": lambda a, b: a<<b if b<=8192 else U
 ,">>": lambda a, b: a>>b
 ,">>>": lambda a, b: a>>b
}
EQUAL = {"==": 1, "===": 1, "==?": 1, "!=": 0, "!==": 0, "!=?": 0}
STEP = {"++": 1, "--": -1}


class Maker:
  """Compiles the syntax of one function or block. e_* are expressions, which
  become f(frame) -> value, s_* are statements, which become f(frame) -> signal."""

  def __init__(self, ip, scope, fn=None):
    self.ip = ip
    self.fn = fn
    self.scope = scope
    self.ctx = ast.ASTContext(scope, ast.LookupLocation.max)
    self.names = [{}]

  # ---- names and types ----
  def later(self):
    """The same names, for something that is compiled when it is needed."""
    other = Maker(self.ip, self.scope, self.fn)
    other.names = list(self.names)
    return other

  def slot(self, name):
    for level in reversed(self.names):
      if( name in level ):
        return level[name]
    return None

  def declare(self, name, ty, static=False):
    slot = Slot(name, ty, static)
    self.names[-1][name] = slot
    return slot

  def find(self, node):
    """What slang knows under a name."""
    res = ast.LookupResult()
    try:
      ast.Lookup.name(node, self.ctx, ast.LookupFlags.None_, res)
    except SLIPS:
      return None
    sym = res.found
    while( sym is not None and sym.kind==SK.TransparentMember ):
      sym = sym.wrapped
    return sym

  def type_name(self, node):
    """Ty of a name that stands for a type, or None."""
    sym = self.find(node)
    if( sym is None ):
      return None
    if( sym.kind==SK.TypeParameter ):
      return self.ip.type_of(sym.targetType.type)
    return self.ip.type_of(sym) if hasattr(sym, "canonicalType") else None

  def type_node(self, node):
    """Ty of the syntax of a data type."""
    kind = node.kind.name
    if( kind in KEYWORDS ):
      width, signed = KEYWORDS[kind]
      sign = node.signing.valueText if node.signing else ""
      out = Ty("int", width, signed if not sign else sign=="signed")
      for dim in reversed(nodes(node.dimensions)):
        out = self.packed(out, dim)
      return out
    if( kind=="StringType" ):
      return STR
    if( kind in ("RealType", "ShortRealType", "RealTimeType") ):
      return REAL
    if( kind=="VirtualInterfaceType" ):
      return Ty("vif")
    if( kind in ("NamedType", "IdentifierName", "ScopedName", "ClassName") ):
      name = node.name if kind=="NamedType" else node
      out = self.type_name(name)
      if( out is None or out.k=="other" ):
        out = Ty("other")
        out.tname = text_of(name)
      return out
    return OTHER

  def bounds(self, dim):
    """(left, right) of [left:right] or [size], None for the other dimensions."""
    spec = dim.specifier
    if( spec is None or spec.kind.name!="RangeDimensionSpecifier" ):
      return None
    sel = spec.selector
    fr = Frame(None)
    if( sel.kind.name=="BitSelect" ):
      size = self.expr(sel.expr)(fr)
      return (0, size-1) if isinstance(size, int) else None
    left = self.expr(sel.left)(fr)
    right = self.expr(sel.right)(fr)
    return (left, right) if isinstance(left, int) and isinstance(right, int) else None

  def packed(self, ty, dim):
    ends = self.bounds(dim)
    if( ends is None ):
      return ty
    out = Ty("int", ty.w*(abs(ends[0]-ends[1])+1), ty.s)
    out.el = ty
    out.lo = min(ends)
    return out

  def with_dims(self, ty, dims):
    """Type of a declarator with unpacked dimensions."""
    for dim in reversed(nodes(dims)):
      ends = self.bounds(dim)
      spec = dim.specifier
      kind = spec.kind.name if spec is not None else ""
      if( ends is not None ):
        out = Ty("fixed")
        out.lo = min(ends)
        out.n = abs(ends[0]-ends[1])+1
        out.down = ends[0]>ends[1]
      elif( kind=="RangeDimensionSpecifier" or kind=="WildcardDimensionSpecifier" ):
        out = Ty("dict")
      else:
        out = Ty("list")
      out.el = ty
      ty = out
    return ty

  def ty(self, node):
    """Static type of an expression, or None."""
    kind = node.kind.name
    if( kind=="IdentifierName" ):
      slot = self.slot(node.identifier.valueText)
      return slot.ty if slot is not None else self.ip.sym_type(self.find(node))
    if( kind=="IdentifierSelectName" ):
      slot = self.slot(node.identifier.valueText)
      out = slot.ty if slot is not None else self.ip.sym_type(self.bare(node))
      return self.ty_select(out, node.selectors)
    if( kind=="ScopedName" ):
      if( node.separator.valueText=="::" ):
        return self.ip.sym_type(self.find(node))
      if( node.left.kind.name=="SuperHandle" ):
        return self.ip.sym_type(self.find(node))
      name = node.right.identifier.valueText if hasattr(node.right, "identifier") else ""
      out = self.ip.member_type(self.ty(node.left), name)
      return self.ty_select(out, node.right.selectors) if node.right.kind.name=="IdentifierSelectName" else out
    if( kind=="MemberAccessExpression" ):
      return self.ip.member_type(self.ty(node.left), node.name.valueText)
    if( kind=="ElementSelectExpression" ):
      return self.ty_select(self.ty(node.left), [node.select])
    if( kind=="ParenthesizedExpression" ):
      return self.ty(node.expression)
    in_object = kind=="ThisHandle" and self.fn is not None and self.fn.info is not None
    if( in_object ):
      return self.ip.type_of(self.fn.info.sym)
    return None

  @staticmethod
  def ty_select(ty, selectors):
    for sel in nodes(selectors):
      if( ty is None ):
        return None
      what = sel.selector
      if( what is None or what.kind.name!="BitSelect" ):
        return Ty("list") if ty.k in ("list", "fixed") else INT
      ty = ty.el if ty.el is not None else ( INT if ty.k in ("int", "str") else None )
    return ty

  def bare(self, node):
    """Symbol of name[...] without the selection."""
    return self.ip.unqualified(self.scope, node.identifier.valueText)

  # ---- expressions ----
  def strip(self, node):
    """An argument without the property and sequence layers around it."""
    while( node is not None and node.kind.name in ("SimplePropertyExpr", "SimpleSequenceExpr", "ParenthesizedPropertyExpr", "ParenthesizedSequenceExpr") ):
      node = node.expr
    return node

  def expr(self, node):
    node = self.strip(node)
    if( node is None ):
      return nothing
    kind = node.kind.name
    made = getattr(self, "e_"+kind, None)
    if( made is not None ):
      return made(node)
    shape = type(node).__name__
    if( shape=="BinaryExpressionSyntax" ):
      return self.binary(node)
    if( shape in ("PrefixUnaryExpressionSyntax", "PostfixUnaryExpressionSyntax") ):
      return self.unary(node)
    if( shape in ("IntegerTypeSyntax", "KeywordTypeSyntax", "NamedTypeSyntax", "VirtualInterfaceTypeSyntax") ):
      ty = self.type_node(node)
      return lambda fr: ty
    return nothing

  @staticmethod
  def const(val):
    return lambda fr: val

  def e_StringLiteralExpression(self, node):
    return self.const(node.literal.valueText)

  def e_IntegerLiteralExpression(self, node):
    return self.const(plain_int(node.literal.value))

  def e_IntegerVectorExpression(self, node):
    hit = re.fullmatch(r"\s*(\d*)\s*'\s*(s?)([bdoh])\s*([0-9a-fxz?_\s]+)", text_of(node), re.I)
    digits = re.sub(r"[_\s]", "", hit.group(4)) if hit else "x"
    if( re.search(r"[xz?]", digits, re.I) ):
      return self.const(U)
    val = int(digits, {"b": 2, "d": 10, "o": 8, "h": 16}[hit.group(3).lower()])
    wide = int(hit.group(1) or 32)
    if( hit.group(2) and val>>(wide-1)&1 ):
      val -= 1<<wide
    return self.const(val)

  def e_UnbasedUnsizedLiteralExpression(self, node):
    return self.const({"'0": 0, "'1": -1}.get(text_of(node), U))

  def e_RealLiteralExpression(self, node):
    return self.const(float(text_of(node).replace("_", "")))

  def e_NullLiteralExpression(self, node):
    return self.const(None)

  def e_WildcardLiteralExpression(self, node):
    return lambda fr: fr.last

  def e_ParenthesizedExpression(self, node):
    return self.expr(node.expression)

  def e_MinTypMaxExpression(self, node):
    return self.expr(node.typ)

  def e_EmptyQueueExpression(self, node):
    return lambda fr: []

  def e_ThisHandle(self, node):
    return lambda fr: fr.this

  def e_IdentifierName(self, node):
    name = node.identifier.valueText
    slot = self.slot(name)
    if( slot is not None ):
      mem = self.ip.mem
      return (lambda fr: mem.get(slot, U)) if slot.static else (lambda fr: fr.v.get(slot, U))
    return self.symbol(self.find(node), node)

  def e_ClassName(self, node):
    return self.symbol(self.find(node), node)

  def symbol(self, sym, node):
    """Value of a name that slang has found."""
    ip = self.ip
    if( sym is None ):
      ip.lost(text_of(node))
      return nothing
    kind = sym.kind
    if( kind in (SK.Parameter, SK.EnumValue) ):
      return self.const(ip.constant(sym))
    if( kind==SK.ClassProperty ):
      if( sym.lifetime.name=="Static" ):
        return lambda fr: ip.glob(sym)
      return lambda fr: ip.prop(fr.this, sym) if isinstance(fr.this, Obj) else U
    if( kind in (SK.Subroutine, SK.MethodPrototype) ):
      return self.call_sub(sym, node, None)
    if( kind in (SK.Variable, SK.Net) ):
      return lambda fr: ip.glob(sym)
    if( kind in (SK.Instance, SK.InterfacePort, SK.Modport, SK.InstanceArray, SK.UninstantiatedDef) ):
      val = ip.instance(sym)
      return self.const(val)
    if( hasattr(sym, "canonicalType") or kind==SK.TypeParameter ):
      ty = self.type_name(node)
      return self.const(TypeRef(ty.sym) if ty is not None and ty.k=="class" else ty)
    return nothing

  def e_ScopedName(self, node):
    if( node.separator.valueText=="::" and node.left.kind.name=="LocalScope" ):
      return self.expr(node.right)
    if( node.separator.valueText=="::" ):
      sym = self.find(node)
      if( sym is None ):
        ghost = self.ghost_call(node, None)
        if( ghost is not None ):
          return ghost
      return self.symbol(sym, node)
    if( node.left.kind.name=="SuperHandle" ):
      sym = self.find(node)
      return self.call_sub(sym, node, None, True) if sym is not None and sym.kind==SK.Subroutine else self.symbol(sym, node)
    path = self.hierarchical(node)
    if( path is not None ):
      return path
    return self.member(self.expr(node.left), node.right)

  def member(self, base, right):
    """base.name or base.name[index]"""
    ip = self.ip
    name = right.identifier.valueText if hasattr(right, "identifier") else text_of(right)

    def get(fr):
      return ip.member(base(fr), name, fr)

    if( right.kind.name=="IdentifierSelectName" ):
      return self.selects(get, None, right.selectors)
    return get

  def hierarchical(self, node):
    """Value of a name that goes through the instances of the design, or None
    when its first part is a variable."""
    root = node
    while( root.kind.name=="ScopedName" ):
      root = root.left
    kind = root.kind.name
    if( kind not in ("IdentifierName", "IdentifierSelectName", "RootScope") ):
      return None
    if( kind!="RootScope" ):
      if( self.slot(root.identifier.valueText) is not None ):
        return None
      sym = self.bare(root)
      if( sym is not None and sym.kind not in (SK.Instance, SK.InstanceArray, SK.GenerateBlock, SK.GenerateBlockArray, SK.Definition) ):
        return None
      is_iface = sym is not None and sym.kind==SK.Instance and sym.isInterface
      if( is_iface ):
        return None
    rest = []
    at = node
    while( at.kind.name=="ScopedName" ):
      sym = self.find(at)
      right = at.right
      name = right.identifier.valueText if hasattr(right, "identifier") else ""
      hit = sym is not None and (sym.name==name or right.kind.name=="IdentifierSelectName")
      if( hit ):
        get = self.symbol(sym, at)
        for part in reversed(rest):
          get = self.member(get, part)
        return get
      rest.append(right)
      at = at.left
    return nothing

  def e_MemberAccessExpression(self, node):
    base = self.expr(node.left)
    name = node.name.valueText
    ip = self.ip
    return lambda fr: ip.member(base(fr), name, fr)

  def e_IdentifierSelectName(self, node):
    slot = self.slot(node.identifier.valueText)
    if( slot is not None ):
      mem = self.ip.mem
      base = (lambda fr: mem.get(slot, U)) if slot.static else (lambda fr: fr.v.get(slot, U))
      return self.selects(base, slot.ty, node.selectors)
    sym = self.bare(node)
    if( sym is not None and sym.kind in (SK.InstanceArray, SK.Instance) ):
      return self.symbol(self.find(node), node)
    return self.selects(self.symbol(sym, node), self.ip.sym_type(sym), node.selectors)

  def e_ElementSelectExpression(self, node):
    return self.selects(self.expr(node.left), self.ty(node.left), [node.select])

  def selects(self, base, ty, selectors):
    for sel in nodes(selectors):
      base = self.select(base, ty, sel.selector)
      ty = self.ty_select(ty, [sel])
    return base

  def select(self, base, ty, sel):
    ip = self.ip
    if( sel is None ):
      return nothing
    if( sel.kind.name=="BitSelect" ):
      index = self.expr(sel.expr)

      def one(fr):
        box = base(fr)
        return ip.item(box, self.within(fr, box, index), ty)

      return one
    left = self.expr(sel.left)
    right = self.expr(sel.right)
    how = sel.kind.name

    def part(fr):
      box = base(fr)
      return ip.part(box, self.within(fr, box, left), self.within(fr, box, right), how, ty)

    return part

  @staticmethod
  def within(fr, box, index):
    """An index in which $ stands for the last element."""
    old = fr.last
    fr.last = len(box)-1 if type(box) is list else 0
    out = index(fr)
    fr.last = old
    return out

  def e_ConditionalExpression(self, node):
    conds = [self.expr(c.expr) for c in nodes(node.predicate.conditions)]
    left = self.expr(node.left)
    right = self.expr(node.right)

    def choose(fr):
      known = [truth(c(fr)) for c in conds]
      if( False in known ):
        return right(fr)
      if( None not in known ):
        return left(fr)
      a = left(fr)
      b = right(fr)
      return a if a is b or equal(a, b)==1 else ( a if b is None else b if a is None else U )

    return choose

  def e_ConcatenationExpression(self, node):
    parts = [(self.expr(x), self.ty(x)) for x in nodes(node.expressions)]

    def join(fr):
      vals = [(p(fr), ty) for p, ty in parts]
      if( any(isinstance(v, (list, Obj)) or v is None for v, _ in vals) ):
        out = []
        for v, _ in vals:
          out += copy(v) if isinstance(v, list) else [v]
        return out
      if( any(isinstance(v, str) for v, _ in vals) ):
        return "".join("?" if v is U else str(as_text(v)) for v, _ in vals)
      if( any(v is U or not isinstance(v, int) or ty is None for v, ty in vals) ):
        return U
      out = 0
      for v, ty in vals:
        out = out<<ty.w|v&((1<<ty.w)-1)
      return out

    return join

  def e_MultipleConcatenationExpression(self, node):
    count = self.expr(node.expression)
    part = self.expr(node.concatenation)

    def repeat(fr):
      n = count(fr)
      val = part(fr)
      known = isinstance(val, str) and isinstance(n, int) and 0<=n<=65536
      return val*n if known else U

    return repeat

  def e_AssignmentPatternExpression(self, node):
    pattern = node.pattern
    kind = pattern.kind.name
    if( kind=="StructuredAssignmentPattern" ):
      keys = {}
      other = None
      for item in nodes(pattern.items):
        key = text_of(item.key)
        if( key=="default" ):
          other = self.expr(item.expr)
        else:
          keys[key] = (self.expr(item.key), self.expr(item.expr))
      return lambda fr: Pattern([], {k: (q[0](fr), q[1](fr)) for k, q in keys.items()}, other(fr) if other else None)
    items = [self.expr(x) for x in nodes(pattern.items)]
    if( kind=="ReplicatedAssignmentPattern" ):
      count = self.expr(pattern.countExpr)

      def many(fr):
        n = count(fr)
        return Pattern([i(fr) for _ in range(n if isinstance(n, int) and n<=65536 else 0) for i in items], {}, None)

      return many
    return lambda fr: Pattern([i(fr) for i in items], {}, None)

  def e_InsideExpression(self, node):
    val = self.expr(node.expr)
    ranges = self.ranges(node.ranges)
    return lambda fr: ranges(fr, val(fr))

  def ranges(self, node):
    """{a, [b:c]} as a test f(frame, value)"""
    tests = []
    for item in nodes(node.valueRanges):
      if( item.kind.name=="ValueRangeExpression" ):
        tests.append((self.expr(item.left), self.expr(item.right)))
      else:
        tests.append((self.expr(item), None))

    def check(fr, val):
      out = 0
      for low, high in tests:
        a = low(fr)
        if( high is None ):
          hits = [equal(val, x) for x in a] if isinstance(a, list) else [equal(val, a)]
        else:
          b = high(fr)
          vague = val is U or a is U or b is U
          hits = [U if vague else int(a<=val<=b)]
        if( 1 in [h for h in hits if h is not U] ):
          return 1
        if( any(h is U for h in hits) ):
          out = U
      return out

    return check

  def e_CastExpression(self, node):
    val = self.expr(node.right)
    left = node.left
    ip = self.ip
    ty = self.type_node(left) if left.kind.name not in ("IntegerLiteralExpression", "ParenthesizedExpression") else None
    if( ty is None or ty.k=="other" ):
      return val
    return lambda fr: ip.fit(val(fr), ty)

  def e_SignedCastExpression(self, node):
    return self.expr(node.inner)

  def e_TimingControlExpression(self, node):
    return self.expr(node.expr)

  # ---- operators ----
  def unary(self, node):
    text = node.operatorToken.valueText
    val = self.expr(node.operand)
    if( text in STEP ):
      put = self.put(node.operand)
      step = STEP[text]
      late = type(node).__name__=="PostfixUnaryExpressionSyntax"

      def count(fr):
        old = val(fr)
        new = old+step if isinstance(old, (int, float)) else U
        put(fr, new)
        return old if late else new

      return count
    if( text=="!" ):

      def invert(fr):
        known = truth(val(fr))
        return U if known is None else int(not known)

      return invert
    ty = self.ty(node.operand)
    mask = (1<<ty.w)-1 if ty is not None and ty.k=="int" else (1<<32)-1

    def apply(fr):
      v = val(fr)
      if( not isinstance(v, (int, float)) ):
        return U
      if( text in ("+", "-") ):
        return v if text=="+" else -v
      bits = int(v)&mask
      if( text=="~" ):
        return ~int(v)
      flip = text in ("~&", "~|", "~^", "^~")
      out = {"&": bits==mask, "|": bits!=0, "^": bin(bits).count("1")&1}[text.strip("~") or "^"]
      return int(bool(out)!=flip)

    return apply

  def binary(self, node):
    text = node.operatorToken.valueText
    kind = node.kind.name
    if( "Assignment" in kind ):
      return self.assignment(node, text)
    left = self.expr(node.left)
    right = self.expr(node.right)
    if( text in EQUAL ):
      want = EQUAL[text]

      def compare(fr):
        same = equal(left(fr), right(fr))
        return U if same is U else int(same==want)

      return compare
    if( text in ("&&", "||", "->") ):
      # the right side is not read when the left one decides
      stop = text=="||"

      def logic(fr):
        a = truth(left(fr))
        if( text=="->" and a is not None ):
          a = not a
        halt = stop or text=="->"
        if( a is halt ):
          return int(halt)
        b = truth(right(fr))
        if( b is halt ):
          return int(halt)
        return U if a is None or b is None else int(b)

      return logic
    if( text=="<->" ):

      def same(fr):
        a = truth(left(fr))
        b = truth(right(fr))
        return U if a is None or b is None else int(a==b)

      return same
    work = BINARY.get(text)
    if( work is None ):
      return nothing

    def apply(fr):
      a = left(fr)
      b = right(fr)
      if( isinstance(a, str) and isinstance(b, str) ):
        return work(a, b) if text in ("<", "<=", ">", ">=") else U
      a = as_number(a)
      b = as_number(b)
      if( not isinstance(a, (int, float)) or not isinstance(b, (int, float)) ):
        return U
      return work(a, b)

    return apply

  def assignment(self, node, text):
    target = self.strip(node.left)
    source = self.strip(node.right)
    put = self.put(target)
    if( text in ("=", "<=") ):
      if( source.kind.name in ("NewClassExpression", "NewArrayExpression", "CopyClassExpression") ):
        val = self.create(source, self.ty(target))
      else:
        val = self.expr(source)

      ip = self.ip

      def store(fr):
        new = copy(val(fr))
        put(fr, new)
        if( isinstance(new, Comp) and new.site is not node ):
          # the figure shows where a variable got another component
          ip.given.setdefault(new, []).append(node)
        return new

      return store
    old = self.expr(target)
    val = self.expr(source)
    work = BINARY.get(text[:-1])

    def change(fr):
      a = old(fr)
      b = val(fr)
      good = isinstance(a, (int, float)) and isinstance(b, (int, float)) and work is not None
      put(fr, work(a, b) if good else U)

    return change

  # ---- places that take a value ----
  def put(self, node):
    """f(frame, value) that stores into an expression."""
    node = self.strip(node)
    ip = self.ip
    kind = node.kind.name
    if( kind=="ParenthesizedExpression" ):
      return self.put(node.expression)
    if( kind=="IdentifierName" ):
      slot = self.slot(node.identifier.valueText)
      if( slot is not None ):
        return self.put_slot(slot)
      return self.put_symbol(self.find(node))
    if( kind in ("ScopedName", "MemberAccessExpression") ):
      return self.put_member(node)
    if( kind=="IdentifierSelectName" ):
      name = node.identifier.valueText
      slot = self.slot(name)
      if( slot is not None ):
        mem = ip.mem
        get = (lambda fr: mem.get(slot, U)) if slot.static else (lambda fr: fr.v.get(slot, U))
        return self.put_select(get, self.put_slot(slot), slot.ty, node.selectors)
      sym = self.bare(node)
      if( sym is None or sym.kind not in (SK.ClassProperty, SK.Variable, SK.FormalArgument) ):
        return lambda fr, val: None
      return self.put_select(self.symbol(sym, node), self.put_symbol(sym), ip.sym_type(sym), node.selectors)
    if( kind=="ElementSelectExpression" ):
      return self.put_select(self.expr(node.left), self.put(node.left), self.ty(node.left), [node.select])
    if( kind=="ConcatenationExpression" ):
      parts = [(self.put(x), self.ty(x)) for x in nodes(node.expressions)]

      def split(fr, val):
        for put, ty in reversed(parts):
          known = isinstance(val, int) and ty is not None
          put(fr, val&((1<<ty.w)-1) if known else U)
          val = val>>ty.w if known else U

      return split
    return lambda fr, val: None

  def put_slot(self, slot):
    ip = self.ip
    ty = slot.ty
    if( slot.static ):
      mem = ip.mem

      def keep(fr, val):
        mem[slot] = ip.fit(val, ty)

      return keep

    def store(fr, val):
      fr.v[slot] = ip.fit(val, ty)

    return store

  def put_symbol(self, sym):
    ip = self.ip
    if( sym is None or sym.kind not in (SK.ClassProperty, SK.Variable) ):
      return lambda fr, val: None
    ty = ip.sym_type(sym)
    inner = sym.kind==SK.ClassProperty and sym.lifetime.name!="Static"

    def store(fr, val):
      if( not inner ):
        ip.mem[sym] = ip.fit(val, ty)
      elif( isinstance(fr.this, Obj) ):
        fr.this.v[sym] = ip.fit(val, ty)

    return store

  def put_member(self, node):
    ip = self.ip
    if( node.kind.name=="ScopedName" ):
      direct = node.separator.valueText=="::" or node.left.kind.name=="SuperHandle"
      if( direct and node.right.kind.name=="IdentifierName" ):
        return self.put_symbol(self.find(node))
      right = node.right
      base = self.expr(node.left)
      name = right.identifier.valueText if hasattr(right, "identifier") else ""
    else:
      right = None
      base = self.expr(node.left)
      name = node.name.valueText

    def store(fr, val):
      ip.set_member(base(fr), name, val)

    if( right is not None and right.kind.name=="IdentifierSelectName" ):
      ty = ip.member_type(self.ty(node.left), name)
      return self.put_select(lambda fr: ip.member(base(fr), name, fr), store, ty, right.selectors)
    return store

  def put_select(self, get, put, ty, selectors):
    """Store into name[i][j]"""
    ip = self.ip
    chain = nodes(selectors)
    for sel in chain[:-1]:
      get, put, ty = self.deeper(get, put, ty, sel)
    sel = chain[-1].selector
    if( sel is None or sel.kind.name!="BitSelect" ):
      left = self.expr(sel.left) if sel is not None else nothing
      right = self.expr(sel.right) if sel is not None else nothing
      how = sel.kind.name if sel is not None else ""

      def store_part(fr, val):
        put(fr, ip.with_part(get(fr), left(fr), right(fr), how, ty, val))

      return store_part
    index = self.expr(sel.expr)

    def store(fr, val):
      box = get(fr)
      at = self.within(fr, box, index)
      new = ip.with_item(box, at, ty, val)
      if( new is not box ):
        put(fr, new)

    return store

  def deeper(self, get, put, ty, sel):
    """One step into an array of arrays, which is made when it does not exist."""
    ip = self.ip
    index = self.expr(sel.selector.expr) if sel.selector is not None and sel.selector.kind.name=="BitSelect" else nothing
    inner = ty.el if ty is not None else None

    def step(fr):
      box = get(fr)
      at = self.within(fr, box, index)
      is_new = type(box) is dict and at not in box and at is not U
      if( is_new ):
        box[at] = ip.default(inner)
      return ip.item(box, at, ty)

    def store(fr, val):
      box = get(fr)
      new = ip.with_item(box, self.within(fr, box, index), ty, val)
      if( new is not box ):
        put(fr, new)

    return step, store, inner

  # ---- calls ----
  def args(self, arglist):
    """(positional, named) arguments: pairs of how to read and how to store"""
    out = []
    names = {}
    for item in nodes(arglist.parameters if arglist is not None else []):
      kind = item.kind.name
      if( kind=="NamedArgument" ):
        if( item.expr is not None ):
          names[item.name.valueText] = self.arg(item.expr)
      elif( kind=="OrderedArgument" ):
        out.append(self.arg(item.expr))
      else:
        out.append(None)
    return out, names

  def arg(self, node):
    node = self.strip(node)
    other = self.later()
    made = []

    def store():
      if( not made ):
        made.append(other.put(node))
      return made[0]

    return (self.expr(node), store)

  def e_InvocationExpression(self, node):
    left = node.left
    kind = left.kind.name
    if( kind=="SystemName" ):
      return self.system(left.systemIdentifier.valueText, node)
    if( kind=="IdentifierName" ):
      name = left.identifier.valueText
      if( name=="randomize" ):
        return self.randomize(lambda fr: fr.this, node.arguments, None)
      sym = self.find(left)
      if( sym is not None and sym.kind in (SK.Subroutine, SK.MethodPrototype) ):
        return self.call_sub(sym, node, node.arguments)
      self.ip.lost(name+"()")
      return nothing
    if( kind=="ScopedName" and left.separator.valueText=="::" ):
      sym = self.find(left)
      if( sym is not None and sym.kind in (SK.Subroutine, SK.MethodPrototype) ):
        return self.call_sub(sym, node, node.arguments, True)
      ghost = self.ghost_call(left, node)
      if( ghost is not None ):
        return ghost
      if( text_of(left)=="std::randomize" ):
        return self.randomize(None, node.arguments, None)
      self.ip.lost(text_of(left)+"()")
      return nothing
    if( kind=="ScopedName" and left.left.kind.name=="SuperHandle" ):
      sym = self.find(left)
      return self.call_sub(sym, node, node.arguments, True) if sym is not None and sym.kind==SK.Subroutine else nothing
    if( kind=="ScopedName" ):
      right = left.right
      name = right.identifier.valueText if hasattr(right, "identifier") else text_of(right)
      return self.call_method(self.expr(left.left), name, node, node.arguments, self.ty(left.left))
    if( kind=="MemberAccessExpression" ):
      return self.call_method(self.expr(left.left), left.name.valueText, node, node.arguments, self.ty(left.left))
    return self.expr(left)

  def call_sub(self, sym, node, arglist, direct=False):
    """Call of a function that slang has found by its name."""
    ip = self.ip
    fn = ip.fn(sym)
    args, names = self.args(arglist)
    is_free = fn.static or not fn.owner or fn.info is None and sym.kind==SK.Subroutine
    if( is_free ):
      return lambda fr: ip.invoke(fn, None, Call(fr, args, names, node, sym))
    name = fn.name

    def run(fr):
      this = fr.this
      call = Call(fr, args, names, node, sym)
      is_fixed = direct or not isinstance(this, Obj) or this.cls is None
      if( is_fixed ):
        return ip.invoke(fn, this, call)
      real = this.cls.find(name) if fn.virtual else None
      return ip.invoke(ip.fn(real) if real is not None else fn, this, call)

    return run

  def call_method(self, base, name, node, arglist, ty):
    """Call of a method of a value: object, array, string or enumeration."""
    ip = self.ip
    if( name=="randomize" ):
      return self.randomize(base, arglist, None)
    args, names = self.args(arglist)
    return lambda fr: ip.method(base(fr), name, Call(fr, args, names, node), ty)

  def e_ArrayOrRandomizeMethodExpression(self, node):
    """a.find( x ) with ( ... ), o.randomize() with { ... }"""
    call = node.method
    arglist = None
    if( call.kind.name=="InvocationExpression" ):
      arglist = call.arguments
      call = call.left
    if( call.kind.name in ("ScopedName", "MemberAccessExpression") ):
      sep = call.separator.valueText if call.kind.name=="ScopedName" else "."
      name = call.right.identifier.valueText if call.kind.name=="ScopedName" and hasattr(call.right, "identifier") else call.name.valueText if call.kind.name=="MemberAccessExpression" else text_of(call.right)
      base = self.expr(call.left) if sep=="." else None
      box_ty = self.ty(call.left) if sep=="." else None
    else:
      name = text_of(call)
      base = lambda fr: fr.this
      box_ty = None
    if( name=="randomize" ):
      return self.randomize(base, arglist, node.constraints)
    if( base is None or node.args is None ):
      return nothing
    item = "item"
    for arg in nodes(arglist.parameters if arglist is not None else []):
      item = text_of(arg)
    self.names.append({})
    slot = self.declare(item, box_ty.el if box_ty is not None and box_ty.el is not None else OTHER)
    tests = [self.expr(x) for x in nodes(node.args.expressions)]
    self.names.pop()
    ip = self.ip

    def run(fr):
      box = base(fr)

      def test(val):
        fr.v[slot] = val
        return tests[0](fr)

      return ip.array_method(box, name, Call(fr, [], {}, node), box_ty, test)

    return run

  def randomize(self, base, arglist, constraints):
    """Random variables become unknown, unless a constraint says name == value."""
    ip = self.ip
    args, _ = self.args(arglist)
    fixes = self.constraint(constraints.items, True) if constraints is not None else []

    def run(fr):
      if( base is None ):
        for pair in args:
          if( pair is not None ):
            pair[1]()(fr, U)
        return 1
      ip.randomize(base(fr), fixes, fr)
      return 1

    return run

  def constraint(self, items, inline):
    """What a constraint decides: [(soft, f(frame, object))]. Inline constraints
    look for their names in the object first."""
    out = []
    for item in nodes(items):
      kind = item.kind.name
      if( kind=="ExpressionConstraint" ):
        self.settle(item.expr, item.soft is not None and item.soft.valueText=="soft", inline, out)
      elif( kind=="ConstraintBlock" ):
        out += self.constraint(item.items, inline)
      elif( kind=="ImplicationConstraint" ):
        self.guarded(item.left, item.constraints, True, inline, out)
      elif( kind=="ConditionalConstraint" ):
        self.guarded(item.condition, item.constraints, True, inline, out)
        if( item.elseClause is not None ):
          self.guarded(item.condition, item.elseClause.constraints, False, inline, out)
    return out

  def guarded(self, cond, body, want, inline, out):
    """The part of a constraint that depends on a condition."""
    test = self.reader(cond, inline)

    def only(work):
      def run(fr, o):
        if( truth(test(fr, o)) is want ):
          work(fr, o)

      return run

    out += [(soft, only(work)) for soft, work in self.constraint([body], inline)]

  def reader(self, node, inline):
    """An expression of a constraint as f(frame, object)"""
    ip = self.ip
    val = self.expr(node)
    name = text_of(node)
    if( inline and re.fullmatch(r"\w+(\.\w+)*", name) ):
      names = name.split(".")

      def look(fr, o):
        is_member = isinstance(o, Obj) and o.cls is not None and o.cls.find(names[0]) is not None
        if( is_member ):
          for part in names:
            o = ip.member(o, part)
          return o
        return val(fr)

      return look
    return lambda fr, o: val(fr)

  def settle(self, node, soft, inline, out):
    """name == value, name, !name, and several of them with &&"""
    ip = self.ip
    kind = node.kind.name
    if( kind=="ParenthesizedExpression" ):
      self.settle(node.expression, soft, inline, out)
      return
    if( kind=="LogicalAndExpression" ):
      self.settle(node.left, soft, inline, out)
      self.settle(node.right, soft, inline, out)
      return
    target = node
    val = lambda fr, o: 1
    if( kind=="EqualityExpression" ):
      target = node.left
      val = self.reader(node.right, inline)
    elif( kind=="UnaryLogicalNotExpression" ):
      target = node.operand
      val = lambda fr, o: 0
    elif( kind=="InsideExpression" ):
      only = nodes(node.ranges.valueRanges)
      target = node.expr
      if( len(only)!=1 or only[0].kind.name=="ValueRangeExpression" ):
        return
      val = self.reader(only[0], inline)
    name = text_of(target)
    if( not re.fullmatch(r"\w+(\.\w+)*", name) ):
      return
    if( not inline ):
      put = self.put(target)
      out.append((soft, lambda fr, o: put(fr, val(fr, o))))
      return
    names = name.split(".")

    def store(fr, o):
      new = val(fr, o)
      for part in names[:-1]:
        o = ip.member(o, part)
      ip.set_member(o, names[-1], new)

    out.append((soft, store))

  def ghost_call(self, left, node):
    """X::type_id::create(...), X::get_type() and X::type_id::get() of a class
    without source."""
    ip = self.ip
    text = text_of(left)
    hit = re.fullmatch(r"(.+?)\s*::\s*(type_id\s*::\s*create|type_id\s*::\s*get|get_type)", text)
    if( not hit ):
      return None
    head = left.left
    if( "type_id" in hit.group(2) ):
      head = head.left
    if( self.find(head) is not None ):
      return None
    tname = neat(hit.group(1))
    if( not hit.group(2).endswith("create") ):
      return self.const(TypeRef(None, tname))
    args, names = self.args(node.arguments if node is not None else None)
    return lambda fr: ip.create_ghost(tname, Call(fr, args, names, node))

  # ---- objects ----
  def e_NewClassExpression(self, node):
    return self.create(node, None)

  def e_NewArrayExpression(self, node):
    return self.create(node, None)

  def e_CopyClassExpression(self, node):
    return self.create(node, None)

  def e_SuperNewDefaultedArgsExpression(self, node):
    return self.super_new(None, node)

  def super_new(self, arglist, node):
    ip = self.ip
    if( self.fn is not None ):
      self.fn.supers = True
    args, names = self.args(arglist)
    owner = self.fn.info if self.fn is not None else None

    def run(fr):
      if( owner is not None and owner.base is not None ):
        ip.construct(owner.base, fr.this, Call(fr, args, names, node))
      elif( owner is not None and owner.hole ):
        ip.construct_hole(owner, fr.this, Call(fr, args, names, node))
      return None

    return run

  def create(self, node, ty):
    """new, new[n] and new other, for a variable of the given type"""
    ip = self.ip
    kind = node.kind.name
    if( kind=="NewArrayExpression" ):
      size = self.expr(node.sizeExpr)
      init = self.expr(node.initializer.expression) if node.initializer is not None else None
      inner = ty.el if ty is not None else None

      def array(fr):
        n = size(fr)
        if( not isinstance(n, int) or n>1000000 ):
          return U
        old = init(fr) if init is not None else []
        old = copy(old) if isinstance(old, list) else []
        return old[:n]+[ip.default(inner) for _ in range(n-len(old))]

      return array
    if( kind=="CopyClassExpression" ):
      val = self.expr(node.expr)
      return lambda fr: ip.clone(val(fr))
    name = node.scopedNew
    if( name.kind.name=="ScopedName" and name.left.kind.name=="SuperHandle" ):
      return self.super_new(node.argList, node)
    if( name.kind.name=="ScopedName" ):
      ty = self.type_name(name.left) or ty
    args, names = self.args(node.argList)
    if( ty is None or ty.k!="class" ):
      tname = ty.tname if ty is not None else ""
      return (lambda fr: ip.create_ghost(tname, Call(fr, args, names, node))) if tname else nothing
    info = ty.sym

    def run(fr):
      if( fr.fn is None or not fr.fn.lib ):
        ip.site = node
      return ip.make(info, Call(fr, args, names, node))

    return run

  def system(self, name, node):
    """$functions"""
    ip = self.ip
    args, names = self.args(node.arguments)
    first = next((self.strip(x.expr) for x in nodes(node.arguments.parameters) if x.kind.name=="OrderedArgument"), None) if node.arguments is not None else None
    if( name=="$cast" and first is not None ):
      ty = self.ty(first)
      return lambda fr: ip.cast(Call(fr, args, names, node), ty)
    if( name in ("$bits", "$high", "$low", "$left", "$right") and first is not None ):
      return self.const(self.measure(name, first))
    work = ip.sys.get(name)
    if( work is None ):
      return nothing
    return lambda fr: work(Call(fr, args, names, node))

  def measure(self, name, node):
    """$bits and the bounds of a type or a variable"""
    ty = self.ty(node)
    if( ty is None ):
      ty = self.type_name(node) if node.kind.name in ("IdentifierName", "ScopedName", "ClassName") else self.type_node(node)
    if( ty is None ):
      return U
    if( name=="$bits" ):
      count = ty.n if ty.k=="fixed" else 1
      wide = ty.el.w if ty.k=="fixed" and ty.el is not None else ty.w
      return count*wide or U
    if( ty.k=="fixed" ):
      ends = (ty.lo, ty.lo+ty.n-1)
      down = ty.down
    elif( ty.k=="int" and ty.w ):
      ends = (ty.lo, ty.lo+ty.w//(ty.el.w if ty.el is not None and ty.el.w else 1)-1)
      down = True
    else:
      return U
    return {"$low": ends[0], "$high": ends[1], "$left": ends[int(down)], "$right": ends[int(not down)]}[name]

  def e_SystemName(self, node):
    work = self.ip.sys.get(node.systemIdentifier.valueText)
    return (lambda fr: work(Call(fr))) if work is not None else nothing

  # ---- statements ----
  def stmt(self, node):
    made = getattr(self, "s_"+node.kind.name, None)
    return made(node) if made is not None else None

  def block(self, items):
    todo = [f for f in [self.stmt(x) for x in nodes(items)] if f is not None]

    def run(fr):
      for step in todo:
        sig = step(fr)
        if( sig ):
          return sig
      return NEXT

    return todo[0] if len(todo)==1 else run

  def body(self, node):
    """A statement that may be missing."""
    made = self.stmt(node) if node is not None else None
    return made if made is not None else (lambda fr: NEXT)

  def s_SequentialBlockStatement(self, node):
    self.names.append({})
    out = self.block(node.items)
    self.names.pop()
    return out

  def s_ParallelBlockStatement(self, node):
    self.names.append({})
    todo = [f for f in [self.stmt(x) for x in nodes(node.items)] if f is not None]
    self.names.pop()

    def run(fr):
      for step in todo:
        step(fr)
      return NEXT

    return run

  def s_ExpressionStatement(self, node):
    work = self.expr(node.expr)
    ip = self.ip

    def run(fr):
      try:
        work(fr)
      except SLIPS as err:
        ip.slip(node, err)
      return NEXT

    return run

  def s_VoidCastedCallStatement(self, node):
    return self.s_ExpressionStatement(node)

  def s_DataDeclaration(self, node):
    ip = self.ip
    ty = self.type_node(node.type)
    static = any(t.valueText=="static" for t in node.modifiers) and self.fn is not None
    todo = []
    for item in nodes(node.declarators):
      kind = self.with_dims(ty, item.dimensions)
      init = None
      if( item.initializer is not None ):
        source = self.strip(item.initializer.expr)
        fresh = source.kind.name in ("NewClassExpression", "NewArrayExpression", "CopyClassExpression")
        init = self.create(source, kind) if fresh else self.expr(source)
      todo.append((self.declare(item.name.valueText, kind, static), init))

    def run(fr):
      for slot, init in todo:
        if( slot.static and slot in ip.mem ):
          continue
        try:
          val = ip.fit(copy(init(fr)), slot.ty) if init is not None else ip.default(slot.ty)
        except SLIPS as err:
          ip.slip(node, err)
          val = U
        if( slot.static ):
          ip.mem[slot] = val
        else:
          fr.v[slot] = val
      return NEXT

    return run

  def decide(self, conds, fr):
    """True, False or None of a list of conditions."""
    out = True
    for cond in conds:
      try:
        known = truth(cond(fr))
      except SLIPS as err:
        self.ip.slip(None, err)
        known = None
      if( known is False ):
        return False
      if( known is None ):
        out = None
    return out

  def s_ConditionalStatement(self, node):
    ip = self.ip
    conds = [self.expr(c.expr) if c.matchesClause is None else nothing for c in nodes(node.predicate.conditions)]
    yes = self.body(node.statement)
    no = self.body(node.elseClause.clause) if node.elseClause is not None else (lambda fr: NEXT)

    def run(fr):
      known = self.decide(conds, fr)
      if( known is None ):
        return ip.both([yes, no], fr)
      return yes(fr) if known else no(fr)

    return run

  def s_CaseStatement(self, node):
    ip = self.ip
    val = self.expr(node.expr)
    inside = node.matchesOrInside is not None and node.matchesOrInside.valueText=="inside"
    items = []
    other = lambda fr: NEXT
    for item in nodes(node.items):
      kind = item.kind.name
      if( kind=="DefaultCaseItem" ):
        other = self.body(item.clause)
      elif( kind=="StandardCaseItem" ):
        tests = []
        for x in nodes(item.expressions):
          if( inside and x.kind.name=="ValueRangeExpression" ):
            tests.append((self.expr(x.left), self.expr(x.right)))
          else:
            tests.append((self.expr(x), None))
        items.append((tests, self.body(item.clause)))
      else:
        items.append(([(nothing, None)], self.body(item.statement)))

    def matches(fr, tests, v):
      out = 0
      for low, high in tests:
        a = low(fr)
        if( high is not None ):
          b = high(fr)
          hit = U if v is U or a is U or b is U else int(a<=v<=b)
        else:
          hit = equal(v, a)
        if( hit is U ):
          out = U
        elif( hit ):
          return 1
      return out

    def run(fr):
      v = val(fr)
      ways = []
      for tests, work in items:
        hit = matches(fr, tests, v)
        if( hit is U ):
          ways.append(work)
        elif( hit ):
          ways.append(work)
          break
      else:
        ways.append(other)
      return ways[0](fr) if len(ways)==1 else ip.both(ways, fr)

    return run

  def s_ForLoopStatement(self, node):
    self.names.append({})
    first = []
    ty = INT
    for item in nodes(node.initializers):
      if( item.kind.name=="ForVariableDeclaration" ):
        ty = self.type_node(item.type) if item.type is not None else ty
        init = self.expr(item.declarator.initializer.expr) if item.declarator.initializer is not None else nothing
        first.append((self.declare(item.declarator.name.valueText, ty), init))
      else:
        first.append((None, self.expr(item)))
    stop = [self.expr(node.stopExpr)] if node.stopExpr is not None else []
    steps = [self.expr(x) for x in nodes(node.steps)]
    work = self.body(node.statement)
    self.names.pop()

    def run(fr):
      for slot, init in first:
        val = init(fr)
        if( slot is not None ):
          fr.v[slot] = val

      def after():
        for step in steps:
          step(fr)

      return self.loop(fr, stop, work, after)

    return run

  def loop(self, fr, conds, work, after=None, late=False):
    """Turns of a loop. An unknown condition gives one uncertain turn."""
    ip = self.ip
    most = ip.turns()
    n = 0
    while( n<most ):
      known = True if late and n==0 else self.decide(conds, fr)
      if( known is False ):
        break
      if( known is None ):
        sig = ip.both([work], fr)
        return RETURN if sig==RETURN else NEXT
      sig = work(fr)
      if( sig==RETURN ):
        return RETURN
      if( sig==BREAK ):
        break
      if( after is not None ):
        after()
      n += 1
      ip.tick()
    if( n>=most ):
      ip.long_loop()
    return NEXT

  def s_LoopStatement(self, node):
    val = self.expr(node.expr)
    work = self.body(node.statement)
    if( node.repeatOrWhile.valueText=="while" ):
      return lambda fr: self.loop(fr, [val], work)

    def run(fr):
      count = val(fr)
      left = [count if isinstance(count, int) else 1]

      def more(_):
        left[0] -= 1
        return int(left[0]>=0)

      return self.loop(fr, [more], work)

    return run

  def s_DoWhileStatement(self, node):
    val = self.expr(node.expr)
    work = self.body(node.statement)
    return lambda fr: self.loop(fr, [val], work, None, True)

  def s_ForeverStatement(self, node):
    work = self.body(node.statement)

    def run(fr):
      # one turn shows what the loop does
      return RETURN if work(fr)==RETURN else NEXT

    return run

  def s_ForeachLoopStatement(self, node):
    ip = self.ip
    box = self.expr(node.loopList.arrayName)
    ty = self.ty(node.loopList.arrayName)
    self.names.append({})
    slots = []
    for item in nodes(node.loopList.loopVariables):
      name = item.identifier.valueText if item.kind.name=="IdentifierName" else ""
      slots.append(self.declare(name, INT) if name else None)
    work = self.body(node.statement)
    self.names.pop()

    def level(fr, val, kind, k):
      if( k==len(slots) ):
        return work(fr)
      pairs = ip.pairs(val, kind)
      if( pairs is None ):
        for slot in slots[k:]:
          if( slot is not None ):
            fr.v[slot] = 0
        return ip.both([work], fr)
      inner = kind.el if kind is not None else None
      for key, item in pairs:
        if( slots[k] is not None ):
          fr.v[slots[k]] = key
        sig = level(fr, item, inner, k+1)
        if( sig in (BREAK, RETURN) ):
          return sig
        ip.tick()
      return NEXT

    def run(fr):
      return RETURN if level(fr, box(fr), ty, 0)==RETURN else NEXT

    return run

  def s_ReturnStatement(self, node):
    source = self.strip(node.returnValue) if node.returnValue is not None else None
    if( source is None ):
      return lambda fr: RETURN
    if( source.kind.name in ("NewClassExpression", "NewArrayExpression") ):
      val = self.create(source, self.fn.result.ty if self.fn is not None and self.fn.result is not None else None)
    else:
      val = self.expr(source)
    ip = self.ip

    def run(fr):
      try:
        fr.ret = (copy(val(fr)),)
      except SLIPS as err:
        ip.slip(node, err)
      return RETURN

    return run

  def s_JumpStatement(self, node):
    sig = BREAK if node.breakOrContinue.valueText=="break" else CONTINUE
    return lambda fr: sig

  def s_TimingControlStatement(self, node):
    return self.stmt(node.statement)

  def s_WaitStatement(self, node):
    return self.stmt(node.statement)

  def check(self, node):
    """assert( ... ) statement else statement"""
    cond = self.expr(node.expr)
    yes = self.body(node.action.statement)
    no = self.body(node.action.elseClause.clause) if node.action.elseClause is not None else (lambda fr: NEXT)

    def run(fr):
      return no(fr) if self.decide([cond], fr) is False else yes(fr)

    return run

  def s_ImmediateAssertStatement(self, node):
    return self.check(node)

  def s_ImmediateAssumeStatement(self, node):
    return self.check(node)

  def s_RandCaseStatement(self, node):
    ip = self.ip
    ways = [self.body(x.statement) for x in nodes(node.items)]
    return lambda fr: ip.both(ways, fr) if ways else NEXT


# ---------------------------------------------------------------------------
# the interpreter
# ---------------------------------------------------------------------------
class Entry:
  """One uvm_config_db::set or uvm_resource_db::set. meant: components without
  source that it is likely to be for"""
  __slots__ = ("k", "scope", "field", "key", "shown", "value", "prec", "who", "site", "maybe", "used", "db", "meant")

  def __init__(self, **how):
    for name in self.__slots__:
      setattr(self, name, how.get(name))
    self.used = []
    self.meant = []


class Start:
  """A sequence that is started on a sequencer."""
  __slots__ = ("k", "seq", "cls", "on", "up", "by", "phase", "site", "maybe", "n", "items", "how")

  def __init__(self, **how):
    for name in self.__slots__:
      setattr(self, name, how.get(name))
    self.n = 1
    self.items = {}


class Link:
  """port.connect( provider )"""
  __slots__ = ("to", "site", "maybe")

  def __init__(self, to, site, maybe):
    self.to = to
    self.site = site
    self.maybe = maybe


class Interp:
  """Everything that belongs to one design; begin() clears what belongs to one test."""

  def __init__(self, comp, root, sm, plus=()):
    self.comp = comp
    self.root = root
    self.sm = sm
    self.plus = list(plus)
    self.infos = {}
    self.fns = {}
    self.types = {}
    self.sym_types = {}
    self.inits = {}
    self.ifaces = {}
    self.paths = {}
    self.mem = {}
    self.lib = Library(self)
    self.sys = Sys(self).table
    self.unknown_names = {}
    self.slips = {}
    self.open = set()
    self.package = next((p for p in comp.getPackages() if p.name in LIBRARY), None)
    self.begin()

  def begin(self):
    self.mem.clear()
    self.steps = 0
    self.depth = 0
    self.maybe = 0
    self.running = False
    self.phase = ""
    self.site = None
    self.asked = None
    self.entries = []
    self.asks = []
    self.logs = []
    self.type_over = {}
    self.inst_over = []
    self.starts = []
    self.start_keys = {}
    self.now = None
    self.callbacks = []
    self.maps = []
    self.given = {}
    self.cut = False
    self.top = Comp(self.uvm_class("uvm_root"), "")
    self.tools = {}

  # ---- classes, functions, types ----
  def uvm_class(self, name):
    sym = self.package.find(name) if self.package is not None else None
    return self.info(sym) if sym is not None and sym.kind==SK.ClassType else None

  def tool(self, name):
    """The one object of a library class such as the factory."""
    if( name not in self.tools ):
      info = self.uvm_class(name)
      self.tools[name] = Obj(info, name) if info is not None else U
    return self.tools[name]

  def info(self, typ):
    key = typ.canonicalType
    if( key not in self.infos ):
      self.infos[key] = Info(self, key)
    return self.infos[key]

  def type_text(self, typ):
    """Name of a type without the names that lead to it."""
    key = typ.canonicalType
    if( key.kind==SK.ClassType ):
      # a class may have itself as a parameter
      have = self.infos.get(key)
      return have.shown if have is not None and hasattr(have, "shown") else key.name if key in self.open else self.inner_text(key)
    text = neat(str(key))
    if( key.kind==SK.VirtualInterfaceType ):
      return "virtual "+re.sub(r"\b[A-Za-z_]\w*=", "", text)
    return str(typ).split("::")[-1] if key.isEnum else text

  def inner_text(self, key):
    self.open.add(key)
    try:
      return key.name+Info.params(self, key)
    finally:
      self.open.discard(key)

  @staticmethod
  def base_text(sym):
    """Name of the base class as it is written."""
    node = sym.syntax
    clause = getattr(node, "extendsClause", None) if node is not None else None
    return neat(text_of(clause.baseName)) if clause is not None else "?"

  def fn(self, sub):
    if( sub not in self.fns ):
      self.fns[sub] = Fn(self, sub)
    return self.fns[sub]

  def follows(self, sub):
    """Is the code of a library function followed?"""
    name = self.sm.getFileName(sub.location)
    if( name not in self.paths ):
      base = os.path.basename(name)
      self.paths[name] = os.path.basename(os.path.dirname(name)) in FOLLOW or base.startswith(FOLLOW_FILES)
    return self.paths[name]

  def unqualified(self, scope, name):
    try:
      sym = ast.Lookup.unqualified(scope, name)
    except SLIPS:
      return None
    while( sym is not None and sym.kind==SK.TransparentMember ):
      sym = sym.wrapped
    return sym

  def type_of(self, typ):
    if( typ is None ):
      return OTHER
    key = typ.canonicalType
    if( key not in self.types ):
      self.types[key] = OTHER
      self.types[key] = self.make_type(key)
    return self.types[key]

  def make_type(self, t):
    if( t.kind==SK.ClassType ):
      out = Ty("class")
      out.sym = self.info(t)
      return out
    if( t.kind==SK.VirtualInterfaceType ):
      out = Ty("vif")
      out.sym = t
      return out
    if( t.isString ):
      return STR
    if( t.isFloating ):
      return REAL
    if( t.isEnum ):
      out = Ty("int", t.bitWidth, t.isSigned)
      out.names = {plain_int(v.value.value): v.name for v in t if v.kind==SK.EnumValue}
      return out
    if( t.isUnpackedStruct or t.kind==SK.PackedStructType ):
      out = Ty("struct")
      out.w = t.bitWidth if t.kind==SK.PackedStructType else 0
      out.fields = {f.name: self.type_of(f.type) for f in t if f.kind==SK.Field}
      return out
    if( t.isIntegral ):
      out = Ty("int", t.bitWidth, t.isSigned)
      if( t.isPackedArray ):
        out.el = self.type_of(t.arrayElementType)
        out.lo = min(t.fixedRange.left, t.fixedRange.right)
      return out
    if( t.isAssociativeArray ):
      out = Ty("dict")
    elif( t.kind==SK.FixedSizeUnpackedArrayType ):
      out = Ty("fixed")
      rng = t.fixedRange
      out.lo = min(rng.left, rng.right)
      out.n = abs(rng.left-rng.right)+1
      out.down = rng.left>rng.right
    elif( t.isUnpackedArray ):
      out = Ty("list")
    else:
      return Ty("other")
    out.el = self.type_of(t.arrayElementType)
    return out

  def sym_type(self, sym):
    """Ty of what a name stands for."""
    if( sym is None ):
      return None
    if( sym in self.sym_types ):
      return self.sym_types[sym]
    kind = sym.kind
    out = None
    if( kind in (SK.ClassProperty, SK.Variable, SK.FormalArgument, SK.Net, SK.Parameter, SK.Field) ):
      out = self.type_of(sym.type)
      is_unknown = out.k=="other" and out.tname=="" and kind in (SK.ClassProperty, SK.Variable)
      if( is_unknown ):
        out = self.declared(sym) or out
    elif( kind==SK.Subroutine ):
      out = self.type_of(sym.returnType)
    self.sym_types[sym] = out
    return out

  def declared(self, sym):
    """Type of a variable as it is written, for a class that slang cannot find."""
    try:
      maker = Maker(self, sym.parentScope)
      ty = maker.type_node(sym.declaredType.typeSyntax)
      return maker.with_dims(ty, getattr(sym.syntax, "dimensions", None))
    except SLIPS:
      return None

  def member_type(self, ty, name):
    if( ty is None ):
      return None
    if( ty.k=="class" ):
      return self.sym_type(ty.sym.find(name))
    return ty.fields.get(name) if ty.k=="struct" else None

  # ---- values ----
  def default(self, ty):
    if( ty is None ):
      return U
    k = ty.k
    if( k=="int" ):
      return Enum(0, ty.names.get(0, ""), ty.names) if ty.names is not None else 0
    if( k=="str" ):
      return ""
    if( k=="real" ):
      return 0.0
    if( k in ("class", "vif") ):
      return None
    if( k=="list" ):
      return []
    if( k=="dict" ):
      return {}
    if( k=="fixed" ):
      return [self.default(ty.el) for _ in range(ty.n)] if ty.n<=65536 else U
    if( k=="struct" ):
      return Struct((n, self.default(q)) for n, q in ty.fields.items())
    return None if ty.tname else U

  def fit(self, val, ty):
    """A value as a variable of the type holds it."""
    is_empty = val is U or val is None or ty is None
    if( is_empty ):
      return val
    k = ty.k
    if( isinstance(val, Pattern) ):
      return self.from_pattern(val, ty)
    if( k=="int" ):
      if( isinstance(val, str) ):
        val = as_number(val)
      if( isinstance(val, float) ):
        val = int(round(val))
      if( not isinstance(val, int) ):
        return val
      if( ty.names is not None ):
        num = int(val)
        return val if isinstance(val, Enum) and val.names is ty.names else Enum(num, ty.names.get(num, ""), ty.names)
      num = int(val)
      if( ty.w and not (0<=num<1<<(ty.w-1)) ):
        num &= (1<<ty.w)-1
        if( ty.s and num>>(ty.w-1) ):
          num -= 1<<ty.w
      return num
    if( k=="str" ):
      return as_text(val)
    if( k=="real" and isinstance(val, int) ):
      return float(val)
    return val

  def from_pattern(self, val, ty):
    k = ty.k
    if( k=="struct" ):
      out = Struct()
      for i, (name, sub) in enumerate(ty.fields.items()):
        if( i<len(val.items) ):
          got = val.items[i]
        elif( name in val.keys ):
          got = val.keys[name][1]
        else:
          got = val.other if val.other is not None else self.default(sub)
        out[name] = self.fit(got, sub)
      return out
    if( k=="dict" ):
      return {key: self.fit(q, ty.el) for key, q in val.keys.values()}
    if( k in ("list", "fixed") ):
      out = [self.fit(q, ty.el) for q in val.items]
      if( k=="fixed" ):
        fill = val.other if val.other is not None else self.default(ty.el)
        out += [self.fit(copy(fill), ty.el) for _ in range(ty.n-len(out))]
        if( ty.down ):
          out.reverse()
        for key, q in val.keys.values():
          if( isinstance(key, int) and 0<=key-ty.lo<len(out) ):
            out[key-ty.lo] = self.fit(q, ty.el)
      return out
    return U

  def constant(self, sym):
    """Value of a parameter or of a name of an enumeration."""
    val = sym.value.value if sym.value is not None else None
    if( sym.kind==SK.EnumValue ):
      names = self.type_of(sym.type).names
      return Enum(plain_int(val), sym.name, names)
    return self.from_slang(val, self.type_of(sym.type))

  def from_slang(self, val, ty):
    if( isinstance(val, (str, float)) ):
      return val
    if( isinstance(val, (list, tuple)) ):
      return [self.from_slang(getattr(q, "value", q), ty.el if ty is not None else None) for q in val]
    if( val is None ):
      return U
    num = plain_int(val)
    return U if num is U else self.fit(num, ty)

  def prop(self, o, sym):
    """Variable of an object. It gets its first value when somebody reads it."""
    box = o.v
    if( sym not in box ):
      box[sym] = U
      box[sym] = self.initial(sym, o)
    return box[sym]

  def initial(self, sym, this):
    ty = self.sym_type(sym)
    if( sym not in self.inits ):
      node = sym.declaredType.initializerSyntax
      make = None
      if( node is not None ):
        maker = Maker(self, sym.parentScope)
        fresh = node.kind.name in ("NewClassExpression", "NewArrayExpression", "CopyClassExpression")
        make = maker.create(node, ty) if fresh else maker.expr(node)
      self.inits[sym] = make
    make = self.inits[sym]
    if( make is None ):
      return self.default(ty)
    try:
      return self.fit(copy(make(Frame(this))), ty)
    except SLIPS as err:
      self.slip(None, err)
      return U

  def glob(self, sym):
    """Variable of a package or a module, or a static one of a class."""
    if( sym in self.mem ):
      return self.mem[sym]
    ty = self.sym_type(sym)
    place = repr(sym.parentScope)
    signal = sym.kind==SK.Net or (ty is not None and ty.k in ("int", "struct") and ("InstanceBody" in place or "GenerateBlock" in place))
    if( signal ):
      return U
    self.mem[sym] = U
    self.mem[sym] = self.initial(sym, None)
    return self.mem[sym]

  def member(self, o, name, fr=None):
    if( o is U ):
      return U
    if( isinstance(o, Obj) ):
      sym = o.cls.find(name) if o.cls is not None else None
      if( sym is None ):
        return self.ghost_member(o, name) if o.cls is None or o.cls.hole else U
      if( sym.kind==SK.ClassProperty ):
        return self.glob(sym) if sym.lifetime.name=="Static" else self.prop(o, sym)
      if( sym.kind in (SK.Parameter, SK.EnumValue) ):
        return self.constant(sym)
      if( sym.kind in (SK.Subroutine, SK.MethodPrototype) ):
        return self.invoke(self.fn(sym), o, Call(fr))
      return U
    if( isinstance(o, Struct) ):
      return o.get(name, U)
    if( isinstance(o, Iface) ):
      return self.iface_member(o, name)
    if( o is None ):
      return U
    return self.method(o, name, Call(fr))

  def set_member(self, o, name, val):
    if( isinstance(o, Struct) ):
      o[name] = val
      return
    if( not isinstance(o, Obj) ):
      return
    sym = o.cls.find(name) if o.cls is not None else None
    if( sym is None ):
      o.v[name] = val
    elif( sym.kind==SK.ClassProperty ):
      box = self.mem if sym.lifetime.name=="Static" else o.v
      box[sym] = self.fit(val, self.sym_type(sym))

  def item(self, box, at, ty):
    if( isinstance(box, Ghost) ):
      return self.ghost_member(box, "["+str(at)+"]")
    el = ty.el if ty is not None else None
    is_lost = box is U or at is U or at is None
    if( is_lost ):
      return U
    if( type(box) is list ):
      k = at-(ty.lo if ty is not None and ty.k=="fixed" else 0) if isinstance(at, int) else -1
      return box[k] if 0<=k<len(box) else self.default(el)
    if( type(box) is dict ):
      if( at not in box ):
        return self.default(el)
      return box[at]
    if( isinstance(box, str) ):
      return ord(box[at]) if isinstance(at, int) and 0<=at<len(box) else 0
    if( isinstance(box, int) and isinstance(at, int) ):
      wide = el.w if el is not None and el.w else 1
      off = (at-(ty.lo if ty is not None else 0))*wide
      return int(box)>>off&((1<<wide)-1) if off>=0 else U
    return U

  def with_item(self, box, at, ty, val):
    """The container after box[at] = val."""
    el = ty.el if ty is not None else None
    if( at is U or at is None ):
      return box
    if( type(box) is list ):
      k = at-(ty.lo if ty is not None and ty.k=="fixed" else 0)
      grows = k==len(box) and (ty is None or ty.k=="list")
      if( 0<=k<len(box) ):
        box[k] = self.fit(val, el)
      elif( grows ):
        box.append(self.fit(val, el))
      return box
    if( type(box) is dict ):
      box[at] = self.fit(val, el)
      return box
    is_bit = isinstance(box, int) and isinstance(at, int) and isinstance(val, int)
    if( is_bit ):
      wide = el.w if el is not None and el.w else 1
      off = (at-(ty.lo if ty is not None else 0))*wide
      mask = (1<<wide)-1
      return int(box)&~(mask<<off)|(int(val)&mask)<<off if off>=0 else U
    is_letter = isinstance(box, str) and isinstance(at, int) and isinstance(val, int)
    if( is_letter ):
      return box[:at]+chr(val&255)+box[at+1:]
    is_missing = box is None or box is U and (ty is None or ty.k=="other")
    if( is_missing ):
      # an array whose type is not known
      return {at: val}
    return box

  @staticmethod
  def span(left, right, how, ty):
    """(offset, size) of a part-select, or None."""
    if( not isinstance(left, int) or not isinstance(right, int) ):
      return None
    low = ty.lo if ty is not None and ty.k in ("int", "fixed") else 0
    if( how=="SimpleRangeSelect" ):
      return (min(left, right)-low, abs(left-right)+1)
    if( how=="AscendingRangeSelect" ):
      return (left-low, right)
    return (left-right+1-low, right)

  def part(self, box, left, right, how, ty):
    span = self.span(left, right, how, ty)
    if( span is None or span[0]<0 ):
      return U
    if( type(box) is list ):
      # q[1:0] is empty
      is_reversed = ty is not None and ty.k=="list" and how=="SimpleRangeSelect" and left>right
      if( is_reversed ):
        return []
      return copy(box[span[0]:span[0]+span[1]])
    if( isinstance(box, int) ):
      wide = ty.el.w if ty is not None and ty.el is not None and ty.el.w else 1
      return int(box)>>(span[0]*wide)&((1<<(span[1]*wide))-1)
    return U

  def with_part(self, box, left, right, how, ty, val):
    span = self.span(left, right, how, ty)
    known = span is not None and span[0]>=0 and isinstance(box, int) and isinstance(val, int)
    if( not known ):
      return box if isinstance(box, (list, dict)) else U
    wide = ty.el.w if ty is not None and ty.el is not None and ty.el.w else 1
    mask = (1<<(span[1]*wide))-1
    return int(box)&~(mask<<(span[0]*wide))|(int(val)&mask)<<(span[0]*wide)

  def pairs(self, val, ty):
    """[(index, element)] for foreach, None when nobody knows them."""
    if( val is U or isinstance(val, Ghost) ):
      return None
    if( type(val) is list ):
      low = ty.lo if ty is not None and ty.k=="fixed" else 0
      out = [(low+i, q) for i, q in enumerate(val)]
      return out[::-1] if ty is not None and ty.k=="fixed" and ty.down else out
    if( type(val) is dict ):
      return [(k, val[k]) for k in self.order(val)]
    if( isinstance(val, str) ):
      return [(i, ord(ch)) for i, ch in enumerate(val)]
    is_number = isinstance(val, int) and ty is not None and ty.k=="int"
    if( is_number ):
      count = ty.w//(ty.el.w if ty.el is not None and ty.el.w else 1)
      return [(ty.lo+i, self.item(val, ty.lo+i, ty)) for i in reversed(range(min(count, 4096)))]
    return []

  @staticmethod
  def order(box):
    """Keys of an associative array in the order of first and next."""
    try:
      return sorted(box)
    except TypeError:
      return sorted(box, key=str)

  # ---- instances of the design ----
  def instance(self, sym):
    """Iface of an interface instance, a port that carries one, or a modport."""
    kind = sym.kind
    if( kind==SK.InterfacePort ):
      conn = sym.connection
      return self.instance(conn[0]) if conn and conn[0] is not None else U
    if( kind==SK.InstanceArray ):
      return [self.instance(q) for q in sym.elements]
    if( kind==SK.Modport ):
      path = sym.hierarchicalPath.rsplit(".", 1)[0]
      whole = self.ifaces.get(path)
      return Iface(path, whole.sym if whole is not None else None, sym.name)
    # an instance without source counts as an interface: it is used like one
    is_other = kind!=SK.UninstantiatedDef and (kind!=SK.Instance or not sym.isInterface)
    if( is_other ):
      return U
    path = sym.hierarchicalPath
    if( path not in self.ifaces ):
      self.ifaces[path] = Iface(path, sym)
    return self.ifaces[path]

  def iface_member(self, o, name):
    if( o.body is None ):
      return Iface(o.path, o.sym, name) if o.sym is not None else U
    sym = o.body.find(name)
    if( sym is None ):
      return U
    if( sym.kind==SK.Parameter ):
      return self.constant(sym)
    if( sym.kind==SK.Instance ):
      return self.instance(sym)
    if( sym.kind==SK.Modport ):
      return Iface(o.path, o.sym, name)
    if( sym.kind==SK.Variable and self.sym_type(sym).k in ("class", "str") ):
      return self.glob(sym)
    return U

  # ---- calls ----
  def tick(self):
    self.steps += 1
    if( self.steps>STEPS ):
      raise Budget()

  def turns(self):
    return TURNS_RUN if self.running else TURNS

  def long_loop(self):
    if( not self.running ):
      self.cut = True

  def both(self, ways, fr):
    """Follow every way of a branch that nobody can decide."""
    self.maybe += 1
    try:
      ends = {way(fr) for way in ways}
    finally:
      self.maybe -= 1
    return ends.pop() if len(ends)==1 else NEXT

  def prepare(self, fn):
    """Compile a function."""
    maker = Maker(self, fn.sub, fn)
    args = []
    for a in fn.sub.arguments:
      ty = self.type_of(a.type)
      slot = maker.declare(a.name, ty)
      source = getattr(a, "defaultValue", None)
      node = source.syntax if source is not None else None
      args.append((slot, {"Out": "o", "InOut": "x", "Ref": "x"}.get(a.direction.name, "i"), maker.expr(node) if node is not None else None))
    fn.args = args
    fn.result = maker.declare(fn.name, self.type_of(fn.sub.returnType)) if fn.name!="new" else None
    maker.names.append({})
    fn.body = maker.block(fn.sub.syntax.items)

  def invoke(self, fn, this, call):
    self.tick()
    if( fn.native is not None ):
      return fn.native(this, call)
    is_closed = not fn.follow or fn.sub.kind!=SK.Subroutine or not hasattr(fn.sub.syntax, "items")
    if( is_closed ):
      return U
    if( fn.lib and self.running ):
      return U
    if( self.depth>=DEPTH ):
      return U
    if( fn.body is None ):
      self.prepare(fn)
    fr = Frame(this, fn, call.fr.scope if call.fr is not None else "")
    fr.ret = None
    for k, (slot, way, init) in enumerate(fn.args):
      pair = call.pair(k, slot.name)
      is_unset = way=="o" or pair is None and init is None
      if( is_unset ):
        val = self.default(slot.ty)
      else:
        val = self.fit(copy(pair[0](call.fr) if pair is not None else init(fr)), slot.ty)
      fr.v[slot] = val
    self.depth += 1
    try:
      fn.body(fr)
    finally:
      self.depth -= 1
    for k, (slot, way, _) in enumerate(fn.args):
      if( way!="i" ):
        call.put(k, slot.name, fr.v[slot])
    if( fr.ret is not None ):
      return self.fit(fr.ret[0], fn.result.ty if fn.result is not None else None)
    return fr.v.get(fn.result, U)

  def method(self, o, name, call, ty=None):
    """o.name( ... ) by the class of the object"""
    if( o is None or o is U ):
      # a static method needs no object
      sym = ty.sym.find(name) if ty is not None and ty.k=="class" else None
      is_static = sym is not None and sym.kind==SK.Subroutine and self.fn(sym).static
      if( is_static ):
        return self.invoke(self.fn(sym), None, call)
      return U
    if( isinstance(o, Obj) ):
      sym = o.cls.find(name) if o.cls is not None else None
      if( sym is None ):
        return self.lib.ghost_method(o, name, call) if o.cls is None or o.cls.hole else U
      return self.invoke(self.fn(sym), o, call) if sym.kind in (SK.Subroutine, SK.MethodPrototype) else U
    if( isinstance(o, TypeRef) ):
      return self.lib.type_method(o, name, call)
    if( type(o) in (list, dict) ):
      return self.array_method(o, name, call, ty)
    if( isinstance(o, str) ):
      return self.text_method(o, name, call)
    if( isinstance(o, int) ):
      return self.enum_method(o, name, call, ty)
    return U

  def enum_method(self, val, name, call, ty):
    names = val.names if isinstance(val, Enum) and val.names else ty.names if ty is not None else None
    if( not names ):
      return U
    if( name=="name" ):
      return names.get(int(val), "")
    keys = list(names)
    if( name=="num" ):
      return len(keys)
    if( name in ("first", "last") ):
      pick = keys[0] if name=="first" else keys[-1]
    else:
      if( int(val) not in names ):
        return U
      step = call.val(0, "N", 1)
      step = step if isinstance(step, int) else 1
      pick = keys[(keys.index(int(val))+(step if name=="next" else -step))%len(keys)]
    return Enum(pick, names[pick], names)

  @staticmethod
  def text_method(val, name, call):
    if( name=="len" ):
      return len(val)
    if( name in ("toupper", "tolower") ):
      return val.upper() if name=="toupper" else val.lower()
    if( name=="getc" ):
      at = call.val(0)
      return ord(val[at]) if isinstance(at, int) and 0<=at<len(val) else 0
    if( name=="substr" ):
      a = call.val(0)
      b = call.val(1)
      return val[a:b+1] if isinstance(a, int) and isinstance(b, int) and 0<=a<=b<len(val) else "" if a is not U and b is not U else U
    if( name in ("compare", "icompare") ):
      other = call.val(0)
      if( not isinstance(other, str) ):
        return U
      a, b = (val, other) if name=="compare" else (val.lower(), other.lower())
      return (a>b)-(a<b)
    base = {"atoi": 10, "atohex": 16, "atooct": 8, "atobin": 2}.get(name)
    if( base is not None ):
      hit = re.match({10: r"[0-9_]+", 16: r"[0-9a-fA-F_]+", 8: r"[0-7_]+", 2: r"[01_]+"}[base], val)
      return int(hit.group().replace("_", ""), base) if hit and hit.group().strip("_") else 0
    if( name=="atoreal" ):
      hit = re.match(r"[-+]?\d+(\.\d*)?([eE][-+]?\d+)?", val)
      return float(hit.group()) if hit else 0.0
    return U

  def array_method(self, box, name, call, ty=None, test=None):
    if( type(box) not in (list, dict) ):
      return U
    keys = self.order(box) if type(box) is dict else None
    vals = [box[k] for k in keys] if keys is not None else box
    if( name in ("size", "num", "len") ):
      return len(box)
    if( name=="exists" ):
      at = call.val(0)
      return U if at is U else int(at in box)
    if( name in ("first", "last", "next", "prev") and keys is not None ):
      return self.walk_keys(keys, name, call)
    if( name=="delete" ):
      if( not call.has(0) ):
        box.clear()
        return U
      at = call.val(0)
      if( keys is not None ):
        box.pop(at, None)
      elif( isinstance(at, int) and 0<=at<len(box) ):
        del box[at]
      return U
    if( name.startswith("find") or name in ("unique", "unique_index", "map") ):
      return self.search(name, vals, keys, test)
    if( name in ("sum", "product", "and", "or", "xor", "min", "max") ):
      return self.reduce(name, vals, test)
    if( keys is not None ):
      return U
    el = ty.el if ty is not None else None
    if( name in ("push_back", "push_front") ):
      box.insert(len(box) if name=="push_back" else 0, self.fit(copy(call.val(0)), el))
    elif( name in ("pop_back", "pop_front") ):
      return box.pop(-1 if name=="pop_back" else 0) if box else self.default(el)
    elif( name=="insert" ):
      at = call.val(0)
      if( isinstance(at, int) and 0<=at<=len(box) ):
        box.insert(at, self.fit(copy(call.val(1)), el))
    elif( name=="reverse" ):
      box.reverse()
    elif( name in ("sort", "rsort") ):
      rank = [test(v) if test is not None else v for v in box]
      if( all(isinstance(r, (int, float)) for r in rank) or all(isinstance(r, str) for r in rank) ):
        order = sorted(range(len(box)), key=lambda i: rank[i], reverse=name=="rsort")
        box[:] = [box[i] for i in order]
    return U

  @staticmethod
  def walk_keys(keys, name, call):
    if( name in ("first", "last") ):
      if( not keys ):
        return 0
      call.put(0, "index", keys[0 if name=="first" else -1])
      return 1
    now = call.val(0)
    if( now is U ):
      return 0
    try:
      rest = [k for k in keys if (k>now if name=="next" else k<now)]
    except TypeError:
      return 0
    if( not rest ):
      return 0
    call.put(0, "index", rest[0 if name=="next" else -1])
    return 1

  @staticmethod
  def search(name, vals, keys, test):
    index = keys if keys is not None else list(range(len(vals)))
    if( name=="map" ):
      return [test(v) for v in vals] if test is not None else list(vals)
    if( name.startswith("unique") ):
      seen = []
      out = []
      for i, v in zip(index, vals):
        key = test(v) if test is not None else v
        if( not any(equal(key, q)==1 for q in seen) ):
          seen.append(key)
          out.append(i if name.endswith("index") else v)
      return out
    hits = [(i, v) for i, v in zip(index, vals) if test is None or truth(test(v)) is not False]
    if( "first" in name ):
      hits = hits[:1]
    elif( "last" in name ):
      hits = hits[-1:]
    return [i if name.endswith("index") else v for i, v in hits]

  @staticmethod
  def reduce(name, vals, test):
    vals = [test(v) if test is not None else v for v in vals]
    if( any(not isinstance(v, (int, float)) for v in vals) ):
      return U
    if( name in ("min", "max") ):
      return [min(vals) if name=="min" else max(vals)] if vals else []
    out = {"product": 1, "and": -1}.get(name, 0)
    for v in vals:
      out = {"sum": out+v, "product": out*v}[name] if name in ("sum", "product") else {"and": int(out)&int(v), "or": int(out)|int(v), "xor": int(out)^int(v)}[name]
    return out if vals else 0

  # ---- objects ----
  def make(self, info, call):
    """new object, its constructors have run"""
    o = Comp(info) if info.kind in ("comp", "port") else Obj(info)
    o.site = self.site if self.site is not None else call.node
    self.construct(info, o, call)
    return o

  def construct(self, info, o, call):
    native = getattr(self.lib, info.name+"__new", None) if info.lib else None
    if( native is not None ):
      native(o, call)
      return
    is_library = info.lib and (info.ctor is None or not self.follows(info.ctor))
    if( is_library ):
      self.lib.basic_new(o, call)
      return
    if( info.ctor is None ):
      if( info.base is not None ):
        self.construct(info.base, o, Call(call.fr, node=call.node))
      self.made_at_once(info, o)
      return
    fn = self.fn(info.ctor)
    if( fn.body is None ):
      self.prepare(fn)
    if( not fn.supers and info.base is not None ):
      self.construct(info.base, o, Call(call.fr, node=call.node))
    self.invoke(fn, o, call)
    self.made_at_once(info, o)

  def made_at_once(self, info, o):
    """Ports and components that a class makes in the declaration of a variable.
    Other first values can wait until somebody reads them."""
    if( info.lib or not isinstance(o, Comp) ):
      return
    key = ("made", info.sym)
    if( key not in self.inits ):
      own = [m for m in info.sym if m.kind==SK.ClassProperty and m.lifetime.name!="Static" and m.declaredType.initializerSyntax is not None]
      self.inits[key] = [m for m in own if re.search(r"\bnew\b|\bcreate\b", text_of(m.declaredType.initializerSyntax))]
    for sym in self.inits[key]:
      self.prop(o, sym)

  def construct_hole(self, info, o, call):
    """The base class has no source: do what the UVM asks of every constructor."""
    self.lib.basic_new(o, call)

  def clone(self, val):
    if( not isinstance(val, Obj) or isinstance(val, Comp) ):
      return val
    out = Obj(val.cls, val.name)
    out.site = val.site
    out.v = {k: copy(q) for k, q in val.v.items()}
    return out

  def cast(self, call, ty):
    """$cast( target, value )"""
    val = call.val(1)
    if( val is U ):
      call.put(0, "", U)
      return U
    is_object = isinstance(val, Obj) and val.cls is not None and ty is not None and ty.k=="class"
    if( is_object ):
      if( ty.sym not in val.cls.chain and not val.cls.hole ):
        return 0
    is_outside = isinstance(val, int) and ty is not None and ty.names and int(val) not in ty.names
    if( is_outside ):
      return 0
    call.put(0, "", val)
    return 1

  def randomize(self, o, inline, fr):
    """o.randomize() with { inline }"""
    if( not isinstance(o, Obj) or o.cls is None ):
      return
    todo = []
    self.scramble(o, todo, set())
    todo += [(soft, work, fr, o) for soft, work in inline]
    # a condition of one constraint may depend on what another one decides
    hard = [q for q in todo if not q[0]]
    order = [q for q in todo if q[0]]+hard*3
    for _, work, frame, target in order*2 if len(hard)<len(todo) else order:
      work(frame, target)
    self.hook(o, "post_randomize")

  def scramble(self, o, todo, seen):
    """Random variables of an object and of the random objects inside of it"""
    is_done = id(o) in seen or not isinstance(o, Obj) or o.cls is None or len(seen)>10000
    if( is_done ):
      return
    seen.add(id(o))
    self.hook(o, "pre_randomize")
    for sym in self.random_names(o.cls):
      ty = self.sym_type(sym)
      if( ty.k in ("int", "real") ):
        o.v[sym] = U
      elif( ty.k=="class" ):
        self.scramble(self.prop(o, sym), todo, seen)
      elif( ty.k in ("list", "fixed", "dict") and ty.el is not None ):
        box = self.prop(o, sym)
        if( ty.el.k=="int" ):
          o.v[sym] = [U]*len(box) if isinstance(box, list) else U
        elif( ty.el.k=="class" ):
          for item in ( box if isinstance(box, list) else box.values() if isinstance(box, dict) else [] ):
            self.scramble(item, todo, seen)
    here = Frame(o)
    todo += [(soft, work, here, o) for soft, work in self.class_fixes(o)]

  def hook(self, o, name):
    """Call a method that belongs to the user's code."""
    sym = o.cls.find(name)
    is_written = sym is not None and sym.kind==SK.Subroutine and not self.fn(sym).lib and hasattr(sym.syntax, "items")
    if( is_written ):
      self.invoke(self.fn(sym), o, Call(Frame(None)))

  def random_names(self, info):
    key = ("rand", info.sym)
    if( key not in self.inits ):
      out = []
      for q in info.chain:
        if( not q.lib ):
          out += [m for m in q.sym if m.kind==SK.ClassProperty and m.randMode.name!="None_" and m.randMode.name!="None"]
      self.inits[key] = out
    return self.inits[key]

  def class_fixes(self, o):
    """What the constraint blocks of a class decide"""
    info = o.cls
    key = ("fixes", info.sym)
    if( key not in self.inits ):
      blocks = {}
      for q in reversed(info.chain):
        if( not q.lib ):
          # a block of the same name replaces the one of the base class
          blocks.update({m.name: m for m in q.sym if m.kind==SK.ConstraintBlock})
      out = []
      for m in blocks.values():
        block = getattr(m.syntax, "block", None)
        if( block is not None ):
          out += Maker(self, m.parentScope).constraint(block.items, False)
      self.inits[key] = out
    return self.inits[key]

  # ---- objects without source ----
  def create_ghost(self, tname, call):
    """X::type_id::create( name, parent ) or new( name, parent ) of an unknown class"""
    name = call.val(0, "name", "")
    up = call.val(1, "parent", None)
    out = Ghost(tname, name if isinstance(name, str) else "?")
    out.site = call.node
    if( isinstance(up, Comp) ):
      self.lib.adopt(out, up)
    return out

  def ghost_member(self, o, name):
    if( name not in o.v ):
      o.v[name] = Ghost("", name, o)
    return o.v[name]

  # ---- notes ----
  def where(self, node):
    """(file, first line, last line) of a syntax node"""
    if( node is None ):
      return None
    span = node.sourceRange
    try:
      name = self.sm.getFileName(self.sm.getFullyExpandedLoc(span.start))
      return (name, self.sm.getLineNumber(span.start), self.sm.getLineNumber(span.end))
    except SLIPS:
      return None

  def lost(self, name):
    self.unknown_names[name] = self.unknown_names.get(name, 0)+1

  def slip(self, node, err):
    """Something that this interpreter cannot do. The next statement goes on."""
    key = (self.where(node), type(err).__name__+": "+str(err)[:160])
    self.slips[key] = self.slips.get(key, 0)+1
    if( os.environ.get("RTLSCH_DEBUG")=="2" ):
      raise err


# ---------------------------------------------------------------------------
# $functions
# ---------------------------------------------------------------------------
class Sys:
  """System functions whose result does not depend on the simulation."""

  def __init__(self, ip):
    self.ip = ip
    self.table = {
      "$sformatf": self.sformatf, "$psprintf": self.sformatf, "$sformat": self.sformat, "$swrite": self.sformat
     ,"$value$plusargs": self.value_plusargs, "$test$plusargs": self.test_plusargs
     ,"$clog2": lambda c: self.number(c, lambda v: max(0, (int(v)-1).bit_length()) if v>0 else 0)
     ,"$countones": lambda c: self.number(c, lambda v: bin(int(v)&(1<<64)-1).count("1"))
     ,"$onehot": lambda c: self.number(c, lambda v: int(bin(int(v)&(1<<64)-1).count("1")==1))
     ,"$onehot0": lambda c: self.number(c, lambda v: int(bin(int(v)&(1<<64)-1).count("1")<2))
     ,"$rtoi": lambda c: self.number(c, int), "$itor": lambda c: self.number(c, float)
     ,"$ceil": lambda c: self.number(c, lambda v: float(-int(-v//1))), "$floor": lambda c: self.number(c, lambda v: float(v//1))
     ,"$pow": lambda c: self.pair(c, lambda a, b: float(a)**b)
     ,"$signed": lambda c: c.val(0), "$unsigned": lambda c: c.val(0)
     ,"$isunknown": lambda c: 0, "$time": lambda c: 0, "$realtime": lambda c: 0.0, "$stime": lambda c: 0
     ,"$size": self.size, "$typename": lambda c: self.type_text(c.val(0))
     ,"$fatal": lambda c: self.log(c, 3), "$error": lambda c: self.log(c, 2)
    }

  @staticmethod
  def number(c, work):
    val = c.val(0)
    return work(val) if isinstance(val, (int, float)) else U

  @staticmethod
  def pair(c, work):
    a = c.val(0)
    b = c.val(1)
    return work(a, b) if isinstance(a, (int, float)) and isinstance(b, (int, float)) else U

  @staticmethod
  def size(c):
    val = c.val(0)
    return len(val) if isinstance(val, (list, dict, str)) else U

  @staticmethod
  def type_text(val):
    if( isinstance(val, Obj) and val.cls is not None ):
      return "class "+val.cls.shown
    return U

  def log(self, c, level):
    parts = [c.val(k) for k in range(len(c.args))]
    if( parts and isinstance(parts[0], int) ):
      parts = parts[1:]
    text = self.format(parts, c.fr) if parts else ""
    self.ip.lib.report(c.fr.this, level, "$fatal" if level==3 else "$error", text, c.node)
    return U

  def sformatf(self, c):
    return self.format([c.val(k) for k in range(len(c.args))], c.fr)

  def sformat(self, c):
    c.put(0, "", self.format([c.val(k) for k in range(1, len(c.args))], c.fr))
    return U

  def format(self, vals, fr):
    """$sformatf. A part that nobody knows becomes ?"""
    if( not vals or not isinstance(vals[0], str) ):
      return "?" if vals and vals[0] is U else "".join(str(as_text(v)) for v in vals)
    rest = list(vals[1:])

    def put(hit):
      flags, letter = hit.group(1), hit.group(2).lower()
      if( letter=="%" ):
        return "%"
      if( letter=="m" ):
        return fr.scope or "?"
      if( letter=="l" ):
        return "?"
      val = rest.pop(0) if rest else U
      return self.one(val, flags, letter)

    out = re.sub(r"%([-0-9.]*)([a-zA-Z%])", put, vals[0])
    return out+"".join(str(as_text(v)) if v is not U else "?" for v in rest) if rest and "%" not in vals[0] else out

  @staticmethod
  def one(val, flags, letter):
    if( val is U ):
      return "?"
    if( letter=="s" ):
      text = str(as_text(val)) if isinstance(val, (int, str)) else "null" if val is None else "?"
    elif( letter=="p" ):
      text = val.name if isinstance(val, Enum) else '"'+val+'"' if isinstance(val, str) else str(val) if isinstance(val, (int, float)) else "null" if val is None else "?"
    elif( letter in ("f", "e", "g") ):
      return ("%"+flags+letter)%val if isinstance(val, (int, float)) else "?"
    elif( letter=="c" ):
      text = chr(int(as_number(val))&255) if isinstance(val, (int, str)) else "?"
    else:
      num = as_number(val)
      if( not isinstance(num, (int, float)) ):
        return "?"
      num = int(num)
      base = {"d": "d", "h": "x", "x": "x", "b": "b", "o": "o"}.get(letter, "d")
      text = format(num if base=="d" else num&(1<<64)-1 if num<0 else num, base)
    wide = re.fullmatch(r"(-?)(0?)(\d*)(\.\d*)?", flags)
    if( wide and wide.group(3) ):
      n = int(wide.group(3))
      if( wide.group(1) ):
        return text.ljust(n)
      return text.rjust(n, "0" if wide.group(2) or letter in "hxbo" else " ")
    return text

  def value_plusargs(self, c):
    want = c.val(0)
    if( not isinstance(want, str) ):
      return 0
    hit = re.match(r"(.*?)%(\d*)([a-zA-Z])", want)
    if( not hit ):
      return self.test_plusargs(c)
    for item in self.ip.plus:
      if( item.startswith(hit.group(1)) ):
        text = item[len(hit.group(1)):]
        letter = hit.group(3).lower()
        base = {"d": 10, "h": 16, "x": 16, "b": 2, "o": 8}.get(letter)
        if( letter=="s" ):
          c.put(1, "", text)
        elif( base is not None ):
          num = re.match({10: r"-?\d+", 16: r"[0-9a-fA-F]+", 2: r"[01]+", 8: r"[0-7]+"}[base], text)
          c.put(1, "", int(num.group(), base) if num else 0)
        elif( letter in ("f", "e", "g") ):
          num = re.match(r"-?\d+(\.\d*)?([eE][-+]?\d+)?", text)
          c.put(1, "", float(num.group()) if num else 0.0)
        return 1
    return 0

  def test_plusargs(self, c):
    want = c.val(0)
    return int(any(item.startswith(want) for item in self.ip.plus)) if isinstance(want, str) else 0


# ---------------------------------------------------------------------------
# the UVM library
# ---------------------------------------------------------------------------
NUMBERS = re.compile(r"^(uvm_bitstream_t|uvm_integral_t|int|integer|int unsigned|bit(\[.*\])?|logic(\[.*\])?|longint.*|shortint.*|byte.*|time)$")
SEVERITY = {2: "error", 3: "fatal"}


class Library:
  """Answers to calls into the UVM library: <class>__<method>( object, call ).
  pkg__ is for functions of the package, any__ for a method of whatever class."""

  def __init__(self, ip):
    self.ip = ip

  # ---- hierarchy ----
  def adopt(self, o, up):
    """Put a component below its parent."""
    ip = self.ip
    if( up is None ):
      up = ip.top
    if( not isinstance(up, Comp) ):
      return
    name = o.name
    if( up.kids.get(name) not in (None, o) ):
      if( not ip.maybe ):
        self.report(up, 3, "CLDEXT", "two children of "+(up.full or "uvm_top")+" have the name "+name, o.site)
      k = 2
      while( name+"#"+str(k) in up.kids ):
        k += 1
      name = name+"#"+str(k)
    up.kids[name] = o
    o.up = up
    o.full = up.full+"."+name if up.full else name
    o.maybe = ip.maybe>0

  def basic_new(self, o, c):
    """What the constructors of the library do for every object."""
    name = c.val(0, "name", "")
    o.name = name if isinstance(name, str) else "?"
    if( isinstance(o, Comp) ):
      self.adopt(o, c.val(1, "parent", None))

  def uvm_component__new(self, o, c):
    self.basic_new(o, c)

  def uvm_port_base__new(self, o, c):
    kind = c.val(2, "port_type", 0)
    o.port = {0: "port", 1: "export", 2: "imp"}.get(int(kind) if isinstance(kind, int) else 0, "port")
    least = c.val(3, "min_size", 0)
    o.least = int(least) if isinstance(least, int) else 0
    self.basic_new(o, c)

  def uvm_port_base__connect(self, o, c):
    ip = self.ip
    to = c.val(0, "provider", U)
    if( isinstance(to, Comp) ):
      o.links.append(Link(to, c.node, ip.maybe>0))
    return U

  def any__get_name(self, o, c):
    return o.name if isinstance(o, Obj) else U

  def any__set_name(self, o, c):
    name = c.val(0, "name")
    is_below = isinstance(o, Comp) and o.up is not None and isinstance(name, str)
    if( is_below ):
      o.up.kids.pop(o.name, None)
      o.name = name
      self.adopt(o, o.up)
    elif( isinstance(o, Obj) and isinstance(name, str) ):
      o.name = name
    return U

  def any__get_full_name(self, o, c):
    return o.full if isinstance(o, Comp) else o.name if isinstance(o, Obj) else U

  def any__get_type_name(self, o, c):
    return o.cls.name if isinstance(o, Obj) and o.cls is not None else U

  def any__get_parent(self, o, c):
    if( not isinstance(o, Comp) ):
      return U
    return None if o.up is self.ip.top else o.up

  def any__get_comp(self, o, c):
    return o

  def uvm_component__get_child(self, o, c):
    return o.kids.get(c.val(0, "name"))

  def names(self, o):
    return sorted(n for n, k in o.kids.items() if not k.port)

  def uvm_component__get_children(self, o, c):
    c.put(0, "children", [o.kids[n] for n in self.names(o)])
    return U

  def uvm_component__get_num_children(self, o, c):
    return len(o.kids)

  def uvm_component__has_child(self, o, c):
    return int(c.val(0, "name") in o.kids)

  def uvm_component__get_first_child(self, o, c):
    names = self.names(o)
    if( names ):
      c.put(0, "name", names[0])
    return int(bool(names))

  def uvm_component__get_next_child(self, o, c):
    now = c.val(0, "name", "")
    rest = [n for n in self.names(o) if isinstance(now, str) and n>now]
    if( rest ):
      c.put(0, "name", rest[0])
    return int(bool(rest))

  def uvm_component__get_depth(self, o, c):
    return o.full.count(".")+1 if o.full else 0

  def uvm_component__lookup(self, o, c):
    name = c.val(0, "name")
    if( not isinstance(name, str) ):
      return U
    at = self.ip.top if name.startswith(".") else o
    for part in name.strip(".").split("."):
      at = at.kids.get(part) if at is not None else None
    return at

  def every(self, o=None):
    """All components below one, in the order of the phases."""
    o = o or self.ip.top
    out = []
    for name in sorted(o.kids):
      kid = o.kids[name]
      out.append(kid)
      out += self.every(kid)
    return out

  def uvm_root__find(self, o, c):
    want = c.val(0, "comp_match")
    hits = [q for q in self.every() if isinstance(want, str) and glob_match(want, q.full)]
    return hits[0] if hits else None

  def uvm_root__find_all(self, o, c):
    want = c.val(0, "comp_match")
    below = c.val(2, "comp", None)
    c.put(1, "comps", [q for q in self.every(below if isinstance(below, Comp) else None) if isinstance(want, str) and glob_match(want, q.full)])
    return U

  def uvm_root__get(self, o, c):
    return self.ip.top

  def any__get_root(self, o, c):
    return self.ip.top

  # ---- objects ----
  def uvm_object__clone(self, o, c):
    return self.ip.clone(o)

  def uvm_object__copy(self, o, c):
    rhs = c.val(0, "rhs")
    if( isinstance(o, Obj) and isinstance(rhs, Obj) ):
      o.v.update({k: copy(q) for k, q in rhs.v.items()})
    return U

  def uvm_object__create(self, o, c):
    return self.ip.make(o.cls, Call(c.fr, fixed(c.val(0, "name", "")), node=c.node)) if isinstance(o, Obj) and o.cls is not None else U

  def uvm_object__get_object_type(self, o, c):
    return TypeRef(o.cls) if isinstance(o, Obj) and o.cls is not None else U

  def uvm_object__sprint(self, o, c):
    return ""

  def uvm_object__convert2string(self, o, c):
    return ""

  # ---- messages ----
  def report(self, o, level, tag, text, node):
    ip = self.ip
    who = o.full if isinstance(o, Comp) else ""
    ip.logs.append({"sev": SEVERITY.get(level, "info"), "id": tag, "text": text, "who": who, "at": ip.where(node), "maybe": ip.maybe>0, "phase": ip.phase, "run": ip.running})

  @staticmethod
  def level(val):
    return int(val) if isinstance(val, int) else 0

  def any__uvm_report_enabled(self, o, c):
    return int(self.level(c.val(1, "severity", 0))>=2)

  def pkg__uvm_report_enabled(self, o, c):
    return self.any__uvm_report_enabled(o, c)

  def any__get_report_verbosity_level(self, o, c):
    return 0 if self.level(c.val(0, "severity", 0))>=2 else -1

  def any__get_report_action(self, o, c):
    return int(self.level(c.val(0, "severity", 0))>=2)

  def any__uvm_get_report_object(self, o, c):
    return o if isinstance(o, Obj) else self.ip.top

  def message(self, o, c, level):
    tag = c.val(0, "id", "")
    text = c.val(1, "message", "")
    who = o if o is not None else c.fr.this
    self.report(who, level, tag if isinstance(tag, str) else "?", text if isinstance(text, str) else "?", c.node)
    return U

  def any__uvm_report_fatal(self, o, c):
    return self.message(o, c, 3)

  def any__uvm_report_error(self, o, c):
    return self.message(o, c, 2)

  def any__uvm_report(self, o, c):
    level = self.level(c.val(0, "severity", 0))
    if( level>=2 ):
      self.report(o, level, c.val(1, "id", ""), c.val(2, "message", ""), c.node)
    return U

  # ---- factory ----
  def param(self, c, name="T"):
    """A type parameter of the class whose static method is called: Info, or
    the written name of a type without source."""
    scope = c.sub.parentScope if c.sub is not None else None
    sym = scope.find(name) if scope is not None else None
    typ = sym.targetType.type if sym is not None and sym.kind==SK.TypeParameter else None
    if( typ is not None and typ.canonicalType.kind==SK.ClassType ):
      return self.ip.info(typ)
    return ""

  def refer(self, val):
    """Info or name of a TypeRef or a name"""
    if( isinstance(val, TypeRef) ):
      return val.info if val.info is not None else val.tname
    if( isinstance(val, str) ):
      return self.ip.registered().get(val, val)
    return None

  @staticmethod
  def mark(kind):
    return kind.sym if isinstance(kind, Info) else kind

  def override(self, kind, path):
    """(class that the factory creates, the override that is responsible)"""
    ip = self.ip
    seen = []
    how = None
    while( True ):
      key = self.mark(kind)
      rec = next((r for r in ip.inst_over if r["key"]==key and glob_match(r["path"], path)), None) or ip.type_over.get(key)
      if( rec is None or key in seen ):
        return kind, how
      seen.append(key)
      kind = rec["to"]
      rec["used"].append(path)
      how = rec

  def set_override(self, orig, new, c, path=None, replace=1):
    orig = self.refer(orig)
    new = self.refer(new)
    if( orig is None or new is None ):
      return U
    ip = self.ip
    rec = {"key": self.mark(orig), "from": orig, "to": new, "path": path, "site": c.node, "used": [], "maybe": ip.maybe>0}
    if( path is not None ):
      ip.inst_over.append(rec)
    elif( rec["key"] not in ip.type_over or truth(replace) is not False ):
      ip.type_over[rec["key"]] = rec
    return U

  def build(self, kind, name, parent, contxt, c, comp):
    """An object by way of the factory."""
    ip = self.ip
    where = parent.full if isinstance(parent, Comp) else contxt if isinstance(contxt, str) else ""
    text = name if isinstance(name, str) else "?"
    path = where+"."+text if where and text else where or text
    real, how = self.override(kind, path)
    old = ip.site
    if( c.fr.fn is None or not c.fr.fn.lib ):
      ip.site = c.node
    try:
      args = fixed(name, parent) if comp else fixed(name)
      if( isinstance(real, Info) ):
        out = ip.make(real, Call(c.fr, args, node=c.node))
      else:
        out = ip.create_ghost(real, Call(c.fr, args, node=c.node))
      if( isinstance(out, Comp) and how is not None ):
        out.over = how
      return out
    finally:
      ip.site = old

  def uvm_component_registry__create(self, o, c):
    return self.build(self.param(c), c.val(0, "name", ""), c.val(1, "parent", None), c.val(2, "contxt", ""), c, True)

  def uvm_object_registry__create(self, o, c):
    return self.build(self.param(c), c.val(0, "name", ""), c.val(1, "parent", None), c.val(2, "contxt", ""), c, False)

  def registry_get(self, o, c):
    kind = self.param(c)
    return TypeRef(kind) if isinstance(kind, Info) else TypeRef(None, kind)

  uvm_component_registry__get = registry_get
  uvm_object_registry__get = registry_get
  uvm_abstract_component_registry__get = registry_get
  uvm_abstract_object_registry__get = registry_get

  def registry_type_override(self, o, c):
    return self.set_override(TypeRef(self.param(c)), c.val(0, "override_type"), c, None, c.val(1, "replace", 1))

  uvm_component_registry__set_type_override = registry_type_override
  uvm_object_registry__set_type_override = registry_type_override
  uvm_abstract_component_registry__set_type_override = registry_type_override
  uvm_abstract_object_registry__set_type_override = registry_type_override

  def registry_inst_override(self, o, c):
    path = c.val(1, "inst_path", "")
    up = c.val(2, "parent", None)
    if( isinstance(up, Comp) and up.full ):
      path = up.full+"."+path if path else up.full
    return self.set_override(TypeRef(self.param(c)), c.val(0, "override_type"), c, path)

  uvm_component_registry__set_inst_override = registry_inst_override
  uvm_object_registry__set_inst_override = registry_inst_override

  def type_method(self, ref, name, c):
    """Methods of what T::get_type() gives"""
    kind = ref.info if ref.info is not None else ref.tname
    if( name=="get_type_name" ):
      return ref.info.name if ref.info is not None else ref.tname
    if( name in ("create_object", "create_component") ):
      return self.build(kind, c.val(0, "name", ""), c.val(1, "parent", None), "", c, name=="create_component")
    return U

  def any__get_factory(self, o, c):
    return self.ip.tool("uvm_default_factory") or self.ip.tool("uvm_factory")

  uvm_factory__get = any__get_factory

  def uvm_coreservice_t__get(self, o, c):
    return self.ip.tool("uvm_default_coreservice_t")

  def any__set_type_override_by_type(self, o, c):
    return self.set_override(c.val(0, "original_type"), c.val(1, "override_type"), c, None, c.val(2, "replace", 1))

  def any__set_type_override_by_name(self, o, c):
    return self.set_override(c.val(0, "original_type_name"), c.val(1, "override_type_name"), c, None, c.val(2, "replace", 1))

  uvm_component__set_type_override = any__set_type_override_by_name

  def any__set_inst_override_by_type(self, o, c):
    return self.set_override(c.val(0, "original_type"), c.val(1, "override_type"), c, self.path_text(c.val(2, "full_inst_path")))

  def any__set_inst_override_by_name(self, o, c):
    return self.set_override(c.val(0, "original_type_name"), c.val(1, "override_type_name"), c, self.path_text(c.val(2, "full_inst_path")))

  @staticmethod
  def path_text(val):
    return val if isinstance(val, str) else "?"

  def uvm_component__set_inst_override_by_type(self, o, c):
    return self.set_override(c.val(1, "original_type"), c.val(2, "override_type"), c, self.below(o, c.val(0, "relative_inst_path", "")))

  def uvm_component__set_inst_override(self, o, c):
    return self.set_override(c.val(1, "original_type_name"), c.val(2, "override_type_name"), c, self.below(o, c.val(0, "relative_inst_path", "")))

  @staticmethod
  def below(o, inst):
    """Full path of a name that is relative to a component"""
    inst = inst if isinstance(inst, str) else "?"
    full = o.full if isinstance(o, Comp) else ""
    if( not inst ):
      return full
    return full+"."+inst if full else inst

  def by_type(self, c, comp):
    kind = self.refer(c.val(0, "requested_type"))
    name = c.val(2, "name", "")
    up = c.val(3, "parent", None) if comp else None
    return self.build(kind, name, up, c.val(1, "parent_inst_path", ""), c, comp) if kind is not None else U

  def any__create_component_by_type(self, o, c):
    return self.by_type(c, True)

  def any__create_object_by_type(self, o, c):
    return self.by_type(c, False)

  def any__create_component_by_name(self, o, c):
    return self.by_type(c, True)

  def any__create_object_by_name(self, o, c):
    return self.by_type(c, False)

  def uvm_component__create_component(self, o, c):
    kind = self.refer(c.val(0, "requested_type_name"))
    return self.build(kind, c.val(1, "name", ""), o, "", c, True) if kind is not None else U

  def uvm_component__create_object(self, o, c):
    kind = self.refer(c.val(0, "requested_type_name"))
    return self.build(kind, c.val(1, "name", ""), o, "", c, False) if kind is not None else U

  def any__find_wrapper_by_name(self, o, c):
    kind = self.refer(c.val(0, "type_name"))
    return TypeRef(kind) if isinstance(kind, Info) else None

  # ---- configuration ----
  def type_key(self, c, name="T"):
    """(what must be equal, what is shown) of the type of a configuration"""
    scope = c.sub.parentScope if c.sub is not None else None
    sym = scope.find(name) if scope is not None else None
    typ = sym.targetType.type if sym is not None and sym.kind==SK.TypeParameter else None
    if( typ is None or typ.canonicalType.kind==SK.ErrorType ):
      text = text_of(c.node.left) if c.node is not None and hasattr(c.node, "left") else "?"
      hit = re.match(r"[\w:]+\s*#\s*\(\s*(.*?)\s*\)\s*::", text)
      text = neat(hit.group(1)) if hit else "?"
      return ("?"+text, text)
    key = typ.canonicalType
    text = self.ip.type_text(typ)
    if( key.kind==SK.ClassType ):
      return (self.ip.info(key).path+"|"+text, text)
    return (("virtual " if key.kind==SK.VirtualInterfaceType else "")+neat(str(key)), text)

  def store(self, scope, field, value, key, shown, prec, c, db, who=None):
    ip = self.ip
    ip.entries.append(Entry(
      k=len(ip.entries), scope=scope if isinstance(scope, str) else "?", field=field if isinstance(field, str) else "?", key=key, shown=shown
     ,value=value, prec=prec, who=who.full if isinstance(who, Comp) else "", site=c.node, maybe=ip.maybe>0, db=db
    ))

  def lookup(self, path, field, key, db_scope=False):
    """(best entry or None, entries of another type that would fit)"""
    ip = self.ip
    fits = [e for e in ip.entries if (e.field==field or e.field=="?") and glob_match(e.scope, path)]
    same = [e for e in fits if e.key==key]
    best = max(same, key=lambda e: (e.prec, e.k)) if same else None
    return best, [e for e in fits if e.key!=key]

  def scope_of(self, c):
    """Full path from the context and the instance name of a call"""
    up = c.val(0, "cntxt", None)
    return self.below(up, c.val(1, "inst_name", "")), up

  def precedence(self, up):
    # in the build phase the settings of the higher component win
    depth = up.full.count(".")+1 if isinstance(up, Comp) and up.full else 0
    return 1000-depth if self.ip.phase==BUILD else 1000

  def uvm_config_db__set(self, o, c):
    path, up = self.scope_of(c)
    key, shown = self.type_key(c)
    self.store(path, c.val(2, "field_name", ""), c.val(3, "value"), key, shown, self.precedence(up), c, "config", up)
    return U

  def ask(self, path, field, key, shown, c, slot, name, who):
    ip = self.ip
    best, near = self.lookup(path, field, key)
    ip.asks.append({"path": path, "field": field, "shown": shown, "hit": best.k if best is not None else -1, "near": [e.k for e in near] if best is None else [], "who": who.full if isinstance(who, Comp) else "", "at": ip.where(c.node), "maybe": ip.maybe>0})
    if( best is None ):
      return 0
    best.used.append(path)
    c.put(slot, name, best.value)
    return 1

  def uvm_config_db__get(self, o, c):
    path, up = self.scope_of(c)
    key, shown = self.type_key(c)
    return self.ask(path, c.val(2, "field_name", ""), key, shown, c, 3, "value", up)

  def uvm_config_db__exists(self, o, c):
    path, _ = self.scope_of(c)
    key, _ = self.type_key(c)
    return int(self.lookup(path, c.val(2, "field_name", ""), key)[0] is not None)

  def uvm_resource_db__set(self, o, c):
    key, shown = self.type_key(c)
    self.store(c.val(0, "scope", ""), c.val(1, "name", ""), c.val(2, "val"), key, shown, 1000, c, "resource", c.val(3, "accessor", None))
    return U

  def uvm_resource_db__read_by_name(self, o, c):
    key, shown = self.type_key(c)
    return self.ask(c.val(0, "scope", ""), c.val(1, "name", ""), key, shown, c, 2, "val", c.val(3, "accessor", None))

  def uvm_resource_db__read_by_type(self, o, c):
    key, _ = self.type_key(c)
    path = c.val(0, "scope", "")
    hits = [e for e in self.ip.entries if e.key==key and isinstance(path, str) and glob_match(e.scope, path)]
    if( not hits ):
      return 0
    hits[-1].used.append(path)
    c.put(1, "val", hits[-1].value)
    return 1

  def set_config(self, o, c, key, shown):
    self.store(self.below(o, c.val(0, "inst_name", "")), c.val(1, "field_name", ""), c.val(2, "value"), key, shown, self.precedence(o), c, "config", o)
    return U

  def uvm_component__set_config_int(self, o, c):
    return self.set_config(o, c, "uvm_bitstream_t", "uvm_bitstream_t")

  def uvm_component__set_config_string(self, o, c):
    return self.set_config(o, c, "string", "string")

  def uvm_component__set_config_object(self, o, c):
    return self.set_config(o, c, "uvm_pkg::uvm_object|uvm_object", "uvm_object")

  def get_config(self, o, c, test):
    """get_config_* of the old UVM, which looks at the name of the component"""
    field = c.val(0, "field_name", "")
    hits = [e for e in self.ip.entries if e.field==field and glob_match(e.scope, o.full) and test(e)]
    if( not hits ):
      return 0
    best = max(hits, key=lambda e: (e.prec, e.k))
    best.used.append(o.full)
    c.put(1, "value", best.value)
    return 1

  def uvm_component__get_config_int(self, o, c):
    return self.get_config(o, c, lambda e: isinstance(e.value, int))

  def uvm_component__get_config_string(self, o, c):
    return self.get_config(o, c, lambda e: isinstance(e.value, str))

  def uvm_component__get_config_object(self, o, c):
    return self.get_config(o, c, lambda e: isinstance(e.value, Obj))

  # ---- phases ----
  def automatic(self, o):
    """Fields of the `uvm_field_* macros take their value from the configuration."""
    if( not isinstance(o, Comp) or o.cls is None ):
      return
    for kind, name in self.ip.field_names(o.cls):
      hits = [e for e in self.ip.entries if e.field==name and glob_match(e.scope, o.full)]
      if( not hits ):
        continue
      best = max(hits, key=lambda e: (e.prec, e.k))
      good = isinstance(best.value, Obj) if "object" in kind else isinstance(best.value, str) if "string" in kind else isinstance(best.value, int)
      if( good ):
        best.used.append(o.full)
        self.ip.set_member(o, name, best.value)

  def old_name(self, o, c, name):
    """The phases of the OVM and of UVM 1.0 had no _phase in their names."""
    sym = o.cls.find(name) if isinstance(o, Obj) and o.cls is not None else None
    is_written = sym is not None and sym.kind==SK.Subroutine and not self.ip.fn(sym).lib
    if( is_written ):
      self.ip.invoke(self.ip.fn(sym), o, Call(c.fr))
    return U

  def uvm_component__build_phase(self, o, c):
    self.automatic(o)
    return self.old_name(o, c, "build")

  def uvm_component__build(self, o, c):
    self.automatic(o)
    return U

  def uvm_component__apply_config_settings(self, o, c):
    self.automatic(o)
    return U

  def uvm_component__connect_phase(self, o, c):
    return self.old_name(o, c, "connect")

  def uvm_component__end_of_elaboration_phase(self, o, c):
    return self.old_name(o, c, "end_of_elaboration")

  def uvm_component__start_of_simulation_phase(self, o, c):
    return self.old_name(o, c, "start_of_simulation")

  def uvm_component__run_phase(self, o, c):
    return self.old_name(o, c, "run")

  def uvm_agent__build_phase(self, o, c):
    self.uvm_component__build_phase(o, c)
    hits = [e for e in self.ip.entries if e.field=="is_active" and glob_match(e.scope, o.full) and isinstance(e.value, int)]
    if( hits ):
      best = max(hits, key=lambda e: (e.prec, e.k))
      best.used.append(o.full)
      self.ip.set_member(o, "is_active", best.value)
    return U

  uvm_agent__build = uvm_agent__build_phase

  def uvm_agent__get_is_active(self, o, c):
    return self.ip.member(o, "is_active")

  uvm_sequencer_base__build_phase = uvm_component__build_phase
  uvm_sequencer_base__build = uvm_component__build

  def pkg__run_test(self, o, c):
    name = c.val(0, "test_name", "")
    self.ip.asked = name if isinstance(name, str) else ""
    return U

  uvm_root__run_test = pkg__run_test

  # ---- command line ----
  def uvm_cmdline_processor__get_inst(self, o, c):
    return self.ip.tool("uvm_cmdline_processor")

  def plus_values(self, want):
    plus = ["+"+p for p in self.ip.plus]
    return [p[len(want):] for p in plus if isinstance(want, str) and p.startswith(want)]

  def uvm_cmdline_processor__get_arg_value(self, o, c):
    hits = self.plus_values(c.val(0, "match"))
    if( hits ):
      c.put(1, "value", hits[0])
    return len(hits)

  def uvm_cmdline_processor__get_arg_values(self, o, c):
    hits = self.plus_values(c.val(0, "match"))
    c.put(1, "values", hits)
    return len(hits)

  def uvm_cmdline_processor__get_plusargs(self, o, c):
    c.put(0, "args", ["+"+p for p in self.ip.plus])
    return U

  uvm_cmdline_processor__get_args = uvm_cmdline_processor__get_plusargs

  # ---- sequences ----
  def set_field(self, o, name, val):
    sym = o.cls.find(name) if isinstance(o, Obj) and o.cls is not None else None
    if( sym is not None ):
      o.v[sym] = val

  def get_field(self, o, name):
    sym = o.cls.find(name) if isinstance(o, Obj) and o.cls is not None else None
    return self.ip.prop(o, sym) if sym is not None else U

  def uvm_sequence_item__set_sequencer(self, o, c):
    self.attach(o, c.val(0, "sequencer", None))
    return U

  def attach(self, o, sqr):
    self.set_field(o, "m_sequencer", sqr)
    if( isinstance(o, Obj) and o.cls is not None ):
      self.ip.hook(o, "m_set_p_sequencer")

  def uvm_sequence_item__get_sequencer(self, o, c):
    return self.get_field(o, "m_sequencer")

  def uvm_sequence_item__set_item_context(self, o, c):
    sqr = c.val(1, "sequencer", None)
    up = c.val(0, "parent_seq", None)
    self.set_field(o, "m_parent_sequence", up)
    self.attach(o, sqr if sqr is not None else self.get_field(up, "m_sequencer"))
    return U

  def uvm_sequence_item__get_parent_sequence(self, o, c):
    return self.get_field(o, "m_parent_sequence")

  def uvm_sequence_base__create_item(self, o, c):
    ref = c.val(0, "type_var")
    name = c.val(2, "name", "")
    kind = self.refer(ref)
    if( kind is None ):
      return U
    out = self.build(kind, name, None, "", c, False)
    self.attach(out, c.val(1, "l_sequencer", None))
    return out

  def uvm_sequence_base__start_item(self, o, c):
    ip = self.ip
    item = c.val(0, "item")
    sqr = c.val(2, "sequencer", None)
    is_running = ip.now is not None and isinstance(item, Obj) and item.cls is not None
    if( is_running ):
      sqr = sqr if sqr is not None else self.get_field(item, "m_sequencer")
      name = item.cls.shown
      ip.now.items[name] = ip.now.items.get(name, 0)+1
    return U

  def uvm_sequence_item__is_item(self, o, c):
    return int(not isinstance(o, Obj) or o.cls is None or o.cls.kind!="seq")

  uvm_sequence_base__is_item = uvm_sequence_item__is_item

  def uvm_sequence_base__get_randomize_enabled(self, o, c):
    val = self.get_field(o, "do_not_randomize")
    return U if val is U else int(not val)

  def uvm_sequence_base__start(self, o, c):
    self.ip.start(o, c.val(0, "sequencer", None), c.val(1, "parent_sequence", None), c.node, "start")
    return U

  def uvm_sequence_library__init_sequence_library(self, o, c):
    return U

  # ---- register model, callbacks ----
  def uvm_reg_block__create_map(self, o, c):
    info = self.ip.uvm_class("uvm_reg_map")
    out = Obj(info, c.val(0, "name", "")) if info is not None else U
    if( out is not U ):
      out.site = c.node
      out.v["block"] = o
    return out

  def uvm_reg_map__set_sequencer(self, o, c):
    ip = self.ip
    adapter = c.val(1, "adapter", None)
    ip.maps.append({"map": o, "on": c.val(0, "sequencer", None), "adapter": adapter.cls.shown if isinstance(adapter, Obj) and adapter.cls is not None else "", "site": c.node, "maybe": ip.maybe>0})
    return U

  def uvm_callbacks__add(self, o, c):
    cb = c.val(1, "cb")
    self.ip.callbacks.append({"on": c.val(0, "obj", None), "cb": cb.cls.shown if isinstance(cb, Obj) and cb.cls is not None else "?", "site": c.node})
    return U

  # ---- helpers of the package ----
  def pkg__uvm_is_match(self, o, c):
    want = c.val(0, "expr")
    text = c.val(1, "str")
    return int(glob_match(want, text)) if isinstance(want, str) and isinstance(text, str) else U

  # ---- objects without source ----
  def ghost_method(self, o, name, c):
    """A call on something of which only the name is known."""
    if( name=="connect" ):
      to = c.val(0)
      if( isinstance(to, Comp) ):
        o.links.append(Link(to, c.node, self.ip.maybe>0))
      return U
    if( name=="get_full_name" ):
      return o.full
    if( name=="get_name" ):
      return o.name
    if( name=="start" ):
      self.ip.start(o, c.val(0), c.val(1, "", None), c.node, "start")
      return U
    return self.ip.ghost_member(o, name+"()")


# ---------------------------------------------------------------------------
# from the design to the components of a test
# ---------------------------------------------------------------------------
class Bench(Interp):
  """Finds the tests and builds the hierarchy of one."""

  def __init__(self, comp, root, sm, plus=()):
    self.by_name = None
    self.macros = {}
    self.blocks = None
    self.texts = {}
    self.lines = {}
    super().__init__(comp, root, sm, plus)

  # ---- classes ----
  def classes(self):
    """Every class of the packages and of the files, except the library."""
    todo = [p for p in self.comp.getPackages() if p.name not in LIBRARY and p.name!="std"]
    todo += list(self.comp.getCompilationUnits())
    out = []
    for place in todo:
      out += [m for m in place if m.kind==SK.ClassType]
    for inst in self.instances():
      out += [m for m in inst.body if m.kind==SK.ClassType]
    return out

  def registered(self):
    """{name in the factory: Info}"""
    if( self.by_name is None ):
      self.by_name = {}
      for sym in self.classes():
        info = self.info(sym)
        reg = info.sym.find("type_id")
        is_foreign = reg is None or reg.kind!=SK.TypeAlias or not without_params(reg.hierarchicalPath).startswith(info.path+"::")
        if( is_foreign ):
          continue
        name = reg.targetType.type.canonicalType
        label = name.find("Tname") if name.kind==SK.ClassType else None
        text = label.value.value if label is not None and label.kind==SK.Parameter else ""
        self.by_name[text if isinstance(text, str) and text not in ("", "<unknown>") else info.name] = info
    return self.by_name

  def is_base(self, name):
    """Is a test the base of another one?"""
    kind = self.registered()[name]
    return any(kind in q.chain[1:] for q in self.registered().values())

  def version(self):
    """Version of the library as it calls itself"""
    for name in ("UVM_VERSION_STRING", "uvm_revision"):
      sym = self.package.find(name) if self.package is not None else None
      if( sym is not None and sym.kind==SK.Parameter ):
        val = self.constant(sym)
        return val if isinstance(val, str) else ""
    return ""

  def complete(self, rows):
    """Compare with the topology of a simulation and add what only the
    simulation knows, such as the inside of a VIP without source."""
    mine = {o.full: o for o in self.lib.every()}
    more = []
    for path, kind in rows:
      if( path in mine ):
        continue
      up, _, name = path.rpartition(".")
      above = mine.get(up) if up else self.top
      if( above is None ):
        continue
      out = Ghost(kind.replace(" #(", "#("), name)
      if( re.search(PORT_NAME, kind) ):
        out.port = "port" if "_port" in kind else "imp" if "_imp" in kind else "export"
      out.up = above
      out.full = path
      out.kids = {}
      above.kids[name] = out
      mine[path] = out
      more.append(path)
    known = {p for p, _ in rows}
    less = [p for p, o in mine.items() if p not in known and p not in more and not self.quiet(o)]
    return {"rows": len(rows), "more": more, "less": less}

  def quiet(self, o):
    """Parts that print_topology leaves out as well"""
    while( o is not None ):
      sym = o.cls.find("print_enabled") if o.cls is not None else None
      is_on = sym is not None and o.v.get(sym) is not None and equal(o.v.get(sym), 0)==1
      if( is_on ):
        return True
      o = o.up
    return False

  def tests(self):
    """Names of the tests that +UVM_TESTNAME can choose."""
    out = []
    for name, info in self.registered().items():
      is_test = "uvm_test" in info.names or info.hole and info.kind=="comp" and re.search(r"test", info.name, re.I)
      if( is_test ):
        if( not info.sym.isAbstract ):
          out.append(name)
    return sorted(out)

  def source(self, name):
    """Lines of a file, for the macros that slang has replaced."""
    if( name not in self.lines ):
      try:
        with open(name, encoding="utf-8", errors="replace") as fh:
          self.lines[name] = fh.read().splitlines()
      except OSError:
        self.lines[name] = []
    return self.lines[name]

  def field_names(self, info):
    """[(kind, name)] of the `uvm_field_* macros of a class and its bases"""
    if( info not in self.macros ):
      out = []
      for q in info.chain:
        if( q.lib or q.sym.syntax is None ):
          continue
        span = q.sym.syntax.sourceRange
        name = self.sm.getFileName(span.start)
        text = "\n".join(self.source(name)[self.sm.getLineNumber(span.start)-1:self.sm.getLineNumber(span.end)])
        out += RE_FIELD.findall(re.sub(r"//.*", "", text))
      self.macros[info] = out
    return self.macros[info]

  # ---- the design ----
  def instances(self):
    """Every instance below the top modules, without repeating what is inside
    of modules that hold neither classes nor calls into the UVM."""
    if( self.blocks is None ):
      self.blocks = []
      self.places = []
      for top in self.root.topInstances:
        self.visit(top)
    return self.places

  def visit(self, inst):
    self.places.append(inst)
    self.scan(inst.body, inst.hierarchicalPath)

  def scan(self, scope, path):
    for item in scope:
      kind = item.kind
      if( kind==SK.Instance ):
        self.visit(item)
      elif( kind==SK.InstanceArray ):
        self.scan(item.elements, path)
      elif( kind==SK.GenerateBlockArray ):
        for block in item.entries:
          if( not block.isUninstantiated ):
            self.scan(block, block.hierarchicalPath)
      elif( kind==SK.GenerateBlock ):
        if( not item.isUninstantiated ):
          self.scan(item, item.hierarchicalPath)
      elif( kind==SK.ProceduralBlock and item.procedureKind.name=="Initial" ):
        if( self.uses(item) ):
          self.blocks.append((scope, item, path))

  def uses(self, block):
    """Does an initial block have to do with the testbench?"""
    loc = block.location
    key = (self.sm.getFileName(loc), loc.offset)
    if( key not in self.texts ):
      self.texts[key] = bool(RE_USES.search(text_of(block.syntax)))
    return self.texts[key]

  # ---- one test ----
  def guard(self, work, *args):
    """Run something. False when the budget is used up."""
    try:
      work(*args)
    except Budget:
      self.cut = True
      return False
    except SLIPS as err:
      self.slip(None, err)
    return True

  def initial_blocks(self):
    """The initial blocks that use the UVM, run_test last."""
    self.instances()
    first = []
    last = []
    for scope, item, path in self.blocks:
      ( last if "run_test" in text_of(item.syntax) else first ).append((scope, item, path))
    for scope, item, path in first+last:
      key = ("block", item)
      if( key not in self.inits ):
        maker = Maker(self, scope)
        self.inits[key] = maker.body(item.syntax.statement)
      if( not self.guard(self.inits[key], Frame(None, None, path)) ):
        return

  def elaborate(self, test=None):
    """Build the hierarchy of a test. Returns the name that was used."""
    self.begin()
    self.initial_blocks()
    given = next((p[len("UVM_TESTNAME="):] for p in self.plus if p.startswith("UVM_TESTNAME=")), None)
    name = test or given or self.asked or next(iter(self.tests()), None)
    if( not name ):
      return None
    kind = self.registered().get(name)
    if( kind is None ):
      return None
    here = Call(Frame(None))
    self.guard(lambda: self.lib.build(kind, "uvm_test_top", None, "", here, True))
    if( self.descend(self.top) ):
      for phase in AFTER_BUILD:
        self.ascend(self.top, phase)
    self.sequences()
    return name

  def do_phase(self, o, phase):
    if( o.port or o.cls is None ):
      return True
    sym = o.cls.find(phase)
    if( sym is None or sym.kind!=SK.Subroutine ):
      return True
    self.phase = phase
    token = Obj(self.uvm_class("uvm_phase"), phase[:-len("_phase")])
    return self.guard(lambda: self.invoke(self.fn(sym), o, Call(Frame(o), fixed(token))))

  def descend(self, o):
    """build_phase from the top down. Children appear while it runs."""
    if( o is not self.top and not self.do_phase(o, BUILD) ):
      return False
    done = set()
    while( True ):
      rest = sorted(n for n in o.kids if n not in done)
      if( not rest ):
        return True
      done.add(rest[0])
      if( not self.descend(o.kids[rest[0]]) ):
        return False

  def ascend(self, o, phase):
    """The other phases run from the leaves up."""
    for name in sorted(o.kids):
      self.ascend(o.kids[name], phase)
    if( o is not self.top ):
      self.do_phase(o, phase)

  # ---- sequences ----
  def sequences(self):
    """Follow the sequences that the run time phases start."""
    self.running = True
    comps = [o for o in self.lib.every() if not o.port and o.cls is not None]
    for o in comps:
      if( "uvm_sequencer_base" in o.cls.names ):
        for phase in RUN_PHASES:
          self.default_sequence(o, phase)
    for o in comps:
      for phase in RUN_PHASES:
        sym = self.task_of(o, phase)
        if( sym is not None and self.starts_something(sym) ):
          self.now = None
          self.do_phase(o, phase)
    self.running = False

  def task_of(self, o, phase):
    """What the user wrote for a run time phase, also under the old name run"""
    for name in (phase, OLD_NAMES.get(phase)):
      sym = o.cls.find(name) if name else None
      is_written = sym is not None and sym.kind==SK.Subroutine and not self.fn(sym).lib and sym.syntax is not None
      if( is_written ):
        return sym
    return None

  def starts_something(self, sym):
    """Drivers and monitors have nothing to add here."""
    key = ("starts", sym)
    if( key not in self.inits ):
      self.inits[key] = bool(re.search(r"\bstart\b|start_item|create_item|\bnew\b|type_id", text_of(sym.syntax))) or self.calls_user_code(sym)
    return self.inits[key]

  @staticmethod
  def calls_user_code(sym):
    text = text_of(sym.syntax)
    return not re.search(r"get_next_item|try_next_item|@\s*\(|\bposedge\b", text) and bool(re.search(r"\w\s*\(", text))

  def default_sequence(self, o, phase):
    # UVM 1.1 also knows the name of a sequence, given to the sequencer itself
    named = phase=="run_phase"
    hits = [e for e in self.entries if e.field=="default_sequence" and (glob_match(e.scope, o.full+"."+phase) or named and isinstance(e.value, str) and glob_match(e.scope, o.full))]
    if( not hits ):
      return
    best = max(hits, key=lambda e: (e.prec, e.k))
    best.used.append(o.full+"."+phase)
    val = best.value
    self.phase = phase
    if( isinstance(val, str) ):
      kind = self.lib.refer(val)
      val = TypeRef(kind) if isinstance(kind, Info) else None
    if( isinstance(val, TypeRef) ):
      kind = val.info if val.info is not None else val.tname
      val = self.lib.build(kind, "default_sequence", None, "", Call(Frame(o), node=best.site), False)
    if( isinstance(val, Obj) ):
      self.now = None
      self.guard(lambda: self.start(val, o, None, best.site, "default_sequence"))

  def start(self, seq, sqr, up, node, how):
    """seq.start( sqr ): note it and look into body()."""
    if( not isinstance(seq, Obj) ):
      return
    on = sqr.full if isinstance(sqr, Comp) else "" if sqr is None else "?"
    kind = seq.cls.shown if seq.cls is not None else seq.tname
    above = self.now
    key = (above.k if above is not None else -1, kind, on, self.where(node))
    if( key in self.start_keys ):
      self.start_keys[key].n += 1
      return
    rec = Start(k=len(self.starts), seq=seq.name, cls=seq.cls if seq.cls is not None else kind, on=on, up=above.k if above is not None else -1, phase=self.phase, site=node, maybe=self.maybe>0, how=how)
    self.starts.append(rec)
    self.start_keys[key] = rec
    if( seq.cls is None or len(self.starts)>5000 ):
      return
    self.lib.attach(seq, sqr)
    self.now = rec
    old_fn = self.depth
    try:
      for name in ("pre_start", "pre_body", "body", "post_body", "post_start"):
        self.hook(seq, name)
    finally:
      self.now = above
      self.depth = old_fn


# ---------------------------------------------------------------------------
# which signals of an interface does a component use?
# ---------------------------------------------------------------------------
class Usage:
  """Reads the methods of the classes for vif.signal and cfg.vif.signal."""

  def __init__(self, bench):
    self.bench = bench
    self.known = {}

  def of_class(self, info):
    """[(names, how)] of a class without its bases. how: w written, r read, c called"""
    if( info not in self.known ):
      found = {}
      for sym in info.sym:
        body = getattr(sym.syntax, "items", None) if sym.kind==SK.Subroutine else None
        for item in nodes(body):
          self.walk(item, "r", found)
      self.known[info] = list(found)
    return self.known[info]

  def walk(self, node, how, found):
    shape = type(node).__name__
    if( shape=="Token" ):
      return
    kind = node.kind.name
    if( shape=="BinaryExpressionSyntax" and "Assignment" in kind ):
      self.walk(node.left, "w", found)
      self.walk(node.right, "r", found)
      return
    if( kind=="InvocationExpression" ):
      self.walk(node.left, "c", found)
      if( node.arguments is not None ):
        self.walk(node.arguments, "r", found)
      return
    if( kind in ("ScopedName", "MemberAccessExpression", "ElementSelectExpression") ):
      names = self.names(node)
      if( names is not None ):
        found[(tuple(names), how)] = 1
      if( kind=="ElementSelectExpression" or names is None ):
        for part in node:
          self.walk(part, how if part is getattr(node, "left", None) else "r", found)
        return
      self.inside(node, found)
      return
    for part in node:
      self.walk(part, how, found)

  def inside(self, node, found):
    """Indexes in the middle of a name are read."""
    if( type(node).__name__=="Token" ):
      return
    if( node.kind.name=="IdentifierSelectName" ):
      for sel in nodes(node.selectors):
        self.walk(sel, "r", found)
      return
    for part in node:
      if( type(part).__name__!="Token" and part.kind.name in ("ScopedName", "IdentifierSelectName", "MemberAccessExpression") ):
        self.inside(part, found)

  def names(self, node):
    """a.b[1].c -> [a, b, c], None for anything else"""
    kind = node.kind.name
    if( kind in ("IdentifierName", "IdentifierSelectName") ):
      return [node.identifier.valueText]
    if( kind=="ThisHandle" ):
      return []
    if( kind=="ScopedName" and node.separator.valueText=="." ):
      left = self.names(node.left)
      right = self.names(node.right) if left is not None else None
      return left+right if right is not None else None
    if( kind=="MemberAccessExpression" ):
      left = self.names(node.left)
      return left+[node.name.valueText] if left is not None else None
    if( kind=="ElementSelectExpression" ):
      return self.names(node.left)
    return None

  def of(self, comp):
    """{path of the interface: {"by": how the component calls it, "w", "r", "c"}}"""
    out = {}
    if( comp.cls is None ):
      return out
    for info in comp.cls.chain:
      if( info.lib ):
        continue
      for names, how in self.of_class(info):
        for iface, by, rest in self.reach(comp, names):
          self.note(out, iface, by, rest, how)
    return out

  @staticmethod
  def note(out, iface, by, rest, how):
    rec = out.setdefault(iface.path, {"by": by, "iface": iface, "w": {}, "r": {}, "c": {}})
    if( rest ):
      # a clocking block or a modport stands before the signal
      sym = iface.body.find(rest[0]) if iface.body is not None else None
      is_inner = len(rest)>1 and sym is not None and sym.kind in (SK.ClockingBlock, SK.Modport)
      if( is_inner ):
        rest = rest[1:]
        sym = iface.body.find(rest[0])
      is_known = how=="c" and sym is not None and sym.kind!=SK.Subroutine
      if( is_known ):
        how = "r"
      rec[how][rest[0]] = 1

  def reach(self, comp, names):
    """[(interface, names up to it, names behind it)]"""
    ip = self.bench
    first = comp.cls.find(names[0]) if names else None
    if( first is None or first.kind!=SK.ClassProperty ):
      return []
    now = [comp]
    for k, name in enumerate(names):
      after = []
      for o in now:
        is_skipped = not isinstance(o, Obj) or isinstance(o, Comp) and o is not comp
        if( is_skipped ):
          continue
        val = ip.member(o, name)
        after += self.flat(val)
      hits = [v for v in after if isinstance(v, Iface)]
      if( hits ):
        return [(v, ".".join(names[:k+1]), list(names[k+1:])) for v in hits]
      now = after
    return []

  def flat(self, val):
    if( isinstance(val, list) ):
      return [q for v in val for q in self.flat(v)]
    if( type(val) is dict ):
      return [q for v in val.values() for q in self.flat(v)]
    return [val]

  def held(self, comp):
    """{path of the interface: name} of the interfaces in variables of a component"""
    out = {}
    empty = []
    for sym in self.properties(comp):
      ty = self.bench.sym_type(sym)
      deep = ty
      while( deep is not None and deep.k in ("list", "fixed", "dict") ):
        deep = deep.el
      if( deep is None or deep.k!="vif" ):
        continue
      vals = [v for v in self.flat(comp.v.get(sym)) if isinstance(v, Iface)]
      for v in vals:
        out.setdefault(v.path, (sym.name, v))
      if( not vals and comp.v.get(sym) is None ):
        empty.append(sym.name)
    return out, empty

  @staticmethod
  def properties(comp):
    out = []
    for info in comp.cls.chain if comp.cls is not None else []:
      if( not info.lib ):
        out += [m for m in info.sym if m.kind==SK.ClassProperty]
    return out


# ---------------------------------------------------------------------------
# from components to records that the viewer can draw
# ---------------------------------------------------------------------------
KINDS = (
  ("uvm_test", "test"), ("uvm_env", "env"), ("uvm_agent", "agent"), ("uvm_sequencer_base", "sequencer")
 ,("uvm_driver", "driver"), ("uvm_push_driver", "driver"), ("uvm_monitor", "monitor"), ("uvm_scoreboard", "scoreboard")
 ,("uvm_subscriber", "subscriber"), ("uvm_reg_predictor", "predictor"), ("uvm_tlm_fifo_base", "fifo")
 ,("uvm_in_order_comparator", "scoreboard"), ("uvm_algorithmic_comparator", "scoreboard")
)
NAMED = (
  (r"(^|_)(base_)?test(_|$)", "test"), (r"(^|_)env(ironment)?(_|$)", "env"), (r"(^|_)(agent|agt)(_|$)", "agent")
 ,(r"(^|_)v(irtual)?_?(sequencer|seqr|sqr)(_|$)", "vsequencer"), (r"(^|_)(sequencer|seqr|sqr)(_|$)", "sequencer")
 ,(r"(^|_)(driver|drv)(_|$)", "driver"), (r"(^|_)(monitor|mon)(_|$)", "monitor"), (r"(^|_)(scoreboard|scb|sb|checker)(_|$)", "scoreboard")
 ,(r"(^|_)(coverage|cov|subscriber)(_|$)", "subscriber")
)
PORT_NAME = re.compile(r"(_port|_export|_imp\w*|_socket)\b")
ROOT = "$root"


def is_vip(name, package, path):
  """Does a class or an interface belong to verification IP? Names of vendors,
  a package with vip in its name, or a folder with the name vip say so."""
  folders = path.replace("\\", "/").lower().split("/")[:-1]
  return bool(RE_VIP.search(name) or RE_VIP_PART.search(package) or "vip" in folders or "vips" in folders)


def pulls(names):
  """Does a port fetch its data (get, peek, item of a sequencer)?"""
  text = " ".join(names)
  if( re.search(r"seq_item_(pull|port|export)", text) ):
    return True
  hit = re.search(r"uvm_(?:blocking_|nonblocking_)?(get_peek|get|peek|put|master|slave|transport)_", text)
  return bool(hit) and hit.group(1) in ("get_peek", "get", "peek")


class Scope:
  """Ports, nets and connections of one component while they are collected."""

  def __init__(self, comp):
    self.comp = comp
    self.ports = {}
    self.sig = {}
    self.pins = {}

  def port(self, name, way, kind, typ="", **more):
    if( name not in self.ports ):
      rec = {"n": name, "d": way, "w": 1, "k": kind}
      if( typ ):
        rec["if" if kind=="vif" else "t"] = typ
      rec.update(more)
      self.ports[name] = rec
    return self.ports[name]

  def net(self, name, kind, typ="", at=None):
    """at: [file, line] of a statement that makes the connection"""
    rec = self.sig.setdefault(name, (kind, typ, []))
    if( at is not None and at not in rec[2] ):
      rec[2].append(at)

  def pin(self, child, port, net):
    nets = self.pins.setdefault(child, {}).setdefault(port, [])
    if( net not in nets ):
      nets.append(net)


class Drawing:
  """Turns the components of the tests into module records."""

  def __init__(self, bench, ext, options=None):
    self.bench = bench
    self.ext = ext
    self.usage = Usage(bench)
    self.records = {}
    self.options = options or {}
    self.sources = {}
    self.homes = {}
    self.pool = []
    self.pool_at = {}
    self.classes = {}

  # ---- names ----
  def origin(self, comp):
    """own, uvm or vip"""
    if( comp.cls is None ):
      return "vip"
    if( comp.cls.lib ):
      return "uvm"
    return self.class_origin(comp.cls)

  def class_origin(self, info):
    if( info.lib ):
      return "uvm"
    key = ("origin", info)
    if( key not in self.classes ):
      package = info.path.split("::")[0] if "::" in info.path else ""
      vip = is_vip(info.name, package, self.bench.sm.getFileName(info.sym.location)) or info.hole and RE_VIP.search(info.hole)
      self.classes[key] = "vip" if vip else "own"
    return self.classes[key]

  def kind(self, comp):
    if( comp.port ):
      return "port"
    names = comp.cls.names if comp.cls is not None else ()
    base = next((k for n, k in KINDS if n in names), "")
    text = comp.cls.name if comp.cls is not None else comp.tname
    guess = next((k for want, k in NAMED if re.search(want, text, re.I)), "")
    if( base=="sequencer" ):
      return "vsequencer" if guess=="vsequencer" or self.handles(comp) else base
    return base or guess or "comp"

  @staticmethod
  def shown(comp):
    name = comp.cls.shown if comp.cls is not None else comp.tname or "?"
    return name.replace("#(", " #(") if "#(" in name else name

  # ---- what belongs to the figure ----
  def hidden(self, comp):
    """Parts of the library that print_topology does not show either"""
    if( comp.cls is None ):
      return False
    sym = comp.cls.find("print_enabled")
    return sym is not None and comp.v.get(sym) is not None and equal(comp.v.get(sym), 0)==1

  def visible(self, comp):
    """Children of a component that are drawn, in the order of their creation"""
    return [k for k in comp.kids.values() if not self.hidden(k)]

  def drawn(self, comp, out):
    for kid in self.visible(comp):
      out[kid.full] = kid
      self.drawn(kid, out)
    return out

  def handles(self, comp):
    """{name: component} of variables that hold a sequencer somewhere else"""
    out = {}
    for sym in self.usage.properties(comp):
      ty = self.bench.sym_type(sym)
      deep = ty
      while( deep is not None and deep.k in ("list", "fixed", "dict") ):
        deep = deep.el
      is_plain = deep is None or deep.k not in ("class", "other") or deep.k=="class" and "uvm_component" not in deep.sym.names
      if( is_plain ):
        continue
      val = comp.v.get(sym)
      pairs = [(sym.name, val)]
      if( isinstance(val, list) ):
        pairs = [(sym.name+"["+str(i)+"]", v) for i, v in enumerate(val)]
      elif( type(val) is dict ):
        pairs = [(sym.name+"["+str(k)+"]", v) for k, v in val.items()]
      for name, v in pairs:
        far = isinstance(v, Comp) and v.cls is not None and "uvm_sequencer_base" in v.cls.names and v is not comp and v.up is not comp
        # a sequencer inside of a component without source has only its name
        dark = type(v) is Ghost and not v.tname and re.search(r"(sequencer|seqr|sqr)$", v.name, re.I) is not None and v.up is not comp
        if( far or dark ):
          out[name] = v
    return out

  # ---- wires ----
  @staticmethod
  def line(comp):
    """The component and everything above it, the component first"""
    out = []
    while( comp is not None ):
      out.append(comp)
      comp = comp.up
    return out

  def pin_below(self, scopes, top, comp, name, net, way, kind, typ, at=None):
    """Join a pin of a component to a net of a component further up. Every
    component on the way gets a port that carries the wire."""
    chain = self.line(comp)
    chain = chain[:chain.index(top)]
    label = name
    inner = None
    for q in chain:
      if( inner is not None ):
        # the port of this level has the name of what is behind it
        label = inner.name+"."+label
        scopes[q].port(label, way, kind, typ, g=1)
        scopes[q].net(label, kind, typ, at)
        scopes[q].pin(inner.name, last, label)
      inner = q
      last = label
    scopes[top].pin(inner.name, last, net)

  def link(self, scopes, a, b, site):
    """port a.connect( port b ), in the statement at site"""
    p = a.up
    q = b.up
    is_loose = p is None or q is None or p is q
    if( is_loose ):
      return
    over_p = self.line(p)
    over_q = self.line(q)
    top = next(x for x in over_p if x in over_q)
    pull = pulls(self.chain_names(a)) or pulls(self.chain_names(b))
    typ = self.item_type(a) or self.item_type(b)
    if( top is q ):
      net = b.name
    elif( top is p ):
      net = a.name
    else:
      below = over_p[:over_p.index(top)]
      net = ".".join([x.name for x in reversed(below)]+[a.name])
    at = self.place(self.bench.where(site))
    scopes[top].net(net, "tlm", typ, at)
    if( top is not p ):
      self.pin_below(scopes, top, p, a.name, net, "i" if pull else "o", "tlm", typ, at)
    if( top is not q ):
      self.pin_below(scopes, top, q, b.name, net, "o" if pull else "i", "tlm", typ, at)

  @staticmethod
  def chain_names(port):
    return [q.name for q in port.cls.chain] if port.cls is not None else [port.tname or port.name]

  def item_type(self, port):
    """Class of the transactions that go through a port"""
    if( port.cls is None ):
      return ""
    for q in port.cls.chain:
      for m in q.sym if q.lib or q is port.cls else []:
        is_item = m.kind==SK.TypeParameter and m.name in ("T", "REQ") and m.isPortParam
        if( is_item ):
          if( m.targetType.type.canonicalType.kind==SK.ErrorType ):
            return self.item_text(port)
          return self.bench.type_text(m.targetType.type)
    return ""

  def item_text(self, port):
    """The same as it is written, for a class without source"""
    for sym in self.usage.properties(port.up) if port.up is not None and port.up.cls is not None else []:
      if( port.up.v.get(sym) is port ):
        hit = re.search(r"#\s*\(\s*([\w:]+)", text_of(sym.declaredType.typeSyntax))
        return hit.group(1) if hit else ""
    return ""

  def way(self, port):
    """Direction of the data at a port"""
    pull = pulls(self.chain_names(port))
    out = (port.port!="port")==pull
    return "o" if out else "i"

  # ---- components without source ----
  def lend(self, comps):
    """The code connects ports inside of a component whose source is missing.
    They become ports of the component, or of the one with this name that a
    simulation log has brought in."""
    inside = []

    def walk(o, names, home):
      for name, sub in list(o.v.items()):
        is_named = isinstance(name, str) and type(sub) is Ghost and not sub.tname and sub.up is o
        if( is_named ):
          inside.append((sub, names+[name], home))
          walk(sub, names+[name], home)

    self.homes = {}
    for c in list(comps.values()):
      if( self.dark(c) ):
        walk(c, [], c)
    aims = {link.to for c in list(comps.values())+[q[0] for q in inside] for link in c.links}
    real = {}
    for ghost, names, home in inside:
      label = names[0]+"".join(n if n.startswith("[") else "."+n for n in names[1:])
      have = comps.get(home.full+"."+label)
      self.homes[ghost] = (home, label) if have is None else (have, "handle")
      if( have is not None ):
        have.links += ghost.links
        real[ghost] = have
      elif( ghost.links or ghost in aims ):
        ghost.port = "port" if ghost.links else "export"
        ghost.up = home
        ghost.name = label
        ghost.full = home.full+"."+label
        comps[ghost.full] = ghost
    for c in comps.values():
      for link in c.links:
        link.to = real.get(link.to, link.to)

  @staticmethod
  def dark(comp):
    """Is the source of a component missing, or that of a base class?"""
    return not comp.port and (comp.cls is None or bool(comp.cls.hole))

  def assume(self, comps, uses):
    """Interfaces for components without source: uvm_config_db tells for whom
    they are meant."""
    dark = [c for c in comps.values() if self.dark(c)]
    for e in self.bench.entries:
      is_skipped = not isinstance(e.value, Iface) or e.used or not isinstance(e.scope, str) or not e.scope.strip("*.")
      if( is_skipped ):
        continue
      hits = [c for c in dark if glob_match(e.scope, c.full)] or [c for c in dark if leads_to(e.scope, c.full+".")]
      # the innermost of them
      for c in [q for q in hits if not any(p.full.startswith(q.full+".") for p in hits)]:
        e.meant.append(c.full)
        uses[c]["use"].setdefault(e.value.path, {"by": e.field, "iface": e.value, "w": {}, "r": {}, "c": {}, "guess": 1})

  # ---- one test ----
  def test(self, name):
    """Records of the hierarchy of the test that the bench holds now"""
    bench = self.bench
    top = bench.top
    comps = self.drawn(top, {})
    self.lend(comps)
    self.sources = {}
    for c in comps.values():
      for link in c.links:
        self.sources.setdefault(link.to, set()).add(c.full)
    scopes = {top: Scope(top)}
    for c in comps.values():
      if( not c.port ):
        scopes[c] = Scope(c)
    used = set()
    for c in comps.values():
      for link in c.links:
        far = link.to
        good = c.port and far.port and c.up in scopes and far.up in scopes
        if( good and far.full in comps ):
          used.add(c)
          used.add(far)
    # ports first, so that they keep the order of their creation
    for c in comps.values():
      if( c.port and c.up in scopes ):
        quiet = c not in used and self.library_made(c)
        if( not quiet ):
          more = {"at": self.site(c)} if not self.library_made(c) else {}
          if( c not in used ):
            more["nc"] = 1
          scopes[c.up].port(c.name, self.way(c), "tlm", self.item_type(c), tk=c.port, tt=self.shown(c) if c.cls is not None or c.tname else None, **more)
          scopes[c.up].net(c.name, "tlm", self.item_type(c))
    for c in comps.values():
      for link in c.links:
        if( c in used and link.to in used ):
          self.link(scopes, c, link.to, link.site)
    uses = {}
    for c in comps.values():
      if( not c.port ):
        uses[c] = self.interfaces(c)
        for name_, far in self.handles(c).items():
          home, label = self.homes.get(far, (far, "handle"))
          if( home.full in comps ):
            self.handle(scopes, c, name_, home, label, far)
    self.assume(comps, uses)
    ends = self.virtual(scopes, uses)
    key = {}
    for c in sorted((q for q in scopes if q is not top), key=lambda q: -q.full.count(".")):
      key[c] = self.record(c, scopes[c], key)
    kids = [(k.name, key[k], scopes[top].pins.get(k.name, {}), self.site(k)) for k in self.visible(top) if not k.port]
    return {"kids": kids, "ends": ends, "nets": scopes[top].sig, "infos": self.infos(comps, uses), "comps": comps, "uses": uses}

  @staticmethod
  def library_made(port):
    """Is it a port that a class of the library makes, such as rsp_port?"""
    up = port.up
    if( up.cls is None ):
      return False
    return up.cls.lib or port.name in ("rsp_port", "rsp_export", "seq_item_port", "seq_item_export", "req_port", "req_export") and "uvm_component" in up.cls.names

  def handle(self, scopes, comp, name, far, label, held):
    """A variable that holds a sequencer: a dashed line to it. label: its pin
    there, held: the sequencer itself"""
    over = self.line(comp)
    over_far = self.line(far)
    top = next(x for x in over if x in over_far)
    if( top is far or top is comp ):
      return
    below = over[:over.index(top)]
    net = ".".join([x.name for x in reversed(below)]+[name])
    word = name.split("[")[0]
    site = next((n for n in self.bench.given.get(held, []) if re.search(r"\b"+re.escape(word)+r"\b", text_of(n.left))), None)
    at = self.place(self.bench.where(site))
    scopes[top].net(net, "han", "", at)
    scopes[comp].port(name, "o", "han", self.shown(held) if held.cls is not None else None, at=self.declared(comp, word))
    self.pin_below(scopes, top, comp, name, net, "o", "han", "", at)
    scopes[far].port(label, "i", "han", at=self.class_loc(far.cls)[:2] if far.cls is not None else None)
    self.pin_below(scopes, top, far, label, net, "i", "han", "", at)

  def interfaces(self, comp):
    """The interfaces that a component works with"""
    out = self.usage.of(comp)
    held, empty = self.usage.held(comp)
    below = set()
    for q in self.bench.lib.every(comp):
      if( not q.port and q.cls is not None ):
        below |= set(self.usage.held(q)[0])
    for path, (name, iface) in held.items():
      if( path not in out and path not in below ):
        # its use is not visible, but nobody below it takes it over
        out[path] = {"by": name, "iface": iface, "w": {}, "r": {}, "c": {}}
    # a component that only hands an interface on is not connected to it
    keep = {p: r for p, r in out.items() if r["w"] or r["r"] or r["c"] or p in held and p not in below}
    return {"use": keep, "empty": empty}

  def virtual(self, scopes, uses):
    """Wires from the components to the instances of their interfaces. Returns
    {path of the interface: net of the root}"""
    paths = {p: r["iface"] for q in uses.values() for p, r in q["use"].items()}
    short = {}
    for path in paths:
      inside = path.split(".", 1)[-1]
      twin = [p for p in paths if p!=path and p.split(".", 1)[-1]==inside]
      short[path] = path if twin else inside
    for comp, q in uses.items():
      for path, rec in q["use"].items():
        typ = self.iface_type(rec["iface"])
        name = rec["by"]
        while( name in scopes[comp].ports and scopes[comp].ports[name]["if"]!=typ ):
          name += "'"
        label = short[path]
        # two interfaces under one name: an array of virtual interfaces
        if( name in scopes[comp].ports ):
          name = name+":"+label
        scopes[comp].port(name, "o", "vif", typ, at=self.declared(comp, rec["by"].split(".")[0].split("[")[0]), s=[sorted(rec["w"]), sorted(rec["r"]), sorted(rec["c"])], guess=rec.get("guess"))
        last = name
        inner = comp
        for up in self.line(comp)[1:]:
          scopes[up].net(label, "vif", typ)
          scopes[up].pin(inner.name, last, label)
          if( up.up is not None ):
            scopes[up].port(label, "o", "vif", typ, g=1)
          last = label
          inner = up
    return short

  @staticmethod
  def iface_type(iface):
    return iface.type

  def declared(self, comp, name):
    """[file, line] of a variable of a component"""
    sym = comp.cls.find(name) if comp.cls is not None else None
    if( sym is None or sym.kind!=SK.ClassProperty ):
      return None
    return [self.ext.file(sym.location), self.ext.line(sym.location)]

  def site(self, comp):
    """[file, line] of the statement that creates a component"""
    where = self.bench.where(comp.site)
    return self.place(where)

  def place(self, where):
    if( where is None ):
      return None
    return [self.ext.file_index(where[0]), where[1]]+([where[2]] if where[2]>where[1] else [])

  def class_loc(self, info):
    return self.ext.loc(info.sym.location, info.sym.syntax)

  def record(self, comp, scope, key):
    """Module record of a component. Equal ones share it."""
    kids = [k for k in self.visible(comp) if not k.port]
    insts = []
    for k in kids:
      pins = scope.pins.get(k.name, {})
      c = {n: {"p": [[0, 1, net, 0] for net in nets], "w": 1} for n, nets in pins.items()}
      insts.append({"n": k.name, "loc": self.site(k) or [0, 1], "c": c, "m": key[k]})
    loc = self.class_loc(comp.cls) if comp.cls is not None else self.site(comp) or [0, 1]
    ports = []
    for p in scope.ports.values():
      ports.append({"l": loc[1], **{k: v for k, v in p.items() if v is not None}})
    params = [[m.name, neat(str(m.value)) if m.kind==SK.Parameter else self.bench.type_text(m.targetType.type)] for m in (comp.cls.sym if comp.cls is not None else []) if m.kind in (SK.Parameter, SK.TypeParameter) and m.isPortParam]
    rec = {
      "name": self.shown(comp), "loc": loc, "par": params, "ports": ports, "insts": insts, "regs": [], "comb": [], "alias": []
     ,"sig": {n: [1, typ if kind=="vif" else "", loc[1], "", kind]+([at] if at else []) for n, (kind, typ, at) in scope.sig.items()}
     ,"u": {"k": self.kind(comp), "o": self.origin(comp)}
    }
    marks = {"gone": comp.cls is None, "maybe": comp.maybe, "over": comp.over is not None}
    rec["u"].update({k: 1 for k, on in marks.items() if on})
    return self.share(rec)

  def share(self, rec):
    text = json.dumps(rec, sort_keys=True)
    if( text not in self.records ):
      self.records[text] = "uvm:"+str(len(self.records))
      self.ext.mods[self.records[text]] = rec
    return self.records[text]

  # ---- details ----
  def infos(self, comps, uses):
    """{path: number of its details in the pool}"""
    out = {}
    for path, c in comps.items():
      if( not c.port ):
        info = self.info(c, uses[c])
        text = json.dumps(info, sort_keys=True)
        if( text not in self.pool_at ):
          self.pool_at[text] = len(self.pool)
          self.pool.append(info)
        out[path] = self.pool_at[text]
    return out

  def info(self, comp, use):
    """What the page tells about one component"""
    bench = self.bench
    out = {"at": self.site(comp)}
    if( comp.cls is not None ):
      out["ext"] = [[q.shown.replace("#(", " #("), "uvm" if q.lib else self.class_origin(q), self.class_loc(q) if not q.lib else None] for q in comp.cls.chain if q.name not in ("uvm_void", "uvm_object", "uvm_report_object")]
      if( comp.cls.hole ):
        out["hole"] = comp.cls.hole
      own = {}
      for q in comp.cls.chain:
        if( not q.lib ):
          for m in q.sym:
            is_phase = m.kind==SK.Subroutine and m.name.endswith("_phase") and m.name not in own and m.syntax is not None
            if( is_phase ):
              own[m.name] = [m.name]+self.ext.loc(m.location, m.syntax)
      out["ph"] = list(own.values())
    if( comp.over is not None ):
      rec = comp.over
      new = rec["to"]
      out["over"] = [rec["from"].shown if isinstance(rec["from"], Info) else rec["from"], new.shown if isinstance(new, Info) else new, self.place(bench.where(rec["site"])), rec["path"] or ""]
    if( comp.maybe ):
      out["maybe"] = 1
    out["vif"] = [[r["by"], p, self.iface_type(r["iface"]), sorted(r["w"]), sorted(r["r"]), sorted(r["c"])]+([1] if "guess" in r else []) for p, r in use["use"].items()]
    # [name, port or export or imp, transaction, connected to, connected from]
    out["tlm"] = [[k.name, k.port, self.item_type(k), sorted({q.to.full for q in k.links}), sorted(self.sources.get(k, ()))] for k in self.visible(comp) if k.port and (k.links or k in self.sources or not self.library_made(k))]
    if( use["empty"] ):
      out["novif"] = use["empty"]
    quiet = [k.name for k in self.visible(comp) if k.port and self.library_made(k) and not k.links and k not in self.sources]
    if( quiet ):
      out["free"] = quiet
    out["val"] = self.values(comp)
    return {k: v for k, v in out.items() if v not in (None, [], {})}

  LIMIT = 60

  def values(self, comp):
    """[[name, value]] of the variables of a component and of its configuration objects"""
    out = []
    for sym in self.usage.properties(comp):
      if( sym not in comp.v or len(out)>=self.LIMIT ):
        continue
      val = comp.v[sym]
      text = self.value(val)
      is_object = isinstance(val, Obj) and not isinstance(val, Comp) and val.cls is not None and not val.cls.lib
      if( text ):
        out.append([sym.name, text])
      elif( is_object ):
        out.append([sym.name, val.cls.shown+( " "+val.name if val.name else "" )])
        for q in val.cls.chain:
          for m in q.sym if not q.lib else []:
            is_shown = m.kind==SK.ClassProperty and m in val.v and len(out)<self.LIMIT
            if( is_shown ):
              inner = self.value(val.v[m])
              if( inner ):
                out.append([sym.name+"."+m.name, inner])
    return out

  def value(self, val):
    if( isinstance(val, Enum) ):
      return val.name or str(int(val))
    if( isinstance(val, bool) or isinstance(val, (int, float)) ):
      return str(val)
    if( isinstance(val, str) ):
      return '"'+val[:80]+'"' if val else ""
    if( isinstance(val, Iface) ):
      return val.path+( "."+val.modport if val.modport else "" )
    return ""

  def describe(self, val):
    """A value of uvm_config_db as text"""
    text = self.value(val)
    if( text ):
      return text
    if( val is U ):
      return "?"
    if( val is None ):
      return "null"
    if( isinstance(val, Comp) ):
      return val.full
    if( isinstance(val, Obj) and val.cls is not None ):
      return val.cls.shown+( " ("+val.name+")" if val.name else "" )
    if( isinstance(val, Ghost) ):
      return val.tname or val.name
    if( isinstance(val, TypeRef) ):
      return val.tname+"::get_type()"
    if( isinstance(val, (list, dict)) ):
      return str(len(val))+" elements"
    return ""

  # ---- tables of one test ----
  def config(self):
    """The settings of uvm_config_db and uvm_resource_db"""
    out = []
    for e in self.bench.entries:
      rec = {"s": e.scope, "f": e.field, "t": e.shown, "v": self.describe(e.value), "at": self.place(self.bench.where(e.site)), "use": sorted(set(e.used))}
      if( e.who ):
        rec["by"] = e.who
      if( e.meant ):
        rec["to"] = e.meant
      if( e.db!="config" ):
        rec["db"] = e.db
      if( e.maybe ):
        rec["maybe"] = 1
      out.append(rec)
    return out

  def sequences(self):
    """The sequences that were started, a nested one names the one above it"""
    out = []
    for q in self.bench.starts:
      own = isinstance(q.cls, Info)
      rec = {"c": q.cls.shown if own else q.cls, "n": q.seq if isinstance(q.seq, str) else "", "on": q.on, "up": q.up, "ph": q.phase, "at": self.place(self.bench.where(q.site)), "it": sorted(q.items.items())}
      if( own and not q.cls.lib ):
        rec["loc"] = self.class_loc(q.cls)
      if( q.n>1 ):
        rec["x"] = q.n
      if( q.maybe ):
        rec["maybe"] = 1
      if( q.how!="start" ):
        rec["how"] = q.how
      out.append(rec)
    return out

  def overrides(self):
    out = []
    for rec in list(self.bench.type_over.values())+self.bench.inst_over:
      new = rec["to"]
      out.append({"from": rec["from"].shown if isinstance(rec["from"], Info) else rec["from"], "to": new.shown if isinstance(new, Info) else new, "path": rec["path"] or "", "at": self.place(self.bench.where(rec["site"])), "use": sorted(set(rec["used"]))})
    return out

  def registers(self):
    """Which sequencer a map of a register model uses"""
    out = []
    for m in self.bench.maps:
      block = m["map"].v.get("block") if isinstance(m["map"], Obj) else None
      out.append({"map": m["map"].name if isinstance(m["map"], Obj) else "?", "block": block.cls.shown if isinstance(block, Obj) and block.cls is not None else "", "on": m["on"].full if isinstance(m["on"], Comp) else "?", "adapter": m["adapter"], "at": self.place(self.bench.where(m["site"]))})
    return out

  def called(self, port):
    """Does the component use a port to fetch items, as a driver does?"""
    up = port.up
    if( port.name!="seq_item_port" or up.cls is None ):
      return False
    return any(names[0]==port.name and how=="c" for q in up.cls.chain if not q.lib for names, how in self.usage.of_class(q) if names)

  def checks(self, comps, uses):
    """What a simulation of this test would complain about, and what looks odd"""
    bench = self.bench
    out = []
    into = {}
    for c in comps.values():
      for link in c.links:
        into[link.to] = into.get(link.to, 0)+1
    for path, c in comps.items():
      is_open = c.port and not c.links and c.port!="imp"
      is_free = c.port=="imp" and not c.links and c not in into and not self.library_made(c)
      is_empty = not c.port and not c.maybe and c in uses and uses[c]["empty"]
      if( is_open ):
        if( c.least>0 and not c.maybe ):
          out.append({"k": "open", "sev": "error", "who": c.up.full, "port": c.name, "least": c.least})
        elif( c not in into and self.called(c) ):
          out.append({"k": "free", "sev": "warn", "who": c.up.full, "port": c.name, "used": 1})
        elif( c not in into and not self.library_made(c) ):
          out.append({"k": "free", "sev": "info", "who": c.up.full, "port": c.name})
      elif( is_free ):
        out.append({"k": "free", "sev": "info", "who": c.up.full, "port": c.name})
      elif( is_empty ):
        out.append({"k": "novif", "sev": "warn", "who": path, "names": uses[c]["empty"]})
    fatal = {(q["who"]) for q in bench.logs if not q["run"] and not q["maybe"]}
    for a in bench.asks:
      is_fine = a["hit"]>=0 or a["maybe"] or not isinstance(a["field"], str)
      if( is_fine ):
        continue
      sev = "warn" if a["near"] else "error" if a["who"] in fatal and a["who"] else "info"
      out.append({"k": "miss", "sev": sev, "who": a["who"] or a["path"], "f": a["field"], "t": a["shown"], "near": a["near"], "at": self.place(a["at"])})
    for e in bench.entries:
      is_unused = not e.used and not e.meant and not e.maybe and e.field!="?"
      if( is_unused ):
        out.append({"k": "unused", "sev": "warn" if e.db=="config" else "info", "e": e.k})
    for i, rec in enumerate(self.overrides()):
      if( not rec["use"] ):
        out.append({"k": "idle", "sev": "warn", "o": i})
    seen = set()
    for q in bench.logs:
      key = (q["sev"], q["id"], q["text"], q["who"])
      is_skipped = q["maybe"] or q["run"] and "?" in q["text"] or key in seen
      if( is_skipped ):
        continue
      seen.add(key)
      out.append({"k": "log", "sev": "error", "lv": q["sev"], "id": q["id"], "tx": q["text"][:300], "who": q["who"], "ph": q["phase"], "at": self.place(q["at"])})
    if( bench.cut ):
      out.append({"k": "cut", "sev": "warn"})
    order = {"error": 0, "warn": 1, "info": 2}
    return sorted(out, key=lambda q: order[q["sev"]])


# ---------------------------------------------------------------------------
# print_topology of a simulation log
# ---------------------------------------------------------------------------
def read_topology(path):
  """{"test": name, "rows": [[path, type]]} of the last topology table of a log"""
  test = ""
  rows = []
  state = 0
  stack = []
  with open(path, encoding="utf-8", errors="replace") as fh:
    for line in fh:
      line = line.rstrip("\n")
      hit = re.search(r"\[RNTST\] Running test (\S+?)\.\.\.", line)
      if( hit ):
        test = hit.group(1)
      if( "UVM testbench topology" in line ):
        state = 1
        rows = []
        stack = []
      elif( state==1 and re.match(r"Name\s+Type\s", line) ):
        state = 2
      elif( state in (2, 3) and re.match(r"-{10,}", line) ):
        state = 3 if state==2 else 0
      elif( state==3 ):
        hit = re.match(r"^( *)(\S+)\s+(.*?)\s{2,}(\S+)\s+(\S*)\s*$", line) or re.match(r"^( *)(\S+)\s+(\S+)\s+(\S+)\s+(\S*)\s*$", line)
        if( hit ):
          depth = len(hit.group(1))//2
          stack = stack[:depth]+[hit.group(2)]
          # components have an object number, their variables have not
          if( hit.group(5).startswith("@") ):
            rows.append([".".join(stack), hit.group(3).strip()])
  if( not rows ):
    return None
  # the first row is uvm_root in some versions
  head = rows[0][0]
  if( rows[0][1]=="uvm_root" or head in ("<unnamed>", "uvm_top", "__top__") ):
    rows = [[p[len(head)+1:], t] for p, t in rows[1:]]
  return {"test": test, "rows": [r for r in rows if r[0]]}
