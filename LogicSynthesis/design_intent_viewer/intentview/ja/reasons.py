"""Japanese status labels and translation of the status reasons (the English texts of power/effect.py,
sdc/effect.py and the builders).

The reasons are built from a fixed set of English templates; each rule below matches one template as a
whole and rebuilds the sentence in Japanese (names, file:line and values are kept as they are).  A reason
that no rule matches is returned unchanged.
"""

import re
from collections import OrderedDict

# status -> (label, what the status means)
STATUS_JA = OrderedDict([
  ('error', ('エラー', 'エラーです。Tcl のエラー、未知のコマンド、解釈できない引数、または優先度が同じ記述どうしの衝突があります。')),
  ('not_executed', ('未実行', 'Tcl として実行されていません (if の条件が偽、呼ばれない proc、エラーの後など)。')),
  ('no_effect', ('効果なし', '実行されましたが、当てはまるもの (オブジェクト・ポート・パス) が無く、何も変えていません。')),
  ('overridden', ('上書き', 'この記述が決めようとしたものは、すべてほかの記述 (優先度が高い記述、またはあとの記述) が決めています。'
                          '今はこの記述で変わっているものはありません。')),
  ('partial', ('一部上書き', '効いていますが、一部 (ポート・パス・値) はほかの記述が決めています。')),
  ('applied', ('有効', '書いたとおりに効いています。')),
  ('unmodeled', ('未解析', 'このコマンドは記録しますが、効果は解析・表示していません。')),
  ('tcl', ('Tcl', 'Tcl の記述 (変数・制御など) です。電源やタイミングの指定そのものではありません。')),
])

_EN_STATUS = {'error': 'エラー', 'not executed': '未実行', 'no effect': '効果なし', 'overridden': '上書き',
              'partly overridden': '一部上書き', 'in effect': '有効', 'not interpreted': '未解析', 'Tcl': 'Tcl'}

_CHECK = {'setup': 'setup', 'hold': 'hold', 'recovery': 'recovery (リセット解除)', 'removal': 'removal (リセット解除)',
          'async': '非同期リセット'}


def status_ja( status ):
  """(label, meaning) of a statement status."""
  return STATUS_JA.get(status, (status, ''))


# ----- phrase helpers (applied to parts of a matched sentence) ---------------------------------------
def _phrases( text ):
  """Small English phrases inside names / lists -> Japanese."""
  t = text
  t = re.sub(r' \.\.\. \(\+(\d+)\)', r' … (ほか \1 件)', t)
  t = re.sub(r'\.\.\. \(\+(\d+) more\)', r'… (ほか \1 件)', t)
  t = t.replace('<top>', 'トップ').replace(' -> ', ' → ')
  t = re.sub(r'\(by ([^()]*)\)', r'(\1 による)', t)
  t = re.sub(r'(\d+) by (-[a-z_]+)( \(no voltage step\))?',
             lambda m: '%s で除外 %s 件%s' % (m.group(2), m.group(1), ' (電圧差なし)' if m.group(3) else ''), t)
  t = re.sub(r'(\d+) not in -elements', r'-elements に含まれない \1 件', t)
  t = t.replace('-no_isolation: no isolation cell', '-no_isolation: isolation セルを入れない')
  t = t.replace('-no_shift: no level shifter', '-no_shift: レベルシフタを入れない')
  return t


def _score( text ):
  """'-from object + -to clock' (specificity) -> Japanese."""
  t = text
  for en, ja in (('no -from / -to / -through', '-from / -to / -through なし'), ('-from object', '-from のオブジェクト'),
                 ('-to object', '-to のオブジェクト'), ('-from clock', '-from のクロック'), ('-to clock', '-to のクロック')):
    t = t.replace(en, ja)
  return t


def _why( text ):
  """Why one exception beats another (sdc/effect._why_wins) -> Japanese."""
  m = re.fullmatch(r'more specific: (.*) beats (.*)', text)
  if( m ):
    return 'より具体的: %s が %s に勝つ' % (_score(m.group(1)), _score(m.group(2)))
  m = re.fullmatch(r'same specificity \((.*)\), defined later', text)
  if( m ):
    return '具体性が同じ (%s) で、あとに書かれている' % _score(m.group(1))
  m = re.fullmatch(r'(.*) has precedence over (.*)', text)
  if( m ):
    return '%s は %s より優先' % (m.group(1), m.group(2))
  if( text=='precedence' ):
    return '優先順位による'
  return text


