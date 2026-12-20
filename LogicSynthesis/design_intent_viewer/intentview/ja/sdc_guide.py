"""How to decide the values of SDC constraints (Japanese help of the SDC Viewer).

- TOPICS: one entry per kind of constraint: what to decide, how to decide it (formulas), an example, what to
  check in the viewer and the references.
- guide_html(): the whole guide (Help > SDC の設定値の決め方, F1).
- context_html(rep, sid): the part for one statement, with the numbers of that statement worked out (time left
  inside the chip for an I/O delay, uncertainty as a share of the period, the resulting setup / hold of a
  multicycle path, ...).
- port_budget(session, row): the same budget for a port of the Ports tab.
"""

from collections import OrderedDict
from html import escape


class Topic:

  def __init__( self, key, cmds, title, decide, how, example, check, refs, summary ):
    self.key = key
    self.cmds = cmds
    self.title = title
    self.decide = decide
    self.how = how
    self.example = example
    self.check = check
    self.refs = refs
    self.summary = summary


_UG903 = 'https://docs.amd.com/r/en-US/ug903-vivado-using-constraints'
REF = {
  'ug949_in': ('AMD UG949: Defining Input Delays', 'https://docs.amd.com/r/2023.1-English/ug949-vivado-design-methodology/Defining-Input-Delays'),
  'ug1387_in': ('AMD UG1387: Defining Input Delays',
                'https://docs.amd.com/r/2025.2-English/ug1387-acap-hardware-ip-platform-dev-methodology/Defining-Input-Delays'),
  'ug1387_out': ('AMD UG1387: Defining Output Delays',
                 'https://docs.amd.com/r/en-US/ug1387-acap-hardware-ip-platform-dev-methodology/Defining-Output-Delays'),
  'ug949_out': ('AMD UG949: Defining Output Delays', 'https://docs.amd.com/r/en-US/ug949-vivado-design-methodology/Defining-Output-Delays'),
  'intel_in': ('Intel Timing Analyzer Cookbook: System Synchronous Input',
               'https://www.intel.com/content/www/us/en/docs/programmable/683081/22-2/system-synchronous-input.html'),
  'intel_out': ('Intel Timing Analyzer Cookbook: System Synchronous Output',
                'https://intel.com/content/www/us/en/docs/programmable/683081/22-2/system-synchronous-output.html'),
  'intel_unc': ('Intel: Set Clock Uncertainty (set_clock_uncertainty)',
                'https://resources.altera.com/quartushelp/19.3/analyze/sta/sta_db_set_clock_uncertainty.htm'),
  'ug835_unc': ('AMD UG835: set_clock_uncertainty', 'https://docs.amd.com/r/2021.2-English/ug835-vivado-tcl-commands/set_clock_uncertainty'),
  'ug949_unc': ('AMD UG949: Additional Uncertainty', 'https://docs.amd.com/r/en-US/ug949-vivado-design-methodology/Additional-Uncertainty'),
  'intel_lat': ('Intel: Set Clock Latency (set_clock_latency)',
                'https://www.intel.com/content/www/us/en/docs/programmable/683243/22-1/set-clock-latency-set-clock-latency.html'),
  'ug903_lat': ('AMD UG903: Clock Latency', 'https://docs.amd.com/r/2023.1-English/ug903-vivado-using-constraints/Clock-Latency'),
  'cdn_cts': ('Cadence Community: purpose of preCTS latency / skew settings',
              'https://community.cadence.com/cadence_technology_forums/f/digital-implementation/47264/purpose-of-prects-stage-latency-skew-setting'),
  'ug903_gen': ('AMD UG903: Generated clock, Example One (division by 2)', _UG903.replace('en-US', '2025.2-English')
                + '/Example-One-Simple-Division-by-2'),
  'intel_gen': ('Intel Timing Analyzer Cookbook: Basic Clock Divider Using -divide_by',
                'https://intel.com/content/www/us/en/docs/programmable/683081/22-2/basic-clock-divider-using-divide-by.html'),
  'intel_groups': ('Intel: Set Clock Groups (set_clock_groups)',
                   'https://www.intel.com/content/www/us/en/docs/programmable/683068/18-1/set-clock-groups-set-clock-groups.html'),
  'intel_clk30042': ('Intel: CLK-30042 Incorrect Clock Group Type',
                     'https://www.intel.com/content/www/us/en/programmable/quartushelp/21.1/da_rules/clk_30042.htm'),
  'ug903_fp': ('AMD UG903: False Paths', 'https://docs.amd.com/r/2025.1-English/ug903-vivado-using-constraints/False-Paths'),
  'ug903_async': ('AMD UG903: Constraining Asynchronous Signals',
                  'https://docs.amd.com/r/2022.1-English/ug903-vivado-using-constraints/Constraining-Asynchronous-Signals'),
  'ug903_mcp': ('AMD UG903: set_multicycle_path Syntax', 'https://docs.amd.com/r/2023.2-English/ug903-vivado-using-constraints/set_multicycle_path-Syntax'),
  'ug903_mcp2': ('AMD UG903: Example Two: Setup=3 / Hold=2 (-end)', _UG903 + '/Example-Two-Setup-3/Hold-2-end'),
  'intel_mcp': ('Intel: Relaxing Setup with Multicycle (set_multicycle_path)',
                'https://intel.com/content/www/us/en/docs/programmable/683243/22-1/relaxing-setup-with-multicycle-set-multicyle.html'),
  'ug949_cdc': ('AMD UG949: Constraints on Individual CDC Paths',
                'https://docs.amd.com/r/en-US/ug949-vivado-design-methodology/Constraints-on-Individual-CDC-Paths'),
  'ug835_max': ('AMD UG835: set_max_delay', 'https://docs.amd.com/r/2024.1-English/ug835-vivado-tcl-commands/set_max_delay'),
  'ug903_case': ('AMD UG903: Case Analysis', 'https://docs.amd.com/r/2022.1-English/ug903-vivado-using-constraints/Case-Analysis'),
  'ug949_case': ('AMD UG949: Case Analysis', 'https://docs.amd.com/r/2021.2-English/ug949-vivado-design-methodology/Case-Analysis'),
}

