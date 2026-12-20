"""Tcl list helpers shared by every UPF evaluation back-end.

UPF is an extension of Tcl, so option values such as ``-elements {u_a u_b}``
or ``-on_state {ON vin {sw_en}}`` arrive as Tcl list strings.  These helpers
split and build such strings following the Tcl list rules (braces, double
quotes and backslash sequences).
"""

_WS = ' \t\n\r\f\v'
_SPECIAL = set(' \t\n\r\f\v{}[]$"\\;')


def backslash_subst( text, pos ):
  """Decode one backslash sequence starting at text[pos]=='\\'.

  Returns (decoded_string, next_position).
  """
  n = len(text)
  simple = {'a': '\a', 'b': '\b', 'f': '\f', 'n': '\n', 'r': '\r', 't': '\t', 'v': '\v'}
  if( pos+1>=n ):
    return '\\', pos + 1
  ch = text[pos + 1]
  if( ch=='\n' ):
    j = pos + 2
    while( j<n and text[j] in ' \t' ):
      j += 1
    return ' ', j
  if( ch in simple ):
    return simple[ch], pos + 2
  if( ch=='x' ):
    j = pos + 2
    hexd = ''
    while( j<n and len(hexd)<2 and text[j] in '0123456789abcdefABCDEF' ):
      hexd += text[j]
      j += 1
    if( hexd ):
      return chr(int(hexd, 16)), j
    return 'x', pos + 2
  if( ch=='u' ):
    j = pos + 2
    hexd = ''
    while( j<n and len(hexd)<4 and text[j] in '0123456789abcdefABCDEF' ):
      hexd += text[j]
      j += 1
    if( hexd ):
      return chr(int(hexd, 16)), j
    return 'u', pos + 2
  if( ch in '01234567' ):
    j = pos + 1
    octd = ''
    while( j<n and len(octd)<3 and text[j] in '01234567' ):
      octd += text[j]
      j += 1
    return chr(int(octd, 8) & 0xFF), j
  return ch, pos + 2


def find_close_brace( text, pos ):
  """Return the index of the '}' matching the '{' at text[pos] (or -1)."""
  depth = 0
  i = pos
  n = len(text)
  while( i<n ):
    c = text[i]
    if( c=='\\' ):
      i += 2
      continue
    if( c=='{' ):
      depth += 1
    elif( c=='}' ):
      depth -= 1
      if( depth==0 ):
        return i
    i += 1
  return -1


def split_tcl_list( text ):
  """Split a Tcl list string into a Python list of element strings."""
  items = []
  i = 0
  n = len(text) if text is not None else 0
  while( True ):
    while( i<n ):
      is_bsnl = text[i]=='\\' and i+1<n and text[i + 1]=='\n'
      if( is_bsnl ):
        i += 2
      elif( text[i] in _WS ):
        i += 1
      else:
        break
    if( i>=n ):
      break
    ch = text[i]
    if( ch=='{' ):
      end = find_close_brace(text, i)
      if( end<0 ):
        items.append(text[i + 1:])
        break
      items.append(text[i + 1:end])
      i = end + 1
    elif( ch=='"' ):
      j = i + 1
      buf = []
      while( j<n and text[j]!='"' ):
        if( text[j]=='\\' ):
          dec, j = backslash_subst(text, j)
          buf.append(dec)
        else:
          buf.append(text[j])
          j += 1
      items.append(''.join(buf))
      i = j + 1
    else:
      j = i
      buf = []
      while( j<n and text[j] not in _WS ):
        if( text[j]=='\\' and j+1<n and text[j + 1]=='\n' ):
          break
        if( text[j]=='\\' ):
          dec, j = backslash_subst(text, j)
          buf.append(dec)
        else:
          buf.append(text[j])
          j += 1
      items.append(''.join(buf))
      i = j
  return items


def _braces_balanced( text ):
  depth = 0
  i = 0
  n = len(text)
  while( i<n ):
    c = text[i]
    if( c=='\\' ):
      i += 2
      continue
    if( c=='{' ):
      depth += 1
    elif( c=='}' ):
      depth -= 1
      if( depth<0 ):
        return False
    i += 1
  return depth==0


def quote_tcl_word( text ):
  """Quote one element so that split_tcl_list() returns it unchanged."""
  if( text=='' ):
    return '{}'
  needs = any(c in _SPECIAL for c in text) or text[0]=='#'
  if( not needs ):
    return text
  is_brace_ok = _braces_balanced(text) and not text.endswith('\\')
  if( is_brace_ok ):
    return '{' + text + '}'
  out = []
  for c in text:
    if( c in _SPECIAL ):
      if( c=='\n' ):
        out.append('\\n')
      elif( c=='\t' ):
        out.append('\\t')
      else:
        out.append('\\' + c)
    else:
      out.append(c)
  return ''.join(out)


def join_tcl_list( items ):
  """Build a Tcl list string from Python strings."""
  return ' '.join(quote_tcl_word(str(x)) for x in items)
