#!/usr/bin/env python3
"""rtlsch : RTL / xrun log -> interactive RTL schematic (single HTML file).

usage examples
  rtlsch.py --top soc_top -f rtl.f -o soc.html
  rtlsch.py --top soc_top ./rtl -o soc.html
  rtlsch.py --log xrun.log -o soc.html
  rtlsch.py --log xrun.log ./rtl --top soc_top -o soc.html
"""
import argparse
import json
import os
import re
import shlex
import sys
import time

try:
  import pyslang
  from pyslang import ast
  from pyslang import driver as sdrv
except ImportError:
  sys.exit("rtlsch: pyslang is required (Python 3.11 or later): pip install pyslang")

VERSION = "0.4.0"
HERE = os.path.dirname(os.path.abspath(__file__))
SK = ast.SymbolKind
EK = ast.ExpressionKind
STK = ast.StatementKind
RTL_EXT = (".sv", ".v", ".vp", ".svp")
HDR_EXT = (".svh", ".vh", ".h")
RE_RST = re.compile(r"(^|_)(a|p|h|s|n|cpu|sys|core|por)*(rst|reset)(_?n|_?ni|_?b|_?x)?(_|$|\d)", re.I)
RE_CLK = re.compile(r"(^|_)([a-z]{0,4})(clk|clock)(_?i|\d*)(_|$)", re.I)


# ---------------------------------------------------------------------------
# input collection : file lists and xrun logs
# ---------------------------------------------------------------------------
class Inputs:
  """Normalized compile inputs collected from arguments, file lists and logs."""

  def __init__(self):
    self.files = []
    self.incdirs = []
    self.defines = []
    self.libfiles = []
    self.libdirs = []
    self.libexts = []
    self.params = []
    self.tops = []
    self.ignored = []
    self.missing = []
    self.single_unit = False

  def add(self, attr, value):
    lst = getattr(self, attr)
    if( value not in lst ):
      lst.append(value)


# xrun options that take one following value and do not affect the netlist
OPT_WITH_VALUE = {
  "-l", "-logfile", "-input", "-access", "-timescale", "-nowarn", "-xmlibdirname", "-xmlibdirpath"
 ,"-snapshot", "-covfile", "-covdut", "-covoverwrite", "-cov_cgsample", "-svseed", "-seed", "-coverage"
 ,"-work", "-cdslib", "-hdlvar", "-uvmhome", "-errormax", "-override_timescale", "-loadpli1", "-loadvpi"
 ,"-sv_lib", "-status3", "-mccodegen", "-lps_1801", "-write_metrics", "-log_xmelab", "-log_xmvlog"
 ,"-abvevalnochange", "-libmap", "-reflib", "-name", "-history_file", "-xceligen", "-filemap", "-makelib"
 ,"-cds_implicit_tmpdir", "-ALLOWREDEFINITION_FILE", "-uvmnocdnsextra_dir", "-date_file"
}


def tokenize(text):
  """Split file list text into tokens, dropping comments."""
  text = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
  lines = []
  for line in text.splitlines():
    line = re.sub(r"(^|\s)(//|#).*$", "", line)
    lines.append(line)
  try:
    return shlex.split(" ".join(lines))
  except ValueError:
    return " ".join(lines).split()


def norm_path(base, path, remap):
  path = os.path.expandvars(path)
  for old, new in remap:
    if( path.startswith(old) ):
      path = new+path[len(old):]
      break
  if( not os.path.isabs(path) ):
    path = os.path.join(base, path)
  return os.path.normpath(path)


def consume(tokens, base, inp, remap, lists_expanded=False, depth=0):
  """Interpret xrun style tokens. lists_expanded: '-f' contents already follow."""
  i = 0
  n = len(tokens)
  while( i<n ):
    tok = tokens[i]
    nxt = tokens[i+1] if i+1<n else ""
    low = tok.lower()
    i += 1
    if( tok in ("-f", "-F", "-file") ):
      i += 1
      if( not lists_expanded ):
        path = norm_path(base, nxt, remap)
        if( not os.path.isfile(path) ):
          inp.add("missing", path)
        elif( depth<20 ):
          with open(path, encoding="utf-8", errors="replace") as fh:
            sub = tokenize(fh.read())
          sub_base = os.path.dirname(path) if tok=="-F" else base
          consume(sub, sub_base, inp, remap, False, depth+1)
      continue
    if( low.startswith("+incdir+") ):
      for part in tok[8:].split("+"):
        if( part ):
          inp.add("incdirs", norm_path(base, part, remap))
      continue
    if( low.startswith("+define+") ):
      for part in tok[8:].split("+"):
        if( part ):
          inp.add("defines", part)
      continue
    if( low.startswith("+libext+") ):
      for part in tok[8:].split("+"):
        if( part ):
          inp.add("libexts", part)
      continue
    if( low=="-incdir" ):
      inp.add("incdirs", norm_path(base, nxt, remap))
      i += 1
      continue
    if( low=="-define" ):
      inp.add("defines", nxt)
      i += 1
      continue
    if( tok=="-y" ):
      inp.add("libdirs", norm_path(base, nxt, remap))
      i += 1
      continue
    if( tok=="-v" ):
      inp.add("libfiles", norm_path(base, nxt, remap))
      i += 1
      continue
    if( low=="-top" ):
      name = re.sub(r":\w+$", "", nxt).split(".")[-1]
      inp.add("tops", name)
      i += 1
      continue
    if( low in ("-defparam", "-gpg", "-generic") ):
      inp.add("ignored", tok+" "+nxt)
      i += 1
      continue
    if( tok in OPT_WITH_VALUE ):
      i += 1
      continue
    if( tok.startswith(("-", "+")) ):
      inp.add("ignored", tok)
      continue
    if( os.path.splitext(tok)[1].lower() in RTL_EXT+HDR_EXT ):
      inp.add("files", norm_path(base, tok, remap))
      continue
    inp.add("ignored", tok)


