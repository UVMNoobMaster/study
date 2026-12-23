"""Japanese texts of the GUIs: state tags, time-chart group names, port decisions, SDC path details, summaries.

The analysis keeps its English texts (the CLI, the JSON output and the tests use them); the GUIs pass them
through the functions below when they show them.
"""

import os
import re

from ..power.effect import STATUS_INFO
from .reasons import status_ja

# time-chart groups (analysis.track_groups keys) -> label shown in the GUI
GROUP_LABEL = {
  'Pseudo scenario': '疑似シナリオ', 'Power domains': '電源ドメイン', 'Power states': 'パワーステート', 'Isolation': 'isolation',
  'Retention': 'リテンション', 'Power switches': '電源スイッチ', 'Supply nets': '電源ネット', 'Signals': '信号',
  'Violations': '違反', 'SDC clocks (ideal)': 'SDC クロック (理想波形)', 'Waveform clocks': '波形で測ったクロック',
  'Case analysis': 'case analysis の信号', 'Inputs (arrival after the clock edge)': '遅れて到着した入力',
}

_LIVE = [
  (re.compile(r'^(\d+) objects: (.*)$'), lambda m: '%s 個: %s' % (m.group(1), live_ja(m.group(2)))),
]
_WORDS = [('pass-through', '通過'), ('clamping', 'クランプ中'), ('enable X', '有効化信号 X'), ('restoring', '復元中'),
          ('saving', '保存中'), ('holding', '保持中')]
_LABELS = {'switch': 'スイッチ', 'isolation': 'isolation', 'retention': 'リテンション', 'state': '状態', 'PST': 'PST'}


def status_label( status ):
  """'✓ 有効' style label of a statement status for the GUI."""
  info = STATUS_INFO.get(status)
  return '%s %s' % (info[0], status_ja(status)[0]) if info else status


def live_ja( text ):
  """State tag at the end of a statement line ('switch ON', 'clamping', 'holding (PD_CPU OFF)') in Japanese."""
  if( not text ):
    return text
  for rx, fn in _LIVE:
    m = rx.match(text)
    if( m ):
      return fn(m)
  parts = []
  for part in text.split('  '):
    p = part
    head, _, rest = p.partition(' ')
    if( head in _LABELS and rest ):
      p = '%s %s' % (_LABELS[head], rest)
    for en, ja in _WORDS:
      p = p.replace(en, ja)
    parts.append(p)
  return '  '.join(parts)


def group_label( name ):
  return GROUP_LABEL.get(name, name)


def statements_summary( rep ):
  """'UPF の記述 42 個: ✓ 有効 30、✕ 上書き 2 …' (Japanese form of EffectReport.summary())."""
  cnt = rep.counts()
  parts = ['%s %d' % (status_label(k), cnt[k]) for k in STATUS_INFO if cnt.get(k)]
  tool = getattr(rep, 'tool', 'upf').upper()
  return '%s の記述 %d 個: %s' % (tool, sum(cnt.values()), '、'.join(parts))


# ----- UPF: strategy decision per port (power/cells.py) ------------------------------------------------------------
_GRAN = {'part of a port': 'ビット指定', 'port': 'ポート指定', 'instance': 'インスタンス指定', 'domain': 'ドメイン指定'}
_OPT = {'-source and -sink': '-source と -sink'}
KIND_JA = {'ISO': 'isolation', 'LS': 'レベルシフタ'}


def rank_ja( text ):
  """Precedence text ('port + -source and -sink') in Japanese ('ポート指定 + -source と -sink')."""
  if( not text ):
    return text
  head, sep, rest = text.partition(' + ')
  out = _GRAN.get(head, head)
  if( sep ):
    out += ' + ' + _OPT.get(rest, rest)
  return out