TOPICS = [
  Topic('clock', ('create_clock',), 'クロック (create_clock)',
        ['<code>-period</code>: 周期 (ns)', '<code>-waveform</code>: 立ち上がりと立ち下がりの時刻 (デューティ)',
         'ソース: クロックが入るポート / ピン (書かなければ仮想クロック)', '<code>-name</code>: クロックの名前'],
        ['周期 = 1 / 周波数。仕様の動作周波数、発振器の周波数、PLL の出力周波数から決めます (例: 200 MHz → 5 ns)。',
         '<code>-waveform {立ち上がり 立ち下がり}</code> を省略すると {0 周期/2} (デューティ 50 %) になります。デューティが 50 % でないとき、'
         '位相がずれているときに書きます。',
         'ソースは、クロックがチップ (ブロック) に入るポート、または PLL / 発振器の出力ピンです。分周器・クロック MUX・クロックゲートの出力は '
         'create_generated_clock にします。',
         'チップのピンには来ないが、入出力ディレイの基準にしたい外部デバイスのクロックは、ソースを書かない仮想クロックにします。',
         '余裕を持たせたいときも周期は実際の値のままにし、余裕は set_clock_uncertainty で足します (周期を変えると入出力ディレイや '
         'multicycle の意味も変わるため)。'],
        'create_clock -name CLK_SYS -period 5.0 [get_ports clk_sys]   ;# 200 MHz\n'
        'create_clock -name VCLK_EXT -period 10.0                     ;# 外部デバイス用の仮想クロック',
        ['SDC オブジェクトのクロック: 周期・ソース・届いているレジスタの数・波形で測った周期', '波形を読むと、測った周期・デューティと比べます '
         '(CLOCK_PERIOD_MISMATCH / CLOCK_DUTY_MISMATCH)', 'クロックの届かないレジスタ (UNCLOCKED_REGISTER)'],
        ['intel_in', 'ug949_unc'],
        '周期 = 1 / 周波数 (仕様・発振器・PLL の出力から)。分周などは create_generated_clock、外部デバイス用は仮想クロック。'),
  Topic('generated', ('create_generated_clock',), '生成クロック (create_generated_clock)',
        ['<code>-source</code>: マスタのクロックが来ている点', '<code>-divide_by</code> / <code>-multiply_by</code> / <code>-edges</code>: 分周・逓倍',
         '対象: 生成クロックが出る点 (分周レジスタの出力など)', '<code>-master_clock</code> / <code>-add</code>: 1 つの点に複数のクロックが来る場合',
         '<code>-invert</code>: 位相の反転'],
        ['RTL で作ったクロック (分周レジスタの出力、クロック MUX・クロックゲートの出力、外部へ送るクロック) に定義します。定義しないと、'
         'その先のレジスタはクロックの届かないレジスタになります。',
         '<code>-source</code> は分周レジスタのクロックピン、またはマスタのクロックのポートです。同じクロックが来ていればどちらでも結果は同じです。',
         '<code>-divide_by</code> は RTL の分周比です (毎周期反転する FF なら 2、N 分周のカウンタなら N)。デューティが 50 % でない分周は '
         '<code>-edges</code> でマスタのエッジ番号 (立ち上がり = 1、立ち下がり = 2、次の立ち上がり = 3 …) を指定します。',
         '<code>-source</code> の点に複数のクロックが来る (MUX の後など) 場合は、<code>-master_clock</code> と <code>-add</code> で 1 つずつ定義します。'],
        'create_generated_clock -name CLK_DIV2 -source [get_pins u_clkdiv/clk_q_reg/CK] -divide_by 2 \\\n'
        '    [get_pins u_clkdiv/clk_q_reg/Q]',
        ['GEN のタグ・バッジ、SDC オブジェクトの周期と「生成クロック (CLK ÷2)」の表示', '波形を読むと、エッジがマスタのエッジに乗っているか (GENERATED_CLOCK_EDGE_MISMATCH)',
         '分周したクロックで動くレジスタにクロックが届いているか'],
        ['ug903_gen', 'intel_gen'],
        '分周レジスタの出力などに定義。-divide_by は RTL の分周比、-source はマスタのクロックピン (またはポート)。'),
  Topic('uncertainty', ('set_clock_uncertainty',), 'クロックの不確かさ (set_clock_uncertainty)',
        ['<code>-setup</code> の値', '<code>-hold</code> の値', '対象: クロック、または <code>-from</code> / <code>-to</code> のクロックの組'],
        ['setup = ジッタ (PLL・発振器) + クロックスキューの見込み (CTS 前) + 余裕。',
         'hold = スキューの見込み (CTS 前) + 余裕。hold は同じエッジどうしで比べるので、周期ごとに変わるジッタは効かず、setup より小さくします。',
         'CTS (クロックツリー合成) の後は実際のスキューが計算されるので、スキューの分を外して小さくします。合成・配置・配線後の段階ごとに '
         'SDC を分けるか、Tcl 変数で切り替えます。',
         'タイミングに余裕を持たせたいときは、周期を変えずにこの値を大きくします。'],
        'set_clock_uncertainty -setup 0.20 [get_clocks CLK_SYS]   ;# ジッタ 0.05 + スキュー見込み 0.10 + 余裕 0.05\n'
        'set_clock_uncertainty -hold  0.05 [get_clocks CLK_SYS]',
        ['この記述を選ぶと、周期に対する割合と、入出力ディレイと合わせてチップ内に使える時間を表示します'],
        ['intel_unc', 'ug835_unc', 'ug949_unc'],
        'setup = ジッタ + スキュー見込み (CTS 前) + 余裕、hold = スキュー見込み + 余裕。CTS 後はスキュー分を外す。'),
  Topic('latency', ('set_clock_latency',), 'クロックのレイテンシ (set_clock_latency)',
        ['<code>-source</code>: チップ (ブロック) の外でクロックにかかる遅延', 'ネットワークレイテンシ (<code>-source</code> なし): CTS 前のクロックツリーの遅延の見込み',
         '<code>-early</code> / <code>-late</code>、<code>-min</code> / <code>-max</code>'],
        ['ソースレイテンシ = クロックの元 (発振器など) からクロックの定義点 (ポート) までの遅延です。ボードの配線などから、早い値を '
         '<code>-early</code>、遅い値を <code>-late</code> にします。',
         'ネットワークレイテンシ = 定義点からレジスタのクロックピンまでの遅延です。CTS 前はクロックが理想 (遅延 0) として扱われるので、'
         '見込みの挿入遅延を書きます。CTS 後は set_propagated_clock で実際の遅延を使います。',
         '入出力ディレイの値にクロックの配線遅延を含めた場合は、ここで同じ遅延を二重に数えないようにします。'],
        'set_clock_latency -source -early 0.2 [get_clocks CLK_SYS]\n'
        'set_clock_latency -source -late  0.5 [get_clocks CLK_SYS]',
        ['この記述を選ぶと、クロックごとのレイテンシを表示します。SDC オブジェクトのクロックの下にも出ます '
         '(このビューアは理想クロックで関係を計算し、レイテンシは表示だけ)'],
        ['intel_lat', 'ug903_lat', 'ug1387_in'],
        'ソース = クロックの元から定義点までの外の遅延 (early / late)。ネットワーク = CTS 前の挿入遅延の見込み。'),
  Topic('transition', ('set_clock_transition', 'set_propagated_clock'), 'クロックの遷移時間・伝搬 (set_clock_transition / set_propagated_clock)',
        ['<code>set_clock_transition</code>: CTS 前のクロックの遷移時間 (スルー)', '<code>set_propagated_clock</code>: CTS 後に実際のクロックツリーを使うか'],
        ['CTS 前はクロックが理想 (遅延・遷移時間 0) として扱われ、楽観的すぎます。実際に近い遷移時間 (クロックツリーの目標値など) を '
         'set_clock_transition で与えます。',
         'CTS 後は set_propagated_clock で実際のクロックツリーの遅延と遷移時間を使います。このとき set_clock_transition やネットワークレイテンシの'
         '見込みは使われません。'],
        'set_clock_transition 0.10 [all_clocks]      ;# CTS 前\n'
        'set_propagated_clock [all_clocks]           ;# CTS 後',
        ['この記述を選ぶと、クロックごとの遷移時間と周期に対する割合を表示します。SDC オブジェクトのクロックの下にも出ます'],
        ['cdn_cts'],
        'CTS 前は実際に近い遷移時間を与え、CTS 後は set_propagated_clock で実際の値を使う。'),
  Topic('input', ('set_input_delay',), '入力ディレイ (set_input_delay)',
        ['<code>-clock</code>: データを送り出す外部デバイスのクロック (仮想クロックのことが多い)', '<code>-max</code>: setup 用 (データが最も遅く着く時刻)',
         '<code>-min</code>: hold 用 (データが最も早く変わる時刻)', '<code>-clock_fall</code>: 立ち下がりで送り出すとき',
         '<code>-add_delay</code>: 同じポートに別のクロックの制約を足すとき'],
        ['同じクロックで動く外部デバイスから受ける (システム同期) 場合:',
         '<b>max</b> = 外部の Tco(max) + データ配線(max) + クロック → 外部デバイス(max) − クロック → このチップ(min)',
         '<b>min</b> = 外部の Tco(min) + データ配線(min) + クロック → 外部デバイス(min) − クロック → このチップ(max)',
         'クロックとデータの配線長がそろっていれば配線の項はほぼ打ち消し合い、max ≒ Tco(max)、min ≒ Tco(min) になります。',
         'チップの中 (入力ポート → 最初のレジスタ) に使える時間 = 周期 − 入力ディレイ max − setup の uncertainty。',
         'クロックのレイテンシを set_clock_latency で別に書いた場合は、クロックの配線の項を入れません。',
         '<code>-add_delay</code> を付けないと、同じポートの前の制約 (別のクロック基準) は置き換えられて消えます。'],
        'set tco_max 2.0 ; set tco_min 0.5   ;# 外部デバイスのデータシート\n'
        'set bd_max  0.3 ; set bd_min  0.1   ;# ボードの配線遅延 (クロックとの差)\n'
        'set_input_delay -clock CLK_SYS -max [expr {$tco_max + $bd_max}] [get_ports din*]\n'
        'set_input_delay -clock CLK_SYS -min [expr {$tco_min + $bd_min}] [get_ports din*]',
        ['この記述を選ぶと、ポートごとにチップ内に使える時間を計算して表示します (ポートのタブでもマウスを合わせると同じ計算)',
         '波形を読むと、実際の到着が -max を超えていないか (INPUT_DELAY_EXCEEDED)', '制約の無い入力 (UNCONSTRAINED_INPUT)',
         '-add_delay の付け忘れで消えた制約 (一部上書き)'],
        ['ug949_in', 'ug1387_in', 'intel_in'],
        'max = Tco(max) + 配線(max) − クロック差、min = Tco(min) + 配線(min) − クロック差。チップ内 = 周期 − max − uncertainty。'),
  Topic('output', ('set_output_delay',), '出力ディレイ (set_output_delay)',
        ['<code>-clock</code>: 外部デバイスがデータを取り込むクロック', '<code>-max</code>: setup 用 (外部の setup 時間 + 配線)',
         '<code>-min</code>: hold 用 (配線 − 外部の hold 時間)', '<code>-clock_fall</code> / <code>-add_delay</code>'],
        ['同じクロックで動く外部デバイスへ送る (システム同期) 場合:',
         '<b>max</b> = 外部の Tsu + データ配線(max) + クロック → このチップ(max) − クロック → 外部デバイス(min)',
         '<b>min</b> = データ配線(min) − 外部の Th + クロック → このチップ(min) − クロック → 外部デバイス(max)',
         '配線長がそろっていれば max ≒ Tsu、min ≒ −Th です (min は負になることが多い)。',
         'チップの中 (最後のレジスタ → 出力ポート) に使える時間 = 周期 − 出力ディレイ max − setup の uncertainty。'],
        'set tsu 1.5 ; set th 0.5            ;# 外部デバイスのデータシート\n'
        'set bd_max 0.3 ; set bd_min 0.1\n'
        'set_output_delay -clock CLK_SYS -max [expr {$tsu + $bd_max}] [get_ports dout*]\n'
        'set_output_delay -clock CLK_SYS -min [expr {$bd_min - $th}]  [get_ports dout*]',
        ['この記述を選ぶと、ポートごとにチップ内に使える時間を計算して表示します', '制約の無い出力 (UNCONSTRAINED_OUTPUT、ブロック図の !)',
         '名前の間違いで何も制約していない記述 (効果なし、SDC_NO_MATCH)'],
        ['ug1387_out', 'ug949_out', 'intel_out'],
        'max = Tsu + 配線(max) + クロック差、min = 配線(min) − Th + クロック差。チップ内 = 周期 − max − uncertainty。'),
  Topic('groups', ('set_clock_groups',), 'クロックグループ (set_clock_groups)',
        ['種類: <code>-asynchronous</code> / <code>-logically_exclusive</code> / <code>-physically_exclusive</code>', '<code>-group</code>: グループに入れるクロック'],
        ['<code>-asynchronous</code>: 別々の発振器など、位相の関係が無いクロック。間のパスは同期化回路で受けることが前提です。',
         '<code>-logically_exclusive</code>: クロック MUX で選ぶクロックのように、どちらも存在するが同時には使わないクロック。',
         '<code>-physically_exclusive</code>: モードごとに同じピンに定義したクロックのように、同時には存在しないクロック。',
         'どれもグループの間のパスをタイミング解析しなくなります。乗り換えの一部に遅延の上限が要る (グレイコードのバスなど) ときは、'
         'set_clock_groups ではなく set_false_path と set_max_delay -datapath_only を組み合わせます (set_clock_groups が最も優先されるため)。'],
        'set_clock_groups -asynchronous -name ASYNC_EXT -group [get_clocks CLK_EXT] \\\n'
        '    -group [get_clocks {CLK_SYS CLK_DIV2}]',
        ['クロックのタブの行列 (切られた組)、CDC タグ (灰色 = 切られている)', '別のソースなのにタイミング検証されている乗り換え (CDC_TIMED)'],
        ['intel_groups', 'intel_clk30042', 'ug903_async'],
        '位相の関係が無い = -asynchronous、MUX で選ぶ = -logically_exclusive、同じピンにモード別 = -physically_exclusive。'),
  Topic('false', ('set_false_path',), 'フォールスパス (set_false_path)',
        ['<code>-from</code> / <code>-to</code> / <code>-through</code>: 切るパス', '<code>-setup</code> / <code>-hold</code>: 片方だけ切るとき (まれ)'],
        ['使う場面: 同期化回路 (2 段 FF など) で受けるクロックの乗り換え、電源投入時に一度だけ書く (ほぼ固定の) 設定レジスタ、'
         'リセットやテスト用の論理。',
         '切ったパスはタイミング解析されないので、本当に検証しなくてよいパスだけに付けます。緩めたいだけで検証は必要なら set_multicycle_path にします。',
         '<code>-from</code> / <code>-to</code> はできるだけ具体的 (レジスタ・ポート) にします。クロックどうしで切ると、その間の全部のパスが対象になります。'],
        'set_false_path -from [get_ports rst_n]          ;# 非同期リセット (同期化回路で受ける)\n'
        'set_false_path -from [get_ports cfg_mode]       ;# 起動時に固定する設定',
        ['この記述を選ぶと、パスのタブに切ったパスの一覧', 'より具体的な記述に負けている記述 (上書き)'],
        ['ug903_fp'],
        '同期化回路の乗り換え・ほぼ固定の設定・リセットやテスト論理だけに。緩めたいだけなら multicycle。'),
  Topic('multicycle', ('set_multicycle_path',), 'マルチサイクルパス (set_multicycle_path)',
        ['N (倍数)', '<code>-setup</code> / <code>-hold</code>', '<code>-start</code> / <code>-end</code>: 送り側 / 受け側のクロックで数えるか', '対象のパス'],
        ['N = 受け側がデータを取り込むまでに許される周期の数です。イネーブルで N 周期に 1 回だけ取り込む回路などで使います。',
         'setup に N を書くと hold の検査も N−1 周期ずれます。同じ -from / -to で hold に N−1 を書いて元に戻します '
         '(同じクロック、または同じ波形のクロックの場合)。',
         '周期の違うクロックの間: 遅い → 速い (受け側が速い) は setup を <code>-end</code> (既定) で N、hold を <code>-end</code> で N−1。'
         '速い → 遅い は setup を <code>-start</code> で N、hold を N−1 (<code>-start</code>、hold の既定)。',
         'hold の倍数を書かないと、hold の検査が厳しくなりすぎます (MCP_HOLD_NOT_ADJUSTED)。'],
        'set_multicycle_path 2 -setup -to [get_cells u_core/u_mac/acc_reg]\n'
        'set_multicycle_path 1 -hold  -to [get_cells u_core/u_mac/acc_reg]',
        ['この記述を選ぶと、結果の setup / hold の関係を表示します', 'クロックのタブ・パスのタブで setup (青) / hold (橙) の矢印',
         'hold を戻していない multicycle (MCP_HOLD_NOT_ADJUSTED)'],
        ['ug903_mcp', 'ug903_mcp2', 'intel_mcp'],
        'N = 取り込みまでに許す周期数。setup に N を書いたら hold に N−1 (同じ -from / -to)。'),
  Topic('maxdelay', ('set_max_delay', 'set_min_delay'), '最大 / 最小遅延 (set_max_delay / set_min_delay)',
        ['値 (ns)', '<code>-datapath_only</code>: クロックのスキュー・ジッタを除いてデータパスだけで比べる', '対象のパス'],
        ['非同期のクロック乗り換えで、グレイコードのバスなど遅延の上限が要るパスは set_max_delay -datapath_only にします。値はふつう送り側の'
         'クロックの周期です (乗り換えのパスに同時に 2 つのデータが乗らないように)。',
         '同期のパスで、周期とは別の上限を付けたいとき (周期の一部だけ使う、外部の要求があるなど) にも使います。',
         'このビューアの優先順位は set_clock_groups > set_false_path > set_max_delay / set_min_delay > set_multicycle_path です。'
         'クロックグループで切ったクロックの間には効きません。'],
        'set_max_delay -datapath_only 5.0 -from [get_cells gray_src_reg*] -to [get_cells gray_dst1_reg*]   ;# 送り側の周期',
        ['この記述を選ぶと、決めたパスのクロックの周期と比べて表示します', 'パスのタブ: この記述が決めたパス・負けたパス'],
        ['ug949_cdc', 'ug835_max', 'ug903_async'],
        'CDC のバスは -datapath_only で送り側の周期。set_clock_groups で切った組には効かない。'),
  Topic('case', ('set_case_analysis',), 'case analysis (set_case_analysis)',
        ['値 (0 / 1)', '対象: モードで固定される信号 (ポート・ピン)'],
        ['モード (機能モード / テストモードなど) ごとに一定の値になる信号 (テストモード、スキャンイネーブル、クロック MUX の選択、設定ピン) に、'
         'そのモードの値を書きます。',
         '機能モードの SDC では test_mode = 0 などにし、テストモードは別の SDC か Tcl 変数で切り替えます。',
         '固定した信号を通るパスは解析されなくなるので、そのモードで本当に固定される信号だけに付けます。'],
        'set_case_analysis 0 [get_ports test_mode]   ;# 機能モード',
        ['この記述を選ぶと、パスのタブに無効になったパス', '波形を読むと、固定したはずの値と違う区間 (CASE_ANALYSIS_VIOLATED)',
         'Tcl 変数 (例: SDC_MODE) を変えて読み直すと、モードごとの違いが見られます'],
        ['ug903_case', 'ug949_case'],
        'モードで固定される信号に、そのモードの値を。テストモードは別 SDC か変数で切り替え。'),
]

