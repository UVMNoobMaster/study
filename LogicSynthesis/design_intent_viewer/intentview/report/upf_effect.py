"""Text / Markdown / JSON listings of which UPF statements are in effect (upfview upf)."""

import os

from ..power.effect import PROBLEM_STATUSES, STATUS_INFO

LABELS = {
  'ja': {'title': 'UPF の有効な記述', 'legend': '凡例', 'line': '行', 'status': '状態', 'stmt': '記述',
         'why': '理由・関係', 'now': '時刻 %s の状態', 'ports': 'ポートごとの strategy の決定',
         'port': 'ポート', 'kind': '種類', 'domain': 'ドメイン', 'winner': '有効な strategy', 'rank': '優先度',
         'lost': '上書きされた strategy', 'filtered': '対象外の strategy (理由)', 'cell': 'セル',
         'vars': 'Tcl 変数 (UPF 評価後の値)', 'yes': 'あり', 'no': 'なし', 'runs': '回'},
  'en': {'title': 'UPF statements in effect', 'legend': 'legend', 'line': 'line', 'status': 'status',
         'stmt': 'statement', 'why': 'why / related', 'now': 'state at %s', 'ports': 'strategy decision per port',
         'port': 'port', 'kind': 'kind', 'domain': 'domain', 'winner': 'strategy in effect', 'rank': 'precedence',
         'lost': 'overridden strategies', 'filtered': 'strategies not applicable (reason)', 'cell': 'cell',
         'vars': 'Tcl variables (values after the UPF)', 'yes': 'yes', 'no': 'no', 'runs': 'x'},
}


def parse_only( text ):
  if( not text ):
    return None
  out = set()
  for item in text.split(','):
    item = item.strip()
    if( item=='problems' ):
      out.update(PROBLEM_STATUSES)
    elif( item in STATUS_INFO ):
      out.add(item)
    elif( item ):
      raise ValueError('unknown status "%s" (use %s or problems)' % (item, ', '.join(STATUS_INFO)))
  return out


def _disp( path ):
  from ..session import display_path
  return display_path(path)


def _visible( rep, st, only, tcl ):
  e = rep.effects[st.sid]
  if( only is not None ):
    return st.kind=='upf' and e.status in only
  if( st.kind in ('upf', 'control', 'call') ):
    return True
  return tcl or e.status=='error'


def _now( rep, sid, t, active ):
  if( t is None ):
    return ''
  e = rep.effects[sid]
  parts = []
  live = rep.live_text(sid, t)
  if( live ):
    parts.append(live)
  act = [rep.clauses[c].label for c in e.clauses if c in active]
  if( act ):
    parts.append('active: ' + ', '.join(act))
  return ' | '.join(parts)


def _related( rep, e ):
  return ['%s %s' % (rel, rep.where(sid, e.sid)) for rel, sid in e.related]


def used_variables( rep ):
  """Tcl variables used in the conditions of if / while statements."""
  out = []
  for st in rep.stmts:
    for blk in st.blocks:
      for item in rep.cond_vars(blk.cond):
        if( item not in out ):
          out.append(item)
  return out


