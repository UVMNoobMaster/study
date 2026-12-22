"""Japanese tooltips of the block diagram parts (UPF and SDC), as plain text with short lines.

The Qt schematic view and the SVG renderer (HTML report) both call these functions, so the two always
explain the same thing.  ``state`` is the analysis state at the cursor time (or None in a static SVG).
SDC parts carry their text from sdc/schematic.py (attribute / meta 'tip_ja'), UPF parts are explained
here from the inferred cells and badges.
"""

DOMAIN_STATE = {'ON': 'ON (電源が入っている)', 'OFF': 'OFF (電源断)', 'RAMP_UP': 'RAMP UP (電源が入る途中)',
                'RAMP_DOWN': 'RAMP DOWN (電源が切れる途中)', 'PARTIAL': 'PARTIAL (一部の電源だけ入っている)',
                'UNKNOWN': '不明 (制御信号が X)', 'ERROR': 'エラー'}
WIRE_KIND = {'clock': 'クロック', 'data': 'データ', 'control': '制御信号', 'supply': '電源', 'reset': 'リセット',
             'other': '信号'}
_SENSE = {'high': '1 (high) のとき', 'low': '0 (low) のとき'}
_LOCATION = {'self': 'self (ドメインの中)', 'parent': 'parent (一つ上の階層)', 'fanout': 'fanout (受け側)',
             'automatic': 'automatic (ツールが決める)', 'other': 'other'}
_CLAMP = {'0': '0 に固定し', '1': '1 に固定し', 'latch': '直前の値のまま保持し (latch)', 'Z': 'ハイインピーダンス (Z) にし',
          'z': 'ハイインピーダンス (Z) にし'}
_DIRECTION = {'in': '入力', 'out': '出力', 'inout': '双方向', 'input': '入力', 'output': '出力'}


def _v( v ):
  return '%.2fV' % v if v is not None else '?V'


def _where( path ):
  return path or 'トップ'


# ----- UPF cells ---------------------------------------------------------------------------------
def cell_tip( c, state=None ):
  """Isolation cell / level shifter inferred from the UPF (power/cells.CellInfo)."""
  if( c is None ):
    return ''
  port = '%s の%s %s' % (_where(c.inst_path), _DIRECTION.get(c.direction, c.direction), c.port)
  if( c.kind=='ISO' ):
    clamp = _CLAMP.get(c.clamp, '%s に固定し' % c.clamp)
    lines = ['isolation セル (UPF の set_isolation %s、ドメイン %s)' % (c.name, c.domain),
             '役割: %s の電源が切れているあいだ、%s を %s、' % (c.domain, port, clamp),
             '      電源の入っている側に不定値 (X) が伝わらないようにします。',
             '有効化: %s が %s' % (c.signal or '?', _SENSE.get(c.sense, c.sense or '?'))]
    lines.append('置き場所: %s' % _LOCATION.get(c.location, c.location))
    if( c.placement=='fanout_load' ):
      lines.append('点線 = 受け側 (fanout) の入力に置かれるセル')
    if( c.supply ):
      lines.append('セルの電源: %s' % c.supply)
    if( c.lib_cells ):
      lines.append('ライブラリセル: %s' % ', '.join(c.lib_cells))
    lines.append('形: D 字形 = 0 に固定 (AND 型)、丸い形 = 1 に固定 (OR 型)、四角 = latch / Z')
    lines.append('色: オレンジ = isolation が有効 (固定中)、白 = 無効 (信号はそのまま通る)')
    if( state is not None ):
      st = state.get('iso:' + c.strategy)
      lines.append('カーソルの時刻: %s' % {'ACTIVE': '有効 (固定中)', 'INACTIVE': '無効 (そのまま通す)',
                                           'UNKNOWN': '不明 (有効化信号が X)'}.get(st, '-'))
  else:
    lines = ['レベルシフタ (UPF の set_level_shifter %s、ドメイン %s)' % (c.name, c.domain),
             '役割: 電圧の違うドメインの間を通る信号の電圧を変換します',
             '      (%s → %s)。' % (_v(c.v_from), _v(c.v_to)),
             '対象: %s' % port, 'ルール: %s' % {'low_to_high': 'low_to_high (低い電圧 → 高い電圧のときに入れる)',
                                               'high_to_low': 'high_to_low (高い電圧 → 低い電圧のときに入れる)',
                                               'both': 'both (どちら向きでも入れる)'}.get(c.rule, c.rule or '-'),
             '置き場所: %s' % _LOCATION.get(c.location, c.location)]
    if( c.supply ):
      lines.append('セルの電源: %s' % c.supply)
    if( c.lib_cells ):
      lines.append('ライブラリセル: %s' % ', '.join(c.lib_cells))
    lines.append('形: 三角形 (LS)')
  if( c.note ):
    lines.append('補足: %s' % c.note.replace('-no_isolation: no isolation cell', '-no_isolation: isolation セルを入れない')
                 .replace('-no_shift: no level shifter', '-no_shift: レベルシフタを入れない'))
  if( c.overridden ):
    lines.append('このポートで負けた方針: %s' % ', '.join(c.overridden))
  lines.append('ダブルクリック: UPF の記述へ')
  return '\n'.join(lines)