def parse_log(path, base, inp, remap):
  """Extract the compile inputs and the hierarchy summary from an xrun log."""
  with open(path, encoding="utf-8", errors="replace") as fh:
    lines = fh.read().splitlines()
  info = {"path": os.path.basename(path), "tool": "", "tops": [], "summary": {}, "units": [], "warn": 0, "err": 0, "msgs": []}
  args = []
  files = []
  state = ""
  for line in lines:
    strip = line.strip()
    m = re.match(r"^(?:TOOL:\s*)?(x(?:run|melab|mvlog)|irun|nc\w+)(?:\(64\))?[:\s]+(\d\d\.\d\d-\w+)", line)
    if( m and not info["tool"] ):
      info["tool"] = m.group(1)+" "+m.group(2)
      continue
    if( re.match(r"^(xrun|irun|ncverilog|xmverilog)\s*$", line) ):
      state = "args"
      continue
    if( re.match(r"^(xrun|irun)\s+[-+./\w]", line) and not args ):
      args += tokenize(line.split(None, 1)[1])
      state = "args"
      continue
    if( state=="args" ):
      if( re.match(r"^\s+\S", line) and not strip.startswith(("file:", "module ")) ):
        args += tokenize(strip)
        continue
      state = ""
    m = re.match(r"^\s*(?:file|Recompiling[^:]*):\s+(\S+)", line)
    if( m ):
      files.append(m.group(1))
      state = ""
      continue
    m = re.match(r"^\s*(module|interface|package|program|primitive)\s+(\w+)\.(\S+?):(\w+)", line)
    if( m ):
      info["units"].append([m.group(1), m.group(3)])
      continue
    if( strip.startswith("Top level design units") ):
      state = "tops"
      continue
    if( state=="tops" ):
      if( re.match(r"^[\w$\\]+$", strip) ):
        if( not strip.startswith("$unit") and strip not in info["tops"] ):
          info["tops"].append(strip)
        continue
      state = ""
    if( strip.startswith("Design hierarchy summary") ):
      state = "sum"
      continue
    if( state=="sum" ):
      m = re.match(r"^([A-Z][\w. ]+?):\s+(\d+)\s+(\d+|-)", strip)
      if( m ):
        info["summary"][m.group(1)] = [int(m.group(2)), m.group(3)]
        continue
      if( strip.startswith("Instances") ):
        continue
      state = ""
    m = re.match(r"^\w+: \*([EWF]),(\w+)", line)
    if( m ):
      info["warn" if m.group(1)=="W" else "err"] += 1
      if( len(info["msgs"])<200 ):
        info["msgs"].append(strip)
  consume(args, base, inp, remap, lists_expanded=True)
  for item in files:
    if( os.path.splitext(item)[1].lower() in RTL_EXT+HDR_EXT ):
      inp.add("files", norm_path(base, item, remap))
  if( not inp.tops ):
    for item in info["tops"]:
      inp.add("tops", item)
  return info


def scan_dir(path, inp):
  """Add every RTL file below a directory, and header directories as incdirs."""
  for root, dirs, names in os.walk(path):
    dirs.sort()
    for name in sorted(names):
      ext = os.path.splitext(name)[1].lower()
      if( ext in RTL_EXT ):
        inp.add("files", os.path.normpath(os.path.join(root, name)))
      elif( ext in HDR_EXT ):
        inp.add("incdirs", os.path.normpath(root))


# ---------------------------------------------------------------------------
# netlist extraction
# ---------------------------------------------------------------------------
DIR_MAP = {"In": "i", "Out": "o", "InOut": "io", "Ref": "io"}


def merge_ranges(items):
  """[[net,lo,w]...] -> sorted list without duplicates or contained ranges."""
  by_net = {}
  for net, lo, w in items:
    by_net.setdefault(net, []).append((lo, lo+w))
  out = []
  for net, spans in by_net.items():
    spans.sort()
    cur = list(spans[0])
    for lo, hi in spans[1:]:
      if( lo<=cur[1] ):
        cur[1] = max(cur[1], hi)
      else:
        out.append([net, cur[0], cur[1]-cur[0]])
        cur = [lo, hi]
    out.append([net, cur[0], cur[1]-cur[0]])
  return out