_DIR = {'input': '入力', 'output': '出力'}
_CANDIDATE = [
  (re.compile(r'^highest precedence \((.*)\)$'), lambda m: '優先度が最も高い (%s)' % rank_ja(m.group(1))),
  (re.compile(r'^only candidate$'), lambda m: '候補はこの strategy だけ'),
  (re.compile(r'^same precedence as (.+) \(([^()]*)\); the last one is used$'),
   lambda m: '%s と優先度が同じ (%s)。あとに書いた記述を使います (IEEE 1801 ではエラー)' % (m.group(1), rank_ja(m.group(2)))),
  (re.compile(r'^same precedence as (.+) \(([^()]*)\); (.+) is used$'),
   lambda m: '%s と優先度が同じ (%s)。%s を使います' % (m.group(1), rank_ja(m.group(2)), m.group(3))),
  (re.compile(r'^(.+) wins: (.+) beats (.+)$'),
   lambda m: '%s が優先 (%s > %s)' % (m.group(1), rank_ja(m.group(2)), rank_ja(m.group(3)))),
  (re.compile(r'^-applies_to (\S+) \(the port is an (input|output)\)$'),
   lambda m: '-applies_to %s (このポートは%s)' % (m.group(1), _DIR[m.group(2)])),
  (re.compile(r'^not in -elements$'), lambda m: '-elements に含まれていない'),
  (re.compile(r'^excluded by -exclude_elements$'), lambda m: '-exclude_elements で除外'),
  (re.compile(r'^-source (\S+) does not match the driver \((.*)\)$'),
   lambda m: '-source %s が送り側のドメイン (%s) と一致しない' % (m.group(1), m.group(2))),
  (re.compile(r'^-sink (\S+) does not match the receiver \((.*)\)$'),
   lambda m: '-sink %s が受け側のドメイン (%s) と一致しない' % (m.group(1), m.group(2))),
  (re.compile(r'^-diff_supply_only TRUE: driver and receiver have the same supply$'),
   lambda m: '-diff_supply_only TRUE: 送り側と受け側の電源が同じ'),
  (re.compile(r'^-rule (\S+): no such voltage step \((.*) -> (.*)\)$'),
   lambda m: '-rule %s: その向きの電圧差がない (%s → %s)' % (m.group(1), m.group(2), m.group(3))),
]
_NOTE = {'-no_isolation: no isolation cell': '-no_isolation: isolation セルを入れない',
         '-no_shift: no level shifter': '-no_shift: レベルシフタを入れない', 'voltage unknown': '電圧が不明'}


def candidate_ja( reason ):
  """Why a strategy wins / loses / does not apply on a port, in Japanese (unknown texts are kept)."""
  for rx, fn in _CANDIDATE:
    m = rx.match(reason or '')
    if( m ):
      return fn(m)
  return reason


def note_ja( note ):
  if( not note ):
    return note
  m = re.match(r'^location (\S+) \(tool dependent\)$', note)
  if( m ):
    return '-location %s (ツールに依存)' % m.group(1)
  return _NOTE.get(note, note)


def port_cells_ja( rep, row ):
  """[port, kind, strategy in effect, precedence, cell, [overridden], [not applicable]] of a port row."""
  lost = []
  filt = []
  for c in row['candidates']:
    if( c.status in ('lost', 'tie') ):
      lost.append('%s (%s)' % (c.name, candidate_ja(c.reason)))
    elif( c.status=='filtered' ):
      filt.append('%s (%s)' % (c.name, candidate_ja(c.reason)))
  win = row['winner'] or '-'
  if( row['winner_sid'] is not None ):
    win = '%s (%s)' % (row['winner'], rep.where(row['winner_sid']))
  if( row['ambiguous'] ):
    win += ' [優先度が同じ: エラー]'
  cell = 'あり' if row['cell'] else (note_ja(row['note']) or 'なし')
  rank = ', '.join(rank_ja(x) for x in row['rank']) or '-'
  return [row['port'], KIND_JA.get(row['kind'], row['kind']), win, rank, cell, lost, filt]


