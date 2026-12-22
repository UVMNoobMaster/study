"""Schematic of one hierarchy level with the SDC on it.

* wires that carry an SDC clock get the colour of that clock (tooltip: the
  clocks); nets named like a clock that no SDC clock reaches are grey
* the halo / subtitle of a module: the clocks of the registers inside it
* tags on ports and pins: CLK / GEN (clock source), IN / OUT (input / output
  delay, coloured like its clock), =0 / =1 (case analysis), FP / MCn / MAX
  (exception through-points), CDC (data from another clock source: grey =
  cut by clock groups / false path, red = still timed), ! (unconstrained I/O)
* badges on modules: GEN, MCP / FP / MAX (exception end points inside), CDC,
  CASE (logic disabled by case analysis)
Double-clicking a tag or badge opens the SDC statement behind it.
"""

from collections import Counter, OrderedDict

from ..ja.reasons import _clock_desc, _io_value
from ..render.style import lighten
from ..schematic.build import ScopeView
from .clocks import fmt_ns
from .objects import base_and_bit, untag

CLOCK_PALETTE = ['#1E8E3E', '#D35400', '#8E44AD', '#16A085', '#B7950B', '#C0392B', '#AF601A', '#6C3483',
                 '#117864', '#7D6608']
NO_CLOCK = '#9AA0A6'
CUT = '#7F8C8D'
BAD = '#C0392B'


def clock_colors( clocks ):
  """clock name -> (stroke, halo fill)."""
  out = {}
  for i, ck in enumerate(clocks):
    base = CLOCK_PALETTE[i % len(CLOCK_PALETTE)]
    if( ck.virtual ):
      base = '#7B7D7D'
    out[ck.name] = (base, lighten(base, 0.82))
  return out


class SdcBadge:

  def __init__( self, kind, name, detail, nav, fill='#FFF2CC', stroke='#7F6000', tip_ja=None ):
    self.kind = kind
    self.name = name
    self.detail = detail
    self.nav = nav
    self.fill = fill
    self.stroke = stroke
    self.tip_ja = tip_ja


class SdcTag:

  kind = 'TAG'

  def __init__( self, label, color, tip, nav=None, placement='inside', fill=None, dashed=False, tip_ja=None ):
    self.label = label
    self.color = color
    self.fill = fill or lighten(color, 0.85)
    self.tip = tip
    self.tip_ja = tip_ja
    self.nav = nav
    self.placement = placement
    self.dashed = dashed


