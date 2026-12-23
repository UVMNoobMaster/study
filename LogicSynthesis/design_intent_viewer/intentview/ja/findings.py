"""Japanese text of the findings (check results) shown in the GUIs.

The checks write their messages from fixed English templates (upf/builder.py, power/cells.py,
power/analyzer.py, pseudo/planner.py, pseudo/scenario.py, sdc/builder.py, sdc/analysis.py).  Each rule below
matches one template as a whole and rebuilds the sentence in Japanese; names, values and file:line are kept.
A message no rule matches is shown as "<what the check means>: <original text>", so every row still says in
Japanese what kind of problem it is.
"""

import re

from .schematic import usage_ja

SEVERITY_JA = {'error': 'エラー', 'warning': '警告', 'info': '情報'}
SOURCE_JA = {'UPF': 'UPF', 'SDC': 'SDC', 'structure': '構造', 'pseudo': '疑似', 'waveform': '波形',
             'pseudo-wave': '疑似波形', 'load': '読み込み'}

# code -> (what the finding means, what to do)
CODE_JA = {
  # ----- UPF: reading -------------------------------------------------------------------------------------------
  'UPF_ERROR': ('UPF の読み込みエラー', 'UPF の該当行を直してください。'),
  'UPF_WARNING': ('UPF の読み込みの警告', 'UPF の該当行を確認してください。'),
  'LOAD_ERROR': ('読み込みエラー', 'ファイルのパスやセッションの設定を確認してください。'),
  'LOAD': ('読み込みの警告', 'ファイルのパスやセッションの設定を確認してください。'),
  'WAVE_CONVERT': ('波形の変換の警告', 'Cadence の変換ツール (simvisdbutil / vwdb2vcd) のメッセージです。'
                   '指定した信号 (wave_convert の signals) や波形の中身を確認してください。'),
  # ----- UPF: structure ------------------------------------------------------------------------------------------
  'STRATEGY_AMBIGUOUS': ('方針の優先度が同じ', '同じポートに当てはまる方針の優先度が同じで、どちらが勝つか決まりません (IEEE 1801 ではエラー)。'
                         '要素の指定を細かくするか、どちらかの対象を外してください。'),
  'ELEMENT_NOT_FOUND': ('ドメインの要素が RTL に無い', 'create_power_domain -elements のインスタンス名が RTL の階層と合っているか確認してください。'),
  'MISSING_ISOLATION': ('isolation が無い', '電源が切れる側から電源が入っている側へ出る信号に isolation の方針がありません。set_isolation を追加してください。'),
  'MISSING_LEVEL_SHIFTER': ('レベルシフタが無い', '電圧の違うドメインの間を通る信号に set_level_shifter がありません。'),
  'CONTROL_FROM_CONTROLLED_DOMAIN': ('制御信号が制御される側から来ている', '電源制御の信号は、電源が切れない (always-on) ドメインで作ってください。'),
  'CONTROL_FROM_SWITCHABLE_DOMAIN': ('制御信号が電源を切れるドメインから来ている', '制御信号を作るドメインが OFF になると、制御信号が不定になります。'),
  'CONTROL_NOT_IN_RTL': ('制御信号が RTL に無い', 'UPF に書いた信号名 (階層名) が RTL と合っているか確認してください。'),
  # ----- UPF: pseudo waveform ----------------------------------------------------------------------------------------
  'PSEUDO_SWITCH_TOO_COMPLEX': ('電源スイッチの制御を解けない', '制御ポートが多すぎるため、疑似波形の制御値を求めていません。'),
  'SWITCH_STATE_OVERLAP': ('スイッチの ON と OFF が重なる', '-on_state と -off_state の論理式が同時に真になる制御値があります。'),
  'SWITCH_STATE_GAP': ('スイッチの状態の抜け', 'どの状態 (-on_state / -off_state / -partial_on_state) も真にならない制御値があります。'),
  'PSEUDO_SWITCH_UNSOLVABLE': ('スイッチを入り切りできない', '論理式を満たす制御値がありません。-on_state / -off_state の式を確認してください。'),
  'PSEUDO_SWITCH_UNUSED': ('使われていない電源スイッチ', 'スイッチの出力がどの電源にも使われていません。'),
  'PSEUDO_ISO_INPUT_DRIVERS': ('入力 isolation の送り側が不明', 'RTL が無いため、入力側の isolation を有効にする条件を推定しています。'),
  'PSEUDO_NO_ISOLATION_SIGNAL': ('isolation の有効化信号が無い', '-isolation_signal が無いため、疑似波形では isolation しないまま電源を切ります。'),
  'PSEUDO_NO_RETENTION_SIGNAL': ('リテンションの信号が無い', '-save_signal / -restore_signal を指定してください。'),
  'PSEUDO_UNKNOWN_TARGET': ('シナリオの状態名が無い', 'シナリオの init / goto に書いた状態名が UPF の状態 (PST / add_power_state) にありません。'),
  'PSEUDO_STATE_UNREACHABLE': ('状態に行けない', 'どの電源・制御の組み合わせでもその状態になりません。'),
  'PSEUDO_STATE_NOT_IN_PST': ('PST に無い組み合わせ', 'その状態は PST の状態ではない電源の組み合わせでしか成り立ちません。'),
  'PSEUDO_NO_LEGAL_PATH': ('正当な経路が無い', '1 度に 1 つの電源だけを変えて、PST の正当な状態だけを通る経路がありません。'),
  'PSEUDO_UNKNOWN_DOMAIN': ('ドメイン名が無い', 'シナリオの domain に書いたドメインが UPF にありません。'),
  'PSEUDO_UNCONTROLLABLE': ('入り切りできない電源', 'その電源には電源スイッチも、切り替えられるトップの電源ポートもありません。'),
  'PSEUDO_SCENARIO_ERROR': ('シナリオの書き方の誤り', 'シナリオファイルの該当行を直してください。'),
  'PSEUDO_NEW_SIGNAL': ('UPF に無い信号', 'set で指定した信号は UPF で参照されていません (波形には追加します)。'),
  'PST_STATE_UNREACHABLE': ('行けない PST の状態', '最初の状態から、正当な状態だけを通ってその状態に行けません。'),
  # ----- UPF: waveform -------------------------------------------------------------------------------------------------
  'ISO_NOT_ENABLED': ('isolation が有効になっていない', 'ドメインの電源が OFF / 立ち上がり中なのに isolation が無効です。電源を切る前に isolation を有効にし、'
                      '電源が入りきってから無効にしてください。'),
  'ISO_UNKNOWN': ('isolation の有効化信号が X', 'ドメインが OFF のあいだ、isolation の有効化信号が不定です。'),
  'RET_SAVE_WHILE_OFF': ('電源断中の save', 'リテンションの保存 (save) は電源が入っているあいだに行ってください。'),
  'RET_RESTORE_WHILE_OFF': ('電源断中の restore', 'リテンションの復元 (restore) は電源が入りきってから行ってください。'),
  'PST_ILLEGAL': ('PST に無い電源の組み合わせ', '電源の組み合わせがパワーステートテーブル (PST) のどの状態にも当てはまりません。'),
  'SWITCH_ERROR': ('スイッチの ON と OFF が同時', '電源スイッチの ON と OFF の状態が同時に成り立っています。'),
  'SIGNAL_NOT_FOUND': ('波形に信号が無い', '波形のスコープや信号の対応付け (信号対応タブ) を確認してください。'),
  'STATE_TRANSITION_ILLEGAL': ('禁止された状態遷移', 'describe_state_transition -illegal などで禁止した遷移が起きています。'),
  'RET_NO_RESTORE': ('restore が無い', '電源が入ったあと、リテンションの復元 (restore) がありません。'),
  'RET_NO_SAVE': ('save が無い', '電源を切る前に、リテンションの保存 (save) がありません。'),
  'CONTROL_X': ('制御信号が X / Z', '電源制御の信号が不定です。リセットや PMU の出力を確認してください。'),
  # ----- SDC ----------------------------------------------------------------------------------------------------------
  'CASE_ANALYSIS_CONFLICT': ('case analysis の値の置き換え', '同じ点に別の set_case_analysis があり、あとの値で置き換えています。'),
  'CLOCK_SOURCE_NOT_IN_RTL': ('クロックのソースが RTL に無い', 'create_clock のポート / ピンが RTL の信号と合っているか確認してください。'),
  'GENERATED_CLOCK_ERROR': ('生成クロックの定義の誤り', 'create_generated_clock のオプションを確認してください。'),
  'GENERATED_CLOCK_NO_MASTER': ('生成クロックのマスタが無い', '-source の点にクロックが届いていません。マスタのクロックを先に定義してください。'),
  'GENERATED_CLOCK_MASTER_AMBIGUOUS': ('生成クロックのマスタが複数', '-source の点に複数のクロックが届いています。-master_clock で指定してください。'),
  'EXCEPTION_OBJECT': ('例外の対象の誤り', '-from / -to / -through の対象が、パスの始点 / 終点 / 途中として正しいか確認してください。'),
  'RTL_MODULE_NOT_SCANNED': ('RTL の中身が無いモジュール', 'ファイルリストにそのモジュールのファイルが入っているか確認してください。'),
  'PARTIALLY_CONSTRAINED_PORT': ('バスの一部だけの制約', 'バスの全ビット ([get_ports name]) か、残りのビットにも制約を付けてください。'),
  'UNCONSTRAINED_INPUT': ('入力ディレイが無い', 'タイミングを見るパスがあるのに set_input_delay がありません (そのパスは検証されません)。'),
  'UNCONSTRAINED_OUTPUT': ('出力ディレイが無い', 'タイミングを見るパスがあるのに set_output_delay がありません (そのパスは検証されません)。'),
  'UNCLOCKED_REGISTER': ('クロックの届かないレジスタ', 'クロックの元 (ポート / 分周器の出力) で create_clock / create_generated_clock を定義してください。'),
  'MULTIPLE_CLOCKS_ON_REGISTER': ('1 つのレジスタに複数のクロック', 'クロックの MUX なら set_clock_groups -logically_exclusive か、MUX の選択信号の set_case_analysis を書いてください。'),
  'VIRTUAL_CLOCK_UNUSED': ('使われていない仮想クロック', 'どの入出力ディレイにも使われていない仮想クロックです。'),
  'CLOCK_REACHES_NO_REGISTER': ('レジスタに届かないクロック', 'クロックのソースや RTL の接続を確認してください。'),
  'CDC_TIMED': ('タイミング検証されているクロック乗り換え', '別のソースのクロックの間のパスをタイミング検証しています。同期化回路があるなら set_clock_groups -asynchronous、'
                'set_false_path、または set_max_delay -datapath_only を書いてください。'),
  'MCP_HOLD_NOT_ADJUSTED': ('multicycle の hold を戻していない', 'set_multicycle_path N -setup だけだと hold の検査も N-1 周期ずれます。同じ -from / -to で '
                            'set_multicycle_path N-1 -hold を書いてください。'),
  'CLOCK_NOT_TOGGLING': ('波形でクロックが動いていない', 'テストベンチのクロックや波形のスコープを確認してください。'),
  'CLOCK_PERIOD_MISMATCH': ('クロック周期が波形と違う', 'SDC の -period とシミュレーションのクロック周期が違います。どちらが正しいか確認してください。'),
  'CLOCK_DUTY_MISMATCH': ('デューティが波形と違う', 'SDC の -waveform とシミュレーションのデューティが違います。'),
  'GENERATED_CLOCK_EDGE_MISMATCH': ('生成クロックのエッジがずれている', '生成クロックのエッジがマスタのエッジに乗っていません。-divide_by / -edges を確認してください。'),
  'CASE_ANALYSIS_VIOLATED': ('case analysis の値と違う', 'タイミング解析は固定値を仮定しています。このモードでは、その信号を通るパスは検証されません。'),
  'INPUT_DELAY_EXCEEDED': ('入力が set_input_delay より遅い', 'テストベンチの外部遅延が制約より大きいか、制約が小さすぎます。'),
  'SDC_BAD_ARGS': ('引数の誤り', 'SDC のコマンドの引数を確認してください。'),
  'SDC_BUS_INDEX_UNBRACED': ('波かっこの無いバスのビット指定', 'Vivado / Quartus と同じくビット指定として読みます。どのツールでも通すには {name[3]} と波かっこで囲んでください。'),
  'SDC_CLOCK_NOT_FOUND': ('クロックが無い', 'そのクロックが定義されているか (読み込み順も) 確認してください。'),
  'SDC_CLOCK_REPLACED': ('クロックの置き換え', '同じソースに -add なしで別のクロックを定義したため、前のクロックが置き換えられました。'),
  'SDC_DESIGN': ('設計名の違い', 'current_design と RTL のトップの名前が違います。'),
  'SDC_EMPTY_OBJECTS': ('対象が空', '対象のオブジェクトが無いため、何も設定されていません。'),
  'SDC_IO_DIRECTION': ('ポートの向きが違う', '入力ディレイを出力ポートに付けるなど、向きが合っていません。'),
  'SDC_NOT_EVALUATED': ('評価していないコマンド', 'このビューアでは評価しないコマンドです (空のコレクションを返します)。'),
  'SDC_NO_MATCH': ('名前が見つからない', '問い合わせ (get_ports など) の名前が RTL に見つかりません。名前・階層・バスの書き方を確認してください。'),
  'SDC_OBJECT_KIND': ('オブジェクトの種類が違う', 'このコマンドでは使えない種類のオブジェクトです。'),
  'SDC_OBJECT_NOT_FOUND': ('オブジェクトが無い', '名前が設計に見つかりません。'),
  'SDC_TCL_ERROR': ('Tcl のエラー', 'SDC の Tcl の書き方を確認してください。'),
  'SDC_UNKNOWN_COMMAND': ('未知のコマンド', 'SDC のコマンド名を確認してください。'),
  'SDC_ERROR': ('SDC のエラー', 'SDC の該当行を確認してください。'),
  'SDC_WARNING': ('SDC の警告', 'SDC の該当行を確認してください。'),
  'SDC_INFO': ('SDC の情報', ''),
}

