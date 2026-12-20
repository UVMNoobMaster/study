"""Japanese tooltip of one UPF / SDC statement.

The same HTML fragment is used by the Qt statement panels (rich-text tooltip) and by the HTML reports
(floating box): what the command does, what each option means with the value written, the status of the
statement and the reasons, and the statements it is related to.
"""

import os
import re
from html import escape

from .commands import QUERY, lookup
from .reasons import reason_ja, status_ja

_KIND = {'port': 'ポート', 'pin': 'ピン', 'cell': 'セル', 'net': 'ネット', 'clock': 'クロック', 'lib_cell': 'ライブラリセル',
         'lib_pin': 'ライブラリのピン', 'design': '設計'}
_TAGGED = re.compile(r'^(port|pin|cell|net|clock|lib_cell|lib_pin|design):\S+$')
_NUMBER = re.compile(r'^-?\d+(\.\d+)?([eE][-+]?\d+)?$')
_RELATION = {'overridden by': '上書きしている記述', 'takes precedence over': 'この記述が勝っている記述',
             'replaced by': '置き換えた記述', 'replaces': 'この記述が置き換えた記述', 'overrides': 'この記述が上書きした記述',
             'makes redundant': 'この記述が不要にした記述', 'redundant with': '同じパスを切っている記述',
             'source taken by': 'ソースを取った記述', 'takes a source of': 'ソースを取られた記述'}
RELATION_JA = _RELATION
_REASON_LINES = 8


def _short( text, n=70 ):
  text = ' '.join(str(text).split())
  return text if len(text)<=n else text[:n - 1] + '…'


def _pretty_value( value ):
  """Evaluated argument -> readable text ('port:din port:din_vld' -> 'ポート din, din_vld')."""
  items = value.split()
  if( items and all(_TAGGED.match(x) for x in items) ):
    groups = {}
    for x in items:
      kind, name = x.split(':', 1)
      groups.setdefault(kind, []).append(name)
    return ' / '.join('%s %s' % (_KIND.get(k, k), _short(', '.join(v), 60)) for k, v in groups.items())
  return _short(value, 60)


def _strip( text ):
  t = text.strip()
  if( t.startswith('{') and t.endswith('}') ):
    t = t[1:-1].strip()
  if( t.startswith('"') and t.endswith('"') ):
    t = t[1:-1]
  return t


def _arguments( rep, st, cmd ):
  """[(written text, meaning, evaluated value or '')] for the words after the command name."""
  sf = rep.sm.files[st.file]
  words = st.words
  out = []
  pos = 0
  i = 1
  while( i<len(words) ):
    text = sf.word_text(words[i])
    is_opt = text.startswith('-') and not _NUMBER.match(text) and len(text)>1
    if( is_opt ):
      meaning = cmd.opts.get(text, '') if cmd is not None else ''
      flag = cmd is not None and text in cmd.flags
      unknown_opt = not flag and cmd is not None and text not in cmd.opts
      if( unknown_opt ):
        nxt = sf.word_text(words[i + 1]) if i + 1<len(words) else ''
        flag = (not nxt) or (nxt.startswith('-') and not _NUMBER.match(nxt))
      if( flag or i + 1>=len(words) ):
        out.append((text, meaning or 'オプション', ''))
        i += 1
        continue
      vtext = sf.word_text(words[i + 1])
      ev = rep._evaluated_arg(st.sid, i + 1, None)
      out.append(('%s %s' % (text, _short(vtext, 48)), meaning or 'オプション', _evaluated(vtext, ev)))
      i += 2
      continue
    meaning = ''
    if( cmd is not None and pos<len(cmd.pos) ):
      meaning = cmd.pos[pos]
    ev = rep._evaluated_arg(st.sid, i, None)
    out.append((_short(text, 56), meaning or '引数', _evaluated(text, ev)))
    pos += 1
    i += 1
  return out


def _evaluated( written, ev ):
  if( ev is None ):
    return ''
  ev = str(ev)
  if( _strip(written)==ev.strip() or written.strip()==ev.strip() ):
    return ''
  if( '$' not in written and '[' not in written ):
    return ''
  return _pretty_value(ev)


def _queries( text ):
  names = []
  for m in re.finditer(r'\[\s*([a-z_]+)', text):
    if( m.group(1) in QUERY and m.group(1) not in names ):
      names.append(m.group(1))
  return [(n, QUERY[n]) for n in names]


