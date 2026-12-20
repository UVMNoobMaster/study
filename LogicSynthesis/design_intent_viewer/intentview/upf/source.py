"""Static map of UPF (Tcl) source files.

The UPF is split into commands ("statements") without evaluating it.  Every
command the Tcl engine evaluated carries its file and line (``info frame``),
so it can be attached to its statement; UPF statements that never ran (branch
of an ``if`` that was not taken, a ``proc`` that was never called, lines after
a Tcl error) are found the same way.  Bodies of control commands (``if``,
``foreach``, ``for``, ``while``, ``proc``, ``switch`` ...) are split
recursively when they are braced, like Tcl itself compiles them.
"""

import bisect
import os
from collections import OrderedDict
from dataclasses import dataclass, field

from .backends import KNOWN_UPF_COMMANDS

UPF_COMMANDS = set(KNOWN_UPF_COMMANDS) | {'load_upf'}
CONTROL_COMMANDS = ('if', 'foreach', 'lmap', 'for', 'while', 'proc', 'namespace', 'catch', 'eval', 'time',
                    'uplevel', 'switch', 'dict', 'foreach_in_collection')


@dataclass
class SrcWord:
  start: int
  end: int          # exclusive
  kind: str         # brace | quote | bare


@dataclass
class SrcBlock:
  """A braced script argument of a control command (then / else / body ...)."""
  label: str
  cond: str
  start: int
  end: int
  stmts: list = field(default_factory=list)   # sids of the statements directly inside


@dataclass
class SrcStmt:
  sid: int
  file: str
  start: int
  end: int
  line: int
  end_line: int
  name: str
  words: list = field(default_factory=list)
  parent: int = -1        # sid of the control statement whose body holds this statement
  block: int = -1         # index of that body in parent.blocks
  depth: int = 0
  blocks: list = field(default_factory=list)
  kind: str = 'tcl'       # upf | control | call | tcl

  @property
  def nlines( self ):
    return self.end_line - self.line + 1


class SourceFile:

  def __init__( self, path, text ):
    self.path = path
    self.text = text
    self.line_starts = [0]
    for i, ch in enumerate(text):
      if( ch=='\n' ):
        self.line_starts.append(i + 1)
    self.sids = []          # statements of this file (pre-order)
    self.error = ''

  @property
  def lines( self ):
    return self.text.split('\n')

  def line_of( self, offset ):
    """1-based line number of a character offset."""
    return bisect.bisect_right(self.line_starts, max(0, offset))

  def col_of( self, offset ):
    return offset - self.line_starts[self.line_of(offset) - 1]

  def word_text( self, w ):
    return self.text[w.start:w.end]

  def word_value( self, w ):
    t = self.text[w.start:w.end]
    if( w.kind in ('brace', 'quote') and len(t)>=2 ):
      return t[1:-1]
    return t


#------------------------------------------------------------------------------
# lexical helpers (Tcl rules, no substitution)
#------------------------------------------------------------------------------
def _match_brace( text, pos, end ):
  """Index of the brace closing text[pos]=='{' (-1 if unbalanced)."""
  depth = 0
  p = pos
  while( p<end ):
    ch = text[p]
    if( ch=='\\' ):
      p += 2
      continue
    if( ch=='{' ):
      depth += 1
    elif( ch=='}' ):
      depth -= 1
      if( depth==0 ):
        return p
    p += 1
  return -1


def _skip_quote( text, pos, end ):
  """Index after the quote closing text[pos]=='"'."""
  p = pos + 1
  while( p<end ):
    ch = text[p]
    if( ch=='\\' ):
      p += 2
      continue
    if( ch=='[' ):
      p = _match_bracket(text, p, end)
      continue
    if( ch=='"' ):
      return p + 1
    p += 1
  return end


def _match_bracket( text, pos, end ):
  """Index after the bracket closing a command substitution text[pos]=='['."""
  depth = 0
  p = pos
  word_start = True
  while( p<end ):
    ch = text[p]
    if( ch=='\\' ):
      p += 2
      word_start = False
      continue
    if( ch=='{' and word_start ):
      close = _match_brace(text, p, end)
      p = close + 1 if close>=0 else end
      word_start = False
      continue
    if( ch=='"' and word_start ):
      p = _skip_quote(text, p, end)
      word_start = False
      continue
    if( ch=='[' ):
      depth += 1
      word_start = True
      p += 1
      continue
    if( ch==']' ):
      depth -= 1
      p += 1
      if( depth==0 ):
        return p
      word_start = False
      continue
    word_start = ch in ' \t\r\n;'
    p += 1
  return end


def _skip_comment( text, pos, end ):
  p = pos
  while( p<end and text[p]!='\n' ):
    if( text[p]=='\\' and p+1<end ):
      p += 2
      continue
    p += 1
  return p