_ON_OFF = {'on': 'ON', 'off': 'OFF'}


def _usage( text ):
  return usage_ja(text) if text else text


def _r( pattern, template ):
  rx = re.compile('^' + pattern + '$', re.S)
  return rx, lambda m: template.format(**m.groupdict())


def _f( pattern, fn ):
  return re.compile('^' + pattern + '$', re.S), fn


_N = r'(?P<{0}>[^\s,;()]+)'


def N( name ):
  return _N.format(name)


_RULES = [
  # ----- UPF: reading ---------------------------------------------------------------------------------------------
  _r(r'unknown power domain "(?P<d>[^"]*)"', '存在しない電源ドメイン "{d}" が指定されています'),
  _r(r'(?P<c>\S+): could not interpret arguments \((?P<e>.*)\)', '{c}: 引数を解釈できませんでした ({e})'),
  _r(r'unknown command "(?P<c>[^"]*)" ignored', '未知のコマンド "{c}" を無視しました'),
  _r(r'Tcl error: (?P<e>.*)', 'Tcl のエラー: {e}'),
  _r(r'puts: (?P<t>.*)', 'puts の出力: {t}'),
  _r(r'isolation (?P<i>\S+) refers to unknown domain (?P<d>\S+)', 'isolation {i} が存在しないドメイン {d} を指しています'),
  _r(r'set_scope (?P<s>\S+) leaves the load_upf scope', 'set_scope {s} で load_upf のスコープの外に出ています'),
  _r(r'supply net (?P<n>\S+) redefined', '電源ネット {n} を定義し直しています'),
  _r(r'associate_supply_set: unknown power domain "(?P<d>[^"]*)"', 'associate_supply_set: 存在しない電源ドメイン "{d}"'),
  _r(r'map_power_switch: unknown power switch (?P<s>\S+)', 'map_power_switch: 存在しない電源スイッチ {s}'),
  _r(r'mapping for unknown strategy (?P<s>\S+) in (?P<d>\S+)', '{d} に無い方針 {s} へのセルの割り当て'),
  _r(r'use_interface_cell: unknown strategy (?P<s>\S+) in (?P<d>\S+)', 'use_interface_cell: {d} に無い方針 {s}'),
  _r(r'add_pst_state (?P<s>\S+): unknown PST (?P<p>\S*)', 'add_pst_state {s}: 存在しない PST {p}'),
  _r(r'add_pst_state (?P<s>\S+): (?P<n>\d+) states for (?P<m>\d+) supplies', 'add_pst_state {s}: 電源 {m} 本に対して状態が {n} 個です'),
  _r(r'describe_state_transition (?P<s>\S+): needs -object and -from/-to or -paired',
     'describe_state_transition {s}: -object と、-from / -to または -paired が必要です'),
  _r(r'add_state_transition (?P<s>\S+): needs an object and -from/-to or -paired',
     'add_state_transition {s}: 対象と、-from / -to または -paired が必要です'),
  # ----- UPF: structure ---------------------------------------------------------------------------------------------
  _r(r'(?P<p>\S+): (?P<k>\S+) strategies (?P<s>.+) have the same precedence \((?P<w>.*)\); IEEE 1801 5\.7\.9 makes this an error, '
     r'upfview uses (?P<u>\S+)', '{p}: {k} の方針 {s} の優先度が同じです ({w})。IEEE 1801 5.7.9 ではエラーです (このツールは {u} を使います)'),
  _r(r'(?P<p>\S+): retention strategies (?P<a>\S+) and (?P<b>\S+) have the same precedence \((?P<w>.*)\); IEEE 1801 5\.7\.9 makes '
     r'this an error, upfview uses (?P<u>\S+)', '{p}: リテンションの方針 {a} と {b} の優先度が同じです ({w})。IEEE 1801 5.7.9 ではエラーです '
     '(このツールは {u} を使います)'),
  _r(r'domain (?P<d>\S+) element (?P<e>\S+) not found in the RTL', 'ドメイン {d} の要素 {e} が RTL にありません'),
  _r(r'(?P<p>\S+): (?P<d>\S+) can be off while (?P<o>.+) is on, but no isolation strategy applies',
     '{p}: {d} が OFF で {o} が ON になることがありますが、isolation の方針が当てはまっていません'),
  _r(r'(?P<p>\S+): (?P<v1>[\d.]+V) \((?P<d1>\S+)\) -> (?P<v2>[\d.]+V) \((?P<d2>\S+)\) without level shifter',
     '{p}: {v1} ({d1}) → {v2} ({d2}) なのにレベルシフタがありません'),
  _f(r'(?P<s>\S+) \((?P<u>[^()]+)\) is generated inside (?P<d>\S+), which it controls',
     lambda m: '%s (%s) が、それ自身が制御するドメイン %s の中で作られています' % (m['s'], _usage(m['u']), m['d'])),
  _f(r'(?P<s>\S+) \((?P<u>[^()]+)\) comes from switchable domain (?P<d>\S+)',
     lambda m: '%s (%s) が、電源を切れるドメイン %s から来ています' % (m['s'], _usage(m['u']), m['d'])),
  _f(r'(?P<s>\S+) \((?P<u>[^()]+)\) not found in the RTL', lambda m: '%s (%s) が RTL にありません' % (m['s'], _usage(m['u']))),
  # ----- UPF: pseudo waveform ----------------------------------------------------------------------------------------
  _r(r'power switch (?P<s>\S+): (?P<n>\d+) control ports, not solved', '電源スイッチ {s}: 制御ポートが {n} 本あり、制御値を求めていません'),
  _r(r'power switch (?P<s>\S+): -on_state and -off_state are both true for (?P<v>.+) \((?P<l>[^()]+)\)',
     '電源スイッチ {s}: {v} のとき -on_state と -off_state が両方とも真になります ({l})'),
  _r(r'power switch (?P<s>\S+): no on / off / partial state is true for (?P<v>.+) \((?P<l>[^()]+)\)',
     '電源スイッチ {s}: {v} のとき、どの状態 (on / off / partial) も真になりません ({l})'),
  _r(r'power switch (?P<s>\S+): no control value makes (?P<o>-\w+) true', '電源スイッチ {s}: {o} を真にする制御値がありません'),
  _r(r'power switch (?P<s>\S+) drives no supply group', '電源スイッチ {s} の出力はどの電源にも使われていません'),
  _r(r'isolation (?P<i>\S+) \(inputs\): drivers unknown without RTL, enabled whenever another switchable domain is off',
     'isolation {i} (入力側): RTL が無いので送り側が分からず、ほかの電源を切れるドメインが OFF のときは常に有効にします'),
  _r(r'isolation (?P<i>\S+) has no -isolation_signal; (?P<d>\S+) is powered down unisolated',
     'isolation {i} に -isolation_signal がありません。{d} は isolation しないまま電源を切ります'),
  _r(r'retention (?P<r>\S+) has no -(?P<k>save|restore)_signal', 'リテンション {r} に -{k}_signal がありません'),
  _f(r'power switch (?P<s>\S+) cannot be turned (?P<o>on|off)',
     lambda m: '電源スイッチ %s を %s にできません' % (m['s'], _ON_OFF[m['o']])),
  _r(r'init: unknown state "(?P<s>[^"]*)" \(all_on used\)', 'init: 状態 "{s}" がありません (すべて ON で始めます)'),
  _r(r'init: state (?P<s>\S+) cannot be reached', 'init: 状態 {s} になる組み合わせがありません'),
  _r(r'goto: unknown state "(?P<s>[^"]*)"', 'goto: 状態 "{s}" がありません'),
  _r(r'goto (?P<t>\S+): no supply / control combination satisfies (?P<o>[^\s.]+(?:/[^\s.]+)*)\.(?P<s>\S+)',
     'goto {t}: {o}.{s} を満たす電源・制御の組み合わせがありません'),
  _r(r'goto (?P<t>\S+): (?P<o>\S+?)\.(?P<s>\S+) is only reachable in a supply combination that is not a PST state',
     'goto {t}: {o}.{s} は PST の状態ではない電源の組み合わせでしか成り立ちません'),
  _r(r'goto (?P<t>\S+): no supply combination reaches it', 'goto {t}: その状態になる電源の組み合わせがありません'),
  _r(r'goto (?P<t>\S+): no path through legal PST states \(one supply change at a time\); direct order used',
     'goto {t}: 1 度に 1 つの電源だけを変えて正当な PST の状態だけを通る経路がありません (直接の順で変えます)'),
  _r(r'domain: unknown power domain "(?P<d>[^"]*)"', 'domain: 電源ドメイン "{d}" がありません'),
  _r(r'domain (?P<d>\S+): its supply (?P<s>\S+) has no power switch or switchable supply port',
     'domain {d}: 電源 {s} には電源スイッチも、切り替えられる電源ポートもありません'),
  _f(r'supply: (?P<s>\S+) is not a top-level supply port(?: \(driven by power switch (?P<w>\S+): use "domain"\))?',
     lambda m: 'supply: %s はトップの電源ポートではありません%s'
     % (m['s'], ' (電源スイッチ %s の出力です。"domain" を使ってください)' % m['w'] if m['w'] else '')),
  _r(r'supply (?P<s>\S+): unknown state "(?P<t>[^"]*)"', 'supply {s}: 状態 "{t}" がありません'),
  _r(r'set: (?P<p>\S+) is not referenced by the UPF \(added to the waveform\)', 'set: {p} は UPF で参照されていません (波形には追加します)'),
  _r(r'(?P<p>\S+) state (?P<s>\S+) cannot be reached from (?P<f>\S+) through legal states \(one supply change at a time\)',
     '{p} の状態 {s} には、{f} から正当な状態だけを通って行けません (1 度に 1 つの電源だけを変える場合)'),
  # scenario syntax (planner adds "line N: ")
  _f(r'line (?P<n>\d+): (?P<m>.*)', lambda m: '%s 行目: %s' % (m['n'], _scenario(m['m']))),
  # ----- UPF: waveform -------------------------------------------------------------------------------------------------
  _r(r'isolation (?P<i>\S+) inactive while (?P<d>\S+) is (?P<s>\S+)', 'isolation {i} が無効のまま、{d} が {s} です'),
  _r(r'isolation (?P<i>\S+) control is X while (?P<d>\S+) is (?P<s>\S+)', 'isolation {i} の有効化信号が X のまま、{d} が {s} です'),
  _f(r'retention (?P<r>\S+) (?P<k>save|restore) asserted while (?P<d>\S+) is (?P<s>\S+)',
     lambda m: 'リテンション %s の%s信号が、%s が %s のあいだに有効になっています'
     % (m['r'], '保存 (save) ' if m['k']=='save' else '復元 (restore) ', m['d'], m['s'])),
  _f(r'retention (?P<r>\S+) (?P<k>save|restore) (?P<e>posedge|negedge) while (?P<d>\S+) is (?P<s>\S+)',
     lambda m: 'リテンション %s の%s信号の%sが、%s が %s のあいだに起きています'
     % (m['r'], '保存 (save) ' if m['k']=='save' else '復元 (restore) ', '立ち上がり' if m['e']=='posedge' else '立ち下がり',
        m['d'], m['s'])),
  _r(r'supply combination is not a state of (?P<p>\S+) \((?P<c>.*)\)', '電源の組み合わせが {p} のどの状態にも当てはまりません ({c})'),
  _r(r'power switch (?P<s>\S+): on and off states true at the same time', '電源スイッチ {s}: ON と OFF の状態が同時に成り立っています'),
  _f(r'UPF signal (?P<p>\S+) not found in the waveform \((?P<u>.*)\)',
     lambda m: 'UPF の信号 %s が波形にありません (%s)' % (m['p'], '、'.join(_usage(u.strip()) for u in m['u'].split(';')))),
  _r(r'(?P<o>\S+): transition (?P<a>\S+) -> (?P<b>\S+) is declared illegal \((?P<w>.*)\)', '{o}: 禁止と宣言された遷移 {a} → {b} が起きています ({w})'),
  _r(r'(?P<d>\S+) powered up without a (?P<r>\S+) restore', '{d} の電源が入りましたが、{r} の復元 (restore) がありません'),
  _r(r'(?P<d>\S+) powered down without a (?P<r>\S+) save since it was powered up',
     '{d} の電源が切れましたが、電源が入ってから {r} の保存 (save) がありません'),
  _f(r'(?P<p>\S+) \((?P<u>[^()]+)\) is X/Z', lambda m: '%s (%s) が X / Z (不定) です' % (m['p'], _usage(m['u']))),
  # ----- SDC: analysis ------------------------------------------------------------------------------------------------------
  _r(r'set_case_analysis (?P<v>\S+) on (?P<n>\S+) replaces the value (?P<o>\S+) set at (?P<w>\S+)',
     'set_case_analysis {v} ({n}) が、{w} で設定した値 {o} を置き換えています'),
  _r(r'clock (?P<c>\S+): source (?P<s>\S+) is not a net of the RTL graph', 'クロック {c}: ソース {s} が RTL の信号にありません'),
  _r(r'generated clock (?P<c>\S+): no clock reaches its -source (?P<s>\S+)(?: \(-master_clock (?P<m>\S+)\))?',
     '生成クロック {c}: -source {s} にクロックが届いていません'),
  _r(r'generated clock (?P<c>\S+): several clocks reach (?P<n>\S+) \((?P<l>[^()]*)\); using (?P<u>\S+), give -master_clock',
     '生成クロック {c}: {n} に複数のクロック ({l}) が届いています。{u} を使います (-master_clock で指定してください)'),
  _r(r'generated clock (?P<c>\S+): (?P<k>\d+) rising edge\(s\) of (?P<s>\S+) do not line up with an edge of the master (?P<m>\S+)',
     '生成クロック {c}: {s} の立ち上がりエッジ {k} 回が、マスタ {m} のエッジに乗っていません'),
  _r(r'generated clock (?P<c>\S+): (?P<e>.*)', '生成クロック {c}: {e}'),
  _r(r'no RTL body found for module\(s\) (?P<m>.+): their registers and logic are unknown',
     'モジュール {m} の RTL の中身がありません (中のレジスタと論理が分かりません)'),
  _f(r'(?P<k>input|output|inout) port (?P<p>\S+): (?P<w>\S+) covers only some bits; bit\(s\) (?P<b>.+) have none',
     lambda m: '%sポート %s: %s が一部のビットにしか付いていません (ビット %s に制約がありません)' % (_DIR[m['k']], m['p'], m['w'], m['b'])),
  _f(r'(?P<k>input|output|inout) port (?P<p>\S+) has timed paths but no (?P<w>\S+) \(the paths are not checked\)',
     lambda m: '%sポート %s にタイミングを見るパスがありますが、%s がありません (そのパスは検証されません)' % (_DIR[m['k']], m['p'], m['w'])),
  _f(r'register (?P<r>\S+) \(clock pin (?P<c>\S+)\) is not reached by any SDC clock(?P<w>.*)',
     lambda m: 'レジスタ %s (クロックピン %s) にはどの SDC クロックも届いていません%s' % (m['r'], m['c'], _unclocked_why(m['w']))),
  _r(r'register (?P<r>\S+) is clocked by (?P<c>.+); they are not exclusive \(set_clock_groups -logically_exclusive / set_case_analysis '
     r'on the clock mux\)', 'レジスタ {r} は {c} で動きます。これらは排他になっていません (クロック MUX なら set_clock_groups '
     '-logically_exclusive か、選択信号の set_case_analysis)'),
  _r(r'virtual clock (?P<c>\S+) is not used by any input / output delay', '仮想クロック {c} はどの入出力ディレイにも使われていません'),
  _r(r'clock (?P<c>\S+) reaches no register of the RTL', 'クロック {c} は RTL のどのレジスタにも届いていません'),
  _r(r'clocks (?P<a>\S+) -> (?P<b>\S+) come from different sources but (?P<n>\d+) path\(s\) between them are timed \(setup (?P<s>[^()]+)\)',
     'クロック {a} → {b} は別のソースから来ていますが、間のパス {n} 本をタイミング検証しています (setup {s})'),
  _r(r'set_multicycle_path (?P<n>\d+) -setup ?(?P<r>.*?) \((?P<w>[^()]+)\): the hold check moves with it, hold relationship is \+(?P<h>.+?) '
     r'on (?P<a>\S+) -> (?P<b>\S+)', 'set_multicycle_path {n} -setup {r} ({w}): hold の検査も一緒にずれ、{a} → {b} の hold の関係が +{h} '
     'になっています'),
  _r(r'clock (?P<c>\S+): source (?P<s>\S+) is not in the waveform', 'クロック {c}: ソース {s} が波形にありません'),
  _r(r'clock (?P<c>\S+): (?P<s>\S+) toggles (?P<n>\d+) time\(s\) in the waveform', 'クロック {c}: 波形で {s} は {n} 回しか変化していません'),
  _r(r'clock (?P<c>\S+): (?P<s>\S+) has period (?P<p>.+?) in the waveform, the SDC says (?P<q>.+)',
     'クロック {c}: 波形の {s} の周期は {p} ですが、SDC では {q} です'),
  _r(r'clock (?P<c>\S+): duty cycle (?P<d>[\d.]+) % in the waveform, the SDC waveform gives (?P<e>[\d.]+) %',
     'クロック {c}: 波形のデューティは {d} % ですが、SDC の -waveform では {e} % です'),
  _r(r'set_case_analysis (?P<v>\S+) (?P<n>\S+): the waveform has (?P<m>\S+) = (?P<w>\d) for (?P<t>.+)',
     'set_case_analysis {v} {n}: 波形では {m} = {w} の区間が {t} あります'),
  _f(r'input (?P<p>\S+) changes (?P<d>.+?) after the (?P<e>rising|falling) edge of (?P<c>\S+) in the waveform; set_input_delay -max is (?P<m>.+)',
     lambda m: '入力 %s が波形で %s の%sの %s 後に変化しています (set_input_delay -max は %s)'
     % (m['p'], m['c'], '立ち上がり' if m['e']=='rising' else '立ち下がり', m['d'], m['m'])),
  _f(r'(?P<c>set_\w+|create_\w+)( [^:]*)?: (?P<m>clock \S+ is not defined|\S+ \S+ is not a valid (?:start|end)point|\S+ \S+ is not on any data path)',
     lambda m: '%s: %s' % (m['c'], _exc_obj(m['m']))),
  # ----- SDC: evaluation ----------------------------------------------------------------------------------------------------
  _f(r'(?P<k>\w+) (?P<n>\S+) is not a valid (?P<w>.+?) here \(expects (?P<e>[^()]+)\)',
     lambda m: '%s %s はここでは %s として使えません (使えるのは %s)' % (m['k'], m['n'], m['w'], m['e'])),
  _r(r'(?P<w>\w+) "(?P<n>[^"]*)" not found in the design', '{w} "{n}" が設計にありません'),
  _r(r'(?P<k>\w+) (?P<n>\S+) is not a clock', '{k} {n} はクロックではありません'),
  _r(r'clock "(?P<c>[^"]*)" is not defined \(yet\)', 'クロック "{c}" が (まだ) 定義されていません'),
  _r(r'clock (?P<c>\S+) is not defined', 'クロック {c} が定義されていません'),
  _r(r'clock (?P<c>\S+) is redefined \(previous definition at line (?P<l>\d+) is replaced\)',
     'クロック {c} を定義し直しています ({l} 行目の定義を置き換えます)'),
  _r(r'clock (?P<c>\S+) on (?P<s>.+) is replaced by (?P<n>\S+) \(no -add\)', '{s} のクロック {c} は {n} に置き換えられました (-add なし)'),
  _r(r'clock (?P<c>\S+) loses source (?P<s>.+) to (?P<n>\S+) \(no -add\)', 'クロック {c} のソース {s} は {n} に取られました (-add なし)'),
  _r(r'-master_clock (?P<c>\S+) is not defined', '-master_clock {c} が定義されていません'),
  _r(r'(?P<c>\S+): no port given \(nothing is constrained\)', '{c}: ポートの指定が無いため、何も制約していません'),
  _f(r'(?P<c>set_\w+) on (?P<d>\w+) port (?P<p>\S+)', lambda m: '%s が%sポート %s に付いています' % (m['c'], _DIR.get(m['d'], m['d']), m['p'])),
  _r(r'set_case_analysis: no object given \(nothing is set\)', 'set_case_analysis: 対象が無いため、何も設定していません'),
  _r(r'(?P<c>\S+): no object \(nothing is set\)', '{c}: 対象が無いため、何も設定していません'),
  _r(r'current_design (?P<d>\S+), but the RTL top is (?P<t>\S+)', 'current_design は {d} ですが、RTL のトップは {t} です'),
  _f(r'(?P<c>get_\w+|all_\w+): no (?P<k>\w+) matched (?P<n>.+)', lambda m: '%s: %s "%s" が見つかりません' % (m['c'], _KIND.get(m['k'], m['k']), m['n'])),
  _r(r'(?P<c>\S+) is not evaluated by sdcview \(returns an empty collection\)', '{c} はこのビューアでは評価しません (空のコレクションを返します)'),
  _r(r'unknown command "(?P<c>[^"]*)"', '未知のコマンド "{c}"'),
  _r(r'\[(?P<n>[^\]]+)\] without braces is read as a bus index .*', '波かっこの無い [{n}] をバスのビット指定として読みました '
     '(Vivado / Quartus と同じ。どのツールでも通すには {{name[{n}]}} と波かっこで囲みます)'),
]