class Extractor:
  """Walks an elaborated slang design and emits one record per unique module."""

  def __init__(self, comp, sm, blackbox):
    self.comp = comp
    self.sm = sm
    self.blackbox = set(blackbox)
    self.mods = {}
    self.files = []
    self.file_ix = {}
    self.body = None
    self.prefix = ""
    self.ectx = None
    self.ifports = set()
    self.xmr = 0
    self.sigs = {}

  # ---- helpers ----
  def loc(self, sym_loc):
    name = self.sm.getFileName(sym_loc)
    if( name not in self.file_ix ):
      self.file_ix[name] = len(self.files)
      self.files.append(name)
    return [self.file_ix[name], self.sm.getLineNumber(sym_loc)]

  def text(self, expr, limit=160):
    if( expr is None or expr.syntax is None ):
      return ""
    out = re.sub(r"\s+", " ", re.sub(r"//.*", "", str(expr.syntax))).strip()
    return out if len(out)<=limit else out[:limit]+" ..."

  def const(self, expr):
    val = expr.constant
    if( val is None or not val ):
      try:
        val = expr.eval(self.ectx)
      except Exception:
        return None
    try:
      if( val is None or not val ):
        return None
      return int(val.value)
    except Exception:
      return None

  @staticmethod
  def width(typ):
    try:
      return max(1, int(typ.selectableWidth))
    except Exception:
      return 1

  def sig_name(self, expr):
    """Module relative signal name of a value expression, or None."""
    sym = expr.symbol
    if( expr.kind==EK.HierarchicalValue or sym.kind==SK.ModportPort ):
      head = re.split(r"[.\s]", str(expr.syntax).strip(), maxsplit=1)[0]
      base = re.split(r"\[", head)[0]
      if( base in self.ifports ):
        return head
    if( sym.kind not in (SK.Net, SK.Variable, SK.ModportPort) ):
      return None
    path = sym.hierarchicalPath
    if( not path.startswith(self.prefix) ):
      self.xmr += 1
      return None
    name = path[len(self.prefix):]
    if( name in self.sigs ):
      return name
    # member of a local interface instance -> the interface itself
    head = name.rsplit(".", 1)[0]
    if( head in self.sigs and self.sigs[head].get("if") ):
      return head
    if( expr.kind==EK.HierarchicalValue ):
      self.xmr += 1
    return None

  def resolve(self, expr):
    """Expression -> (net, lo, width) when it is a plain (part of a) signal."""
    kind = expr.kind
    if( kind in (EK.NamedValue, EK.HierarchicalValue) ):
      name = self.sig_name(expr)
      if( name is None ):
        return None
      if( self.sigs.get(name, {}).get("if") or name.split("[")[0] in self.ifports ):
        return (name, 0, 1)
      return (name, 0, self.width(expr.type))
    if( kind==EK.ElementSelect ):
      base = self.resolve(expr.value)
      if( base is None or self.is_if(base[0]) ):
        return base
      idx = self.const(expr.selector)
      ew = self.width(expr.type)
      rng = expr.value.type.fixedRange if expr.value.type.hasFixedRange else None
      if( idx is None or rng is None ):
        return base
      off = (idx-min(rng.left, rng.right))*ew
      if( off<0 or off+ew>base[2] ):
        return base
      return (base[0], base[1]+off, ew)
    if( kind==EK.RangeSelect ):
      base = self.resolve(expr.value)
      if( base is None or self.is_if(base[0]) ):
        return base
      left = self.const(expr.left)
      right = self.const(expr.right)
      rng = expr.value.type.fixedRange if expr.value.type.hasFixedRange else None
      known = left is not None and right is not None and rng is not None
      if( not known ):
        return base
      total = self.width(expr.type)
      sel = expr.selectionKind.name
      low = min(rng.left, rng.right)
      if( sel=="Simple" ):
        count = abs(left-right)+1
        first = min(left, right)
      elif( sel=="IndexedUp" ):
        count = right
        first = left
      else:
        count = right
        first = left-right+1
      ew = total//max(1, count)
      off = (first-low)*ew
      if( off<0 or off+total>base[2] ):
        return base
      return (base[0], base[1]+off, total)
    if( kind==EK.MemberAccess ):
      base = self.resolve(expr.value)
      if( base is None or self.is_if(base[0]) ):
        return base
      if( expr.member.kind!=SK.Field ):
        return base
      w = self.width(expr.type)
      off = int(expr.member.bitOffset)
      if( off+w>base[2] ):
        return base
      return (base[0], base[1]+off, w)
    return None

  def is_if(self, name):
    return bool(self.sigs.get(name, {}).get("if")) or name.split("[")[0] in self.ifports

  def is_select(self, expr):
    return expr.kind in (EK.NamedValue, EK.HierarchicalValue, EK.ElementSelect, EK.RangeSelect, EK.MemberAccess)

  def dynamic(self, expr):
    """True when a select chain contains a run-time index."""
    while( expr.kind in (EK.ElementSelect, EK.RangeSelect, EK.MemberAccess) ):
      if( expr.kind==EK.ElementSelect and self.const(expr.selector) is None ):
        return True
      if( expr.kind==EK.RangeSelect and self.const(expr.left) is None ):
        return True
      expr = expr.value
    return False

  def pieces(self, expr):
    """Expression -> LSB first [(ref|None, width)], or None if it needs logic."""
    if( expr.kind==EK.Conversion ):
      inner = self.pieces(expr.operand)
      if( inner is None ):
        return None
      want = self.width(expr.type)
      out = []
      pos = 0
      for ref, w in inner:
        take = min(w, want-pos)
        if( take<=0 ):
          break
        out.append(((ref[0], ref[1], take) if ref else None, take))
        pos += take
      if( pos<want ):
        out.append((None, want-pos))
      return out
    if( self.is_select(expr) ):
      ref = self.resolve(expr)
      if( ref is None ):
        return None if expr.constant is None else [(None, self.width(expr.type))]
      if( self.dynamic(expr) ):
        return None
      return [(ref, ref[2])]
    if( expr.kind==EK.ConditionalOp ):
      live = self.live_branch(expr)
      return self.pieces(live) if live is not None else None
    if( expr.kind==EK.Concatenation ):
      out = []
      for item in reversed(list(expr.operands)):
        sub = self.pieces(item)
        if( sub is None ):
          return None
        out += sub
      return out
    if( expr.kind in (EK.IntegerLiteral, EK.UnbasedUnsizedIntegerLiteral) ):
      return [(None, self.width(expr.type))]
    return None

  def live_branch(self, expr):
    """Selected operand of ?: when the condition is an elaboration constant."""
    conds = list(expr.conditions)
    val = self.const(conds[0].expr) if len(conds)==1 else None
    if( val is None ):
      return None
    return expr.left if val!=0 else expr.right

  def refs(self, node, out):
    """Collect every signal read by an expression or statement."""
    def visit(n):
      if( isinstance(n, ast.Expression) and n.kind==EK.ConditionalOp ):
        live = self.live_branch(n)
        if( live is not None ):
          self.refs(live, out)
          return ast.VisitAction.Skip
      if( isinstance(n, ast.Expression) and self.is_select(n) ):
        ref = self.resolve(n)
        if( ref is not None ):
          out.append(list(ref))
        cur = n
        while( cur.kind in (EK.ElementSelect, EK.RangeSelect, EK.MemberAccess) ):
          if( cur.kind==EK.ElementSelect ):
            self.refs(cur.selector, out)
          elif( cur.kind==EK.RangeSelect ):
            self.refs(cur.left, out)
          cur = cur.value
        if( cur.kind not in (EK.NamedValue, EK.HierarchicalValue) ):
          self.refs(cur, out)
        return ast.VisitAction.Skip
      return ast.VisitAction.Advance
    if( node is not None ):
      node.visit(visit)

  def lhs(self, expr, outs, ins):
    """Collect assignment targets; run-time indices are inputs."""
    if( expr.kind==EK.Concatenation ):
      for item in expr.operands:
        self.lhs(item, outs, ins)
      return
    if( expr.kind==EK.Conversion ):
      self.lhs(expr.operand, outs, ins)
      return
    if( self.is_select(expr) ):
      ref = self.resolve(expr)
      if( ref is not None ):
        outs.append(list(ref))
      cur = expr
      while( cur.kind in (EK.ElementSelect, EK.RangeSelect, EK.MemberAccess) ):
        if( cur.kind==EK.ElementSelect ):
          self.refs(cur.selector, ins)
        cur = cur.value

  # ---- statements ----
  def assigns(self, stmt, conds, out):
    """Flatten a statement into (targets, inputs) with enclosing conditions."""
    kind = stmt.kind
    if( kind==STK.List ):
      for item in stmt.list:
        self.assigns(item, conds, out)
    elif( kind==STK.Block ):
      self.assigns(stmt.body, conds, out)
    elif( kind==STK.Timed ):
      self.assigns(stmt.stmt, conds, out)
    elif( kind==STK.Conditional ):
      cur = list(conds)
      items = list(stmt.conditions)
      val = self.const(items[0].expr) if len(items)==1 else None
      if( val is not None ):
        live = stmt.ifTrue if val!=0 else stmt.ifFalse
        if( live is not None ):
          self.assigns(live, conds, out)
        return
      for cond in items:
        self.refs(cond.expr, cur)
      self.assigns(stmt.ifTrue, cur, out)
      if( stmt.ifFalse is not None ):
        self.assigns(stmt.ifFalse, cur, out)
    elif( kind==STK.Case ):
      cur = list(conds)
      self.refs(stmt.expr, cur)
      for item in stmt.items:
        for label in item.expressions:
          self.refs(label, cur)
      for item in stmt.items:
        self.assigns(item.stmt, cur, out)
      if( stmt.defaultCase is not None ):
        self.assigns(stmt.defaultCase, cur, out)
    elif( kind in (STK.ForLoop, STK.RepeatLoop, STK.WhileLoop, STK.DoWhileLoop, STK.ForeverLoop, STK.ForeachLoop) ):
      self.assigns(stmt.body, conds, out)
    elif( kind==STK.ExpressionStatement ):
      expr = stmt.expr
      if( expr.kind==EK.Assignment ):
        outs = []
        ins = []
        self.lhs(expr.left, outs, ins)
        self.refs(expr.right, ins)
        out.append((outs, ins+conds))
      elif( expr.kind==EK.UnaryOp and "crement" in expr.op.name ):
        outs = []
        ins = []
        self.lhs(expr.operand, outs, ins)
        out.append((outs, outs+ins+conds))
      elif( expr.kind==EK.Call ):
        ins = []
        self.refs(expr, ins)
        out.append(([], ins+conds))

  def first_cond(self, stmt):
    """Signals of the first if condition of an edge triggered block."""
    while( stmt is not None ):
      if( stmt.kind==STK.Timed ):
        stmt = stmt.stmt
      elif( stmt.kind==STK.Block ):
        stmt = stmt.body
      elif( stmt.kind==STK.List ):
        items = [x for x in stmt.list if x.kind not in (STK.Empty, STK.VariableDeclaration)]
        stmt = items[0] if items else None
      elif( stmt.kind==STK.Conditional ):
        out = []
        for cond in stmt.conditions:
          self.refs(cond.expr, out)
        return {x[0] for x in out}
      else:
        return set()
    return set()

  def events(self, stmt):
    """[(net, edge)] of the sensitivity list, [] when not edge triggered."""
    while( stmt.kind==STK.Block ):
      stmt = stmt.body
    if( stmt.kind==STK.List and len(list(stmt.list))==1 ):
      stmt = list(stmt.list)[0]
    if( stmt.kind!=STK.Timed ):
      return []
    ctl = stmt.timing
    items = list(ctl.events) if ctl.kind.name=="EventList" else [ctl]
    out = []
    for item in items:
      if( item.kind.name!="SignalEvent" or item.edge.name=="None_" ):
        continue
      if( item.edge.name not in ("PosEdge", "NegEdge", "BothEdges") ):
        continue
      ref = self.resolve(item.expr)
      if( ref is not None ):
        out.append((list(ref), "p" if item.edge.name=="PosEdge" else "n"))
    return out

  # ---- module ----
  def if_dir(self, idef, modport, nm):
    """Direction of an interface port: o = initiator side, i = target side."""
    dirs = {}
    if( modport is not None ):
      for item in modport:
        if( item.kind==SK.ModportPort ):
          dirs[item.name.lower()] = DIR_MAP.get(item.direction.name, "io")
    for key in ("awvalid", "arvalid", "tvalid", "psel", "htrans", "valid", "vld", "req"):
      for name, d in dirs.items():
        if( name==key or name.endswith("_"+key) ):
          return "o" if d=="o" else "i"
    label = (modport.name if modport is not None else nm).lower()
    if( re.search(r"(mst|master|manager|initiator|source|src|tx|producer|requester)", label) or label=="m" ):
      return "o"
    if( re.search(r"(slv|slave|subordinate|target|sink|dst|rx|consumer|completer|mon)", label) or label=="s" ):
      return "i"
    outs = sum(1 for d in dirs.values() if d=="o")
    if( dirs and outs*2!=len(dirs) ):
      return "o" if outs*2>len(dirs) else "i"
    return "io"

  def key_of(self, inst):
    parts = [inst.definition.name]
    for par in inst.body.parameters:
      if( par.kind==SK.Parameter ):
        parts.append(par.name+"="+str(par.value))
      else:
        parts.append(par.name+"="+str(par.targetType.type) if hasattr(par, "targetType") else par.name)
    for port in inst.body.portList:
      if( port.kind==SK.InterfacePort ):
        conn = port.connection[0] if port.connection else None
        parts.append(port.name+":"+(self.if_sig(conn) if conn is not None else "?"))
    return "|".join(parts)

  @staticmethod
  def if_sig(conn):
    if( conn.kind!=SK.Instance ):
      return conn.kind.name
    vals = [par.name+"="+str(par.value) for par in conn.body.parameters if par.kind==SK.Parameter]
    return conn.definition.name+"("+",".join(vals)+")"

  def port_rec(self, port):
    if( port.kind==SK.InterfacePort ):
      idef = port.interfaceDef
      conn = port.connection if port.connection else (None, None)
      modport = conn[1] if conn[1] is not None and conn[1].kind==SK.Modport else None
      search = modport is None and conn[0] is not None and conn[0].kind==SK.Instance and port.modport
      if( search ):
        for item in conn[0].body:
          if( item.kind==SK.Modport and item.name==port.modport ):
            modport = item
      name = idef.name if idef is not None else "interface"
      rec = {"n": port.name, "d": self.if_dir(idef, modport, port.name), "w": 1, "if": name, "mp": port.modport or ""}
      if( modport is not None ):
        rec["mem"] = [[x.name, DIR_MAP.get(x.direction.name, "io"), self.width(x.type)] for x in modport if x.kind==SK.ModportPort]
      return rec
    d = DIR_MAP.get(port.direction.name, "io")
    rec = {"n": port.name, "d": d, "w": self.width(port.type) if port.kind==SK.Port else 1}
    if( port.kind==SK.Port ):
      typ = str(port.type)
      if( not re.match(r"^(logic|wire|reg|bit)(\[-?\d+:-?\d+\])*$", typ) ):
        rec["t"] = typ[:80]
      else:
        rng = re.findall(r"\[[^\]]+\]", typ)
        if( rng ):
          rec["r"] = "".join(rng)
    return rec

  def module(self, inst):
    """Emit the record of an instance's module; returns its key."""
    key = self.key_of(inst)
    if( key in self.mods ):
      return key
    body = inst.body
    name = inst.definition.name
    rec = {"name": name, "loc": self.loc(inst.definition.location), "par": [], "ports": [], "insts": [], "regs": [], "comb": [], "alias": [], "sig": {}}
    self.mods[key] = rec
    for par in body.parameters:
      if( par.kind==SK.Parameter and not par.isLocalParam ):
        rec["par"].append([par.name, re.sub(r"^\d+'s?d(\d+)$", r"\1", str(par.value))[:60]])
    for port in body.portList:
      rec["ports"].append(self.port_rec(port))
    if( name in self.blackbox ):
      rec["bb"] = 1
      return key
    saved = (self.body, self.prefix, self.ectx, self.ifports, self.sigs)
    self.body = body
    self.prefix = inst.hierarchicalPath+"."
    self.ectx = ast.EvalContext(ast.ASTContext(body, ast.LookupLocation.max))
    self.ifports = {p.name for p in body.portList if p.kind==SK.InterfacePort}
    self.sigs = {}
    kids = []
    procs = []
    try:
      self.scan(body, kids, procs)
      for port in rec["ports"]:
        if( "if" in port ):
          self.sigs[port["n"]] = {"w": 1, "if": port["if"]}
      regs = {}
      for item in procs:
        self.process(item, rec, regs)
      rec["regs"] = list(regs.values())
      for reg in rec["regs"]:
        reg["in"] = merge_ranges(reg["in"])
        reg["out"] = merge_ranges(reg["out"])
      for item in kids:
        self.child(item, rec)
      self.infer_unknown(rec)
      for sname, sval in self.sigs.items():
        rec["sig"][sname] = [sval["w"], sval.get("if", "")]
      done = [(irec, sub) for irec, sub in ((r, r.pop("_sub", None)) for r in rec["insts"]) if sub is not None]
    finally:
      (self.body, self.prefix, self.ectx, self.ifports, self.sigs) = saved
    for irec, sub in done:
      irec["m"] = self.module(sub)
    return key

  def scan(self, scope, kids, procs):
    """Collect signals, child instances and processes through generate scopes."""
    for item in scope:
      kind = item.kind
      if( kind in (SK.Net, SK.Variable) ):
        name = item.hierarchicalPath[len(self.prefix):]
        self.sigs[name] = {"w": self.width(item.type)}
        init = item.initializer
        if( kind==SK.Net and init is not None ):
          procs.append(("init", item, init))
      elif( kind==SK.Instance ):
        if( item.isInterface ):
          name = item.hierarchicalPath[len(self.prefix):]
          self.sigs[name] = {"w": 1, "if": item.definition.name}
        else:
          kids.append(item)
      elif( kind==SK.InstanceArray ):
        self.scan(item.elements, kids, procs)
      elif( kind==SK.GenerateBlockArray ):
        for block in item.entries:
          if( not block.isUninstantiated ):
            self.scan(block, kids, procs)
      elif( kind==SK.GenerateBlock ):
        if( not item.isUninstantiated ):
          self.scan(item, kids, procs)
      elif( kind==SK.UninstantiatedDef ):
        if( not item.isChecker ):
          kids.append(item)
      elif( kind==SK.ContinuousAssign ):
        procs.append(("assign", item, None))
      elif( kind==SK.ProceduralBlock ):
        procs.append(("proc", item, None))
      elif( kind==SK.PrimitiveInstance ):
        procs.append(("prim", item, None))

  def add_comb(self, rec, kind, ins, outs, loc, text):
    ins = merge_ranges(ins)
    outs = merge_ranges(outs)
    if( outs ):
      rec["comb"].append({"k": kind, "in": ins, "out": outs, "loc": self.loc(loc), "tx": text})

  def wire(self, rec, left, right, loc):
    """Pure wiring assignment -> alias segments. False when it needs logic."""
    lp = self.pieces(left)
    rp = self.pieces(right)
    if( lp is None or rp is None ):
      return False
    if( any(ref is None for ref, _ in lp) or all(ref is None for ref, _ in rp) ):
      return False
    if( any(self.is_if(ref[0]) for ref, _ in lp+rp if ref) ):
      if( len(lp)==1 and len(rp)==1 ):
        self.add_comb(rec, "wire", [list(rp[0][0])], [list(lp[0][0])], loc, self.text(left)+" = "+self.text(right))
        return True
      return False
    li = 0
    lo = 0
    for ref, w in rp:
      done = 0
      while( done<w and li<len(lp) ):
        lref, lw = lp[li]
        take = min(w-done, lw-lo)
        if( ref is not None ):
          rec["alias"].append([lref[0], lref[1]+lo, take, ref[0], ref[1]+done])
        done += take
        lo += take
        if( lo==lw ):
          li += 1
          lo = 0
    return True

  def process(self, item, rec, regs):
    what, sym, extra = item
    if( what=="init" ):
      name = sym.hierarchicalPath[len(self.prefix):]
      ins = []
      self.refs(extra, ins)
      self.add_comb(rec, "assign", ins, [[name, 0, self.width(sym.type)]], sym.location, name+" = "+self.text(extra))
      return
    if( what=="assign" ):
      expr = sym.assignment
      if( expr.kind!=EK.Assignment or self.wire(rec, expr.left, expr.right, sym.location) ):
        return
      outs = []
      ins = []
      self.lhs(expr.left, outs, ins)
      self.refs(expr.right, ins)
      self.add_comb(rec, "assign" if ins else "const", ins, outs, sym.location, self.text(expr))
      return
    if( what=="prim" ):
      outs = []
      ins = []
      for idx, expr in enumerate(sym.portConnections):
        target = expr.left if expr is not None and expr.kind==EK.Assignment else None
        if( target is not None or idx==0 ):
          self.lhs(target if target is not None else expr, outs, ins)
        else:
          self.refs(expr, ins)
      self.add_comb(rec, "gate", ins, outs, sym.location, sym.primitiveType.name+" "+sym.name)
      return
    pk = sym.procedureKind.name
    if( pk=="Final" ):
      return
    flat = []
    self.assigns(sym.body, [], flat)
    evs = self.events(sym.body) if pk in ("Always", "AlwaysFF") else []
    if( not evs ):
      ins = []
      outs = []
      for o, i in flat:
        outs += o
        ins += i
      kind = {"AlwaysComb": "comb", "AlwaysLatch": "latch", "Initial": "initial"}.get(pk, "comb")
      # signals fully produced inside the block and read back are not inputs
      self.add_comb(rec, kind, ins, outs, sym.location, {"comb": "always_comb", "latch": "always_latch"}.get(kind, kind))
      return
    cond = self.first_cond(sym.body)
    rsts = [e for e in evs if e[0][0] in cond] if len(evs)>1 else []
    clks = [e for e in evs if e not in rsts]
    if( not clks ):
      clks = evs[:1]
      rsts = evs[1:]
    ctrl = {e[0][0] for e in rsts+clks}
    for outs, ins in flat:
      for net, lo, w in outs:
        if( self.is_if(net) ):
          self.add_comb(rec, "ff", ins, [[net, lo, w]], sym.location, "always_ff -> "+net)
          continue
        reg = regs.get(net)
        if( reg is None ):
          reg = {"n": net, "w": self.sigs[net]["w"], "ck": clks[0][0], "ce": clks[0][1], "in": [], "out": [], "loc": self.loc(sym.location)}
          if( rsts ):
            reg["rs"] = rsts[0][0]
            reg["re"] = rsts[0][1]
          regs[net] = reg
        reg["out"].append([net, lo, w])
        reg["in"] += [x for x in ins if x[0] not in ctrl]

  def conn_rec(self, expr, direction):
    """Port connection -> {"p": [[plo,w,net,nlo]], "x"/"k"/"nc"}."""
    if( expr is not None and expr.kind==EK.Assignment ):
      expr = expr.left
    if( expr is None or expr.kind==EK.EmptyArgument ):
      return {"nc": 1}
    segs = self.pieces(expr)
    if( segs is not None ):
      pos = 0
      out = []
      for ref, w in segs:
        if( ref is not None ):
          out.append([pos, w, ref[0], ref[1]])
        pos += w
      if( not out ):
        return {"k": self.text(expr, 40), "p": []}
      return {"p": out, "w": pos}
    items = []
    if( direction=="o" ):
      self.lhs(expr, items, [])
    else:
      self.refs(expr, items)
    w = self.width(expr.type) if expr.type is not None else 1
    if( not items ):
      return {"k": self.text(expr, 40), "p": []}
    return {"p": [[0, w, net, lo, nw] for net, lo, nw in merge_ranges(items)], "x": self.text(expr), "w": w}

  def child(self, item, rec):
    name = item.hierarchicalPath[len(self.prefix):]
    irec = {"n": name, "loc": self.loc(item.location), "c": {}}
    if( item.kind==SK.UninstantiatedDef ):
      ports = []
      for idx, expr in enumerate(item.portConnections):
        pname = item.portNames[idx] if idx<len(item.portNames) else ""
        pname = pname or "#"+str(idx)
        inner = getattr(expr, "expr", None)
        conn = {"nc": 1}
        if( inner is not None and not inner.bad ):
          if( inner.kind==EK.ArbitrarySymbol ):
            conn = {"nc": 1}
          else:
            conn = self.conn_rec(inner, "u")
        ports.append({"n": pname, "d": "u", "w": conn.get("w", 1)})
        irec["c"][pname] = conn
      key = "?"+item.definitionName
      if( key not in self.mods ):
        self.mods[key] = {"name": item.definitionName, "loc": irec["loc"], "par": [], "ports": [], "insts": [], "regs": [], "comb": [], "alias": [], "sig": {}, "bb": 1, "unk": 1}
      known = {p["n"] for p in self.mods[key]["ports"]}
      self.mods[key]["ports"] += [p for p in ports if p["n"] not in known]
      irec["m"] = key
      rec["insts"].append(irec)
      return
    for pc in item.portConnections:
      port = pc.port
      if( port.kind==SK.InterfacePort ):
        target = pc.ifaceConn[0]
        label = ""
        if( target is not None ):
          path = target.hierarchicalPath
          if( path.startswith(self.prefix) and path[len(self.prefix):] in self.sigs ):
            label = path[len(self.prefix):]
          elif( pc.expression is not None and pc.expression.syntax is not None ):
            head = re.split(r"\.", str(pc.expression.syntax).strip())[0]
            if( head.split("[")[0] in self.ifports ):
              label = head
        irec["c"][port.name] = {"p": [[0, 1, label, 0]], "w": 1} if label else {"nc": 1}
        continue
      if( port.kind!=SK.Port ):
        continue
      irec["c"][port.name] = self.conn_rec(pc.expression, DIR_MAP.get(port.direction.name, "io"))
    irec["_sub"] = item
    rec["insts"].append(irec)

  def infer_unknown(self, rec):
    """Guess port directions of modules without source from the other drivers."""
    driven = {}

    def mark(net, lo, w):
      driven.setdefault(net, []).append((lo, lo+w))

    for port in rec["ports"]:
      if( port["d"]!="o" ):
        mark(port["n"], 0, 1<<30)
    for reg in rec["regs"]:
      for net, lo, w in reg["out"]:
        mark(net, lo, w)
    for comb in rec["comb"]:
      for net, lo, w in comb["out"]:
        mark(net, lo, w)
    for dst, lo, w, _, _ in rec["alias"]:
      mark(dst, lo, w)
    for irec in rec["insts"]:
      sub = irec.get("_sub")
      if( sub is None ):
        continue
      for port in sub.body.portList:
        if( port.kind==SK.Port and port.direction.name!="In" ):
          for seg in irec["c"].get(port.name, {}).get("p", []):
            mark(seg[2], seg[3], seg[1])
    for irec in rec["insts"]:
      if( "_sub" in irec ):
        continue
      for port in self.mods[irec["m"]]["ports"]:
        if( port["d"]!="u" ):
          continue
        conn = irec["c"].get(port["n"])
        if( conn is None or conn.get("nc") ):
          continue
        hit = "x" in conn or "k" in conn
        for seg in conn.get("p", []):
          for lo, hi in driven.get(seg[2], []):
            hit = hit or (lo<seg[3]+seg[1] and seg[3]<hi)
        port["d"] = "i" if hit else "o"
        port["g"] = 1
        if( port["d"]=="o" ):
          for seg in conn.get("p", []):
            mark(seg[2], seg[3], seg[1])