def _winner( text ):
  """'FP at exceptions.sdc:9 (more specific: ...)' / 'set_clock_groups -asynchronous X (f:29)' -> Japanese."""
  m = re.fullmatch(r'(.*) at (\S+) \((.*)\)', text)
  if( m ):
    return '%s の %s (%s)' % (m.group(2), m.group(1), _why(m.group(3)))
  m = re.fullmatch(r'(.*) at (\S+)', text)
  if( m ):
    return '%s の %s' % (m.group(2), m.group(1))
  m = re.fullmatch(r'set_clock_groups (-\S+ )?(\S+) \((\S+)\)', text)
  if( m ):
    return '%s の set_clock_groups %s%s' % (m.group(3), m.group(1) or '', m.group(2))
  if( text=='another constraint' ):
    return 'ほかの制約'
  return text


def _checks( text ):
  """'2 setup check(s), 1 hold check(s)' -> 'setup の検査 2 件、hold の検査 1 件'."""
  parts = []
  for part in text.split(', '):
    m = re.fullmatch(r'(\d+) (\S+) check\(s\)', part)
    parts.append('%s の検査 %s 件' % (_CHECK.get(m.group(2), m.group(2)), m.group(1)) if m else part)
  return '、'.join(parts)


def _clock_desc( text ):
  """Clock.describe() -> Japanese."""
  if( text=='primary' ):
    return '通常のクロック'
  if( text=='virtual' ):
    return '仮想クロック (入出力ディレイの基準だけ)'
  t = text
  t = re.sub(r'^generated from (\S+)', r'\1 から生成', t)
  t = re.sub(r' / (\d+)', r'、\1 分周', t)
  t = re.sub(r' x (\d+)', r'、\1 逓倍', t)
  t = re.sub(r' edges \{([^}]*)\}', r'、エッジ {\1}', t)
  t = t.replace(' combinational', '、組み合わせ回路のみ').replace(' inverted', '、反転')
  return t


def _clock_prop( text ):
  """'uncertainty setup' / 'latency source' / 'transition' / 'propagated' -> Japanese."""
  m = re.fullmatch(r'uncertainty (\S+)', text)
  if( m ):
    return '不確かさ (%s)' % m.group(1)
  m = re.fullmatch(r'latency (\S+)', text)
  if( m ):
    return '遅延 (%s)' % m.group(1)
  return {'transition': '遷移時間', 'propagated': 'propagated (遅延を計算で求める)'}.get(text, text)


def _clock_parts( text ):
  """'uncertainty setup 0.1 ns; source latency 0.5 ns; transition 0.05 ns' -> Japanese."""
  out = []
  for part in text.split('; '):
    m = re.fullmatch(r'uncertainty (\S+) (.+)', part)
    if( m ):
      out.append('不確かさ (%s) %s' % (m.group(1), m.group(2)))
      continue
    m = re.fullmatch(r'(\S+) latency (.+)', part)
    if( m ):
      out.append('遅延 (%s) %s' % (m.group(1), m.group(2)))
      continue
    m = re.fullmatch(r'transition (.+)', part)
    if( m ):
      out.append('遷移時間 %s' % m.group(1))
      continue
    out.append(part)
  return '、'.join(out)


def _io_value( text ):
  """IOEntry.text() ('1.5/0.5 @CLK_SYS', '2 @CLK_EXT') -> Japanese."""
  m = re.fullmatch(r'(\S+)/(\S+) @(\S+)', text)
  if( m ):
    return 'max %s ns / min %s ns (基準 %s)' % m.groups()
  m = re.fullmatch(r'(\S+) @(\S+)', text)
  if( m ):
    return '%s ns (基準 %s)' % m.groups()
  return text


_GROUP_KIND = {'asynchronous': '非同期', 'logically_exclusive': '論理的に排他', 'physically_exclusive': '物理的に排他'}
_EXC_WHAT = {'cuts': 'を切っています (タイミング解析しない)', 'sets the multicycle on': 'にマルチサイクルを設定しています',
             'sets the max delay on': 'に最大遅延を設定しています', 'sets the min delay on': 'に最小遅延を設定しています'}


def _label_rest( text ):
  """'LABEL (why: x): a -> b' -> (Japanese label, pairs): split at the first ': ' outside parentheses."""
  depth = 0
  for i, ch in enumerate(text):
    if( ch=='(' ):
      depth += 1
    elif( ch==')' ):
      depth -= 1
    else:
      is_split = ch==':' and depth==0 and text[i + 1:i + 2]==' '
      if( is_split ):
        return _winner(text[:i]), _phrases(text[i + 2:])
  return _winner(text), ''