# ----- SDC: paths, clocks, ports -----------------------------------------------------------------------------------
PATH_STATUS = {
  'timed': 'タイミング検証', 'multicycle': 'マルチサイクル', 'max_delay': 'max delay', 'min_delay': 'min delay',
  'false_path': 'フォルスパス', 'clock_groups': 'クロックグループで切断', 'unconstrained': '制約なし',
}
GROUP_KIND = {'asynchronous': '非同期', 'logically_exclusive': '論理的に排他', 'physically_exclusive': '物理的に排他'}
ROLE = {'decides': 'この記述が決めている', 'overridden': 'ほかの記述に負けている'}
PORT_STATE = {'clock': 'クロック入力', 'constant': '定数 (case analysis)', 'unconstrained': '制約なし',
              'no paths': 'パスなし', 'cut': '切断 (フォルスパスなど)', 'constrained': '制約あり'}
DIR = {'in': '入力', 'out': '出力', 'inout': '双方向', '?': '?'}
CHECK = {'setup': 'setup', 'hold': 'hold', 'async': 'recovery / removal (非同期リセット)', 'data': 'データ'}

_DETAIL = [
  (re.compile(r'^false path \((.*)\)$'), lambda m: 'フォルスパス (%s)' % detail_ja(m.group(1))),
  (re.compile(r'^false path$'), lambda m: 'フォルスパス'),
  (re.compile(r'^no launch clock$'), lambda m: '送り側のクロックがない'),
  (re.compile(r'^no capture clock$'), lambda m: '受け側のクロックがない'),
  (re.compile(r'^input (\S+) has no set_input_delay$'), lambda m: '入力 %s に set_input_delay がない' % m.group(1)),
  (re.compile(r'^output (\S+) has no set_output_delay$'), lambda m: '出力 %s に set_output_delay がない' % m.group(1)),
  (re.compile(r'^(\w+) clocks \(set_clock_groups (.*)\)$'),
   lambda m: '%sのクロック (set_clock_groups %s)' % (GROUP_KIND.get(m.group(1), m.group(1)), m.group(2))),
  (re.compile(r'^relationship not computable$'), lambda m: '関係を計算できない (クロックの周期が不明)'),
  (re.compile(r'^multicycle (\d+)( -start| -end)?: (setup|hold) (.+)$'),
   lambda m: 'マルチサイクル %s%s: %s %s' % (m.group(1), m.group(2) or '', m.group(3), m.group(4))),
]


def detail_ja( text ):
  """Detail of a path decision ('false path (input din has no set_input_delay)') in Japanese."""
  if( not text ):
    return text
  for rx, fn in _DETAIL:
    m = rx.match(text)
    if( m ):
      return fn(m)
  return text


def path_status( status ):
  return PATH_STATUS.get(status, status)


def decision_text( status, detail ):
  """'マルチサイクル 2: setup 10 ns' (status and detail of a path check without saying the status twice)."""
  label = path_status(status)
  d = detail_ja(detail)
  if( not d ):
    return label
  if( d.startswith(label) ):
    return d
  return '%s  %s' % (label, d)


def clock_kind_ja( text ):
  """Clock.describe() ('primary', 'virtual', 'generated from CLK / 2') in Japanese."""
  if( text=='primary' ):
    return 'クロック'
  if( text=='virtual' ):
    return '仮想クロック'
  m = re.match(r'^generated from (\S+)(.*)$', text or '')
  if( m ):
    rest = m.group(2)
    rest = re.sub(r' / (\d+)', r' ÷\1', rest)
    rest = re.sub(r' x (\d+)', r' ×\1', rest)
    rest = rest.replace(' edges ', ' エッジ ').replace(' combinational', ' 組み合わせ回路').replace(' inverted', ' 反転')
    return '生成クロック (%s%s)' % (m.group(1), rest)
  return text


def measured_ja( text ):
  if( text=='not toggling' ):
    return '変化していない'
  return text


def port_other_ja( row ):
  """'そのほか' column of the SDC Ports tab."""
  other = []
  if( row['case'] is not None ):
    other.append('case analysis = %s' % row['case'])
  if( row['observed'] ):
    other.append('波形での到着 %s' % row['observed'])
  other.extend('%s %s' % kv for kv in row['props'].items())
  if( row['removed'] ):
    other.append('置き換えられた制約: %s' % re.sub(r'\(removed by ([^()]*)\)', r'(\1 で置き換え)', row['removed']))
  return other