_VIEWER = [
  ('sdc', 'SDC ファイルを読む順に並べます。ふつうはクロック → 入出力 → 例外の順です (あとから読んだ記述が前の記述を置き換えるため)。'),
  ('filelist / rtl', 'シミュレーションや論理合成と同じファイルリスト (.f) を指定します。RTL が無いと SDC だけの表示になります。'),
  ('top', 'RTL のトップのモジュール名です。SDC の current_design と同じにします (省略すると自動で探します)。'),
  ('wave', 'シミュレーションの波形 (VCD / FST)。クロックの周期・case analysis の値・入力の到着時刻を SDC と比べます。無くても使えます。'),
  ('sdc_vars', 'SDC の前に設定する Tcl 変数です。モードを切り替える変数 (例: {"SDC_MODE": "scan"}) に使います。'),
  ('sdc_backend', 'Tcl のエンジン (auto / tkinter / tclsh / mini)。ふつうは auto のままにします。'),
  ('bundle_buses', 'ブロック図でバスを 1 本にまとめるか (true / false)。'),
  ('align_ideal', '理想クロックを波形の最初のエッジに合わせて描くか (false: SDC の時刻 0 に合わせる)。'),
]

_BY_CMD = {}
for _t in TOPICS:
  for _c in _t.cmds:
    _BY_CMD[_c] = _t
