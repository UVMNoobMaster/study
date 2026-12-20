"""Self-contained interactive HTML report of an SDC session (no external resources)."""

import datetime
import json
import re
from html import escape

from .. import __version__
from ..render.svg import _t, render_schematic_svg, render_timeline_svg
from ..sdc.clocks import edge_times, fmt_ns
from .html import _CSS, _SCH_JS, _UPF_JS, _disp, _upf_section
from .sdc_text import STATUS_JA, STATUS_TEXT, clock_rows, path_rows, port_rows

_SDC_CSS = """
.st-timed{background:#e8f4ea}.st-multicycle{background:#efe6f6}.st-false_path{background:#eceff2;color:#566573}
.st-clock_groups{background:#eceff2;color:#566573}.st-unconstrained{background:#fdecea;color:#a93226}
.st-max_delay,.st-min_delay{background:#e5eef7}
table.mx td{text-align:center;cursor:pointer;min-width:120px}table.mx td.na{cursor:default;color:#bbb}
table.mx td.sel{outline:2px solid #1f5fbf}
.rel{display:none;margin-top:8px}.rel.on{display:block}
.pf button{padding:2px 9px;border:1px solid #c9d3de;background:#fff;border-radius:10px;cursor:pointer;font-size:12px}
.pf button.on{background:#1f3b5b;color:#fff}
tr.hide{display:none}
.nav{cursor:pointer}
.ck{display:inline-block;width:12px;height:12px;border-radius:3px;vertical-align:middle;margin-right:4px}
#sdcguide summary{cursor:pointer;font-size:15px;padding:4px 0}
.guide{max-width:1100px;font-size:13px}.guide h1{font-size:18px}.guide h2{font-size:15px;border-bottom:1px solid #d5dce3;margin-top:18px}
.guide pre{white-space:pre-wrap}
"""

_SDC_JS = r"""
function sdcNav(kind,key){const sid=U.nav[kind+'|'+key]; if(sid===undefined) return;
  upfShow(sid,true); document.getElementById('sdcsec').scrollIntoView({behavior:'smooth'});}
document.querySelectorAll('[data-nav]').forEach(e=>e.addEventListener('dblclick',ev=>{
  const p=e.dataset.nav.split('|'); sdcNav(p[0],p[1]); ev.stopPropagation();}));
function relShow(id){document.querySelectorAll('.rel').forEach(e=>e.classList.toggle('on',e.id===id));
  document.querySelectorAll('table.mx td').forEach(e=>e.classList.toggle('sel',e.dataset.rel===id));}
function pathFilter(st){document.querySelectorAll('.pf button').forEach(b=>b.classList.toggle('on',b.dataset.st===st));
  document.querySelectorAll('#ptab tr[data-st]').forEach(r=>r.classList.toggle('hide',st!=='all'&&!r.dataset.st.split(' ').includes(st)));}
document.querySelectorAll('svg.timeline').forEach(svg=>svg.addEventListener('click',ev=>{
  const r=svg.getBoundingClientRect(); const vb=svg.viewBox.baseVal; const x=(ev.clientX-r.left)*vb.width/r.width;
  const x0=+svg.dataset.x0; if(x<x0) return; const c=svg.querySelector('.cursor');
  c.setAttribute('x1',x); c.setAttribute('x2',x); c.setAttribute('visibility','visible');}));
function tlGo(id,t){const svg=document.getElementById(id); if(!svg) return; const t0=+svg.dataset.t0,t1=+svg.dataset.t1,
  x0=+svg.dataset.x0,pw=+svg.dataset.pw; const x=x0+(t-t0)*pw/Math.max(1,t1-t0); const c=svg.querySelector('.cursor');
  c.setAttribute('x1',x); c.setAttribute('x2',x); c.setAttribute('visibility','visible');
  svg.scrollIntoView({behavior:'smooth',block:'center'});}
pathFilter('all');
"""