def _parse_word( text, pos, end ):
  if( text.startswith('{*}', pos) and pos+3<end and text[pos + 3] not in ' \t\r\n;' ):
    pos += 3
  ch = text[pos]
  if( ch=='{' ):
    close = _match_brace(text, pos, end)
    if( close<0 ):
      return SrcWord(pos, end, 'brace'), end
    p = close + 1
    while( p<end and text[p] not in ' \t\r\n;' ):   # "extra characters after close-brace": keep going
      p += 1
    return SrcWord(pos, p, 'brace'), p
  if( ch=='"' ):
    p = _skip_quote(text, pos, end)
    return SrcWord(pos, p, 'quote'), p
  p = pos
  while( p<end ):
    ch = text[p]
    if( ch in ' \t\r\n;' ):
      break
    if( ch=='\\' ):
      p += 2
      continue
    if( ch=='[' ):
      p = _match_bracket(text, p, end)
      continue
    if( ch=='$' and p+1<end and text[p + 1]=='{' ):
      close = text.find('}', p + 2, end)
      p = close + 1 if close>=0 else end
      continue
    p += 1
  return SrcWord(pos, min(p, end), 'bare'), min(p, end)


def split_words( text, start, end ):
  """Words of a Tcl list (used for the pattern/body list of switch)."""
  out = []
  p = start
  while( p<end ):
    ch = text[p]
    if( ch in ' \t\r\n' ):
      p += 1
      continue
    if( ch=='\\' and p+1<end and text[p + 1]=='\n' ):
      p += 2
      continue
    w, p = _parse_word(text, p, end)
    out.append(w)
  return out


def split_commands( text, start=0, end=None ):
  """[(start, end, [SrcWord])] for the commands of a script slice (comments skipped)."""
  end = len(text) if end is None else end
  out = []
  pos = start
  while( pos<end ):
    ch = text[pos]
    if( ch in ' \t\r\n;' ):
      pos += 1
      continue
    if( ch=='\\' and pos+1<end and text[pos + 1]=='\n' ):
      pos += 2
      continue
    if( ch=='#' ):
      pos = _skip_comment(text, pos, end)
      continue
    cmd_start = pos
    words = []
    while( pos<end ):
      while( pos<end ):
        c = text[pos]
        if( c in ' \t\r' ):
          pos += 1
        elif( c=='\\' and pos+1<end and text[pos + 1]=='\n' ):
          pos += 2
        else:
          break
      if( pos>=end or text[pos] in '\n;' ):
        break
      w, pos = _parse_word(text, pos, end)
      words.append(w)
    if( words ):
      out.append((cmd_start, words[-1].end, words))
  return out


#------------------------------------------------------------------------------
# source map
#------------------------------------------------------------------------------
def norm( path ):
  return os.path.normpath(os.path.abspath(path)) if path else ''