TOPIC = OrderedDict((t.key, t) for t in TOPICS)


def topic_for( command ):
  """Topic of an SDC command (None when the guide has no entry for it)."""
  return _BY_CMD.get(command)


def _refs_html( keys ):
  return '<br>'.join('<a href="%s">%s</a>' % (escape(REF[k][1], quote=True), escape(REF[k][0])) for k in keys if k in REF)


def topic_html( t, level=2 ):
  h = 'h%d' % level
  out = ['<a name="%s"></a><%s>%s</%s>' % (t.key, h, escape(t.title), h)]
  out.append('<p><b>決めるもの</b></p><ul>%s</ul>' % ''.join('<li>%s</li>' % d for d in t.decide))
  out.append('<p><b>決め方</b></p><ul>%s</ul>' % ''.join('<li>%s</li>' % d for d in t.how))
  out.append('<p><b>例</b></p><pre style="background:#F4F6F8;padding:4px">%s</pre>' % escape(t.example))
  out.append('<p><b>このビューアで確かめること</b></p><ul>%s</ul>' % ''.join('<li>%s</li>' % escape(c) for c in t.check))
  out.append('<p><b>根拠</b><br>%s</p>' % _refs_html(t.refs))
  return ''.join(out)


def viewer_html():
  rows = ''.join('<tr><td style="padding-right:10px"><code>%s</code></td><td>%s</td></tr>' % (escape(k), escape(v))
                 for k, v in _VIEWER)
  return ('<a name="viewer"></a><h2>このビューアの設定 (セッションファイル sdcview.json)</h2>'
          '<p>ファイル &gt; セッションを保存 で今の設定を保存できます。パスはセッションファイルの場所からの相対です。</p>'
          '<table cellspacing="0" cellpadding="2">%s</table>' % rows)


