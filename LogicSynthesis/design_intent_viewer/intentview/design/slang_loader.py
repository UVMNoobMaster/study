"""pyslang (slang SystemVerilog compiler) back-end: full elaboration."""

import os
import re
import shlex

from .model import Conn, DesignDB, InstNode, PortInfo


def available():
  try:
    import pyslang  # noqa: F401
    from pyslang import driver  # noqa: F401
    return True
  except ImportError:
    return False


_DIR_MAP = {'In': 'in', 'Out': 'out', 'InOut': 'inout', 'Ref': 'inout'}


def _dir( direction ):
  name = str(direction).split('.')[-1]
  return _DIR_MAP.get(name, '?')


def _names( expr, out ):
  """Collect referenced net names of a bound expression."""
  if( expr is None ):
    return out
  from pyslang import ast
  EK = ast.ExpressionKind
  k = expr.kind
  if( k==EK.NamedValue or k==EK.HierarchicalValue ):
    sym = getattr(expr, 'symbol', None)
    if( sym is not None and sym.name not in out ):
      out.append(sym.name)
    return out
  if( k==EK.Assignment ):
    return _names(expr.left, out)
  for attr in ('value', 'operand', 'left', 'right', 'pred', 'concat'):
    sub = getattr(expr, attr, None)
    if( sub is not None and hasattr(sub, 'kind') and sub is not expr ):
      _names(sub, out)
  ops = getattr(expr, 'operands', None)
  if( ops is not None ):
    for sub in ops:
      _names(sub, out)
  return out


class _Comments:

  def __init__( self ):
    self.cache = {}

  def at( self, fname, line ):
    if( not fname or line<=0 ):
      return ''
    if( fname not in self.cache ):
      try:
        with open(fname, 'r', encoding='utf-8', errors='replace') as fh:
          self.cache[fname] = fh.read().split('\n')
      except OSError:
        self.cache[fname] = []
    lines = self.cache[fname]
    if( line-1>=len(lines) ):
      return ''
    m = re.search(r'//(.*)$', lines[line - 1])
    return m.group(1).strip() if m else ''


def load_slang( files, top=None, defines=None, incdirs=None, filelists=None ):
  from pyslang import ast, driver
  args = ['slang', '--ignore-unknown-modules', '--allow-use-before-declare', '-Wnone']
  for f in filelists or []:
    args += ['-f', f]
  for d in incdirs or []:
    args += ['-I', d]
  for k, v in (defines or {}).items():
    args += ['-D', '%s=%s' % (k, v) if v not in (None, '') else k]
  if( top ):
    args += ['--top', top]
  args += list(files)
  drv = driver.Driver()
  drv.addStandardArgs()
  db = DesignDB(backend='slang', files=list(files))
  if( not drv.parseCommandLine(' '.join(shlex.quote(a) for a in args)) ):
    db.messages.append('slang: bad command line')
    return db
  if( not drv.processOptions() or not drv.parseAllSources() ):
    db.messages.append('slang: failed to parse sources')
  comp = drv.createCompilation()
  sm = comp.sourceManager
  for diag in comp.getAllDiagnostics():
    if( diag.isError() if hasattr(diag, 'isError') else False ):
      db.messages.append('slang: %s' % str(diag.code))
  root = comp.getRoot()
  tops = list(root.topInstances)
  if( not tops ):
    db.messages.append('slang: no top instance')
    return db
  if( top ):
    sel = [t for t in tops if t.name==top or t.body.definition.name==top]
    tops = sel or tops
  comments = _Comments()
  SK = ast.SymbolKind

  def loc( sym ):
    try:
      return str(sm.getFileName(sym.location)), int(sm.getLineNumber(sym.location))
    except Exception:
      return '', 0

  def port_list( body ):
    ports = []
    for p in body.portList:
      kind = p.kind
      if( kind==SK.InterfacePort ):
        f, ln = loc(p)
        ports.append(PortInfo(p.name, 'iface', 1, None, None, comments.at(f, ln), 'interface', ln))
        continue
      if( kind==SK.MultiPort ):
        ports.append(PortInfo(p.name, '?', None))
        continue
      t = getattr(p, 'type', None)
      width = None
      msb = lsb = None
      try:
        width = int(t.bitWidth) if t is not None else None
      except Exception:
        width = None
      try:
        rng = t.getFixedRange() if t is not None and hasattr(t, 'getFixedRange') else None
        if( rng is not None and width and width>1 ):
          msb, lsb = int(rng.left), int(rng.right)
      except Exception:
        pass
      f, ln = loc(p)
      ports.append(PortInfo(p.name, _dir(p.direction), width, msb, lsb, comments.at(f, ln), str(t) if t is not None else '', ln))
    return ports

  def members( scope, prefix ):
    """Yield (path prefix, symbol) for instances, recursing into generate blocks."""
    for m in scope:
      k = m.kind
      if( k==SK.Instance ):
        yield prefix, m
      elif( k==SK.InstanceArray ):
        for el in m:
          yield prefix, el
      elif( k==SK.GenerateBlock ):
        if( getattr(m, 'isUninstantiated', False) ):
          continue
        yield from members(m, prefix + [m.name or 'genblk'])
      elif( k==SK.GenerateBlockArray ):
        for el in m:
          if( el.kind==SK.GenerateBlock ):
            yield from members(el, prefix + ['%s[%s]' % (m.name or 'genblk', getattr(el, 'constructIndex', '?'))])

  def build( inst, path, parent, depth ):
    body = inst.body
    node = InstNode(inst.name, body.definition.name, path, parent=parent)
    node.file, node.line = loc(inst)
    node.ports = port_list(body)
    for m in body:
      if( m.kind in (SK.Net, SK.Variable) ):
        try:
          node.nets[m.name] = int(m.type.bitWidth)
        except Exception:
          node.nets[m.name] = None
      elif( m.kind==SK.ContinuousAssign ):
        try:
          asn = m.assignment
          left = _names(asn.left, [])
          right_expr = asn.right
          right = _names(right_expr, [])
          simple = right_expr.kind in (ast.ExpressionKind.NamedValue, ast.ExpressionKind.ElementSelect,
                                       ast.ExpressionKind.RangeSelect, ast.ExpressionKind.Conversion)
          if( len(left)==1 and len(right)==1 and simple ):
            node.aliases.append((left[0], right[0]))
        except Exception:
          pass
    if( depth>64 ):
      return node
    for prefix, child in members(body, []):
      name = '/'.join(prefix + [child.name])
      cpath = name if not path else path + '/' + name
      cnode = build(child, cpath, node, depth + 1)
      cnode.name = name
      cnode.generate = bool(prefix)
      for pc in child.portConnections:
        pname = pc.port.name
        expr = pc.expression
        nets = _names(expr, []) if expr is not None else []
        text = ''
        try:
          if( expr is not None and expr.syntax is not None ):
            text = str(expr.syntax).strip()
        except Exception:
          text = ''
        if( not text ):
          text = ', '.join(nets)
        is_const = expr is not None and not nets
        cnode.conns[pname] = Conn(pname, text, nets, is_const)
      node.children.append(cnode)
    return node

  topinst = tops[0]
  db.top = build(topinst, '', None, 0)
  db.top.name = topinst.body.definition.name
  db.reindex()
  return db