def classify(mods, tops):
  """Mark clock / reset signals and propagate them through the hierarchy."""
  clk = {k: set() for k in mods}
  rst = {k: set() for k in mods}
  for key, mod in mods.items():
    for reg in mod["regs"]:
      clk[key].add(reg["ck"][0])
      if( "rs" in reg ):
        rst[key].add(reg["rs"][0])
    names = {p["n"]: p["w"] for p in mod["ports"]}
    names.update({s: v[0] for s, v in mod["sig"].items() if not v[1]})
    for sname, w in names.items():
      tail = sname.split(".")[-1]
      if( w!=1 or re.search(r"(en|gate|sel|req|ack|cnt|valid|done|lock)(_?[io])?$", tail, re.I) ):
        continue
      if( RE_RST.search(tail) ):
        rst[key].add(sname)
      elif( RE_CLK.search(tail) ):
        clk[key].add(sname)
  changed = True
  while( changed ):
    changed = False
    for key, mod in mods.items():
      for table in (clk, rst):
        size = len(table[key])
        for dst, dlo, w, src, slo in mod["alias"]:
          if( w==1 and mod["sig"].get(dst, [1])[0]==1 ):
            if( dst in table[key] and mod["sig"].get(src, [1])[0]==1 ):
              table[key].add(src)
            elif( src in table[key] ):
              table[key].add(dst)
        for inst in mod["insts"]:
          sub = table[inst["m"]]
          for pname, conn in inst["c"].items():
            for seg in conn.get("p", []):
              one = mod["sig"].get(seg[2], [1])[0]==1
              if( "x" in conn or not one ):
                continue
              if( pname in sub ):
                table[key].add(seg[2])
        changed = changed or len(table[key])!=size
  for key, mod in mods.items():
    mod["clk"] = sorted(clk[key])
    mod["rst"] = sorted(rst[key]-clk[key])