def guide_html( html=False ):
  """Whole guide (HTML for QTextBrowser, or for the HTML report with html=True)."""
  how = ('SDC Viewer の GUI では、記述を選ぶと、その記述の数値を当てはめた計算も記述パネルの下に出ます (F1 でこのヘルプ)。' if html else
         '記述を選んで F1 (または「値の決め方」) を押すと、その種類の項目を開きます。記述パネルの詳細の下には、'
         'その記述の数値を当てはめた計算も出ます。')
  out = ['<h1>SDC の設定値の決め方</h1>',
         '<p>SDC の各コマンドについて、何を決めるか、値をどう決めるか、このビューアで何を確かめるかをまとめました。%s</p>' % how,
         '<p><b>目次</b>: %s</p>' % ' / '.join('<a href="#%s">%s</a>' % (t.key, escape(t.title.split(' (')[0])) for t in TOPICS)
         + ' / <a href="#viewer">このビューアの設定</a>',
         '<p style="color:#555">数値の例はサンプル (examples/sdc_demo) に合わせた説明用の値です。実際の値は、外部デバイスのデータシート、'
         'ボードの配線、PLL のジッタ、クロックツリーの目標などから決めてください。</p>']
  for t in TOPICS:
    out.append(topic_html(t))
  out.append(viewer_html())
  return '<div style="font-size:10pt">%s</div>' % ''.join(out)