_DIR = {'input': '入力', 'output': '出力', 'inout': '双方向', 'in': '入力', 'out': '出力'}
_KIND = {'port': 'ポート', 'pin': 'ピン', 'cell': 'セル', 'net': 'ネット', 'clock': 'クロック'}

_HINTS = [
  _r(r'constrain the whole bus \(\[get_ports (?P<p>\S+)\]\) or the missing bits', 'バス全体 ([get_ports {p}]) か、残りのビットにも制約を付けてください'),
  _r(r'add (?P<w>\S+) -clock <clock> \.\.\. \[get_ports (?P<p>\S+)\] or a false path',
     '{w} -clock <クロック> ... [get_ports {p}] を追加するか、false path にしてください'),
  _r(r'define the clock at its source \(create_clock / create_generated_clock\)',
     'クロックの元で create_clock / create_generated_clock を定義してください'),
  _r(r'set_clock_groups -asynchronous, set_false_path or set_max_delay for the crossing',
     '乗り換えに set_clock_groups -asynchronous、set_false_path、または set_max_delay を書いてください'),
  _r(r'add set_multicycle_path (?P<n>\d+) -hold (?P<r>.+) with the same -from / -to',
     '同じ -from / -to で set_multicycle_path {n} -hold {r} を追加してください'),
  _f(r'the constraint is (?P<w>slower \(optimistic\)|faster \(pessimistic\)) than the clock in the simulation',
     lambda m: '制約はシミュレーションのクロックより%s' % ('遅い (楽観的: 実際より甘い検証になります)' if m['w'].startswith('slower')
                                                   else '速い (悲観的: 実際より厳しい検証になります)')),
  _r(r'the timing analysis assumes the constant; paths through (?P<n>\S+) are not checked in this mode',
     'タイミング解析は固定値を仮定しています。このモードでは {n} を通るパスは検証されません'),
  _r(r'the external delay in the testbench is larger than the constraint', 'テストベンチの外部遅延が制約より大きくなっています'),
]