class SdcPlan:
  """Duck-typed 'plan' for ScopeView: clocks instead of power domains, SDC tags instead of cells."""

  def __init__( self, an, colors ):
    self.an = an
    self.colors = colors
    self.domain_of = {}
    self.inst_clocks = {}
    self.badges = {}
    self._tags = {}
    self._launch_cache = {}
    self._build()

  def cells_at( self, path, port ):
    return self._tags.get((path, port), [])

  def tag( self, path, port, t ):
    lst = self._tags.setdefault((path, port), [])
    if( all(x.label!=t.label for x in lst) ):
      lst.append(t)

  def badge( self, path, b ):
    lst = self.badges.setdefault(path, [])
    if( all(x.kind!=b.kind for x in lst) and len(lst)<4 ):
      lst.append(b)

  def color( self, clock ):
    return self.colors.get(clock, (NO_CLOCK, '#F2F2F2'))[0]

  def _ancestors( self, path ):
    parts = path.split('/')
    for k in range(len(parts), 0, -1):
      yield '/'.join(parts[:k])
    yield ''

  def _build( self ):
    an = self.an
    si = an.si
    counts = {}
    for key, cl in an.reg_clocks.items():
      inst = an.graph.regs[key].inst
      for a in self._ancestors(inst):
        c = counts.setdefault(a, Counter())
        for ck in cl:
          c[ck] += 1
    for path, c in counts.items():
      self.inst_clocks[path] = [k for k, _ in c.most_common()]
      if( c ):
        self.domain_of[path] = c.most_common(1)[0][0]
    for ck in si.live_clocks():
      for s in ck.sources:
        k, n = untag(s)
        base, _ = base_and_bit(n)
        tip = '%s %s: %s, period %s%s' % ('create_generated_clock' if ck.generated else 'create_clock', ck.name,
                                          ck.describe(), fmt_ns(ck.period), '' if s not in ck.lost_sources else
                                          ' (replaced here by a later clock)')
        label = 'GEN' if ck.generated else 'CLK'
        ja = self._clock_tip_ja(ck, s, base)
        if( k=='port' ):
          self.tag('', base, SdcTag(label, self.color(ck.name), tip, ('clock', ck.name), tip_ja=ja))
        elif( k=='pin' and '/' in base ):
          inst, port = base.rsplit('/', 1)
          self.tag(inst, port, SdcTag(label, self.color(ck.name), tip, ('clock', ck.name), tip_ja=ja))
          bja = ('%s: この中に%s %s の出る点 (%s) があります\n周期 %s%s\nダブルクリック: SDC の記述へ'
                 % (label, 'generated clock' if ck.generated else 'クロック', ck.name, base, fmt_ns(ck.period),
                    '、%s' % _clock_desc(ck.describe()) if ck.generated else ''))
          self.badge(inst, SdcBadge(label, ck.name, {'clock': ck.name, 'period': fmt_ns(ck.period), 'source': base},
                                    ('clock', ck.name), lighten(self.color(ck.name), 0.7), self.color(ck.name), bja))
    for row in an.io_rows:
      p = row['port']
      if( row['case'] is not None ):
        ca = [c for c in si.cases if any(base_and_bit(untag(o)[1])[0]==p for o in c.objects)]
        self.tag('', p, SdcTag('=%s' % row['case'], '#8E5A00', 'set_case_analysis %s %s (constant in timing)'
                               % (row['case'], p), ('case', str(si.cases.index(ca[-1]))) if ca else None,
                               tip_ja='=%s: case analysis (set_case_analysis)\n%s を定数 %s として扱います (モードの固定)。\n'
                                      'この値のために通らなくなったパスはタイミング解析しません。\n'
                                      'ダブルクリック: SDC の記述へ' % (row['case'], p, row['case'])))
      for e in row['delays']:
        lab = 'IN' if e.kind=='input' else 'OUT'
        tip = '%s_delay %s on %s' % ('set_input' if e.kind=='input' else 'set_output', e.text(), p)
        self.tag('', p, SdcTag(lab, self.color(e.clock) if e.clock else NO_CLOCK, tip, ('io', p),
                               tip_ja=self._io_tip_ja(e, p)))
      if( row['state']=='unconstrained' ):
        what = 'set_input_delay' if row['kind']!='output' else 'set_output_delay'
        self.tag('', p, SdcTag('!', BAD, '%s %s has timed paths but no %s' % (row['kind'], p, what), None,
                               fill='#FDEDEC',
                               tip_ja='!: 制約なし\n%s %s にはタイミングパスがあるのに %s がありません。\n'
                                      'このポートのパスはタイミング解析されません (%s を書くか、false path にします)。'
                                      % ('出力' if row['kind']=='output' else '入力', p, what, what)))
    self._exception_tags()
    self._cdc()
    self._case_badges()

  # ----- Japanese tooltips -----------------------------------------------------------------------------
  def _clock_tip_ja( self, ck, src, base ):
    lines = ['%s: %s %s のソース (%s)' % ('GEN' if ck.generated else 'CLK', 'generated clock' if ck.generated else 'クロック',
                                         ck.name, 'create_generated_clock' if ck.generated else 'create_clock'),
             '%s、周期 %s、波形 {%s}' % (_clock_desc(ck.describe()), fmt_ns(ck.period),
                                       ' '.join('%g' % w for w in ck.waveform))]
    regs = self.an.clock_regs.get(ck.name, [])
    lines.append('ここから先の %d 個のレジスタが %s で動きます (配線の色 = このクロックの色)' % (len(regs), ck.name))
    if( src in ck.lost_sources ):
      lines.append('ただし、このソースはあとのクロック定義に取られています (-add が無い)')
    lines.append('ダブルクリック: SDC の記述へ')
    return '\n'.join(lines)

  def _io_tip_ja( self, e, port ):
    val = _io_value(e.text())
    ck = self.an.si.clock(e.clock) if e.clock else None
    virt = ' (仮想クロック)' if ck is not None and ck.virtual else ''
    if( e.kind=='input' ):
      lines = ['IN: 入力ディレイ (set_input_delay) %s%s' % (val, virt),
               '外部の回路から %s のエッジのあと、この時間でデータが届く前提で' % (e.clock or '?'),
               '%s から中のレジスタまでのパスをタイミング解析します。' % port]
    else:
      lines = ['OUT: 出力ディレイ (set_output_delay) %s%s' % (val, virt),
               '外部の回路が %s のエッジのこの時間前までにデータを必要とする前提で' % (e.clock or '?'),
               '中のレジスタから %s までのパスをタイミング解析します。' % port]
    lines.append('色 = 基準のクロックの色')
    lines.append('ダブルクリック: SDC の記述へ')
    return '\n'.join(lines)

  def _exc_tip_ja( self, ex, label, eff ):
    an = self.an
    what = {'false_path': 'フォルスパス: このパスはタイミング解析しません',
            'multicycle': 'マルチサイクル: このパスは %s サイクルかけてよい' % ('%g' % ex.value if ex.value is not None else '?'),
            'max_delay': '最大遅延: このパスの遅延の上限を %s ns に直接指定' % ('%g' % (ex.value or 0)),
            'min_delay': '最小遅延: このパスの遅延の下限を %s ns に直接指定' % ('%g' % (ex.value or 0))}[ex.kind]
    lines = ['%s: %s (%s)' % (label, what, an.where(ex.idx)),
             'この記述が決めている検査 %d 件、ほかの記述に取られた検査 %d 件' % (len(eff['won']), len(eff['lost']))]
    if( not eff['won'] ):
      lines.append('点線 = この記述はほかの記述に上書きされて効いていません')
    lines.append('ダブルクリック: SDC の記述へ')
    return '\n'.join(lines)

  def _exception_tags( self ):
    an = self.an
    si = an.si
    for i, ex in enumerate(si.exceptions):
      res = an.exc_res[i] if i<len(an.exc_res) else None
      if( res is None ):
        continue
      label = {'false_path': 'FP', 'multicycle': 'MC%d' % int(ex.value or 0), 'max_delay': 'MAX',
               'min_delay': 'MIN'}[ex.kind]
      eff = an.exc_effect[i]
      color = '#6C3483' if ex.kind=='multicycle' else ('#566573' if ex.kind=='false_path' else '#1A5276')
      if( not eff['won'] ):
        color = CUT
      tip = '%s (%s): decides %d path check(s), overridden on %d' % (ex.label(), an.where(ex.idx), len(eff['won']),
                                                                    len(eff['lost']))
      ja = self._exc_tip_ja(ex, label, eff)
      for side in ('froms', 'tos'):
        for o in getattr(ex, side):
          k, n = untag(o)
          base, _ = base_and_bit(n)
          if( k=='port' ):
            self.tag('', base, SdcTag(label, color, tip, ('exception', str(i)), dashed=not eff['won'], tip_ja=ja))
          elif( k=='cell' ):
            d = an.db.info('cell', base) or {}
            inst = d.get('reg') and an.graph.regs[d['reg']].inst
            inst = inst if inst is not None and d.get('reg') else (base if d.get('hier') else None)
            if( inst is not None ):
              kind = 'MCP' if ex.kind=='multicycle' else label
              for a in self._ancestors(inst):
                if( a ):
                  self.badge(a, SdcBadge(kind, ex.label(), {'statement': an.where(ex.idx), 'decides': len(eff['won'])},
                                         ('exception', str(i)), lighten(color, 0.75), color,
                                         '%s: この中に %s (%s) の始点 / 終点のレジスタがあります\n%s'
                                         % (kind, ex.label(), an.where(ex.idx), ja.split('\n', 1)[1])))
      for lst in ex.throughs:
        for o in lst:
          k, n = untag(o)
          base, _ = base_and_bit(n)
          if( k=='pin' and '/' in base ):
            inst, port = base.rsplit('/', 1)
            self.tag(inst, port, SdcTag(label, color, tip, ('exception', str(i)), dashed=not eff['won'], tip_ja=ja))

  def _cdc( self ):
    an = self.an
    si = an.si
    done = 0
    bwd_cache = {}
    fwd_cache = {}
    for pt in an.timings:
      if( done>3000 ):
        break
      if( not pt.lclk or not pt.cclk or pt.lclk==pt.cclk ):
        continue
      lc = si.clock(pt.lclk)
      cc = si.clock(pt.cclk)
      if( lc is None or cc is None or lc.virtual or cc.virtual ):
        continue
      if( an.clock_root.get(pt.lclk)==an.clock_root.get(pt.cclk) ):
        continue
      done += 1
      st = pt.setup.status
      cut = st in ('clock_groups', 'false_path', 'max_delay')
      color = CUT if cut else BAD
      if( st=='clock_groups' ):
        nav = ('group', str(pt.setup.by[1]))
      elif( pt.setup.by and pt.setup.by[0]=='exception' ):
        nav = ('exception', str(pt.setup.by[1]))
      else:
        nav = None
      why = pt.setup.detail or st
      tip = 'clock crossing %s -> %s: %s -> %s (%s)' % (pt.lclk, pt.cclk, an.describe_point(pt.path.start),
                                                       an.describe_point(pt.path.end), why)
      how = {'clock_groups': 'クロックグループで切られている (タイミング解析しない)',
             'false_path': 'false path で切られている (タイミング解析しない)',
             'max_delay': '最大遅延 (set_max_delay) で制約されている'}.get(st, 'まだタイミング解析される (同期化回路と制約を確認)')
      by = ''
      try:
        if( st=='clock_groups' ):
          g = an.si.groups[int(pt.setup.by[1])]
          by = '\n決めている記述: set_clock_groups %s (%s)' % (g.name, an.where(g.idx))
        elif( nav and nav[0]=='exception' ):
          ex = an.si.exceptions[int(pt.setup.by[1])]
          by = '\n決めている記述: %s (%s)' % (ex.label(), an.where(ex.idx))
      except (AttributeError, IndexError, TypeError, ValueError):
        by = ''
      cdc_body = ('%s → %s\n扱い: %s%s' % (an.describe_point(pt.path.start), an.describe_point(pt.path.end), how, by))
      tip_ja = ('CDC: クロック乗り換え %s → %s\n%s\n色: 灰色 = 切られている、赤 = タイミング解析される%s'
                % (pt.lclk, pt.cclk, cdc_body, '\nダブルクリック: その記述へ' if nav else ''))
      p = pt.path
      if( p.start not in fwd_cache ):
        fwd_cache[p.start] = an._fwd(p.start)[0]
      key = (p.end, p.check)
      if( key not in bwd_cache ):
        seeds = an.reg_fanin.get(p.end, set()) if p.end_kind=='reg' else an.fanin.get(p.end, set())
        if( p.check=='async' ):
          seeds = an.graph.async_fanin(p.end)
        bwd_cache[key] = self._bwd(seeds)
      route = fwd_cache[p.start] & bwd_cache[key]
      for node in route:
        d = an.db.info('pin', node) or {}
        if( d.get('cls')=='hier' and d.get('direction') in ('in', '?') ):
          inst, port = node.rsplit('/', 1)
          old = [t for t in self._tags.get((inst, port), []) if t.label=='CDC']
          if( old and old[0].color==BAD ):
            continue
          if( old ):
            self._tags[(inst, port)].remove(old[0])
          self.tag(inst, port, SdcTag('CDC', color, tip, nav, fill='#FDEDEC' if not cut else None, tip_ja=tip_ja))
      inst = an.graph.regs[p.end].inst if p.end_kind=='reg' else ''
      if( inst ):
        cur = [b for b in self.badges.get(inst, []) if b.kind=='CDC']
        if( cur and cur[0].stroke==BAD ):
          continue
        if( cur ):
          self.badges[inst].remove(cur[0])
        self.badge(inst, SdcBadge('CDC', '%s->%s' % (pt.lclk, pt.cclk), {'crossing': '%s -> %s' % (pt.lclk, pt.cclk),
                                                                        'treated as': why}, nav or ('clock', pt.cclk),
                                  '#FDEDEC' if not cut else '#EAECEE', color,
                                  'CDC: この中のレジスタに、別のクロック (%s → %s) から来るデータがあります\n%s\n'
                                  'ダブルクリック: SDC の記述へ' % (pt.lclk, pt.cclk, cdc_body)))

  def _bwd( self, seeds ):
    an = self.an
    seen = set()
    work = list(seeds)
    while( work ):
      n = work.pop()
      if( n in seen ):
        continue
      seen.add(n)
      if( n in an.graph.regs ):
        continue
      for f in an.fanin.get(n, ()):
        if( f not in seen ):
          work.append(f)
    return seen

  def _case_badges( self ):
    an = self.an
    by_inst = OrderedDict()
    for p, cases in an.disabled:
      inst = an.graph.regs[p.end].inst if p.end_kind=='reg' else ''
      if( inst ):
        by_inst.setdefault(inst, []).append((p, cases))
    for inst, items in by_inst.items():
      cases = sorted(set(c for _, cs in items for c in cs))
      nav = ('case', str(cases[0])) if cases else None
      self.badge(inst, SdcBadge('CASE', 'case analysis', {'disabled paths': len(items),
                                                          'e.g.': '%s -> %s' % (an.describe_point(items[0][0].start),
                                                                                an.describe_point(items[0][0].end))},
                                nav, '#FCF3CF', '#8E5A00',
                                'CASE: case analysis (定数) のために、この中のレジスタへのパスが %d 本\n'
                                'タイミング解析されていません (そのモードでは存在しないパス)。\n例: %s → %s\n'
                                'ダブルクリック: set_case_analysis の記述へ'
                                % (len(items), an.describe_point(items[0][0].start), an.describe_point(items[0][0].end))))

  # ----- wires ------------------------------------------------------------------------------------------
  def launch_clocks( self, node ):
    if( node in self._launch_cache ):
      return self._launch_cache[node]
    an = self.an
    starts = an._starts([node], an.fanin)
    out = set()
    for s in starts:
      if( s in an.graph.regs ):
        out.update(an.reg_clocks.get(s, []))
      else:
        for e in an.io_for(s, 'input'):
          if( e.clock ):
            out.add(e.clock)
    self._launch_cache[node] = out
    return out