def _purpose( st, tool, cmd ):
  if( cmd is not None ):
    return cmd.purpose
  if( st.kind=='call' ):
    return 'Tcl の手続き %s を呼び出します。中に書かれたコマンドが実行されます。' % st.name
  if( st.kind=='upf' or st.kind=='sdc' ):
    return '%s のコマンドです。' % tool.upper()
  return 'Tcl の記述です。'


def statement_tip( rep, sid, footer=True, extra='' ):
  """HTML fragment (Japanese) for the statement sid of an EffectReport / SdcEffectReport (extra: more HTML
  before the footer, e.g. how to decide the values of an SDC constraint)."""
  st = rep.sm.stmts[sid]
  e = rep.effects[sid]
  tool = getattr(rep, 'tool', 'upf')
  cmd = lookup(st.name, tool)
  label, meaning = status_ja(e.status)
  from ..power.effect import STATUS_INFO
  info = STATUS_INFO.get(e.status, ('', '', '#555555', ''))
  lines = '%d 行目' % st.line if st.end_line==st.line else '%d〜%d 行目' % (st.line, st.end_line)
  head = st.name
  sf = rep.sm.files[st.file]
  if( len(st.words)>1 and st.kind in ('upf', 'sdc') ):
    first = sf.word_text(st.words[1])
    short_name = not first.startswith('-') and len(first)<=40 and '[' not in first
    if( short_name ):
      head += ' ' + first
  out = ['<div style="font-size:9pt">',
         '<b>%s</b> &nbsp;<span style="color:#777777">%s %s</span><br>' % (escape(head), escape(os.path.basename(st.file)), lines)]
  if( st.kind not in ('tcl', 'control') or e.status not in ('tcl', 'applied') ):
    out.append('<span style="color:%s"><b>%s %s</b></span>: %s<br>' % (info[2], escape(info[0]), escape(label), escape(meaning)))
  out.append('<br><b>この記述がすること</b><br>%s<br>' % escape(_purpose(st, tool, cmd)))
  if( st.kind=='control' ):
    conds = [b for b in st.blocks if getattr(b, 'cond', None)]
    if( conds ):
      out.append('<br><b>条件</b><br>')
      for b in conds[:4]:
        out.append('<code>%s</code><br>' % escape(_short(b.cond, 70)))
      vals = rep.cond_vars(' '.join(b.cond for b in conds)) if hasattr(rep, 'cond_vars') else []
      if( vals ):
        out.append('<span style="color:#555555">評価後の変数: %s</span><br>' % escape(', '.join(vals)))
  elif( len(st.words)>1 ):
    args = _arguments(rep, st, cmd)
    if( args ):
      out.append('<br><b>指定の意味</b><table cellspacing="0" cellpadding="1">')
      for text, mean, ev in args[:14]:
        ev_html = '<br><span style="color:#1F5FBF">→ %s</span>' % escape(ev) if ev else ''
        out.append('<tr><td style="padding-right:10px"><code>%s</code></td><td>%s%s</td></tr>'
                   % (escape(text), escape(mean), ev_html))
      if( len(args)>14 ):
        out.append('<tr><td colspan="2">… (ほか %d 個)</td></tr>' % (len(args) - 14))
      out.append('</table>')
    q = _queries(rep.text(sid))
    if( q ):
      out.append('<span style="color:#555555">問い合わせ: %s</span><br>'
                 % escape('、'.join('%s = %s' % (n, m) for n, m in q)))
  reasons = [r for r in e.reasons if str(r).strip()]
  if( reasons and e.status!='tcl' ):
    out.append('<br><b>状態の理由</b><br>')
    for r in reasons[:_REASON_LINES]:
      out.append('・%s<br>' % escape(_short(reason_ja(r), 160)))
    if( len(reasons)>_REASON_LINES ):
      out.append('・… (ほか %d 件。クリックで詳細)<br>' % (len(reasons) - _REASON_LINES))
  rel = []
  for relation, osid in e.related:
    ost = rep.sm.stmts[osid]
    rel.append('%s: %s:%d' % (_RELATION.get(relation, relation), os.path.basename(ost.file), ost.line))
  if( rel ):
    out.append('<span style="color:#555555">関係する記述: %s</span><br>' % escape('、'.join(dict.fromkeys(rel))))
  if( extra ):
    out.append(extra)
  if( footer ):
    out.append('<span style="color:#888888">クリック: 詳細を表示%s</span>'
               % ('、ダブルクリック: ブロック図で表示' if e.nav else ''))
  out.append('</div>')
  return ''.join(out)