L = {
  'ja': {'title': 'SDC Viewer レポート', 'findings': '指摘 (Findings)', 'clocks': 'クロック',
         'rel': 'クロック間の関係 (launch → capture)', 'sch': 'Schematic (SDC の制約を RTL 上に表示)',
         'paths': 'RTL タイミングパスと決定した制約', 'ports': 'ポートの入出力ディレイ', 'stmts': 'SDC の記述: どれが有効か',
         'wave': '波形との比較', 'files': 'SDC ファイル'},
  'en': {'title': 'SDC Viewer report', 'findings': 'Findings', 'clocks': 'Clocks',
         'rel': 'Clock relationships (launch -> capture)', 'sch': 'Schematic (the SDC on the RTL)',
         'paths': 'RTL timing paths and the constraint that decides each', 'ports': 'Port input / output delays',
         'stmts': 'SDC statements: which descriptions are in effect', 'wave': 'Comparison with the waveform',
         'files': 'SDC files'},
}


def _table( headers, rows, cls='', row_attrs=None ):
  out = ['<table class="%s"><tr>%s</tr>' % (cls, ''.join('<th>%s</th>' % escape(h) for h in headers))]
  for i, r in enumerate(rows):
    attrs = row_attrs(i) if row_attrs else ''
    out.append('<tr%s>%s</tr>' % (attrs, ''.join('<td>%s</td>' % c for c in r)))
  out.append('</table>')
  return '\n'.join(out)


def _clock_tip_ja( ck ):
  """Japanese explanation of one row of the ideal clock chart."""
  wf = ' '.join('%g' % v for v in (ck.waveform or []))
  kind = ('仮想クロック (回路のピンに定義されないクロック、点線)' if ck.virtual else
          '生成クロック (create_generated_clock)' if ck.generated else 'クロック (create_clock)')
  return ('%s: %s\n周期 %s、波形 {%s} (立ち上がり / 立ち下がりの時刻)\nSDC の定義から計算した理想波形です'
          % (ck.name, kind, fmt_ns(ck.period), wf))


def _ideal_svg( an, colors, clocks, t0, t1, width=1200, row_h=26, label_w=200, arrows=None, title='' ):
  """Ideal waveforms of some clocks between t0 and t1 (ns), with optional launch -> capture arrows."""
  span = max(t1 - t0, 1e-9)
  pw = width - label_w - 20
  height = 30 + len(clocks) * row_h + (36 if arrows else 10)

  def X( t ):
    return label_w + (t - t0) * pw / span

  out = ["<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 %d %d' width='%d' height='%d'>" % (width, height, width,
                                                                                                 height)]
  out.append("<defs><marker id='ahs' markerWidth='8' markerHeight='8' refX='7' refY='4' orient='auto'>"
             "<path d='M0,0 L8,4 L0,8 z' fill='#1F5FBF'/></marker><marker id='ahh' markerWidth='8' markerHeight='8' "
             "refX='7' refY='4' orient='auto'><path d='M0,0 L8,4 L0,8 z' fill='#D35400'/></marker></defs>")
  out.append("<rect width='%d' height='%d' fill='#fff'/>" % (width, height))
  if( title ):
    out.append(_t(6, 14, title, 11, weight='bold', fill='#1F3B5B',
                  title='SDC のクロックの理想波形 (すべてのクロックで時刻 0 をそろえて表示)'))
  n = 10
  for k in range(n + 1):
    t = t0 + span * k / n
    x = X(t)
    out.append("<line x1='%.1f' y1='20' x2='%.1f' y2='%d' stroke='#f0f0f0'/>" % (x, x, height - 6))
    out.append(_t(x, height - 4 if not arrows else 18, fmt_ns(t), 8.5, 'middle', fill='#777'))
  rows = {}
  y = 26
  for ck in clocks:
    color = colors.get(ck.name, ('#1E8E3E', ''))[0]
    out.append(_t(8, y + row_h / 2.0 + 4, '%s (%s)' % (ck.name, fmt_ns(ck.period)), 10, fill=color, weight='bold',
                  title=_clock_tip_ja(ck)))
    hi = y + 4
    lo = y + row_h - 6
    pts = []
    level = None
    edges = edge_times(ck, t0 - ck.period, t1 + ck.period)
    for t, typ in edges:
      if( t<=t0 ):
        level = 1 if typ=='rise' else 0
    if( level is None ):
      level = 0
    x_prev = X(t0)
    for t, typ in edges:
      if( t<=t0 or t>=t1 ):
        continue
      x = X(t)
      yy = hi if level else lo
      pts.append('%.1f,%.1f %.1f,%.1f' % (x_prev, yy, x, yy))
      level = 1 if typ=='rise' else 0
      pts.append('%.1f,%.1f' % (x, hi if level else lo))
      x_prev = x
    pts.append('%.1f,%.1f %.1f,%.1f' % (x_prev, hi if level else lo, X(t1), hi if level else lo))
    dash = " stroke-dasharray='4 2'" if ck.virtual else ''
    out.append("<polyline points='%s' fill='none' stroke='%s' stroke-width='1.6'%s/>" % (' '.join(pts), color, dash))
    rows[ck.name] = (hi, lo)
    y += row_h
  for a in arrows or []:
    ya = rows.get(a['from'])
    yb = rows.get(a['to'])
    if( ya is None or yb is None ):
      continue
    color = '#1F5FBF' if a['kind']=='setup' else '#D35400'
    xa, xb = X(a['t0']), X(a['t1'])
    y0 = (ya[0] + ya[1]) / 2.0
    y1 = (yb[0] + yb[1]) / 2.0
    dash = " stroke-dasharray='5 3'" if a['kind']=='hold' else ''
    out.append("<line x1='%.1f' y1='%.1f' x2='%.1f' y2='%.1f' stroke='%s' stroke-width='1.8'%s marker-end='url(#%s)'/>"
               % (xa, y0, xb, y1, color, dash, 'ahs' if a['kind']=='setup' else 'ahh'))
    for x in (xa, xb):
      out.append("<line x1='%.1f' y1='22' x2='%.1f' y2='%d' stroke='%s' stroke-width='0.7' stroke-dasharray='2 2'/>"
                 % (x, x, y, color))
    ly = y + (12 if a['kind']=='setup' else 26)
    out.append(_t((xa + xb) / 2.0, ly, a['label'], 10, 'middle', 'bold', color))
  out.append('</svg>')
  return '\n'.join(out)