def badge_tip( b, state=None ):
  """Badge at the top right of a module: UPF PSW / RET (power/cells.BadgeInfo) or an SDC badge."""
  if( getattr(b, 'tip_ja', None) ):
    return b.tip_ja
  d = getattr(b, 'detail', {}) or {}
  if( b.kind=='PSW' ):
    lines = ['PSW: パワースイッチ %s' % b.name,
             '役割: このインスタンスの電源 (ドメイン %s) を入り切りするスイッチです。' % b.domain]
    if( d.get('control') ):
      lines.append('制御信号: %s' % d['control'])
    if( d.get('input') ):
      lines.append('入力の電源: %s' % d['input'])
    if( d.get('output') ):
      lines.append('出力の電源: %s (これがドメインの電源)' % d['output'])
    if( d.get('ack') ):
      lines.append('完了信号 (ack): %s' % d['ack'])
    if( d.get('lib_cells') ):
      lines.append('ライブラリセル: %s' % d['lib_cells'])
    lines.append('色: 緑 = ON、灰色 = OFF')
    if( state is not None ):
      st = state.get('switch:' + d.get('key', ''))
      lines.append('カーソルの時刻: %s' % {'ON': 'ON', 'OFF': 'OFF'}.get(st, st or '-'))
    lines.append('ダブルクリック: create_power_switch の記述へ')
    return '\n'.join(lines)
  if( b.kind in ('RET', 'SAVE', 'RSTR') ):
    lines = ['RET: リテンション %s' % b.name,
             '役割: 電源断のあいだもレジスタの値を保持用の電源で覚えておき、',
             '      電源が戻ったら元の値に戻します (ドメイン %s)。' % b.domain]
    if( d.get('save') ):
      lines.append('保存 (save) の信号: %s' % d['save'])
    if( d.get('restore') ):
      lines.append('復元 (restore) の信号: %s' % d['restore'])
    if( d.get('supply') ):
      lines.append('保持用の電源: %s' % d['supply'])
    if( d.get('lib_cells') ):
      lines.append('ライブラリセル: %s' % d['lib_cells'])
    lines.append('表示: SAVE = 保存中、RSTR = 復元中、RET = それ以外')
    if( state is not None ):
      key = d.get('key', '')
      now = '保存中' if state.get('save:' + key)=='ACTIVE' else ('復元中' if state.get('restore:' + key)=='ACTIVE' else '-')
      lines.append('カーソルの時刻: %s' % now)
    lines.append('ダブルクリック: set_retention の記述へ')
    return '\n'.join(lines)
  lines = ['%s %s' % (b.kind, b.name)] + ['%s: %s' % kv for kv in d.items() if kv[1] and kv[0]!='key']
  return '\n'.join(lines)


def tag_tip( c ):
  """SDC tag next to a port (CLK, GEN, IN, OUT, =0, FP, MCn, MAX, CDC, !)."""
  return getattr(c, 'tip_ja', None) or getattr(c, 'tip', '')


def deco_tip( d, state=None ):
  if( d.kind=='TAG' ):
    return tag_tip(d.meta)
  return cell_tip(d.meta, state) if d.meta is not None else d.label


# ----- nodes / pins / wires -----------------------------------------------------------------------
def _open_lines( m ):
  """What an open / closable box says about its inside (lines starting with クリック are GUI-only)."""
  if( m.get('expanded') ):
    return ['この箱は中の階層をその場で展開して表示しています (中のモジュールと配線)',
            'クリック (左上の −): たたむ']
  if( m.get('expandable') ):
    return ['クリック (左下の ＋): この中をその場で展開して表示']
  return []