# ----- the numbers of one statement -----------------------------------------------------------------------------------
_GROUP_KIND = {'asynchronous': '非同期', 'logically_exclusive': '論理的に排他', 'physically_exclusive': '物理的に排他'}


def _ns( v ):
  return '%g ns' % v if v is not None else '?'


def _period( si, name ):
  ck = si.clock(name) if name else None
  return ck.period if ck is not None else None


def _unc( si, name, kind='setup' ):
  ck = si.clock(name) if name else None
  if( ck is None ):
    return 0.0
  v = ck.uncertainty.get(kind)
  return v[0] if v else 0.0


def io_budget( si, entry, ports=None ):
  """(text, inside time or None) for one input / output delay entry (ports: the names to show, default its port)."""
  T = _period(si, entry.clock)
  mx = entry.value('max')
  mn = entry.value('min')
  u = _unc(si, entry.clock)
  where = '入力ポート → 最初のレジスタ' if entry.kind=='input' else '最後のレジスタ → 出力ポート'
  names = ports if ports is not None else entry.port
  if( T is None or mx is None ):
    return ('%s: 基準クロック %s の周期が分からないため計算できません' % (names, entry.clock or '(なし)'), None)
  T_eff = T / 2.0 if entry.clock_fall else T       # falling-edge reference: half a period to the next rising edge
  inside = T_eff - mx - u
  parts = ['周期 %s' % _ns(T) if not entry.clock_fall else '半周期 %s (立ち下がり基準)' % _ns(T_eff),
           '− %sディレイ max %s' % ('入力' if entry.kind=='input' else '出力', _ns(mx))]
  if( u ):
    parts.append('− uncertainty %s' % _ns(u))
  text = '%s (%s @%s): チップ内 (%s) に使える時間 = %s = <b>%s</b>' % (names, entry.kind == 'input' and '入力' or '出力',
                                                               entry.clock, where, ' '.join(parts), _ns(round(inside, 4)))
  if( inside<=0 ):
    text += ' <span style="color:#C0392B">(0 以下: 制約が厳しすぎるか、値を間違えています)</span>'
  elif( inside<0.2 * T ):
    text += ' <span style="color:#B9770E">(周期の 2 割未満: 厳しい制約です)</span>'
  if( mn is not None ):
    if( entry.kind=='input' ):
      text += '<br>&nbsp;&nbsp;min %s: データはクロックエッジの %s 後までは変わらない、という仮定です (小さいほど hold が厳しい)' % (_ns(mn), _ns(mn))
    elif( mn<0 ):
      text += ('<br>&nbsp;&nbsp;min %s: 外部の hold を満たすため、出力はクロックエッジの %s 後までは変えてはいけません'
               % (_ns(mn), _ns(-mn)))
    else:
      text += ('<br>&nbsp;&nbsp;min %s: hold の要求は緩く、出力はクロックエッジの %s 前から変わってもよいことになります'
               % (_ns(mn), _ns(mn)))
  return (text, inside)


