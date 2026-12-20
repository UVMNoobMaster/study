"""Text / Markdown / JSON views of an SDC session (sdcview clocks / paths / ports / check)."""

from ..sdc.clocks import fmt_ns
from ..sdc.objects import untag
from .upf_effect import _md

STATUS_TEXT = {
  'timed': 'timed', 'multicycle': 'multicycle', 'max_delay': 'max delay', 'min_delay': 'min delay',
  'false_path': 'false path', 'clock_groups': 'cut (clock groups)', 'unconstrained': 'unconstrained',
}
STATUS_JA = {
  'timed': 'タイミング検証', 'multicycle': 'マルチサイクル', 'max_delay': 'max delay', 'min_delay': 'min delay',
  'false_path': 'フォルスパス', 'clock_groups': 'クロックグループで切断', 'unconstrained': '未制約',
}


def _sources( an, ck ):
  out = []
  for s in ck.sources:
    k, n = untag(s)
    out.append('%s%s' % (n, ' (lost)' if s in ck.lost_sources else ''))
  return ', '.join(out) or '-'


def clock_rows( s ):
  an = s.analysis
  rows = []
  for ck in s.si.live_clocks():
    m = an.measured.get(ck.name) or {}
    meas = ''
    if( m.get('period') ):
      meas = '%s / %.1f %%' % (fmt_ns(m['period']), m['duty'] or 0)
    elif( m ):
      meas = 'not toggling'
    rows.append({'name': ck.name, 'kind': ck.describe(), 'period': ck.period, 'waveform': ck.waveform,
                 'sources': _sources(an, ck), 'registers': len(an.clock_regs.get(ck.name, [])),
                 'root': an.clock_root.get(ck.name, ''), 'uncertainty': {k: v[0] for k, v in ck.uncertainty.items()},
                 'latency': {k: v[0] for k, v in ck.latency.items()},
                 'transition': ck.transition[0] if ck.transition else None, 'where': an.where(ck.idx),
                 'measured': meas, 'signal': m.get('signal', ''), 'error': ck.derive_error})
  return rows


def clocks_text( s ):
  an = s.analysis
  lines = ['clocks (%d)' % len(s.si.live_clocks()), '']
  lines.append('%-12s %-9s %-14s %-28s %-24s %5s  %s' % ('clock', 'period', 'waveform', 'kind', 'source', 'regs',
                                                         'defined at'))
  for r in clock_rows(s):
    wf = '{%s}' % ' '.join('%g' % w for w in r['waveform'])
    lines.append('%-12s %-9s %-14s %-28s %-24s %5d  %s' % (r['name'], fmt_ns(r['period']), wf, r['kind'][:28],
                                                           r['sources'][:24], r['registers'], r['where']))
    extra = []
    if( r['uncertainty'] ):
      extra.append('uncertainty ' + ', '.join('%s %s' % (k, fmt_ns(v)) for k, v in r['uncertainty'].items()))
    if( r['latency'] ):
      extra.append('latency ' + ', '.join('%s %s' % (k, fmt_ns(v)) for k, v in r['latency'].items()))
    if( r['transition'] is not None ):
      extra.append('transition %s' % fmt_ns(r['transition']))
    if( r['measured'] ):
      extra.append('waveform %s (%s)' % (r['measured'], r['signal']))
    if( r['error'] ):
      extra.append('ERROR %s' % r['error'])
    if( extra ):
      lines.append('%14s %s' % ('', '; '.join(extra)))
  lines.append('')
  lines.append('clock relationships (launch -> capture, RTL paths between them)')
  lines.append('')
  lines.append('%-12s %-12s %6s  %-34s %-10s %s' % ('launch', 'capture', 'paths', 'treated as', 'setup', 'hold'))
  for (a, b), row in an.clock_matrix().items():
    st = ', '.join('%s %d' % (STATUS_TEXT.get(k, k), n) for k, n in row['status'].items())
    lines.append('%-12s %-12s %6d  %-34s %-10s %s' % (a, b, row['paths'], st[:34], fmt_ns(row['setup']),
                                                      fmt_ns(row['hold'])))
  return '\n'.join(lines) + '\n'


def path_rows( s, status=None, clock=None, start=None, end=None ):
  import fnmatch
  an = s.analysis
  rows = []
  for pt in an.timings:
    sp = an.describe_point(pt.path.start)
    ep = an.describe_point(pt.path.end)
    if( status and pt.setup.status not in status and pt.hold.status not in status ):
      continue
    if( clock and clock not in (pt.lclk, pt.cclk) ):
      continue
    if( start and not fnmatch.fnmatchcase(sp, start) ):
      continue
    if( end and not fnmatch.fnmatchcase(ep, end) ):
      continue
    rows.append({'start': sp, 'end': ep, 'check': pt.path.check, 'launch': pt.lclk, 'ledge': pt.ledge,
                 'capture': pt.cclk, 'cedge': pt.cedge, 'setup': pt.setup.status, 'setup_detail': pt.setup.detail,
                 'setup_rel': pt.setup.rel, 'hold': pt.hold.status, 'hold_detail': pt.hold.detail,
                 'hold_rel': pt.hold.rel, 'setup_by': _by(s, pt.setup), 'hold_by': _by(s, pt.hold), 'timing': pt})
  return rows


def _by( s, d ):
  an = s.analysis
  if( not d.by ):
    return ''
  if( d.by[0]=='group' ):
    g = s.si.groups[d.by[1]]
    return 'set_clock_groups %s (%s)' % (g.name, an.where(g.idx))
  ex = s.si.exceptions[d.by[1]]
  return '%s (%s)' % (ex.label(), an.where(ex.idx))