def _rel_svg( an, colors, pt ):
  si = an.si
  lck = si.clock(pt.lclk)
  cck = si.clock(pt.cclk)
  rel = pt.rel
  if( lck is None or cck is None or rel is None ):
    return ''
  ts = [rel['launch'], rel['capture'], rel['hold_launch'], rel['hold_capture']]
  t0 = min(ts) - max(lck.period, cck.period) * 0.5
  t1 = max(ts) + max(lck.period, cck.period) * 0.5
  arrows = an.arrows(pt, 0)
  for a in arrows:
    a['t0'] = an.t2ns(a['t0'])
    a['t1'] = an.t2ns(a['t1'])
    a['from'] = a['from'].split(':', 1)[1]
    a['to'] = a['to'].split(':', 1)[1]
  clocks = [lck] if lck is cck else [lck, cck]
  title = '%s (%s edge) -> %s (%s edge): %s / %s' % (pt.lclk, pt.ledge, pt.cclk, pt.cedge, pt.setup.detail,
                                                     pt.hold.detail)
  return _ideal_svg(an, colors, clocks, t0, t1, 1100, 30, 190, arrows, title)


def build_sdc_report( session, lang='ja', title=None ):
  si = session.si
  an = session.analysis
  colors = session.colors
  fmt = session.fmt_time
  T = L[lang]
  title = title or '%s - %s' % (T['title'], session.design.top.module if session.design is not None else
                                ', '.join(f.split('/')[-1] for f in session.cfg.sdc))
  parts = ['<!DOCTYPE html><html lang="%s"><head><meta charset="utf-8"><title>%s</title><style>%s%s</style></head><body>'
           % (lang, escape(title), _CSS, _SDC_CSS)]
  parts.append('<header><h1>%s</h1><pre>%s</pre><pre>generated %s by SDC Viewer (sdcview, intentview %s)</pre></header>'
               '<main>' % (escape(title), escape(session.summary()), datetime.datetime.now().strftime('%Y-%m-%d %H:%M'),
                           __version__))
  # findings
  issues = session.all_issues()
  rows = []
  for r in issues:
    t = r['time']
    tcell = '<a onclick="tlGo(\'wavetl\',%d)">%s</a>' % (t, escape(fmt(t))) if t is not None else '-'
    rows.append([tcell, escape(r['severity']), escape(r['code']), escape(r['message'])])
  parts.append('<section><h2>%s (%d)</h2>%s</section>' % (T['findings'], len(issues), _table(
    ['time', 'severity', 'code', 'message'], rows or [['-', '', '', 'none']],
    row_attrs=lambda i: ' class="%s"' % {'error': 'err', 'warning': 'warn'}.get(issues[i]['severity'], 'info')
    if issues else '')))
  # clocks
  crows = []
  for r in clock_rows(session):
    color = colors.get(r['name'], ('#888', ''))[0]
    extra = []
    if( r['uncertainty'] ):
      extra.append('uncertainty ' + ', '.join('%s %s' % (k, fmt_ns(v)) for k, v in r['uncertainty'].items()))
    if( r['latency'] ):
      extra.append('latency ' + ', '.join('%s %s' % (k, fmt_ns(v)) for k, v in r['latency'].items()))
    if( r['transition'] is not None ):
      extra.append('transition %s' % fmt_ns(r['transition']))
    nav = '<a class="nav" onclick="sdcNav(\'clock\',\'%s\')">%s</a>' % (escape(r['name']), escape(r['where']))
    crows.append(['<span class="ck" style="background:%s"></span><b>%s</b>' % (color, escape(r['name'])),
                  escape(r['kind']), fmt_ns(r['period']), '{%s}' % ' '.join('%g' % w for w in r['waveform']),
                  escape(r['sources']), str(r['registers']), escape('; '.join(extra)) or '-',
                  escape(r['measured']) or '-', nav])
  clocks = [c for c in si.live_clocks() if c.period]
  win = an.window_ns()
  parts.append('<section><h2>%s</h2>%s<div class="scroll" style="margin-top:8px">%s</div></section>' % (
    T['clocks'], _table(['clock', 'kind', 'period', 'waveform', 'source', 'registers', 'uncertainty / latency',
                         'waveform measured', 'defined at'], crows),
    _ideal_svg(an, colors, clocks, 0, win, 1300, 26, 200, None, 'ideal waveforms (SDC time origin)') if clocks else ''))
  # relationships
  mx = an.clock_matrix()
  names = [c.name for c in si.live_clocks()]
  rel_divs = []
  head = ['launch \\ capture'] + names
  mrows = []
  k = 0
  for a in names:
    cells = ['<b>%s</b>' % escape(a)]
    for b in names:
      row = mx.get((a, b))
      if( row is None ):
        cells.append('<span style="color:#ccc">-</span>')
        continue
      st = ' '.join('<span class="chip st-%s">%s %d</span>' % (s, escape((STATUS_JA if lang=='ja' else STATUS_TEXT).get(s, s)), n)
                    for s, n in row['status'].items())
      rid = 'rel%d' % k
      k += 1
      rel_txt = ''
      if( row['setup'] is not None ):
        rel_txt = '<br><small>setup %s / hold %s</small>' % (fmt_ns(row['setup']), fmt_ns(row['hold']))
      cells.append('<div data-rel="%s" onclick="relShow(\'%s\')" style="cursor:pointer">%s%s</div>' % (rid, rid, st, rel_txt))
      pts = [pt for pt in row['timings'] if pt.rel is not None and pt.setup.status in ('timed', 'multicycle')]
      if( pts ):
        pt = min(pts, key=lambda x: x.setup.rel if x.setup.rel is not None else 1e9)
        rel_divs.append('<div class="rel" id="%s"><p>%s -&gt; %s: %s -&gt; %s</p>%s</div>' % (
          rid, escape(a), escape(b), escape(an.describe_point(pt.path.start)), escape(an.describe_point(pt.path.end)),
          _rel_svg(an, colors, pt)))
      else:
        why = ', '.join(sorted(set(pt.setup.detail for pt in row['timings'])))
        rel_divs.append('<div class="rel" id="%s"><p>%s -&gt; %s: %s</p></div>' % (rid, escape(a), escape(b), escape(why)))
    mrows.append(cells)
  parts.append('<section><h2>%s</h2><p style="font-size:12px">%s</p>%s%s</section>' % (
    T['rel'], 'セルをクリックすると、その組の最も厳しいパスの launch / capture エッジと setup / hold の関係を矢印で表示します。'
    if lang=='ja' else 'Click a cell for the launch / capture edges and the setup / hold relationship of its tightest path.',
    _table(head, mrows, 'mx'), ''.join(rel_divs)))
  # waveform comparison
  if( session.wave is not None ):
    tl = render_timeline_svg(an, lambda t, d=3: fmt(t, d), width=1400).replace("class='timeline'",
                                                                               "class='timeline' id='wavetl'", 1)
    zoom = ''
    dyn = [f for f in an.findings if f.start is not None]
    if( dyn ):
      f = dyn[0]
      w = an.ns2t(max(c.period for c in clocks) * 4) if clocks else 100000
      z0 = max(0, f.start - w // 3)
      zoom = '<h3 style="font-size:13px">%s: %s</h3><div class="scroll">%s</div>' % (
        escape(f.code), escape(fmt(f.start)), render_timeline_svg(an, lambda t, d=3: fmt(t, d), 1400, t0=z0,
                                                                  t1=min(an.end_time, z0 + w)))
    parts.append('<section><h2>%s</h2><p style="font-size:12px">%s</p><div class="scroll">%s</div>%s</section>' % (
      T['wave'], escape(_disp(session.cfg.wave)), tl, zoom))
  # schematic
  views = []
  if( session.design is not None ):
    for path in session.scope_paths():
      node = session.design.find(path)
      views.append(('%s%s' % (node.module, ' [%s]' % path if path else ''), session.scope_geometry(path)))
  if( views ):
    legend = ''.join('<span><span class="ck" style="background:%s"></span>%s</span>' % (colors[c.name][0], escape(c.name))
                     for c in si.live_clocks() if c.name in colors)
    parts.append('<section><h2>%s</h2><div class="legend">%s<span>CLK / GEN = clock source</span>'
                 '<span>IN / OUT = I/O delay (colour of its clock)</span><span>=0 / =1 = case analysis</span>'
                 '<span>FP / MCn / MAX = exception</span><span>CDC grey = crossing cut, red = still timed</span>'
                 '<span>! = unconstrained</span><span>double-click a tag / badge: its SDC statement</span></div>'
                 '<div class="tabs">' % (T['sch'], legend))
    for i, (name, _) in enumerate(views):
      parts.append('<button onclick="showView(%d)">%s</button>' % (i, escape(name)))
    parts.append('</div><div class="schbar"><b>Zoom</b>'
                 '<button onclick="schZoom(1/SCH.step)">&minus;</button><span class="zp" id="schzp">100%</span>'
                 '<button onclick="schZoom(SCH.step)">+</button><button onclick="schFit()">Fit</button>'
                 '<button onclick="schFitWidth()">Fit width</button><button onclick="schSet(1)">100%</button>'
                 '<label><input type="checkbox" id="schauto" checked onchange="schAutoChanged()">Auto height</label>'
                 '<span class="hint">Ctrl+wheel: zoom &middot; drag: pan &middot; keys + / - / 0</span></div>')
    for name, geo in views:
      svg = render_schematic_svg(geo, colors, None, None, False, hints='html')
      vb = re.search(r"viewBox='0 0 ([0-9.]+) ([0-9.]+)'", svg)
      parts.append('<div class="view"><div class="schvp" data-w="%s" data-h="%s">%s</div></div>' % (vb.group(1),
                                                                                                    vb.group(2), svg))
    parts.append('</section>')
  # paths
  prs = path_rows(session)
  stt = STATUS_JA if lang=='ja' else STATUS_TEXT
  counts = {}
  for r in prs:
    for c in set((r['setup'], r['hold'])):
      counts[c] = counts.get(c, 0) + 1
  chips = ['<button data-st="all" onclick="pathFilter(\'all\')">all %d</button>' % len(prs)]
  for st, n in sorted(counts.items(), key=lambda x: list(STATUS_TEXT).index(x[0]) if x[0] in STATUS_TEXT else 99):
    chips.append('<button data-st="%s" onclick="pathFilter(\'%s\')">%s %d</button>' % (st, st, escape(stt.get(st, st)), n))
  prow = []
  for r in prs:
    by = r['setup_by'] or r['hold_by']
    prow.append('<tr data-st="%s %s"><td>%s</td><td>%s</td><td>%s &rarr; %s%s</td><td class="st-%s">%s</td>'
                '<td class="st-%s">%s</td><td>%s</td></tr>'
                % (r['setup'], r['hold'], escape(r['start']), escape(r['end']), escape(r['launch'] or '-'),
                   escape(r['capture'] or '-'), ' <small>(recovery)</small>' if r['check']=='async' else '',
                   r['setup'], escape(r['setup_detail']), r['hold'], escape(r['hold_detail']), escape(by) or '-'))
  dis = ''
  if( an.disabled ):
    dis = '<p style="font-size:12px"><b>%s</b>: %s</p>' % (
      'case analysis で無効になったパス' if lang=='ja' else 'disabled by case analysis',
      '; '.join(escape('%s -> %s' % (an.describe_point(p.start), an.describe_point(p.end))) for p, _ in an.disabled))
  parts.append('<section><h2>%s (%d)</h2><div class="pf" style="margin-bottom:6px">%s</div><div class="scroll">'
               '<table id="ptab"><tr><th>start</th><th>end</th><th>launch &rarr; capture</th><th>setup</th><th>hold</th>'
               '<th>decided by</th></tr>%s</table></div>%s</section>'
               % (T['paths'], len(prs), ''.join(chips), ''.join(prow), dis))
  # ports
  orows = []
  for r in port_rows(session):
    other = []
    if( r['case'] is not None ):
      other.append('case %s' % r['case'])
    if( r['observed'] ):
      other.append('waveform arrival %s' % r['observed'])
    other.extend('%s %s' % kv for kv in r['props'].items())
    if( r['removed'] ):
      other.append('replaced: %s' % r['removed'])
    cls = {'unconstrained': 'st-unconstrained', 'cut': 'st-false_path', 'constant': 'st-false_path'}.get(r['state'], '')
    orows.append([escape(r['port']), escape(r['dir']), str(r['width']), '<span class="chip %s">%s</span>' % (cls, r['state']),
                  escape(r['delays']), str(r['paths']), escape('; '.join(other)) or '-'])
  parts.append('<section><h2>%s</h2>%s</section>' % (T['ports'], _table(
    ['port', 'dir', 'bits', 'state', 'delay @clock', 'paths', 'other'], orows)))
  # statements
  hint = ('<b>記述をクリック</b>すると、有効 / 上書き / 効果なし / 未実行の理由を表示します。<br><br>'
          '優先度: set_clock_groups &gt; set_false_path &gt; set_max_delay / set_min_delay &gt; set_multicycle_path。'
          '同じ種類では -from オブジェクト &gt; -to オブジェクト &gt; -through &gt; -from クロック &gt; -to クロック、'
          '同等なら後の記述。Schematic のタグ / バッジのダブルクリックでも開きます。') if lang=='ja' else (
          '<b>マウスを合わせると</b>、その記述の意味と状態の理由を日本語で表示します。<br>'
          '<b>Click a statement</b> to see why it is (not) in effect.<br><br>Precedence: set_clock_groups &gt; '
          'set_false_path &gt; set_max_delay / set_min_delay &gt; set_multicycle_path; within a type -from object &gt; '
          '-to object &gt; -through &gt; -from clock &gt; -to clock, then the later one. Double-click a tag / badge '
          'in the schematic to open its statement.')
  sec, data = _upf_section(session, session.effect(), T['stmts'], ports=False, hint=hint, timed=False, sec_id='sdcsec')
  parts.append(sec)
  from ..ja.sdc_guide import guide_html
  parts.append('<section id="sdcguide"><details><summary><b>SDC の設定値の決め方</b> (クリックで開く)</summary>'
               '<div class="guide">%s</div></details></section>' % guide_html(html=True))
  parts.append('<section><h2>%s</h2><ol>%s</ol><p style="font-size:12px">engine: %s%s</p></section>' % (
    T['files'], ''.join('<li><code>%s</code></li>' % escape(_disp(f)) for f in session.cfg.sdc), escape(si.backend),
    ('; Tcl variables: ' + ', '.join('%s=%s' % kv for kv in session.cfg.sdc_vars.items())) if session.cfg.sdc_vars else ''))
  parts.append('</main><script type="application/json" id="upfeff">%s</script><script>%s%s%s</script></body></html>'
               % (json.dumps(data).replace('</', '<\\/'), _SCH_JS, _UPF_JS, _SDC_JS))
  return '\n'.join(parts)


def write_sdc_report( session, path, lang='ja', title=None ):
  with open(path, 'w', encoding='utf-8') as fh:
    fh.write(build_sdc_report(session, lang, title))
  return path
