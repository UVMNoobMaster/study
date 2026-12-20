"""Japanese explanations for the rows of the time chart (shown when the mouse is over a row label)."""


def _m( tk, key, default='' ):
  return (tk.meta or {}).get(key, default) or default


CLICK_CLOCK = '\nクリック: このクロックの記述・オブジェクト・ブロック図の配線を強調表示'
SEVERITY_JA = {'error': 'エラー', 'warning': '警告', 'info': '情報'}


def track_tip( tk, gui=True ):
  """Japanese tooltip for one timeline track (UPF and SDC tracks share the same key scheme: kind:name).

  gui=False leaves out the "click: ..." lines (SVG / HTML time charts have no such action).
  """
  text = _track_tip(tk)
  if( not gui ):
    text = '\n'.join(l for l in text.split('\n') if not l.startswith('クリック'))
  return text


GROUP_JA = {
  'Pseudo scenario': '疑似モードのシナリオ: 命令と、そこから生成した操作',
  'Power domains': '電源ドメイン: 各ドメインの電源状態 (ON / OFF / RAMP_UP / RAMP_DOWN)',
  'Power states': 'パワーステート: PST と add_power_state の状態のうち、成立しているもの',
  'Isolation': 'isolation: イネーブルの状態 (ACTIVE = クランプ中)',
  'Retention': 'リテンション: save / restore 信号',
  'Power switches': '電源スイッチ: ON / OFF',
  'Supply nets': '電源ネット: 状態 (FULL_ON / OFF など)',
  'Signals': '波形ファイルの信号',
  'Violations': 'チェックで見つかった違反 (赤 = エラー、オレンジ = 警告)。印にマウスを合わせると内容を表示',
  'SDC clocks (ideal)': 'SDC で定義したクロックの理想波形 (すべてのクロックで時刻 0 をそろえて表示)',
  'Waveform clocks': '波形ファイルで測定したクロック (SDC の周期・波形と比べます)',
  'Case analysis': 'set_case_analysis で値を固定した信号の実際の波形',
  'Inputs (arrival after the clock edge)': 'set_input_delay の範囲を超えて変化した入力ポート',
}


def group_tip( name ):
  """Tooltip for a group header row of the time chart."""
  return GROUP_JA.get(name, name)


def violation_row_tip( code ):
  """Tooltip for the label of a violation row."""
  return 'チェック %s で見つかった違反。帯の印にマウスを合わせると、時刻と内容を表示します' % code


def segment_tip( tk, value, t_from, t_to, fmt_time ):
  """Tooltip for one state segment of a row: 'PD_CPU: OFF (885 ns 〜 1.485 us)'."""
  label = {'scenario:command': 'シナリオ命令', 'scenario:action': '生成した操作'}.get(tk.key, tk.label)
  return '%s: %s (%s 〜 %s)' % (label, value, fmt_time(int(t_from)), fmt_time(int(t_to)))


def violation_tip( v, fmt_time ):
  """Tooltip for a violation mark: time, severity and the check message."""
  span = fmt_time(v.start) if v.end<=v.start else '%s 〜 %s' % (fmt_time(v.start), fmt_time(v.end))
  return '%s %s: %s\n%s' % (SEVERITY_JA.get(v.severity, v.severity), v.code, span, v.message)


def _track_tip( tk ):
  kind, _, name = tk.key.partition(':')
  if( kind=='domain' ):
    return ('電源ドメイン %s の電源状態の時間変化 (ON / OFF / 立ち上がり中など)\n'
            'カーソル時刻の状態がブロック図の色に反映されます' % name)
  if( kind=='supply' ):
    return '電源ネット (供給ネット) %s の状態の時間変化 (FULL_ON / OFF など)' % name
  if( kind=='switch' ):
    dom = _m(tk, 'domain')
    return ('電源スイッチ %s の ON / OFF (制御信号の値から判定)%s'
            % (name, '\n電源を供給するドメイン: %s' % dom if dom else ''))
  if( kind=='iso' ):
    sig = _m(tk, 'signal', '?')
    sense = _m(tk, 'sense', 'high')
    return ('アイソレーション %s (ドメイン %s) のイネーブル信号 %s\n'
            '%s のときに出力をクランプ (固定値に保持) します'
            % (tk.label.split(' (')[0], _m(tk, 'domain', '?'), sig, 'High' if sense=='high' else 'Low'))
  if( kind=='save' ):
    return ('リテンション %s の保存 (save) 信号 %s\n電源を切る前にレジスタの値を保存するタイミングを示します'
            % (tk.label.rsplit(' ', 1)[0], _m(tk, 'signal', '?')))
  if( kind=='restore' ):
    return ('リテンション %s の復元 (restore) 信号 %s\n電源を入れた後に保存した値を戻すタイミングを示します'
            % (tk.label.rsplit(' ', 1)[0], _m(tk, 'signal', '?')))
  if( kind=='pst' ):
    return 'パワーステートテーブル %s のどの状態 (行) に一致しているか' % name
  if( kind=='pstate' ):
    return 'add_power_state で %s に定義した電源状態のうち、どれが成立しているか' % name
  if( kind=='sig' ):
    return '波形ファイルの信号 %s' % name
  if( kind=='scenario' ):
    if( name=='command' ):
      return '疑似モード: シナリオに書いた命令 (いつ何をするか)'
    return '疑似モード: シナリオから生成した操作 (どの制御信号をどう動かしたか)'
  if( kind=='sdc' ):
    return ('SDC のクロック %s の理想波形 (create_clock / create_generated_clock の定義から計算)' % name
            + CLICK_CLOCK)
  if( kind=='wave' ):
    return '波形ファイルで測定したクロック %s の実際の信号 (%s)' % (name, _m(tk, 'wave', '?')) + CLICK_CLOCK
  if( kind=='case' ):
    return ('set_case_analysis で値を固定した %s の実際の波形\n'
            'SDC で固定した値と違う値になっている区間は違反として表示されます\n'
            'クリック: この set_case_analysis の記述を表示' % name)
  if( kind=='in' ):
    return ('入力ポート %s の実際の波形 (set_input_delay の範囲を超えて変化したポート)\n'
            'クリック: このポートの入出力遅延の記述を表示' % name)
  return tk.label


def label_tips( rows ):
  """{track key: tooltip} for the timeline rows (TimelineView.rows.rows)."""
  out = {}
  for kind, label, tk in rows:
    if( kind=='track' and tk is not None ):
      try:
        out[tk.key] = track_tip(tk)
      except Exception:
        out[tk.key] = label
  return out