def paths_text( s, rows ):
  an = s.analysis
  lines = ['RTL timing paths: %d (start -> end, launch -> capture clock); %d disabled by case analysis'
           % (len(rows), len(an.disabled)), '']
  for r in rows:
    chk = ' [recovery/removal]' if r['check']=='async' else ''
    lines.append('%-26s -> %-26s %s -> %s%s' % (r['start'], r['end'], r['launch'] or '-', r['capture'] or '-', chk))
    sb = ('  <- ' + r['setup_by']) if r['setup_by'] else ''
    hb = ('  <- ' + r['hold_by']) if r['hold_by'] else ''
    lines.append('%30s setup: %-14s %s%s' % ('', STATUS_TEXT.get(r['setup'], r['setup']), r['setup_detail'], sb))
    lines.append('%30s hold : %-14s %s%s' % ('', STATUS_TEXT.get(r['hold'], r['hold']), r['hold_detail'], hb))
  if( an.disabled ):
    lines.append('')
    lines.append('disabled by case analysis (constant -> the path does not exist in this mode):')
    for p, cases in an.disabled:
      lines.append('  %-26s -> %s   (%s)' % (an.describe_point(p.start), an.describe_point(p.end),
                                          ', '.join(an.where(s.si.cases[c].idx) for c in cases)))
  return '\n'.join(lines) + '\n'


def paths_markdown( s, rows, lang='ja' ):
  ja = lang=='ja'
  st = STATUS_JA if ja else STATUS_TEXT
  head = ['始点', '終点', 'launch → capture', 'setup', 'hold', '決めた記述'] if ja else \
         ['start', 'end', 'launch -> capture', 'setup', 'hold', 'decided by']
  out = ['| %s |' % ' | '.join(head), '|---|---|---|---|---|---|']
  for r in rows:
    by = r['setup_by'] or r['hold_by'] or '-'
    out.append('| %s |' % ' | '.join([_md(r['start']), _md(r['end']), '%s → %s' % (r['launch'] or '-', r['capture'] or '-'),
                                      _md('%s %s' % (st.get(r['setup'], r['setup']), fmt_ns(r['setup_rel'])
                                                     if r['setup_rel'] is not None else '')),
                                      _md('%s %s' % (st.get(r['hold'], r['hold']), fmt_ns(r['hold_rel'])
                                                     if r['hold_rel'] is not None else '')),
                                      _md(by)]))
  return '\n'.join(out) + '\n'


def port_rows( s ):
  an = s.analysis
  out = []
  for row in an.io_rows:
    delays = '; '.join(e.text() for e in row['delays']) or '-'
    removed = '; '.join('%s (removed by %s)' % (e.text(), an.where(e.removed_by)) for e in row['removed'])
    obs = row.get('observed')
    out.append({'port': row['port'], 'dir': row['dir'], 'width': row['width'], 'state': row['state'],
                'delays': delays, 'removed': removed, 'paths': row['paths'],
                'case': row['case'], 'props': dict(row['props']),
                'observed': '%s .. %s' % (fmt_ns(obs[0]), fmt_ns(obs[1])) if obs else ''})
  return out


def ports_text( s ):
  lines = ['ports (input / output delays)', '']
  lines.append('%-12s %-5s %4s  %-14s %-28s %5s  %s' % ('port', 'dir', 'bits', 'state', 'delay @clock', 'paths',
                                                        'other'))
  for r in port_rows(s):
    other = []
    if( r['case'] is not None ):
      other.append('case %s' % r['case'])
    if( r['observed'] ):
      other.append('waveform arrival %s' % r['observed'])
    for k, v in r['props'].items():
      other.append('%s %s' % (k, v))
    if( r['removed'] ):
      other.append('replaced: ' + r['removed'])
    lines.append('%-12s %-5s %4s  %-14s %-28s %5d  %s' % (r['port'], r['dir'], r['width'], r['state'], r['delays'][:28],
                                                          r['paths'], '; '.join(other)))
  return '\n'.join(lines) + '\n'


def check_text( s, rows ):
  lines = []
  for r in rows:
    t = s.fmt_time(r['time']) if r['time'] is not None else '-'
    lines.append('%-7s %-28s %-10s %s' % (r['severity'], r['code'], t, r['message']))
  ne = sum(1 for r in rows if r['severity']=='error')
  nw = sum(1 for r in rows if r['severity']=='warning')
  lines.append('%d error(s), %d warning(s), %d info' % (ne, nw, len(rows) - ne - nw))
  return '\n'.join(lines) + '\n'


def session_json( s ):
  an = s.analysis
  return {
    'summary': s.summary(),
    'clocks': [{k: v for k, v in r.items()} for r in clock_rows(s)],
    'clock_matrix': [{'launch': a, 'capture': b, 'paths': row['paths'], 'status': dict(row['status']),
                      'setup': row['setup'], 'hold': row['hold']} for (a, b), row in an.clock_matrix().items()],
    'paths': [{k: v for k, v in r.items() if k!='timing'} for r in path_rows(s)],
    'disabled_paths': [{'start': an.describe_point(p.start), 'end': an.describe_point(p.end),
                        'case_analysis': [an.where(s.si.cases[c].idx) for c in cs]} for p, cs in an.disabled],
    'ports': port_rows(s),
    'findings': [{k: v for k, v in r.items()} for r in s.all_issues()],
  }