_SCENARIO = [
  _r(r'cannot parse "(?P<t>[^"]*)": (?P<e>.*)', '"{t}" を解釈できません: {e}'),
  _r(r'"at" needs a time and a command', '"at" には時刻とコマンドが必要です'),
  _r(r'unknown command "(?P<c>[^"]*)" \((?P<l>.*)\)', '未知のコマンド "{c}" (使えるのは {l})'),
  _r(r'(?P<c>\S+) needs (?P<n>\d+) argument\(s\)', '{c} には引数が {n} 個必要です'),
  _r(r'(?P<c>\S+) needs (?P<a>\d+) to (?P<b>\d+) arguments', '{c} には引数が {a}〜{b} 個必要です'),
  _r(r'domain (?P<d>\S+): expected on or off, got "(?P<g>[^"]*)"', 'domain {d}: on か off を書いてください ("{g}" になっています)'),
  _r(r'init must be the first command \(ignored here\)', 'init は最初のコマンドにしてください (ここでは無視します)'),
  _r(r'only the first init is used', '最初の init だけを使います'),
  _r(r'init is always at t = 0', 'init は常に時刻 0 です'),
  _r(r'bad time "(?P<t>[^"]*)"', '時刻 "{t}" を読めません'),
  _r(r'bad time unit in "(?P<t>[^"]*)"', '"{t}" の時間の単位を読めません'),
  _r(r'bad value "(?P<t>[^"]*)"', '値 "{t}" を読めません'),
  _r(r'unknown option "(?P<o>[^"]*)" \((?P<l>.*)\)', '未知のオプション "{o}" (使えるのは {l})'),
]