# ----- session summaries (tree / log) ---------------------------------------------------------------------------------
def upf_session_summary( s ):
  from ..session import display_path
  pi = s.pi
  lines = ['UPF: %s (エンジン %s、ファイル %d 個)' % (display_path(pi.top_file), pi.backend, len(pi.files)),
           '電源ドメイン %d、電源スイッチ %d、isolation %d、リテンション %d、レベルシフタ %d、PST %d'
           % (len(pi.domains), len(pi.switches), len(pi.isolations), len(pi.retentions), len(pi.level_shifters),
              len(pi.psts))]
  if( s.design is not None ):
    lines.append('RTL: トップ %s、インスタンス %d 個 (%s)' % (s.design.top.module, len(s.design.nodes()), s.design.backend))
  if( s.pseudo is not None ):
    ps = s.pseudo
    lines.append('波形: 疑似波形 (UPF%s から生成、シミュレーションなし)、シナリオ %s、コマンド %d 個、終了 %s'
                 % (' + RTL' if s.design is not None else '', scenario_name_ja(display_path(ps.scenario_name)),
                    sum(1 for x in ps.steps if x.level==0), s.fmt_time(s.end_time())))
  elif( s.wave is not None ):
    lines.append('波形: %s (%s、%s)、終了 %s' % (display_path(s.cfg.wave), s.wave.format, s.wave.reader,
                                           s.fmt_time(s.end_time())))
    lines += converted_lines(s.wave)
  else:
    lines.append('波形: なし')
  return lines


def converted_lines( wave ):
  """The line about the VCD converted from a Cadence database (SHM / VWDB), or none."""
  from ..session import display_path
  conv = getattr(wave, 'converted', None)
  if( conv is None ):
    return []
  return ['  %s を %s で VCD に変換%s: %s' % (conv.kind, os.path.basename(conv.tool),
                                         '済み (前に変換した VCD を使用)' if conv.cached else '', display_path(conv.vcd))]


def sdc_session_summary( s ):
  from ..session import display_path
  si = s.si
  an = s.analysis
  lines = ['SDC: %s (エンジン %s)' % (', '.join(display_path(f) for f in s.cfg.sdc), si.backend)]
  if( s.design is not None ):
    lines.append('RTL: トップ %s、インスタンス %d 個、レジスタ %d 個 (%s)' % (s.design.top.module, len(s.design.nodes()),
                                                                len(s.graph.regs), s.design.backend))
  lines.append('クロック: %s' % ', '.join('%s %s%s' % (c.name, '%g ns' % c.period if c.period else '?',
                                                       ' (生成)' if c.generated else (' (仮想)' if c.virtual else ''))
                                          for c in si.live_clocks()))
  lines.append('制約: 入出力ディレイのポート %d、例外 %d、クロックグループ %d、case analysis %d'
               % (sum(1 for v in si.io.values() if any(e.removed_by is None for e in v)), len(si.exceptions),
                  len(si.groups), len(si.cases)))
  if( s.wave is not None ):
    lines.append('波形: %s (%s、%s)、終了 %s' % (display_path(s.cfg.wave), s.wave.format, s.wave.reader,
                                           s.fmt_time(s.end_time())))
    lines += converted_lines(s.wave)
  counts = an.summary_counts()
  lines.append('パス: %d 本 (%s)、case analysis で無効 %d 本' % (
    len(an.timings), '、'.join('%s %d' % (path_status(k), n) for k, n in counts.items()), len(an.disabled)))
  return lines