def count_instances(mods, key, memo, unknown):
  """Module instances below and including key; unknown=0 skips source-less ones."""
  if( key not in memo ):
    own = unknown if mods[key].get("unk") else 1
    memo[key] = own+sum(count_instances(mods, i["m"], memo, unknown) for i in mods[key]["insts"])
  return memo[key]


# ---------------------------------------------------------------------------
# front end driver
# ---------------------------------------------------------------------------
def quote(arg):
  return '"'+arg.replace("\\", "\\\\").replace('"', '\\"')+'"'


def elaborate(inp, args):
  drv = sdrv.Driver()
  drv.addStandardArgs()
  cmd = ["rtlsch"]
  for item in inp.files:
    cmd.append(quote(item))
  for item in inp.incdirs:
    cmd += ["-I", quote(item)]
  for item in inp.defines:
    cmd += ["-D", quote(item)]
  for item in inp.libfiles:
    cmd += ["-v", quote(item)]
  for item in inp.libdirs:
    cmd += ["-y", quote(item)]
  for item in inp.libexts:
    cmd += ["-Y", quote(item)]
  for item in args.G or []:
    cmd += ["-G", quote(item)]
  tops = args.top or inp.tops
  for item in tops:
    cmd += ["--top", quote(item)]
  if( inp.single_unit ):
    cmd.append("--single-unit")
  cmd += ["--ignore-unknown-modules", "--allow-toplevel-iface-ports", "--timescale", "1ns/1ps", "--error-limit", "0"]
  if( not drv.parseCommandLine(" ".join(cmd)) or not drv.processOptions() ):
    sys.exit("rtlsch: could not process the input options")
  drv.parseAllSources()
  comp = drv.createCompilation()
  root = comp.getRoot()
  return drv, comp, root