def effect_text( rep, fmt=None, at=None, only=None, why=False, tcl=False, title='UPF statements in effect' ):
  active = rep.active_at(at) if at is not None else set()
  legend = '  '.join('%s %s' % (v[0], v[1]) for v in STATUS_INFO.values())
  lines = ['%s - %s' % (title, rep.summary()), 'legend: %s' % legend]
  vars_ = used_variables(rep)
  if( vars_ ):
    lines.append('Tcl variables used in conditions: %s' % ', '.join(vars_))
  if( at is not None ):
    lines.append('at t = %s: ">" marks statements with an active clause; [now: ...] = state of the object' %
                 (fmt(at) if fmt else at))
  for sf in rep.files():
    if( only is not None and not any(_visible(rep, rep.stmt(x), only, tcl) for x in sf.sids) ):
      continue
    lines.append('')
    lines.append('== %s' % _disp(sf.path))
    if( sf.error ):
      lines.append('   (cannot read: %s)' % sf.error)
    for sid in sf.sids:
      st = rep.stmt(sid)
      if( not _visible(rep, st, only, tcl) ):
        continue
      e = rep.effects[sid]
      mark = STATUS_INFO[e.status][0]
      act = '>' if any(c in active for c in e.clauses) else ' '
      indent = '  ' * (0 if only is not None else st.depth)
      runs = '  x%d' % e.runs if e.runs>1 else ''
      head = '%5d %s%s %s%s%s' % (st.line, mark, act, indent, rep.headline(sid, 96 - len(indent)), runs)
      now = _now(rep, sid, at, active)
      if( now ):
        head += '   [now: %s]' % now
      lines.append(head)
      show = why or e.status not in ('applied', 'tcl')
      if( show ):
        items = list(e.reasons) + _related(rep, e)
        limit = len(items) if why else 8
        for r in items[:limit]:
          lines.append('          - %s' % r)
        if( len(items)>limit ):
          lines.append('          - ... (+%d more: --why or --format json for all)' % (len(items) - limit))
  return '\n'.join(lines) + '\n'


def _md( text ):
  text = str(text).replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
  return text.replace('|', '\\|').replace('\n', ' ')


def effect_markdown( rep, fmt=None, at=None, only=None, lang='ja', title=None, ports=True, labels=None ):
  L = dict(LABELS[lang])
  L.update(labels or {})
  active = rep.active_at(at) if at is not None else set()
  out = ['# %s' % (title or L['title']), '', rep.summary(), '']
  idx = 3 if lang=='ja' else 1
  out.append('%s: %s' % (L['legend'], ' / '.join('%s %s' % (v[0], v[idx]) for v in STATUS_INFO.values())))
  out.append('')
  vars_ = used_variables(rep)
  if( vars_ ):
    out.append('%s: %s' % (L['vars'], ', '.join('`%s`' % v for v in vars_)))
    out.append('')
  for sf in rep.files():
    rows = []
    for sid in sf.sids:
      st = rep.stmt(sid)
      if( not _visible(rep, st, only, False) or st.kind!='upf' ):
        continue
      e = rep.effects[sid]
      info = STATUS_INFO[e.status]
      why = list(e.reasons) + _related(rep, e)
      if( e.status=='applied' and not why ):
        why = []
      now = _now(rep, sid, at, active)
      runs = ' (%s%d)' % ('\u00d7', e.runs) if e.runs>1 else ''
      cells = [str(st.line), '%s %s' % (info[0], info[idx]), '`%s`%s' % (rep.headline(sid, 80).replace('|', '\\|'), runs),
               '<br>'.join(_md(x) for x in why) or '-']
      if( at is not None ):
        cells.append(_md(now) or '-')
      rows.append('| %s |' % ' | '.join(cells))
    if( not rows ):
      continue
    out.append('## %s' % _disp(sf.path))
    out.append('')
    head = [L['line'], L['status'], L['stmt'], L['why']]
    if( at is not None ):
      head.append(L['now'] % (fmt(at) if fmt else at))
    out.append('| %s |' % ' | '.join(head))
    out.append('|%s' % ''.join('---:|' if i==0 else '---|' for i in range(len(head))))
    out.extend(rows)
    out.append('')
  if( ports ):
    out.extend(ports_markdown(rep, lang))
  return '\n'.join(out) + '\n'


def port_cells( rep, row, lang='en' ):
  L = LABELS[lang]
  lost = []
  filt = []
  for c in row['candidates']:
    if( c.status in ('lost', 'tie') ):
      lost.append('%s (%s)' % (c.name, c.reason))
    elif( c.status=='filtered' ):
      filt.append('%s (%s)' % (c.name, c.reason))
  win = row['winner'] or '-'
  if( row['winner_sid'] is not None ):
    win = '%s (%s)' % (row['winner'], rep.where(row['winner_sid']))
  if( row['ambiguous'] ):
    win += ' [ambiguous]'
  cell = L['yes'] if row['cell'] else (row['note'] or L['no'])
  return [row['port'], row['kind'], row['domain'], win, ', '.join(row['rank']) or '-', lost, filt, cell]


