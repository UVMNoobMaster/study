"""Elaborated design hierarchy used by the schematic (ports + connectivity)."""

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class PortInfo:
  name: str
  direction: str = '?'        # in | out | inout | iface | ?
  width: Optional[int] = 1
  msb: Optional[int] = None
  lsb: Optional[int] = None
  comment: str = ''
  type_text: str = ''
  line: int = 0


@dataclass
class Conn:
  port: str
  text: str = ''
  nets: list = field(default_factory=list)   # net names in the parent scope
  const: bool = False


@dataclass
class InstNode:
  name: str
  module: str
  path: str = ''
  ports: list = field(default_factory=list)
  conns: dict = field(default_factory=dict)    # this instance's port -> Conn in the parent
  children: list = field(default_factory=list)
  parent: Optional['InstNode'] = None
  aliases: list = field(default_factory=list)  # (net_a, net_b) simple assigns in this scope
  nets: dict = field(default_factory=dict)     # local net -> width
  black_box: bool = False
  generate: bool = False
  file: str = ''
  line: int = 0

  def port( self, name ):
    for p in self.ports:
      if( p.name==name ):
        return p
    return None

  def walk( self ):
    yield self
    for c in self.children:
      yield from c.walk()

  @property
  def title( self ):
    return '%s (%s)' % (self.name, self.module) if self.path else self.module


@dataclass
class DesignDB:
  top: Optional[InstNode] = None
  backend: str = ''
  files: list = field(default_factory=list)
  messages: list = field(default_factory=list)

  def __post_init__( self ):
    self._index = {}

  def reindex( self ):
    self._index = {}
    if( self.top is not None ):
      for node in self.top.walk():
        self._index[node.path] = node

  def find( self, path ):
    return self._index.get(path)

  def nodes( self ):
    return list(self._index.values())


def parse_filelist( path, cwd=None, seen=None ):
  """Parse a simulator style file list (.f).

  Returns (files, incdirs, defines, top).  Relative paths are resolved
  against the file list's directory first, then the current directory.
  Supports // and # comments, +incdir+, +define+, -I, -D, -f/-F, -v and
  $VAR / ${VAR} environment variables.
  """
  import os
  import re
  import shlex
  seen = seen if seen is not None else set()
  path = os.path.abspath(os.path.expandvars(path))
  if( path in seen ):
    return [], [], {}, None
  seen.add(path)
  base = os.path.dirname(path)
  cwd = cwd or os.getcwd()
  files = []
  incdirs = []
  defines = {}
  top = None

  def resolve( p ):
    p = os.path.expandvars(os.path.expanduser(p))
    if( os.path.isabs(p) ):
      return p
    cand = os.path.normpath(os.path.join(base, p))
    if( os.path.exists(cand) ):
      return cand
    return os.path.normpath(os.path.join(cwd, p))

  with open(path, 'r', encoding='utf-8', errors='replace') as fh:
    text = fh.read()
  text = re.sub(r'/\*.*?\*/', ' ', text, flags=re.S)
  tokens = []
  for line in text.splitlines():
    line = re.split(r'//', line, maxsplit=1)[0]
    if( line.strip().startswith('#') ):
      continue
    try:
      tokens.extend(shlex.split(line))
    except ValueError:
      tokens.extend(line.split())
  i = 0
  while( i<len(tokens) ):
    tok = tokens[i]
    if( tok.startswith('+incdir+') ):
      for d in tok[len('+incdir+'):].split('+'):
        if( d ):
          incdirs.append(resolve(d))
    elif( tok.startswith('+define+') ):
      for d in tok[len('+define+'):].split('+'):
        if( d ):
          k, _, v = d.partition('=')
          defines[k] = v
    elif( tok in ('-f', '-F') and i+1<len(tokens) ):
      sub = resolve(tokens[i + 1])
      f2, i2, d2, t2 = parse_filelist(sub, cwd, seen)
      files.extend(f2)
      incdirs.extend(i2)
      defines.update(d2)
      top = top or t2
      i += 1
    elif( tok=='-I' and i+1<len(tokens) ):
      incdirs.append(resolve(tokens[i + 1]))
      i += 1
    elif( tok.startswith('-I') and len(tok)>2 ):
      incdirs.append(resolve(tok[2:]))
    elif( tok=='-D' and i+1<len(tokens) ):
      k, _, v = tokens[i + 1].partition('=')
      defines[k] = v
      i += 1
    elif( tok.startswith('-D') and len(tok)>2 ):
      k, _, v = tok[2:].partition('=')
      defines[k] = v
    elif( tok in ('--top', '-top', '-s') and i+1<len(tokens) ):
      top = tokens[i + 1]
      i += 1
    elif( tok=='-v' and i+1<len(tokens) ):
      files.append(resolve(tokens[i + 1]))
      i += 1
    elif( tok in ('-y',) and i+1<len(tokens) ):
      i += 1
    elif( tok.startswith('-') or tok.startswith('+') ):
      pass
    else:
      files.append(resolve(tok))
    i += 1
  return files, incdirs, defines, top