def _apply( rules, text ):
  for rx, fn in rules:
    m = rx.match(text)
    if( m ):
      return fn(m)
  return None


def _scenario( text ):
  out = _apply(_SCENARIO, text)
  if( out is None ):
    out = _apply(_RULES, text)
  return out if out is not None else text


def _unclocked_why( text ):
  text = text.strip()
  m = re.match(r'^: it is driven by the register (\S+) \(a divided clock needs create_generated_clock\)$', text)
  if( m ):
    return '。クロックピンはレジスタ %s が駆動しています (分周したクロックには create_generated_clock が必要です)' % m.group(1)
  m = re.match(r'^\(its source: (.+)\)$', text)
  if( m ):
    return ' (元の信号: %s)' % m.group(1)
  return (' ' + text) if text else ''


def _exc_obj( text ):
  m = re.match(r'^clock (\S+) is not defined$', text)
  if( m ):
    return 'クロック %s が定義されていません' % m.group(1)
  m = re.match(r'^(\S+) (\S+) is not a valid (start|end)point$', text)
  if( m ):
    return '%s %s はパスの%sになりません' % (_KIND.get(m.group(1), m.group(1)), m.group(2), '始点' if m.group(3)=='start' else '終点')
  m = re.match(r'^(\S+) (\S+) is not on any data path$', text)
  if( m ):
    return '%s %s はどのデータパスの上にもありません' % (_KIND.get(m.group(1), m.group(1)), m.group(2))
  return text