def port_budget( session, row ):
  """Plain-text budget lines for a port row of the Ports tab (tooltip)."""
  si = session.si
  out = []
  for e in row.get('delays', []):
    text, _ = io_budget(si, e)
    out.append(_plain(text))
  return '\n'.join(out)


def _plain( html ):
  import re
  t = re.sub(r'<br>', '\n', html)
  t = re.sub(r'<[^>]+>', '', t)
  return t.replace('&nbsp;', ' ').replace('&gt;', '>').replace('&lt;', '<').replace('&amp;', '&')


def _numbers( rep, sid ):
  """Lines (HTML) with the values of this statement worked out."""
  si = rep.si
  an = rep.an
  st = rep.stmt(sid)
  e = rep.effects[sid]
  idxs = set(e.traces)
  name = st.name
  out = []
  if( name in ('create_clock', 'create_generated_clock') ):
    for ck in si.clock_history:
      if( ck.idx in idxs and ck.period ):
        regs = len(an.clock_regs.get(ck.name, []))
        duty = ''
        if( len(ck.waveform)==2 ):
          duty = '、デューティ %.0f %%' % ((ck.waveform[1] - ck.waveform[0]) / ck.period * 100)
        kind = '仮想クロック' if ck.virtual else ('生成クロック' if ck.generated else 'クロック')
        extra = ''
        if( ck.generated and ck.master_clock ):
          mp = _period(si, ck.master_clock)
          extra = ' (マスタ %s の %s%s)' % (ck.master_clock, _ns(mp), ' ÷ %d' % ck.divide_by if ck.divide_by else
                                             (' × %d' % ck.multiply_by if ck.multiply_by else ''))
        out.append('%s %s: 周期 %s = %.1f MHz%s%s、レジスタ %d 個' % (kind, ck.name, _ns(ck.period), 1000.0 / ck.period, duty, extra, regs))
  elif( name=='set_clock_uncertainty' ):
    for ck in si.live_clocks():
      for kind, (v, i) in ck.uncertainty.items():
        if( i in idxs and ck.period ):
          out.append('%s の %s uncertainty %s = 周期 %s の %.1f %%' % (ck.name, kind, _ns(v), _ns(ck.period), v / ck.period * 100))
    if( out ):
      out.append('setup の uncertainty は、チップ内に使える時間 (周期 − 入出力ディレイ − uncertainty) をその分だけ減らします')
  elif( name=='set_clock_latency' ):
    for ck in si.live_clocks():
      for kind, (v, i) in ck.latency.items():
        if( i in idxs ):
          out.append('%s の %s レイテンシ %s' % (ck.name, {'source': 'ソース'}.get(kind, kind), _ns(v)))
  elif( name in ('set_input_delay', 'set_output_delay') ):
    groups = OrderedDict()             # ports with the same budget are listed together
    for port, entries in si.io.items():
      for ent in entries:
        if( idxs & set(ent.idxs) ):
          key = (io_budget(si, ent, '')[0], ent.removed_by)
          groups.setdefault(key, (ent, []))[1].append(port)
    for (_, removed_by), (ent, ports) in list(groups.items())[:12]:
      names = ', '.join(ports[:8]) + (' … (ほか %d 個)' % (len(ports) - 8) if len(ports)>8 else '')
      text, _ = io_budget(si, ent, names)
      if( removed_by is not None ):
        text += ' <span style="color:#A0522D">(この制約はあとの記述で置き換えられています: %s)</span>' % escape(an.where(removed_by))
      out.append(text)
  elif( name=='set_clock_transition' ):
    for ck in si.live_clocks():
      if( ck.transition and ck.transition[1] in idxs ):
        out.append('%s の遷移時間 %s%s' % (ck.name, _ns(ck.transition[0]),
                                       ' (周期 %s の %.1f %%)' % (_ns(ck.period), ck.transition[0] / ck.period * 100) if ck.period else ''))
  elif( name in ('set_multicycle_path', 'set_max_delay', 'set_min_delay', 'set_false_path') ):
    pairs = OrderedDict()
    for pt, check, role in rep.paths_of.get(sid, []):
      if( role!='decides' ):
        continue
      g = pairs.setdefault((pt.lclk, pt.cclk), {'paths': set(), 'checks': [], 'pt': pt})
      g['paths'].add((pt.path.start, pt.path.end))
      if( check not in g['checks'] ):
        g['checks'].append(check)
    for (lc, cc), g in list(pairs.items())[:8]:
      pt = g['pt']
      Tl = _period(si, lc)
      Tc = _period(si, cc)
      pair = '%s → %s' % (lc or '(入力ポート)', cc or '(出力ポート)')
      periods = '送り側の周期 %s、受け側の周期 %s' % (_ns(Tl), _ns(Tc))
      n = len(g['paths'])
      if( name=='set_multicycle_path' ):
        rs = pt.setup.rel if pt.setup is not None else None
        rh = pt.hold.rel if pt.hold is not None else None
        out.append('%s (%d パス): 結果の関係 setup %s / hold %s (%s)' % (pair, n, _ns(rs), _ns(rh), periods))
      elif( name in ('set_max_delay', 'set_min_delay') ):
        d = pt.setup if 'setup' in g['checks'] else pt.hold
        out.append('%s (%d パス): 上限 %s (%s)%s' % (pair, n, _ns(d.rel if d is not None else None), periods,
                                                 '。CDC なら送り側の周期以下が目安です' if (Tl and lc!=cc) else ''))
      else:
        out.append('%s (%d パス): %s を切っています' % (pair, n, ' / '.join(g['checks'])))
    if( not pairs ):
      out.extend(_exception_without_paths(rep, name, idxs))
    for f in an.findings:
      if( f.code=='MCP_HOLD_NOT_ADJUSTED' and f.idx in idxs ):
        out.append('<span style="color:#B9770E">hold を戻していません。%s</span>' % escape('同じ -from / -to で ' + f.hint.replace('add ', '')
                                                                                         .replace(' with the same -from / -to', '') + ' を追加'))
  elif( name=='set_clock_groups' ):
    for g in si.groups:
      if( g.idx in idxs ):
        roots = [sorted(set(an.clock_root.get(c, c) for c in grp)) for grp in g.groups]
        out.append('%s (-%s = %s): %s' % (g.name or '(名前なし)', g.kind, _GROUP_KIND.get(g.kind, g.kind),
                                          ' | '.join(' '.join(grp) for grp in g.groups)))
        if( g.kind=='asynchronous' ):
          out.append('元のクロック (ソース): %s — 同じソースのクロックが別のグループにあれば、本当に非同期か確認してください'
                     % ' | '.join(' '.join(r) for r in roots))
  elif( name=='set_case_analysis' ):
    for i, ca in enumerate(si.cases):
      if( ca.idx in idxs ):
        n = sum(1 for _, why in an.disabled if i in (why or []))
        out.append('%s = %s (この値で無効になったパス %d 本)' % (', '.join(o.split(':', 1)[-1] for o in ca.objects), ca.value, n))
  return out