# ----- loading progress (status bar) -------------------------------------------------------------------------------
_PROGRESS = {
  'reading UPF': 'UPF を読み込み中', 'reading RTL': 'RTL を読み込み中', 'inferring power cells': '挿入されるセルを推定中',
  'reading waveform': '波形を読み込み中', 'generating the pseudo waveform from UPF + RTL': 'UPF + RTL から疑似波形を生成中',
  'analysing power states': '電源の状態を解析中', 'reading RTL ...': 'RTL を読み込み中 ...',
  'scanning registers and logic ...': 'レジスタと論理を調べています ...', 'evaluating SDC ...': 'SDC を評価中 ...',
  'opening waveform ...': '波形を開いています ...', 'analysing clocks, paths and exceptions ...': 'クロック・パス・例外を解析中 ...',
  'converting the Cadence SHM to VCD with simvisdbutil':
    'Cadence の SHM を simvisdbutil で VCD に変換中 (変換は初回だけ。次からは変換済みの VCD を使います)',
  'converting the Cadence VWDB to VCD with vwdb2vcd':
    'Cadence の VWDB を vwdb2vcd で VCD に変換中 (変換は初回だけ。次からは変換済みの VCD を使います)',
  'using the VCD converted before from the Cadence SHM': 'Cadence の SHM から前に変換した VCD を使います',
  'using the VCD converted before from the Cadence VWDB': 'Cadence の VWDB から前に変換した VCD を使います',
}


def progress_ja( msg ):
  return _PROGRESS.get(msg, msg)


# ----- active parts of a statement (Clause.label of power/effect.py) ------------------------------------------------
_SWITCH_STATE = {'on': 'ON 状態', 'off': 'OFF 状態', 'partial': '部分 ON 状態', 'error': 'エラー状態'}


def clause_ja( label ):
  """'on state sw_on', 'isolation enable', 'PST state RUN' ... in Japanese."""
  if( not label ):
    return label
  if( label=='isolation enable' ):
    return 'isolation の有効化信号がアクティブ'
  if( label=='save' ):
    return 'save (保存) のパルス'
  if( label=='restore' ):
    return 'restore (復元) のパルス'
  m = re.match(r'^PST state (.+)$', label)
  if( m ):
    return 'PST の状態 %s' % m.group(1)
  m = re.match(r'^(legal|illegal) transition (.+)$', label)
  if( m ):
    return '%s %s' % ('許可された遷移' if m.group(1)=='legal' else '禁止された遷移', m.group(2))
  m = re.match(r'^(on|off|partial|error) state (.+)$', label)
  if( m ):
    return '%s %s' % (_SWITCH_STATE[m.group(1)], m.group(2))
  m = re.match(r'^(\S+) state (.+)$', label)
  if( m ):
    return '%s の状態 %s' % (m.group(1), m.group(2))
  return re.sub(r' \(one of (\d+) on states\)$', r' (\1 個ある ON 状態のどれか)', label)


def usage_short_ja( u ):
  """Usage of a signal referenced by the UPF (Signal mapping tab) in a few Japanese words."""
  p = u.split()
  if( u=='supply map' ):
    return '電源の対応 (supply map)'
  if( u=='user signal' ):
    return 'ユーザーが指定した信号'
  is_switch = len(p)>=3 and p[0]=='switch' and p[2] in ('control', 'ack')
  is_state = len(p)==3 and p[0]=='power' and p[1]=='state'
  if( is_switch ):
    return 'スイッチ %s の%s%s' % (p[1], '制御信号' if p[2]=='control' else ' ack 信号', ' %s' % p[3] if len(p)>3 else '')
  if( len(p)==2 and p[0]=='isolation' ):
    return 'isolation %s の有効化' % p[1]
  if( len(p)==3 and p[0]=='retention' ):
    return 'リテンション %s の %s' % (p[1], 'save (保存)' if p[2]=='save' else 'restore (復元)')
  if( is_state ):
    return 'パワーステート %s の条件' % p[2]
  return u


_TRACK = {'scenario command': 'シナリオのコマンド', 'generated action': '生成された動作'}


def track_label_ja( label ):
  """Name of a time-chart row ('VCLK  10 ns (virtual)' -> 'VCLK  10 ns (仮想)', 'generated action' -> '生成された動作')."""
  if( not label ):
    return label
  return _TRACK.get(label, label.replace(' (virtual)', ' (仮想)'))


def scenario_name_ja( name ):
  """Pseudo scenario name for the GUI ('auto' -> '自動')."""
  import os
  base = os.path.basename(name or '')
  return '自動' if base in ('', 'auto') else base