_LOC = re.compile(r'^(?P<body>.*?) \((?P<loc>[^()\s]+:\d+)\)$', re.S)


def code_ja( code ):
  """(title, what to do) of a finding code; the code itself when it is not known."""
  return CODE_JA.get(code, (code, ''))


def message_ja( code, message ):
  """Japanese text of one finding message ('message  -> hint' as the SDC session writes it)."""
  text = str(message or '')
  hint = ''
  if( '  -> ' in text ):
    text, hint = text.split('  -> ', 1)
  loc = ''
  out = None
  m = _LOC.match(text)
  if( m ):                       # "message (file:line)": translate the message, keep the place
    out = _apply(_RULES, m.group('body'))
    if( out is not None ):
      loc = m.group('loc')
  if( out is None ):
    out = _apply(_RULES, text)
  if( out is None ):
    title = code_ja(code)[0]
    out = '%s: %s' % (title, text) if title!=code else text
  if( loc ):
    out += ' (%s)' % loc
  if( hint ):
    h = _apply(_HINTS, hint.strip())
    out += '  → 対処: ' + (h if h is not None else hint.strip())
  return out


def finding_tip( code, message, severity='' ):
  """Tooltip of a finding row: the Japanese message, what the check means / what to do and the original text."""
  title, todo = code_ja(code)
  lines = [message_ja(code, message), '']
  lines.append('%s%s' % ('[%s] ' % SEVERITY_JA.get(severity, severity) if severity else '', title if title!=code else code))
  if( todo ):
    lines.append(todo)
  lines.append('コード: %s' % code)
  lines.append('原文: %s' % message)
  return '\n'.join(lines)