def node_tip( node, state=None ):
  """Module box, power switch, power domain or supply of a block diagram."""
  m = node.meta
  if( m.get('tip_ja') ):
    text = m['tip_ja']
    extra = _open_lines(m)
    if( extra ):
      text += '\n' + '\n'.join(extra)
    if( m.get('has_children') ):
      text += '\nダブルクリック: 中の階層を開く'
    return text
  if( node.kind=='inst' ):
    lines = ['インスタンス %s (モジュール %s)' % (m.get('path') or node.title, m.get('module', '?'))]
    if( m.get('domain') ):
      lines.append('電源ドメイン: %s%s' % (node.subtitle or m['domain'], _domain_note(m)))
      if( state is not None ):
        st = state.get('domain:' + m['domain'])
        if( st ):
          lines.append('カーソルの時刻の状態: %s' % DOMAIN_STATE.get(st, st))
      lines.append('色: 白 = ON、灰色の斜線 = OFF、黄色 = RAMP、赤 = 不明')
    kinds = [b.kind for b in m.get('badges', [])]
    if( kinds ):
      lines.append('右上のバッジ: %s' % '、'.join({'PSW': 'PSW = パワースイッチ', 'RET': 'RET = リテンション'}.get(k, k)
                                                for k in dict.fromkeys(kinds)))
    if( m.get('black_box') ):
      lines.append('中身の無いモジュール (ブラックボックス)')
    lines.extend(_open_lines(m))
    if( m.get('has_children') ):
      lines.append('ダブルクリック: 中の階層を開く')
    lines.append('左右の小さな記号 = UPF から推定した挿入セル (マウスを合わせると説明)')
    return '\n'.join(lines)
  if( node.kind=='switch' ):
    lines = ['パワースイッチ %s' % m.get('switch', node.title),
             '役割: 左の入力の電源 (vin) を制御信号で入り切りし、右の出力 (vout) をドメインの電源にします。']
    if( node.subtitle ):
      lines.append('ライブラリセル: %s' % node.subtitle)
    if( state is not None ):
      st = state.get('switch:' + m.get('switch', ''))
      if( st ):
        lines.append('カーソルの時刻: %s' % st)
    lines.append('色: 緑 = ON、灰色 = OFF')
    return '\n'.join(lines)
  if( node.kind=='domain' ):
    lines = ['電源ドメイン %s (%s)' % (m.get('domain', node.title), node.subtitle),
             '左の端子 = このドメインが使う電源セット (primary = 主電源、iso / ret = isolation / リテンション用)']
    if( m.get('roots') ):
      lines.append('範囲: %s' % ', '.join(_where(r) for r in m['roots'][:6]))
    if( state is not None ):
      st = state.get('domain:' + m.get('domain', ''))
      if( st ):
        lines.append('カーソルの時刻の状態: %s' % DOMAIN_STATE.get(st, st))
    return '\n'.join(lines)
  if( node.kind=='supply' ):
    return '電源 %s\n設計の外から来る電源 (電源ポート)。赤い線 = 電源の配線 (灰色 = OFF)' % node.title
  if( node.kind in ('upf_in', 'upf_out') ):
    lines = ['UPF が参照する信号 (RTL の配線ではなく、UPF の中でつながる)']
    for u in m.get('usage', []):
      lines.append('・%s' % usage_ja(u))
    if( node.kind=='upf_in' ):
      lines.append('← = UPF の部品 (スイッチの ack など) からこの信号へ')
    else:
      lines.append('▸ = この信号が UPF の部品 (スイッチ・isolation・リテンション) を動かす')
    return '\n'.join(lines)
  return node.title


def _domain_note( m ):
  psw = [b.name for b in m.get('badges', []) if b.kind=='PSW']
  return ' (パワースイッチ %s で電源を入り切り)' % ', '.join(psw) if psw else ''


def halo_tip( node ):
  if( node.meta.get('tip_halo_ja') ):
    return node.meta['tip_halo_ja']
  if( node.kind=='supply' ):
    return '電源ネット %s (赤い枠 = 電源ネット / 電源ポート)' % node.title
  d = node.meta.get('domain', '')
  if( not d ):
    return ''
  return '電源ドメイン %s の範囲 (枠の色はドメインごと。点線 = パワースイッチ)' % d


def scope_port_tip( node, scope_title='' ):
  port = node.meta.get('port')
  inp = node.kind=='scope_in'
  lines = ['このスコープ%s の%sポート %s%s' % (' (%s)' % scope_title if scope_title else '', '入力' if inp else '出力',
                                               node.title, ' [%s]' % port.width if port is not None and port.width and
                                               str(port.width)!='1' else '')]
  lines.append('上の階層からの信号がここから入ります' if inp else 'ここから上の階層へ出ていきます')
  if( port is not None and getattr(port, 'comment', '') ):
    lines.append('説明 (RTL のコメント): %s' % port.comment)
  if( node.meta.get('tip_ja') ):
    lines.append(node.meta['tip_ja'])
  return '\n'.join(lines)