def _exception_without_paths( rep, name, idxs ):
  """Lines for an exception that decides no path (no RTL, or nothing matched): its value against the clocks named."""
  si = rep.si
  out = []
  if( getattr(rep.session, 'design', None) is None ):
    out.append('RTL を読み込んでいないため、パスごとの値は計算していません')
  else:
    out.append('この記述が決めているパスはありません (上の理由を参照)')
  for ex in si.exceptions:
    if( ex.idx not in idxs ):
      continue
    fc = [x.split(':', 1)[1] for x in ex.froms if x.startswith('clock:')]
    tc = [x.split(':', 1)[1] for x in ex.tos if x.startswith('clock:')]
    setup_mcp = ex.kind=='multicycle' and ex.value is not None and ex.setup
    if( ex.kind in ('max_delay', 'min_delay') and ex.value is not None ):
      per = ['%s の周期 %s' % (c, _ns(_period(si, c))) for c in fc + tc if _period(si, c)]
      out.append('値 %s%s' % (_ns(ex.value), (' (' + '、'.join(per) + ')') if per else ''))
    elif( setup_mcp ):
      ref = fc if ex.start else tc
      T = _period(si, ref[0]) if ref else None
      if( T ):
        out.append('setup の関係 = %s の周期 %s × %g = %s (同じ周期のクロックの場合)' % (ref[0], _ns(T), ex.value,
                                                                     _ns(round(T * ex.value, 4))))
  return out


def context_html( rep, sid ):
  """'値の決め方' section for the details pane of one SDC statement (empty when the guide has no topic)."""
  st = rep.stmt(sid)
  t = topic_for(st.name)
  if( t is None or st.kind not in ('upf', 'sdc') ):     # tracked commands (the source map calls them 'upf')
    return ''
  out = ['<hr><p style="margin:2px 0"><b>値の決め方 — %s</b> &nbsp;<a href="guide:%s">ヘルプで詳しく (F1)</a></p>' % (escape(t.title), t.key)]
  out.append('<p style="margin:2px 0">%s</p>' % escape(t.summary))
  try:
    nums = _numbers(rep, sid)
  except Exception as exc:              # the help must never break the panel
    nums = ['(計算できませんでした: %s)' % escape(str(exc))]
  if( nums ):
    out.append('<p style="margin:2px 0"><b>この記述の値</b></p><ul style="margin:2px 0 2px -18px">%s</ul>'
               % ''.join('<li>%s</li>' % n for n in nums))
  return ''.join(out)


def tooltip_lines( command, html=False ):
  """Short '値の決め方' block (HTML) for the statement tooltip (html=True: for the HTML report)."""
  t = topic_for(command)
  if( t is None ):
    return ''
  more = 'このレポートの「SDC の設定値の決め方」' if html else 'F1 (ヘルプ: SDC の設定値の決め方)'
  return ('<br><b>値の決め方</b><br>%s<br><span style="color:#888888">詳しくは %s</span><br>' % (escape(t.summary), more))