# ----- pseudo scenario: generated actions ------------------------------------------------------------------------------
_ACTIONS = [
  _r(r'isolation on: (?P<n>.+) \((?P<d>.+) power-down\)', 'isolation を有効: {n} ({d} の電源を切る前)'),
  _r(r'isolation off: (?P<n>.+)', 'isolation を無効: {n}'),
  _f(r'retention (?P<k>save|restore): (?P<r>\S+) \((?P<s>\S+) (?P<g>\S+)\)',
     lambda m: 'リテンションの%s: %s (%s を %s)' % ('保存' if m['k']=='save' else '復元', m['r'], m['g'], m['s'])),
  _f(r'retention (?P<k>save|restore) pulse: (?P<r>\S+) \((?P<w>.+)\)',
     lambda m: 'リテンションの%sパルス: %s (%s)' % ('保存' if m['k']=='save' else '復元', m['r'], m['w'])),
  _r(r'(?P<s>\S+) ack: (?P<p>\S+) = (?P<v>\S+)', '{s} の完了応答 (ack): {p} = {v}'),
  _f(r'supply (?P<s>\S+) (?P<o>on|off)', lambda m: '電源 %s を %s' % (m['s'], _ON_OFF[m['o']])),
  _f(r'switch (?P<s>\S+) (?P<o>on|off) \((?P<v>.*)\)', lambda m: 'スイッチ %s を %s (%s)' % (m['s'], _ON_OFF[m['o']], m['v'])),
  _r(r'already in (?P<t>\S+)', 'すでに {t} です'),
  _r(r'input supply (?P<s>\S+) is off: turned on first', '入力側の電源 {s} が OFF なので、先に ON にします'),
  _f(r'(?P<d>\S+) already (?P<o>on|off)', lambda m: '%s はすでに %s です' % (m['d'], _ON_OFF[m['o']])),
  _r(r'supply (?P<s>\S+) already (?P<t>\S+)', '電源 {s} はすでに {t} です'),
  _r(r'pulse (?P<p>\S+) \((?P<w>.+)\)', 'パルス {p} ({w})'),
]


def action_ja( text ):
  """Japanese text of a generated step of the pseudo scenario (Scenario tab)."""
  text = str(text or '')
  out = _apply(_ACTIONS, text)
  return out if out is not None else text