class SourceMap:
  """Statements of all UPF / Tcl files of a power intent."""

  def __init__( self, commands=None ):
    self.commands = set(commands) if commands is not None else UPF_COMMANDS   # tracked commands (kind 'upf')
    self.files = OrderedDict()   # normalised path -> SourceFile
    self.stmts = []
    self._at = {}                # (path, line) -> [sid]
    self._rr = {}                # round robin for several same-name commands on one line
    self.procs = set()

  def add_file( self, path, text=None ):
    key = norm(path)
    if( key in self.files ):
      return self.files[key]
    if( text is None ):
      try:
        with open(key, 'r', encoding='utf-8', errors='replace') as fh:
          text = fh.read()
      except OSError as exc:
        sf = SourceFile(key, '')
        sf.error = str(exc)
        self.files[key] = sf
        return sf
    sf = SourceFile(key, text)
    self.files[key] = sf
    self._parse(sf, 0, len(text), -1, -1, 0)
    for sid in sf.sids:
      st = self.stmts[sid]
      if( st.kind=='tcl' and st.name in self.procs ):
        st.kind = 'call'
    return sf

  def _parse( self, sf, start, end, parent, block, depth ):
    text = sf.text
    sids = []
    for cstart, cend, words in split_commands(text, start, end):
      name = sf.word_value(words[0])
      st = SrcStmt(len(self.stmts), sf.path, cstart, cend, sf.line_of(cstart), sf.line_of(max(cstart, cend - 1)),
                   name, words, parent, block, depth)
      if( name in self.commands ):
        st.kind = 'upf'
      elif( name in CONTROL_COMMANDS ):
        st.kind = 'control'
      self.stmts.append(st)
      sf.sids.append(st.sid)
      sids.append(st.sid)
      self._at.setdefault((sf.path, st.line), []).append(st.sid)
      if( name=='proc' and len(words)>=2 ):
        self.procs.add(sf.word_value(words[1]))
      for label, cond, w in _bodies(sf, name, words):
        if( w.kind!='brace' ):
          continue
        blk = SrcBlock(label, cond, w.start + 1, w.end - 1)
        st.blocks.append(blk)
        blk.stmts = self._parse(sf, blk.start, blk.end, st.sid, len(st.blocks) - 1, depth + 1)
    return sids

  # ----- queries ------------------------------------------------------------------
  def file_of( self, path ):
    return self.files.get(norm(path))

  def at_line( self, path, line ):
    return [self.stmts[s] for s in self._at.get((norm(path), line), [])]

  def enclosing( self, path, line ):
    """Innermost statement whose lines include `line`."""
    sf = self.file_of(path)
    if( sf is None ):
      return None
    best = None
    for sid in sf.sids:
      st = self.stmts[sid]
      if( st.line<=line<=st.end_line ):
        if( best is None or st.depth>=best.depth ):
          best = st
    return best

  def match( self, path, line, name ):
    """Statement of an evaluated command (file + line from info frame + command name)."""
    cands = self.at_line(path, line)
    same = [st for st in cands if st.name==name]
    if( same ):
      key = (norm(path), line, name)
      i = self._rr.get(key, 0)
      self._rr[key] = i + 1
      return same[i % len(same)]
    other = [st for st in cands if st.kind!='control']
    if( other ):
      return other[0]
    if( cands ):
      return cands[0]
    return self.enclosing(path, line)

  def reset_matching( self ):
    self._rr = {}

  def children( self, st ):
    out = []
    for blk in st.blocks:
      out.extend(blk.stmts)
    return out

  def descendants( self, st ):
    out = []
    todo = list(self.children(st))
    while( todo ):
      sid = todo.pop(0)
      out.append(sid)
      todo[0:0] = self.children(self.stmts[sid])
    return out

  def block_descendants( self, blk ):
    out = []
    for sid in blk.stmts:
      out.append(sid)
      out.extend(self.descendants(self.stmts[sid]))
    return out

  def ancestors( self, st ):
    out = []
    while( st.parent>=0 ):
      p = self.stmts[st.parent]
      out.append((p, p.blocks[st.block] if 0<=st.block<len(p.blocks) else None))
      st = p
    return out


def _bodies( sf, name, words ):
  """(label, condition text, word) for the script arguments of a control command."""
  n = len(words)
  txt = sf.word_value
  out = []
  if( name=='if' ):
    i = 1
    first = True
    while( i<n ):
      cond = sf.word_text(words[i])
      i += 1
      if( i<n and txt(words[i])=='then' ):
        i += 1
      if( i>=n ):
        break
      out.append(('if' if first else 'elseif', cond, words[i]))
      first = False
      i += 1
      if( i<n and txt(words[i])=='elseif' ):
        i += 1
        continue
      if( i<n and txt(words[i])=='else' ):
        i += 1
      if( i<n ):
        out.append(('else', '', words[i]))
      break
  elif( name=='foreach_in_collection' and n>=4 ):
    out.append(('body', ' '.join(sf.word_text(w) for w in words[1:-1]), words[-1]))
  elif( name in ('foreach', 'lmap') and n>=4 ):
    out.append(('body', ' '.join(sf.word_text(w) for w in words[1:-1]), words[-1]))
  elif( name=='for' and n>=5 ):
    out.append(('body', sf.word_text(words[2]), words[4]))
  elif( name=='while' and n>=3 ):
    out.append(('body', sf.word_text(words[1]), words[2]))
  elif( name=='proc' and n>=4 ):
    out.append(('proc %s' % txt(words[1]), '', words[3]))
  elif( name=='namespace' and n>=4 and txt(words[1])=='eval' ):
    out.append(('namespace %s' % txt(words[2]), '', words[-1]))
  elif( name in ('catch', 'eval', 'time') and n>=2 ):
    out.append((name, '', words[1]))
  elif( name=='uplevel' and n>=2 ):
    out.append((name, '', words[-1]))
  elif( name=='dict' and n>=4 and txt(words[1]) in ('for', 'map') ):
    out.append(('body', '', words[-1]))
  elif( name=='switch' and n>=3 and words[-1].kind=='brace' ):
    w = words[-1]
    items = split_words(sf.text, w.start + 1, w.end - 1)
    for k in range(0, len(items) - 1, 2):
      out.append(('switch %s' % sf.word_value(items[k]), sf.word_text(words[-2]), items[k + 1]))
  return out


def build_source_map( pi, commands=None ):
  """SourceMap of every file that holds commands of `pi` (top, load_upf, source); commands = tracked names."""
  sm = SourceMap(commands)
  paths = list(pi.files)
  for tr in getattr(pi, 'trace', []):
    if( tr.file and tr.file not in paths ):
      paths.append(tr.file)
  for p in paths:
    if( p and os.path.isfile(p) ):
      sm.add_file(p)
  return sm