def pin_tip( node, pin, side, decos=() ):
  """Port label inside a module box."""
  inst = node.meta.get('path') or node.title
  width = ' [%d]' % pin.width if pin.width and pin.width>1 else ''
  members = pin.meta.get('bundle')
  lines = ['%s の%sポート %s%s' % (inst, '入力' if side=='in' else '出力', pin.label or pin.name, width)]
  if( members ):
    lines.append('まとめて表示しているポート: %s' % ', '.join(m.name if hasattr(m, 'name') else str(m) for m in members[:8]))
  port = pin.meta.get('port')
  if( port is not None and getattr(port, 'comment', '') ):
    lines.append('説明 (RTL のコメント): %s' % port.comment)
  for d in decos:
    if( d.kind=='TAG' ):
      lines.append('%s: %s' % (d.label, tag_tip(d.meta).split('\n', 1)[0]))
    elif( d.meta is not None ):
      c = d.meta
      if( c.kind=='ISO' ):
        lines.append('isolation セル %s: 電源断のあいだ %sます' % (c.name, _CLAMP.get(c.clamp, '%s に固定し' % c.clamp)))
      else:
        lines.append('レベルシフタ %s: %s → %s' % (c.name, _v(c.v_from), _v(c.v_to)))
  return '\n'.join(lines)


def edge_port_tip( node, decos=() ):
  """Port name on the edge of a box that shows its inside (layout kinds 'port_in' / 'port_out')."""
  pin = (node.outputs or node.inputs)[0]
  text = pin_tip(node, pin, 'in' if node.kind=='port_in' else 'out', decos)
  return text + '\n箱の縁の端子: 箱の外の線 = 一つ上の階層の配線、箱の中の線 = このモジュールの中の配線'


def usage_ja( u ):
  """'switch SW_CPU control sw_en' / 'isolation ISO_CPU' / 'retention RET_CPU save' -> Japanese."""
  p = u.split()
  kind = p[0] if p else ''
  is_switch = kind=='switch' and len(p)>=3
  is_iso = kind=='isolation' and len(p)>=2
  is_ret = kind=='retention' and len(p)>=3
  if( is_switch ):
    if( p[2]=='control' ):
      return 'パワースイッチ %s の制御信号%s' % (p[1], ' (%s)' % p[3] if len(p)>3 else '')
    if( p[2]=='ack' ):
      return 'パワースイッチ %s の完了信号 (ack%s): 電源が入りきったことを知らせる' % (p[1], ' %s' % p[3] if len(p)>3 else '')
  if( is_iso ):
    return 'isolation %s の有効化信号' % p[1]
  if( is_ret ):
    return 'リテンション %s の%s信号' % (p[1], '保存 (save) の' if p[2]=='save' else '復元 (restore) の')
  return u


def wire_tip( wire, state=None ):
  m = wire.meta
  lines = ['ネット %s%s' % (wire.net, ' [%d ビット]' % wire.width if wire.width and wire.width>1 else '')]
  if( m.get('tip_ja') ):
    lines.append(m['tip_ja'])
  else:
    kind = WIRE_KIND.get(wire.kind, wire.kind)
    lines.append('種類: %s%s' % (kind, ' (緑の線)' if wire.kind=='clock' else (' (青い太線 = バス)' if wire.kind=='data' else '')))
  for u in m.get('usage', []) or []:
    lines.append('UPF での使われ方: %s' % usage_ja(u))
  if( m.get('group') ):
    lines.append('電源の配線 (赤 = ON、灰色 = OFF)')
    if( state is not None ):
      st = state.get('supply:' + m['group'])
      if( st ):
        lines.append('カーソルの時刻: %s' % st)
  nets = m.get('nets') or []
  if( len(nets)>1 ):
    lines.append('まとめて表示しているネット: %s%s' % (', '.join(nets[:10]), ' …' if len(nets)>10 else ''))
  loads = m.get('loads') or []
  if( len(loads)>1 ):
    lines.append('つながる先: %d か所 (黒い点 = 分岐)' % len(loads))
  return '\n'.join(lines)


def stub_tip( s ):
  more = getattr(s, 'more', None) or []
  if( more ):
    names = [s.label.rsplit(' +', 1)[0]] + list(more)
    return ('ネット %s\nこのピンの、このスコープの中ではほかにつながる先が無い %d 本のネット (定数を含む)\n'
            '(上や下の階層で使われるか、使われていない信号)'
            % (', '.join(names[:12]) + (' …' if len(names)>12 else ''), len(names)))
  return ('ネット %s\nこのスコープの中ではほかにつながる先がありません\n(上や下の階層で使われるか、使われていない信号)' % s.label)


def frame_tip( geo ):
  meta = geo.frame_meta or {}
  lines = ['スコープ %s の境界' % geo.frame_title]
  if( meta.get('tip_ja') ):
    lines.append(meta['tip_ja'])
  elif( meta.get('domain_label') ):
    lines.append('{ } の中 = このスコープの電源ドメインと電圧 (枠の色がドメインの色)')
  lines.append('左の五角形 = 入力ポート、右の五角形 = 出力ポート (名前は枠の外)')
  lines.append('ダブルクリック (モジュール): 中を開く / Backspace: 一つ上へ')
  return '\n'.join(lines)


def state_tip( dname, st ):
  return '電源ドメイン %s の状態 (カーソルの時刻): %s' % (dname, DOMAIN_STATE.get(st, st or '-'))