class SdcScopeView( ScopeView ):

  def __init__( self, design, plan, scope_path, bundle=True, expansion=None, nested=False, level=0 ):
    super().__init__(design, plan, scope_path, None, None, bundle, expansion, nested, level)
    self._annotate()

  def _nested_view( self, path ):
    return SdcScopeView(self.design, self.plan, path, self.bundle, self.expansion, True, self.level + 1)

  def _dom_label( self, path ):
    clocks = self.plan.inst_clocks.get(path, [])
    main = self.plan.domain_of.get(path, '')
    label = ', '.join(clocks[:3]) + (' +%d' % (len(clocks) - 3) if len(clocks)>3 else '')
    return main, label

  def _annotate( self ):
    plan = self.plan
    an = plan.an
    sp = self.scope.path
    for net in self.nets:
      names = net.meta.get('nets') or []
      clocks = set()
      launch = set()
      const = None
      for n in names:
        node = (sp + '/' + n) if sp else n
        clocks.update(an.node_clocks.get(node, ()))
        if( node in an.consts ):
          const = an.consts[node][0]
        elif( not an.node_clocks.get(node) ):
          launch.update(plan.launch_clocks(node))
      tips = []
      ja = []
      if( clocks ):
        cl = sorted(clocks, key=lambda c: list(plan.colors).index(c) if c in plan.colors else 99)
        net.kind = 'clock'
        net.meta['color'] = plan.color(cl[0])
        net.meta['clocks'] = cl
        tips.append('SDC clock%s: %s' % ('s' if len(cl)>1 else '', ', '.join(cl)))
        ja.append('SDC のクロック %s が通る配線 (色 = クロックの色)'
                  % ', '.join('%s (%s)' % (c, fmt_ns(an.si.clock(c).period)) if an.si.clock(c) else c for c in cl))
      elif( net.kind=='clock' ):
        net.meta['color'] = NO_CLOCK
        tips.append('named like a clock, but no SDC clock reaches it')
        ja.append('クロックらしい名前ですが、SDC のクロックは届いていません (灰色)')
      if( const is not None ):
        tips.append('constant %s (case analysis / tie-off)' % const)
        ja.append('定数 %s として扱う (case analysis / 固定値)' % const)
      if( launch and not clocks ):
        tips.append('data launched by %s' % ', '.join(sorted(launch)))
        ja.append('データ: %s で送り出される' % ', '.join(sorted(launch)))
      if( not ja ):
        ja.append('データ / 制御信号' if net.kind!='clock' else 'クロック')
      if( tips ):
        net.meta['tip'] = '\n'.join(tips)
      net.meta['tip_ja'] = '\n'.join(ja)
    self.meta['domain'] = plan.domain_of.get(sp, '')
    self.meta['domain_label'] = ', '.join(plan.inst_clocks.get(sp, [])[:4])
    self.meta['tip_ja'] = ('{ } の中 = このスコープの中のレジスタが使うクロック (枠の色 = いちばん多いクロック)'
                           if plan.inst_clocks.get(sp) else 'このスコープの中にクロックで動くレジスタはありません')
    for node in self.nodes:
      if( node.kind!='inst' ):
        continue
      path = node.meta.get('path', '')
      cl = plan.inst_clocks.get(path, [])
      lines = ['インスタンス %s (モジュール %s)' % (path, node.meta.get('module', '?'))]
      if( cl ):
        lines.append('中のレジスタのクロック: %s' % ', '.join(
          '%s (%s)' % (c, fmt_ns(an.si.clock(c).period)) if an.si.clock(c) else c for c in cl[:5]))
        lines.append('枠と副題の色 = いちばん多いクロック (%s) の色' % cl[0])
      else:
        lines.append('中にクロックで動くレジスタはありません')
      kinds = [b.kind for b in node.meta.get('badges', [])]
      names = {'GEN': 'GEN = generated clock の出る点', 'MCP': 'MCP = マルチサイクルの端点', 'FP': 'FP = false path の端点',
               'MAX': 'MAX = 最大遅延の端点', 'MIN': 'MIN = 最小遅延の端点', 'CDC': 'CDC = 別のクロックからのデータ',
               'CASE': 'CASE = case analysis で解析されないパス', 'CLK': 'CLK = クロックのソース'}
      if( kinds ):
        lines.append('右上のバッジ: %s' % '、'.join(names.get(k, k) for k in dict.fromkeys(kinds)))
      lines.append('ポートの横のタグ (IN / OUT / CDC など) にマウスを合わせると説明が出ます')
      node.meta['tip_ja'] = '\n'.join(lines)
      if( cl ):
        node.meta['tip_halo_ja'] = '%s の中のレジスタの主なクロック %s (枠の色 = クロックの色)' % (path, cl[0])