def diagnostics(drv, comp):
  """Error / warning counts and readable text of the first messages."""
  sm = drv.sourceManager
  eng = pyslang.DiagnosticEngine(sm)
  out = {"err": 0, "warn": 0, "msgs": []}
  for diag in comp.getAllDiagnostics():
    sev = eng.getSeverity(diag.code, diag.location).name
    if( sev not in ("Error", "Fatal", "Warning") ):
      continue
    out["warn" if sev=="Warning" else "err"] += 1
    if( sev!="Warning" and len(out["msgs"])<100 ):
      where = os.path.basename(sm.getFileName(diag.location))+":"+str(sm.getLineNumber(diag.location))
      out["msgs"].append(where+": "+eng.formatMessage(diag))
  return out


def render(design, title):
  """Embed the design in the viewer page."""
  path = os.path.join(HERE, "rtlsch_viewer.html")
  if( not os.path.isfile(path) ):
    path = os.path.join(HERE, "..", "dist", "rtlsch_viewer.html")
  with open(path, encoding="utf-8") as fh:
    page = fh.read()
  data = json.dumps(design, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
  safe = title.replace("&", "&amp;").replace("<", "&lt;")
  page = page.replace("<title>RTL Schematic Viewer</title>", "<title>"+safe+"</title>", 1)
  return page.replace('<script type="application/json" id="design">null</script>', '<script type="application/json" id="design">'+data+"</script>", 1)


def read_view(par, path):
  """State of a view that was saved in the page."""
  try:
    with open(path, encoding="utf-8") as fh:
      data = json.load(fh)
  except( OSError, ValueError ) as err:
    par.error("--view: "+str(err))
  good = isinstance(data, dict) and data.get("fmt")=="rtlsch-view-1" and isinstance(data.get("state"), dict)
  if( not good ):
    par.error("--view needs a view saved in the page: "+path)
  return data["state"]


def read_rules(par, name):
  """Grouping rules of the user for --if-def, checked before the page is made."""
  try:
    with open(name, encoding="utf-8") as fh:
      data = json.load(fh)
  except( OSError, ValueError ) as err:
    par.error("--if-def: "+str(err))

  def texts(item):
    return isinstance(item, list) and len(item)>0 and all(isinstance(t, str) for t in item)

  known = isinstance(data, dict) and any(isinstance(data.get(k), list) for k in ("protocols", "families"))
  if( not known ):
    par.error("--if-def: needs \"protocols\" or \"families\": "+name)
  for item in data.get("protocols", []):
    good = isinstance(item, dict) and isinstance(item.get("id"), str) and texts(item.get("sig")) and texts(item.get("need"))
    if( not good or not texts(item.get("initiator", ["-"])) ):
      par.error("--if-def: a protocol needs \"id\", \"sig\" and \"need\" (lists of names): "+json.dumps(item, ensure_ascii=False)[:120])
  for item in data.get("families", []):
    good = isinstance(item, dict) and isinstance(item.get("id"), str) and isinstance(item.get("re"), str)
    if( not good ):
      par.error("--if-def: a family needs \"id\" and \"re\": "+json.dumps(item, ensure_ascii=False)[:120])
  return data


def save(path, text):
  """Write a text file; a missing folder is made."""
  try:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
      fh.write(text)
  except OSError as err:
    sys.exit("rtlsch: cannot write "+path+": "+str(err.strerror))


def main(argv=None):
  par = argparse.ArgumentParser(prog="rtlsch", description="RTL files and/or an xrun log -> interactive RTL schematic", allow_abbrev=False)
  par.add_argument("--log", help="xrun log (irun / xmelab logs are accepted too)")
  par.add_argument("--log-cwd", help="directory xrun was started in (default: directory of the log)")
  par.add_argument("--path-map", action="append", default=[], metavar="OLD=NEW", help="replace a path prefix found in the log or file lists")
  par.add_argument("--top", action="append", help="top module (default: from the log, else modules nobody instantiates)")
  par.add_argument("--blackbox", action="append", default=[], metavar="MODULE", help="do not read the contents of this module")
  par.add_argument("-G", action="append", metavar="NAME=VALUE", help="override a top level parameter")
  par.add_argument("--if-def", help="JSON file with additional interface grouping rules")
  par.add_argument("--view", help="view saved in the page (JSON): open with its bundles, colours and levels")
  par.add_argument("-o", "--output", default="schematic.html", help="output HTML")
  par.add_argument("--json", help="also write the extracted design as JSON")
  par.add_argument("--title", help="page title")
  par.add_argument("--version", action="version", version="rtlsch "+VERSION)
  args, rest = par.parse_known_args(argv)
  view = read_view(par, args.view) if args.view else None
  rules = read_rules(par, args.if_def) if args.if_def else None
  remap = []
  for item in args.path_map:
    old, sep, new = item.partition("=")
    if( not sep ):
      par.error("--path-map needs OLD=NEW")
    remap.append((old, new))
  inp = Inputs()
  start = time.time()
  log = None
  if( args.log ):
    if( not os.path.isfile(args.log) ):
      par.error("log not found: "+args.log)
    base = args.log_cwd or os.path.dirname(os.path.abspath(args.log))
    log = parse_log(args.log, base, inp, remap)
    inp.single_unit = True
  tokens = []
  for item in rest:
    if( os.path.isdir(item) ):
      scan_dir(item, inp)
    else:
      tokens.append(item)
  if( any(t in ("-f", "-F") for t in tokens) ):
    inp.single_unit = True
  consume(tokens, os.getcwd(), inp, remap)
  if( log is not None and rest ):
    # files given in addition to the log replace unreadable log entries
    have = {os.path.basename(f) for f in inp.files if os.path.isfile(f)}
    inp.files = [f for f in inp.files if os.path.isfile(f) or os.path.basename(f) not in have]
  gone = [f for f in inp.files if not os.path.isfile(f)]
  inp.files = [f for f in inp.files if os.path.isfile(f)]
  inp.missing += gone
  headers = [f for f in inp.files if f.lower().endswith(HDR_EXT)]
  if( len(headers)<len(inp.files) and log is None ):
    inp.files = [f for f in inp.files if f not in headers]
  for item in inp.missing:
    print("rtlsch: warning: not readable: "+item, file=sys.stderr)
  if( not inp.files ):
    print("rtlsch: error: no readable RTL file.", file=sys.stderr)
    if( log is not None ):
      print("  An xrun log lists files and design units but holds no connections, so the RTL itself is needed.", file=sys.stderr)
      print("  Give the RTL directory as well, or use --log-cwd / --path-map OLD=NEW.", file=sys.stderr)
    return 2
  drv, comp, root = elaborate(inp, args)
  tops = list(root.topInstances)
  if( not tops ):
    print("rtlsch: error: no top module found; use --top", file=sys.stderr)
    return 2
  ext = Extractor(comp, drv.sourceManager, args.blackbox)
  top_keys = [[t.name, ext.module(t)] for t in tops]
  diag = diagnostics(drv, comp)
  classify(ext.mods, top_keys)
  memo = {}
  total = sum(count_instances(ext.mods, k, memo, 1) for _, k in top_keys)
  memo = {}
  resolved = sum(count_instances(ext.mods, k, memo, 0) for _, k in top_keys)
  common = os.path.commonpath([os.path.abspath(f) for f in ext.files]) if ext.files else ""
  common = common if os.path.isdir(common) else os.path.dirname(common)
  ids = {k: "m"+str(i) for i, k in enumerate(ext.mods)}
  for mod in ext.mods.values():
    for inst in mod["insts"]:
      inst["m"] = ids[inst["m"]]
  design = {
    "fmt": "rtlsch-1"
   ,"tops": [[n, ids[k]] for n, k in top_keys]
   ,"mods": {ids[k]: v for k, v in ext.mods.items()}
   ,"files": [os.path.relpath(os.path.abspath(f), common) for f in ext.files]
   ,"meta": {
      "tool": "rtlsch "+VERSION
     ,"slang": str(pyslang.__version__)
     ,"instances": total
     ,"resolved": resolved
     ,"unknown": sorted({m["name"] for m in ext.mods.values() if m.get("unk")})
     ,"diag": diag
     ,"xmr": ext.xmr
     ,"log": log
     ,"missing": [os.path.basename(f) for f in inp.missing]
     ,"ignored": inp.ignored[:80]
    }
  }
  if( rules ):
    design["ifdefs"] = rules
  if( view ):
    design["view"] = view
  if( args.json ):
    save(args.json, json.dumps(design, ensure_ascii=False, separators=(",", ":")))
  save(args.output, render(design, args.title or tops[0].name+" schematic"))
  print("rtlsch: top=%s, %d module instances, %d unique, %d errors, %.1f s -> %s" % (",".join(t.name for t in tops), total, len(ext.mods), diag["err"], time.time()-start, args.output))
  for msg in diag["msgs"][:10]:
    print("  "+msg)
  if( design["meta"]["unknown"] ):
    print("  no source (drawn as blackbox): "+", ".join(design["meta"]["unknown"]))
  if( log is not None and "Modules" in log["summary"] ):
    ref = log["summary"]["Modules"][0]
    print("  xrun log: Modules %d instances, this tool: %d (%s)" % (ref, resolved, "match" if ref==resolved else "differs"))
  return 0


if( __name__=="__main__" ):
  sys.exit(main())