# ----- rules: (pattern, function(match) -> Japanese) ---------------------------------------------------
def _r( pattern, template ):
  """Rule with a format template ({0}, {1} ... are the groups after _phrases)."""
  rx = re.compile(pattern)

  def fn( m ):
    return template.format(*[_phrases(g or '') for g in m.groups()])
  return (rx, fn)


def _f( pattern, fn ):
  return (re.compile(pattern), fn)


_RULES = [
  # --- not executed (UPF and SDC) ---
  _r(r'evaluation of the file stopped at the Tcl error on line (\d+)',
     'このファイルの評価が {0} 行目の Tcl エラーで止まったため、実行されていません'),
  _r(r'never evaluated \(the file was not run up to here\)', 'ファイルがここまで実行されていないため、評価されていません'),
  _r(r'never evaluated \((\S+) on line (\d+)\)', '一度も評価されていません ({1} 行目の {0})'),
  _r(r'never evaluated', '一度も評価されていません'),
  _r(r'body never ran', '中の記述は一度も実行されていません'),
  _r(r'else branch not taken: an earlier condition of the if on line (\d+) was true(.*)',
     '{0} 行目の if の前の条件が真だったため、else の分岐は実行されていません{1}'),
  _r(r'branch not taken: condition (.*) of the if on line (\d+) was false(.*)',
     '{1} 行目の if の条件 {0} が偽だったため、この分岐は実行されていません{2}'),
  _r(r'branch taken: (.*)', '実行された分岐: {0}'),
  _r(r'branch not taken: (.*)', '実行されなかった分岐: {0}'),
  _r(r'proc (\S+) is never called', 'proc {0} は一度も呼ばれていません'),
  _r(r'the (\S+) body on line (\d+) never ran', '{1} 行目の {0} の本体は一度も実行されていません'),
  _r(r'switch case (.*) on line (\d+) not taken', '{1} 行目の switch の {0} は選ばれていません'),
  _r(r'calls proc (\S+) \(UPF commands inside it ran\)', 'proc {0} を呼び出します (中の UPF コマンドが実行されました)'),
  # --- errors ---
  _r(r'Tcl error: (.*)', 'Tcl のエラー: {0}'),
  _r(r'unknown command "(.*)": ignored \(typo, or a command of another tool\?\)',
     '未知のコマンド "{0}" です。無視しました (綴りの間違い、または別のツールのコマンド?)'),
  _r(r'unknown command "(.*)" ignored', '未知のコマンド "{0}" を無視しました'),
  _r(r'unknown command "(.*)"', '未知のコマンド "{0}"'),
  _r(r'arguments could not be interpreted: (.*)', '引数を解釈できません: {0}'),
  _r(r'(\S+): could not interpret arguments \((.*)\)', '{0}: 引数を解釈できません ({1})'),
  _r(r'upfview does not interpret (\S+); it ran (\d+) time\(s\) but its effect is not shown',
     'upfview は {0} を解釈しません ({1} 回実行されましたが、効果は表示しません)'),
  _r(r'sdcview records (\S+) but does not analyse it \(ran (\d+) time\(s\)\)',
     'sdcview は {0} を記録しますが、解析はしません ({1} 回実行)'),
  # --- UPF objects ---
  _r(r'loads (\S+) into scope (.*)', '{0} をスコープ {1} に読み込みます'),
  _f(r'(legal|illegal) transition\(s\) of (\S+): (.*)',
     lambda m: '%s の%s遷移: %s' % (m.group(2), '許される' if m.group(1)=='legal' else '許されない', _phrases(m.group(3)))),
  _r(r'(\S+) (\S+) is already defined \((.*)\); this definition is ignored', '{0} {1} は既に定義されています ({2})。この定義は無視されます'),
  _r(r'replaced by the same setting at (.*)', '{0} の同じ設定で置き換えられています'),
  _r(r'supply port (\S+) is not connected to any supply net', '電源ポート {0} はどの電源ネットにもつながっていません'),
  _r(r'supply net (\S+) is not used by any power domain, switch, strategy or PST',
     '電源ネット {0} は、どの電源ドメイン・スイッチ・方針・電源状態表 (PST) にも使われていません'),
  _r(r'supply set (\S+) is not used by any power domain, strategy or power state',
     '電源セット {0} は、どの電源ドメイン・方針・電源状態にも使われていません'),
  _r(r'(\S+) of (\S+) comes from its primary supply set (\S+) \((.*)\); (\S+) is not used',
     '{1} の {0} は主電源セット {2} ({3}) で決まるため、{4} は使われていません'),
  _r(r'output (\S+) of switch (\S+) is not the supply of any power domain',
     'スイッチ {1} の出力 {0} は、どの電源ドメインの電源にもなっていません'),
  _r(r'switches the supply of (.*)', '{0} の電源を入り切りします'),
  _f(r'the strategy it maps \((.*)\) is (.*)',
     lambda m: 'セルを割り当てる方針 (%s) が「%s」です' % (m.group(1), _EN_STATUS.get(m.group(2), m.group(2)))),
  _r(r'no add_pst_state for (\S+)', '{0} の add_pst_state がありません'),
  _r(r'elements (.*) of (\S+) are not found in the RTL', '{1} の要素 {0} が RTL に見つかりません'),
  _r(r'elements not found in the RTL: (.*)', 'RTL に見つからない要素: {0}'),
  _r(r'(\S+) covers nothing \(no -elements and no domain element\)',
     '{0} は何も対象にしていません (-elements も、ドメインの要素も無い)'),
  _r(r'RTL not loaded: the ports it covers are not checked', 'RTL を読み込んでいないため、対象のポートは確認していません'),
  _r(r'(\S+) has the same precedence as another strategy on (.*) \(IEEE 1801 5\.7\.9: error\)',
     '{1} で、{0} とほかの方針の優先度が同じです (IEEE 1801 5.7.9 ではエラー)'),
  _f(r'(\S+) applies to (\d+) port\(s\)(?: \((.*?)\))?: (.*)',
     lambda m: '%s は %s 個のポートに適用されています%s: %s'
               % (m.group(1), m.group(2), ' (%s)' % _phrases(m.group(3)) if m.group(3) else '', _phrases(m.group(4)))),
  _r(r'overridden on (\d+) port\(s\): (.*)', '{0} 個のポートでは、ほかの方針に上書きされています: {1}'),
  _r(r'every port it covers is taken by another strategy: (.*)', '対象のポートはすべて、ほかの方針に取られています: {0}'),
  _r(r'(\S+) matches no port: the domain has no boundary port in the RTL',
     '{0} に当てはまるポートがありません (RTL にドメインの境界のポートが無い)'),
  _r(r'(\S+) matches no port \((.*)\)', '{0} に当てはまるポートがありません ({1})'),
  _r(r'(\S+): no retention for (.*)', '{0}: {1} はリテンションしません'),
  _r(r'(\S+) retains (.*)', '{0} は {1} の値を保持します'),
  _r(r'except (.*)', 'ただし {0} は除く'),
  _r(r'(\S+) is taken by (.*)', '{0} はほかの方針に取られています: {1}'),
  _r(r'not found in the RTL: (.*)', 'RTL に見つかりません: {0}'),
  _r(r'(\S+) covers (.*)', '{0} の範囲: {1}'),
  # --- UPF builder warnings ---
  _r(r'add_pst_state (\S+): (\d+) states for (\d+) supplies', 'add_pst_state {0}: 電源 {2} 個に対して状態が {1} 個です'),
  _r(r'add_pst_state (\S+): unknown PST (\S+)', 'add_pst_state {0}: 電源状態表 {1} がありません'),
  _r(r'associate_supply_set: unknown power domain "(.*)"', 'associate_supply_set: 電源ドメイン "{0}" がありません'),
  _r(r'map_power_switch: unknown power switch (\S+)', 'map_power_switch: パワースイッチ {0} がありません'),
  _r(r'mapping for unknown strategy (\S+) in (\S+)', '{1} に無い方針 {0} へのセルの割り当てです'),
  _r(r'set_scope (\S+) leaves the load_upf scope', 'set_scope {0} は load_upf のスコープの外に出ます'),
  _r(r'supply net (\S+) redefined', '電源ネット {0} が再定義されています'),
  _r(r'unknown power domain "(.*)"', '電源ドメイン "{0}" がありません'),
  _r(r'use_interface_cell: unknown strategy (\S+) in (\S+)', 'use_interface_cell: {1} に方針 {0} がありません'),
  # --- SDC clocks ---
  _r(r'removes clock\(s\)', 'クロックを削除します'),
  _r(r'recorded; sdcview does not remove timing arcs for set_disable_timing',
     '記録だけです (sdcview は set_disable_timing でタイミングアークを外しません)'),
  _r(r'design setting \((.*)\)', '設計全体の設定です ({0})'),
  _r(r'no object was given or matched, nothing is set', '対象が無い (指定されていない / 一致しない) ため、何も設定していません'),
  _r(r'no clock was created', 'クロックは作られていません'),
  _f(r'(\S+): (.*), period (\S+ ?\S*), waveform \{(.*)\}; redefined / replaced by (.*)',
     lambda m: '%s: %s、周期 %s、波形 {%s}。%s で再定義 / 置き換えられています'
               % (m.group(1), _clock_desc(m.group(2)), m.group(3), m.group(4), m.group(5))),
  _f(r'(\S+): (.*), period (\S+ ?\S*), waveform \{(.*)\}',
     lambda m: '%s: %s、周期 %s、波形 {%s} (立ち上がり / 立ち下がりの時刻)'
               % (m.group(1), _clock_desc(m.group(2)), m.group(3), m.group(4))),
  _r(r'source (\S+) is taken by the clock defined at (.*) \(no -add\)',
     'ソース {0} は {1} で定義されたクロックに取られています (-add が無い)'),
  _r(r'clocks (\d+) register\(s\): (.*)', '{0} 個のレジスタに届いています: {1}'),
  _r(r'reference of the I/O delays of (.*)', '{0} の入出力ディレイの基準になっています'),
  _f(r'((?:uncertainty|latency) \S+|transition) (\S+ ?\S*) on (\S+)',
     lambda m: '%s の%s = %s' % (m.group(3), _clock_prop(m.group(1)), m.group(2))),
  _f(r'((?:uncertainty \S+ \S+ ?\S*|\S+ latency \S+ ?\S*|transition \S+ ?\S*)(?:; .*)?)', lambda m: _clock_parts(m.group(1))),
  _r(r'reaches no register and is not used by an I/O delay', 'どのレジスタにも届かず、入出力ディレイの基準にも使われていません'),
  _f(r'(asynchronous|logically_exclusive|physically_exclusive) groups: (.*)',
     lambda m: '%sのグループ: %s' % (_GROUP_KIND[m.group(1)], m.group(2))),
  _r(r'no timing path between clocks of different groups in the RTL', 'RTL には、違うグループのクロックの間のタイミングパスがありません'),
  _r(r'cuts (\d+) path\(s\): (.*)', '{0} 本のパスを切っています: {1}'),
  _f(r'makes (.*) at (\S+) redundant on (\d+) check\(s\) \(both cut the path\)',
     lambda m: '%s 件の検査で、%s の %s を不要にしています (どちらもパスを切るため)' % (m.group(3), m.group(2), m.group(1))),
  _f(r'takes precedence over (.*) at (\S+) on (\d+) check\(s\)',
     lambda m: '%s 件の検査で、%s の %s より優先されます' % (m.group(3), m.group(2), m.group(1))),
  _r(r'(\S+) uses propagated \(computed\) clock latency', '{0} はクロックの遅延を計算で求めます (propagated)'),
  _f(r'(.*) of (\S+): replaced by (.*)',
     lambda m: '%s の %s: %s で置き換えられています' % (m.group(2), _clock_prop(m.group(1)), m.group(3))),
  _r(r'no object matched, nothing is set', '一致する対象が無いため、何も設定していません'),
  _r(r'sets (\S+) on (\d+) object\(s\)', '{1} 個の対象に {0} (set_{0}) を設定しています'),
  # --- SDC I/O delays ---
  _r(r'no port matched, nothing is constrained', '一致するポートが無いため、何も制約していません'),
  _f(r'(input|output) delay (.*) on (.*)',
     lambda m: '%s に%sディレイ %s を設定しています' % (_phrases(m.group(3)), '入力' if m.group(1)=='input' else '出力',
                                                   _io_value(m.group(2)))),
  _r(r'(\S+): removed by (\S+) \(no -add_delay, other clock / edge\)',
     '{0}: {1} で消されています (-add_delay が無く、基準のクロック / エッジが違う)'),
  _r(r'(\S+): values replaced by (\S+)', '{0}: 値は {1} で置き換えられています'),
  # --- SDC exceptions ---
  _r(r'no exception was created', '例外は作られていません'),
  _r(r'matches (\d+) path\(s\), but only unconstrained ones \(no clock on one side\)',
     '{0} 本のパスに当てはまりますが、どれも制約の無いパス (片側にクロックが無い) です'),
  _r(r'no timing path matches -from / -through / -to', '-from / -through / -to に当てはまるタイミングパスがありません'),
  _f(r'(cuts|sets the multicycle on|sets the max delay on|sets the min delay on) (.*): (.*) -> (.*)',
     lambda m: '%s → %s の %s%s' % (_phrases(m.group(3)), _phrases(m.group(4)), _checks(m.group(2)),
                                  _EXC_WHAT[m.group(1)])),
  _f(r'relationship: (.*)', lambda m: '検査の時間: %s' % m.group(1).replace(', ', '、')),
  _f(r'overridden on (\d+) check\(s\) by (.*)',
     lambda m: '%s 件の検査で、%s に上書きされています: %s' % ((m.group(1),) + _label_rest(m.group(2)))),
  _f(r'(\d+) check\(s\) already cut by (.*)',
     lambda m: '%s 件の検査は %s で既に切られています: %s' % ((m.group(1),) + _label_rest(m.group(2)))),
  _f(r'(\d+) check\(s\) reset \(recovery\) paths cut by (.*)',
     lambda m: '%s 件のリセット (recovery) の検査は %s で切られています: %s' % ((m.group(1),) + _label_rest(m.group(2)))),
  # --- SDC case analysis ---
  _r(r'nothing was set', '何も設定されていません'),
  _r(r'(\S+) on (.*): sdcview only propagates constant 0 / 1', '{1} に {0}: sdcview は定数 0 / 1 だけを伝えます'),
  _r(r'replaced by set_case_analysis at (\S+)', '{0} の set_case_analysis で置き換えられています'),
  _r(r'(.*) = (\S+); propagates to (.*)', '{0} = {1} (定数として扱う)。伝わる先: {2}'),
  _r(r'disables (\d+) path\(s\): (.*)', '定数のために通らなくなった {0} 本のパスを解析しません: {1}'),
  # --- SDC builder warnings ---
  _r(r'(\S+) "(.*)" not found in the design', '{0} "{1}" は設計の中に見つかりません'),
  _r(r'(\S+) (\S+) is not a clock', '{0} {1} はクロックではありません'),
  _r(r'(\S+) (\S+) is not a valid (\S+) here \(expects (.*)\)', '{0} {1} はここでは {2} として使えません ({3} が必要)'),
  _r(r'(\S+) is not evaluated by sdcview \(returns an empty collection\)', '{0} は sdcview では評価しません (空のコレクションを返します)'),
  _r(r'(\S+): no (\S+) matched (.*)', '{0}: {2} に一致する {1} がありません'),
  _r(r'(\S+): no object \(nothing is set\)', '{0}: 対象が無い (何も設定しない)'),
  _r(r'(\S+): no port given \(nothing is constrained\)', '{0}: ポートが無い (何も制約しない)'),
  _r(r'-master_clock (\S+) is not defined', '-master_clock {0} は定義されていません'),
  _r(r'clock "(.*)" is not defined \(yet\)', 'クロック "{0}" は (まだ) 定義されていません'),
  _r(r'clock (\S+) is not defined', 'クロック {0} は定義されていません'),
  _r(r'clock (\S+) is redefined \(previous definition at line (\d+) is replaced\)',
     'クロック {0} が再定義されています ({1} 行目の定義は置き換えられます)'),
  _r(r'clock (\S+) loses source (\S+) to (\S+) \(no -add\)', 'クロック {0} のソース {1} は {2} に取られます (-add が無い)'),
  _r(r'clock (\S+) on (\S+) is replaced by (\S+) \(no -add\)', '{1} のクロック {0} は {2} に置き換えられます (-add が無い)'),
  _r(r'current_design (\S+), but the RTL top is (\S+)', 'current_design は {0} ですが、RTL のトップは {1} です'),
  _r(r'set_case_analysis: no object given \(nothing is set\)', 'set_case_analysis: 対象が無い (何も設定しない)'),
  _r(r'(\S+) (\S+) matched nothing', '{0} {1} は何にも一致しません'),
  _r(r'\[(.*)\] without braces is read as a bus index .*',
     '波かっこの無い [{0}] はバスのビット指定として読みました (Vivado / Quartus と同じ)。標準の Tcl では失敗するので {{名前[{0}]}} と書くのが確実です'),
]


def reason_ja( text ):
  """Japanese version of one reason (English templates of the effect modules), or the text itself."""
  text = str(text)
  for rx, fn in _RULES:
    m = rx.fullmatch(text)
    if( m ):
      return fn(m)
  return _phrases(text)