def ports_markdown( rep, lang='ja' ):
  L = LABELS[lang]
  rows = [r for r in rep.port_rows() if r['considered'] or r['winner']]
  out = ['## %s' % L['ports'], '']
  if( not rep.plan.design_loaded ):
    out.append('(RTL not loaded)')
    out.append('')
    return out
  out.append('| %s |' % ' | '.join([L['port'], L['kind'], L['domain'], L['winner'], L['rank'], L['lost'],
                                    L['filtered'], L['cell']]))
  out.append('|---|---|---|---|---|---|---|---|')
  for r in rows:
    c = port_cells(rep, r, lang)
    out.append('| %s |' % ' | '.join([_md(c[0]), c[1], _md(c[2]), _md(c[3]), _md(c[4]),
                                      '<br>'.join(_md(x) for x in c[5]) or '-',
                                      '<br>'.join(_md(x) for x in c[6]) or '-', _md(c[7])]))
  out.append('')
  return out


def ports_text( rep ):
  rows = rep.port_rows()
  if( not rep.plan.design_loaded ):
    return 'RTL not loaded: no port decisions\n'
  lines = ['strategy decision per domain boundary port (IEEE 1801-2018 5.7.4 precedence)', '']
  for r in rows:
    c = port_cells(rep, r)
    lines.append('%-34s %-3s %-20s -> %s%s' % (c[0], c[1], c[2], c[3], '  [%s]' % c[4] if c[4]!='-' else ''))
    lines.append('%34s cell: %s' % ('', c[7]))
    for x in c[5]:
      lines.append('%34s overridden: %s' % ('', x))
    for x in c[6]:
      lines.append('%34s not applicable: %s' % ('', x))
  return '\n'.join(lines) + '\n'


def effect_json( rep, fmt=None, at=None ):
  active = rep.active_at(at) if at is not None else set()
  files = []
  for sf in rep.files():
    stmts = []
    for sid in sf.sids:
      st = rep.stmt(sid)
      if( st.kind not in ('upf', 'control', 'call') ):
        continue
      e = rep.effects[sid]
      item = {'line': st.line, 'end_line': st.end_line, 'command': st.name, 'kind': st.kind, 'status': e.status,
              'runs': e.runs, 'reasons': list(e.reasons), 'text': rep.headline(sid, 200),
              'related': [{'relation': rel, 'file': _disp(rep.stmt(s).file), 'line': rep.stmt(s).line}
                          for rel, s in e.related],
              'clauses': [{'label': rep.clauses[c].label, 'intervals': rep.clauses[c].intervals,
                           'active': c in active} for c in e.clauses]}
      if( at is not None ):
        item['now'] = rep.live_text(sid, at)
      stmts.append(item)
    files.append({'path': _disp(sf.path), 'statements': stmts})
  ports = []
  for r in rep.port_rows():
    ports.append({'port': r['port'], 'kind': r['kind'], 'domain': r['domain'], 'winner': r['winner'],
                  'ambiguous': r['ambiguous'], 'cell': r['cell'], 'note': r['note'],
                  'candidates': [{'strategy': c.name, 'status': c.status, 'precedence': c.rank_text,
                                  'reason': c.reason} for c in r['candidates']]})
  counts = dict(rep.counts())
  return {'summary': rep.summary(), 'counts': counts, 'time': at,
          'time_text': fmt(at) if (fmt and at is not None) else '',
          'variables': dict(rep.pi.tcl_vars), 'given_variables': dict(rep.pi.variables),
          'files': files, 'ports': ports}


def write_text( path, text ):
  d = os.path.dirname(path)
  if( d ):
    os.makedirs(d, exist_ok=True)
  with open(path, 'w', encoding='utf-8') as fh:
    fh.write(text)
  return path
