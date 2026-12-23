"""Japanese help of the two viewers (Help menu, F1): how to read the screen, the keys, and for the SDC Viewer the
guide to the values of the constraints (sdc_guide).

Each section is (key, title, html); the html starts with an anchor named after the key so that the help dialog can
jump to it.
"""

from html import escape

from ..power.effect import STATUS_INFO
from .reasons import STATUS_JA


def section( key, title, body ):
  return '<a name="%s"></a><h2>%s</h2>%s' % (key, escape(title), body)


def status_table( tool ):
  rows = []
  for status, info in STATUS_INFO.items():
    if( status=='tcl' ):
      continue
    label, meaning = STATUS_JA[status]
    if( tool=='upf' and status=='partial' ):
      meaning = '効いていますが、一部のポートでは別の strategy が勝っています。'
    rows.append('<tr><td style="color:%s;font-weight:bold;padding-right:6px">%s</td><td style="padding-right:8px"><b>%s</b></td>'
                '<td>%s</td></tr>' % (info[2], escape(info[0]), escape(label), escape(meaning)))
  return '<table cellspacing="0" cellpadding="2">%s</table>' % ''.join(rows)


def depth_section( sdc=False ):
  """The hierarchy depth of the block diagram (both viewers)."""
  from ..schematic.build import MAX_BOXES
  state = 'よく使うクロック (枠の色) と SDC のバッジ' if sdc else '電源ドメインと、カーソルの時刻の状態 (灰色の斜線 = OFF など)'
  cells = 'SDC のタグ (IN / OUT / CDC など)' if sdc else 'isolation セル / レベルシフタ'
  return ('depth', 'ブロック図の階層 (深さ)', section('depth', 'ブロック図の階層 (深さ)', """
<p>ブロック図は、ふだんは表示している階層の子のモジュールだけを箱で描きます (<b>深さ 1</b>)。
図の上のバーの <b>階層 − / +</b> (キー <b>[</b> / <b>]</b>) で深さを変えると、子の箱を開いて、その中に一つ下の階層の
モジュールと配線を描きます。深さ 2 = 孫まで、深さ 3 = その下まで、<b>すべて展開</b> (Ctrl+]) = 一番下まで、
<b>1 階層</b> (Ctrl+[) = もとの表示です。</p>
<ul>
<li><b>開いた箱</b>: 上の帯にモジュール名と%sを表示します。左上の <b>−</b> をクリックすると、その箱だけたたみます。</li>
<li><b>中のある閉じた箱</b>: 左下の <b>＋</b> をクリックすると、その箱だけその場で開きます (深さはそのまま)。
右クリックのメニューの「この中を下まですべて展開」で、その箱の下をすべて開きます。開いたりたたんだりしても、その箱は画面の同じ位置に残ります。</li>
<li><b>開いた箱の縁</b>: 左が入力、右が出力のポートです。箱の外の線が一つ上の階層の配線、箱の中の線がそのモジュールの中の配線です。
%sは、箱の縁の内側 (ポート名の手前) に描きます。AXI / AHB / APB のポートは、箱の外と同じようにまとめて 1 本で描きます。</li>
<li>バーの「深さ 2 / 3」 = 表示している深さ / その階層から下の最大の深さ。<b>*</b> は、個別に開いた・たたんだ箱があることを表します。
− で浅くすると個別に開いた箱も閉じ、+ で深くすると個別にたたんだ箱も開きます。</li>
<li>モジュールの箱が %d 個より多くなる深さは、図が大きすぎるため表示しません。＋で見たいところだけ開いてください。</li>
<li>モジュールのダブルクリック (その階層へ移動) は、開いた箱でも同じです。</li>
</ul>
<p>エクスポート: 表示中の図の SVG / PNG は見えているとおり、draw.io (全ページ) は各ページを同じ深さで描きます。
HTML レポートは、図の上の <b>Depth − / +</b> で 1 からその深さまで切り替えられます。
コマンドラインでは <code>report --depth 2</code> (または <code>--depth max</code>) で同じ図を出せます。</p>"""
                                                      % (state, cells, MAX_BOXES)))


def cadence_section( sdc=False ):
  """Cadence waveform databases (SHM / VWDB), both viewers."""
  cfg = 'sdcview.json' if sdc else 'upfview_*.json'
  return ('cadence', 'Cadence の波形 (SHM / VWDB)', section('cadence', 'Cadence の波形 (SHM / VWDB)', """
<p>Xcelium の <b>SHM</b> (<code>waves.shm</code> フォルダの .trn / .dsn) と Verisium Debug の <b>VWDB</b>
(<code>*.vwdb</code> フォルダ) は形式が公開されていないため、Cadence のインストールに付属の変換ツールで VCD にしてから読みます。
SHM は <code>simvisdbutil</code>、VWDB は <code>vwdb2vcd</code> を使います。</p>
<ul>
<li><b>開き方</b>: ファイル &gt; 波形を開く で .shm の中の <b>.trn</b> か <b>.dsn</b> を選ぶか、
ファイル &gt; Cadence の波形フォルダを開く で <b>.shm</b> / <b>.vwdb</b> のフォルダを選びます。
セッションファイル (%s) の <code>"wave"</code> にフォルダを書いても読めます。</li>
<li><b>変換は初回だけ</b>: 変換した VCD はキャッシュのフォルダ (<code>~/.cache/intentview/waves</code>、
環境変数 <code>INTENTVIEW_CACHE</code> で変更) に置き、波形のファイルが変わらない間は再利用します。
ログのタブに変換した VCD の場所が出ます。</li>
<li><b>ツールの場所</b>: PATH → <code>XCELIUM_HOME</code> などの tools/bin → <code>xrun</code> の場所の順に探します。
見つからないときは、環境変数 <code>INTENTVIEW_SIMVISDBUTIL</code> / <code>INTENTVIEW_VWDB2VCD</code>、
またはセッションファイルの <code>"wave_convert": {"simvisdbutil": "..."}</code> で指定します。</li>
<li><b>大きな波形</b>: <code>"wave_convert": {"signals": ["tb_top.u_dut.iso_en", ...]}</code> で、SHM から使う信号だけを
変換すると速くなります (名前は "." でつないだフルパス)。</li>
<li><b>vwdb2vcd の引数</b>: 公開されていないため、よくある形を順に試し、VCD を書き出せた形を覚えます。
うまくいかないときは <code>"wave_convert": {"vwdb2vcd_args": "{db} -o {vcd}"}</code> で指定します
({db} が VWDB、{vcd} が書き出す VCD)。</li>
</ul>
<p>読めないときは、理由と直し方を書いた画面が出ます。コマンドの <code>intentview wave 波形</code> でも、
使ったツール・コマンド・変換した VCD を確かめられます。</p>""" % cfg))


# ----- UPF Power Viewer -------------------------------------------------------------------------------------------
def upf_sections():
  return [
    ('schematic', 'ブロック図', section('schematic', 'ブロック図', """
<p>RTL の 1 つの階層を表示します (<b>階層 +</b> で、下の階層も箱の中に表示できます)。白い箱がモジュール、色の付いた
縁取りが電源ドメインです。カーソルの時刻でドメインが OFF の箱は灰色の斜線、電源の立ち上がり・立ち下がり中は黄色になります。</p>
<ul>
<li><b>ISO 0</b> (AND の形) / <b>ISO 1</b> (OR の形): <code>set_isolation</code> から推定した isolation セルです。
箱の内側 = <code>-location self</code>、外側 = <code>parent</code>。オレンジ = クランプ中 (有効化信号がアクティブ)。</li>
<li><b>LS</b> (三角): 電圧が違うポートに <code>set_level_shifter</code> から推定したレベルシフタです。</li>
<li><b>PSW</b> / <b>RET</b> のバッジ: 電源スイッチ (緑 = ON) とリテンション (SAVE / RSTR はパルス中)。</li>
<li>紫のタグ: UPF のセルだけを駆動する、または UPF のセルだけから駆動されるネット (スイッチの ack、isolation の有効化信号など)。</li>
<li>配線: クロック = 緑、データ (多ビット) / バス = 青、リセットとそのほか = 黒、丸 = 分岐点。</li>
</ul>
<p>ISO / LS のセルや RET / PSW のバッジをダブルクリックすると、そのセルを決めた UPF の記述を開きます。
モジュールをダブルクリックすると、その階層を開きます。</p>""")),
    ('zoom', 'ブロック図の拡大・縮小', section('zoom', 'ブロック図の拡大・縮小', """
<p>図の上のバー: − / + / 倍率、<b>全体表示</b> (F)、<b>幅に合わせる</b> (Shift+F)、<b>100%</b> (Ctrl+1)、Ctrl+ホイール。
拡大・縮小するのはブロック図だけです。</p>
<p><b>高さ自動</b>: 図の倍率に合わせて図のペインの高さが変わり、縮小すると空いた分がタイムチャートに回ります。
図とタイムチャートの間のバーをドラッグすると、図のペインの最大の高さを決められます。</p>""")),
    depth_section(),
    ('timeline', 'タイムチャート', section('timeline', 'タイムチャート', """
<p>電源ドメインの状態、パワーステート、isolation / リテンション / 電源スイッチの制御信号、電源ネットを時間に沿って表示します。
赤い行はチェックで見つかった違反です。</p>
<p>クリック = カーソルの移動、Ctrl+ホイール = 拡大・縮小、Shift+ホイールまたは右ドラッグ = 左右に移動、
名前の欄をダブルクリック = 全体を表示。</p>""")),
    ('statements', 'UPF の記述パネル', section('statements', 'UPF の記述パネル (右、F2)', """
<p>UPF のソースと、記述ごとの状態を表示します。</p>%s
<p>黄色 = カーソルの時刻で動作中の部分 (スイッチの状態、isolation の有効化、save / restore、PST とパワーステート)。
行の末尾のタグは、カーソルの時刻の状態です。記述をクリックすると理由、ダブルクリックするとブロック図で表示します。</p>
<p><b>ポート</b>のタブ: ドメインの境界のポートごとに、勝った strategy を表示します
(IEEE 1801 の優先度: ポートのビット指定 &gt; ポート指定 &gt; インスタンス指定 &gt; ドメイン指定、その次に -no_isolation、
-source と -sink …)。</p>""" % status_table('upf'))),
    ('pseudo', '疑似波形 (シミュレーションなし)', section('pseudo', '疑似波形 (シミュレーションなし)', """
<p>波形を読み込まないと、UPF (+ RTL) から電源制御の手順を生成し、シミュレーションのダンプと同じようにチェックします。
PST のすべての状態を回り、電源を切るときは isolation ON → save → スイッチ OFF → ack、入れるときは
スイッチ ON → ack → restore → isolation OFF の順です。</p>
<p>疑似波形 &gt; シナリオの編集・実行 (Ctrl+R) で、自分の手順 (<code>goto</code>、<code>domain</code>、<code>set</code>、
<code>at</code> …) を実行できます。<b>シナリオ</b>のタブに生成した手順、<b>カバレッジ</b>のタブに通った電源状態と遷移を表示します。</p>""")),
    cadence_section(),
    ('hover', '日本語の説明 (マウスを合わせる)', section('hover', '日本語の説明 (マウスを合わせる)', """
<p>ブロック図の isolation セル / レベルシフタ / PSW・RET のバッジ / モジュール / ポート / 配線 / 紫のタグ、
UPF の記述パネルの記述、タイムチャートの行の名前、チェック結果の行にマウスを合わせると、
何を表しているか (カーソルの時刻の状態も) を日本語で表示します。</p>""")),
    ('keys', 'キー操作', section('keys', 'キー操作', """
<table cellspacing="0" cellpadding="2">
<tr><td style="padding-right:12px"><b>→ / ←</b></td><td>次 / 前の電源イベント</td></tr>
<tr><td><b>Ctrl+→ / Ctrl+←</b></td><td>次 / 前の違反</td></tr>
<tr><td><b>Space</b></td><td>再生 / 一時停止</td></tr>
<tr><td><b>Ctrl+G</b></td><td>指定した時刻へ移動</td></tr>
<tr><td><b>Home / Backspace</b></td><td>トップの階層 / 1 つ上の階層</td></tr>
<tr><td><b>Ctrl+P</b></td><td>電源ネットワーク</td></tr>
<tr><td><b>F / Shift+F / Ctrl+1</b></td><td>ブロック図の全体表示 / 幅に合わせる / 100%</td></tr>
<tr><td><b>] / [</b></td><td>ブロック図の階層を 1 つ深く / 浅く (箱の中に下の階層を描く)</td></tr>
<tr><td><b>Ctrl+] / Ctrl+[</b></td><td>ブロック図の階層をすべて展開 / 1 階層に戻す</td></tr>
<tr><td><b>Ctrl+0</b></td><td>タイムチャート全体を表示</td></tr>
<tr><td><b>F2 / Shift+F2</b></td><td>UPF の記述パネル / 次の完全には効いていない記述</td></tr>
<tr><td><b>Ctrl+R</b></td><td>疑似波形のシナリオの編集・実行</td></tr>
<tr><td><b>F5</b></td><td>再読み込み</td></tr>
</table>""")),
  ]


# ----- SDC Viewer -------------------------------------------------------------------------------------------------
def sdc_legend_sections():
  return [
    ('legend', '画面の見方', section('legend', '画面の見方', """
<p>SDC は本物の Tcl (tclsh / tkinter、または内蔵の MiniTcl) で評価します。<code>get_ports</code>、<code>get_pins</code>、
<code>get_cells</code>、<code>all_registers</code> などは RTL に対して実行します (レジスタはセル <code>&lt;変数名&gt;_reg</code>、
ピンは CK / D / Q)。</p>
<ul>
<li><b>ブロック図</b>: SDC のクロックが通る配線は、そのクロックの色です (灰色: 名前はクロックのようだがクロックが届いていない)。
モジュールの縁取り・副題 = 中のレジスタのクロック。タグ: <b>CLK / GEN</b> クロックの定義点、<b>IN / OUT</b> 入出力ディレイ
(色は基準のクロック)、<b>=0 / =1</b> case analysis、<b>FP / MCn / MAX</b> 例外、<b>CDC</b> 別のクロックのソースから来るデータ
(灰色 = 切ってある、赤 = タイミング検証されたまま)、<b>!</b> 制約のない入出力。タグやバッジをダブルクリックすると、その SDC の記述を開きます。</li>
<li><b>タイムチャート</b>: SDC の理想クロック (共通の時刻 0) と、波形があれば測ったクロック、case analysis の信号、
set_input_delay -max より遅れて到着した入力。クロックの組 (クロックのタブ) やパス (パスのタブ) を選ぶと、
青の矢印 = setup (送りのエッジ → 受けのエッジ)、オレンジの破線 = hold を表示します。
クロックの行をクリックすると、そのクロックの記述・オブジェクト・配線・行をまとめて強調表示します。</li>
<li><b>チェック結果 / クロック / パス / ポート</b> (下): 見つかった問題、クロックどうしの関係の表、RTL のタイミングパス、
入出力ポートの制約。ポートのタブでマウスを合わせると、チップの中に使える時間を計算して表示します。</li>
</ul>""")),
    depth_section(sdc=True),
    ('statements', 'SDC の記述パネル', section('statements', 'SDC の記述パネル (右、F2)', """
<p>SDC のソースと、記述ごとの状態を表示します。</p>%s
<p><b>パス</b>のタブには、選んだ記述が決めているパスと、ほかの記述に負けているパスを表示します。
記述を選ぶと、詳細の下に <b>値の決め方</b> と、その記述の数値を当てはめた計算 (チップの中に使える時間、
周期に対する割合、結果の setup / hold の関係など) を表示します。</p>
<p>優先順位: set_clock_groups &gt; set_false_path &gt; set_max_delay / set_min_delay &gt; set_multicycle_path。
同じ種類の中では -from のオブジェクト &gt; -to のオブジェクト &gt; -through &gt; -from のクロック &gt; -to のクロック、
その次にあとの記述が優先です。</p>""" % status_table('sdc'))),
    cadence_section(sdc=True),
    ('hover', '日本語の説明 (マウスを合わせる)', section('hover', '日本語の説明 (マウスを合わせる)', """
<p>SDC の記述、ブロック図のタグ・バッジ・モジュール・ポート・配線、タイムチャートの行の名前、チェック結果の行に
マウスを合わせると、意味と状態を日本語で表示します。記述の説明の最後には、その種類の制約の値の決め方の要点も出ます。</p>""")),
    ('keys', 'キー操作', section('keys', 'キー操作', """
<table cellspacing="0" cellpadding="2">
<tr><td style="padding-right:12px"><b>F1</b></td><td>SDC の設定値の決め方 (記述を選んでいるときは、その種類の項目)</td></tr>
<tr><td><b>F2 / Shift+F2</b></td><td>SDC の記述パネル / 次の完全には効いていない記述</td></tr>
<tr><td><b>Home / Backspace</b></td><td>トップの階層 / 1 つ上の階層</td></tr>
<tr><td><b>F / Shift+F / Ctrl+1</b></td><td>ブロック図の全体表示 / 幅に合わせる / 100%</td></tr>
<tr><td><b>] / [</b></td><td>ブロック図の階層を 1 つ深く / 浅く (箱の中に下の階層を描く)</td></tr>
<tr><td><b>Ctrl+] / Ctrl+[</b></td><td>ブロック図の階層をすべて展開 / 1 階層に戻す</td></tr>
<tr><td><b>Ctrl+0</b></td><td>タイムチャート全体を表示</td></tr>
<tr><td><b>Esc</b></td><td>setup / hold の矢印を消す</td></tr>
<tr><td><b>F5</b></td><td>再読み込み</td></tr>
</table>""")),
  ]


def sdc_sections():
  """Legend + the guide to the values (one section per kind of constraint) + the viewer settings."""
  from .sdc_guide import TOPICS, topic_html, viewer_html
  intro = section('guide', 'SDC の設定値の決め方', """
<p>SDC の各コマンドについて、<b>何を決めるか</b>、<b>値をどう決めるか</b> (式と例)、<b>このビューアで何を確かめるか</b>を
まとめました。左の一覧から選ぶか、記述を選んで F1 を押すと、その種類の項目を開きます。記述パネルの詳細の下には、
その記述の数値を当てはめた計算も出ます。</p>
<p style="color:#555">例の数値はサンプル (examples/sdc_demo) に合わせた説明用の値です。実際の値は、外部デバイスのデータシート、
ボードの配線、PLL のジッタ、クロックツリーの目標などから決めてください。</p>
<p><b>決める順番の目安</b>: ① クロック (create_clock / create_generated_clock) → ② クロックの不確かさ・レイテンシ・遷移時間 →
③ 入出力ディレイ → ④ クロックグループ (非同期のクロック) → ⑤ 例外 (フォルスパス、マルチサイクル、最大 / 最小遅延) →
⑥ case analysis (モード)。あとから読んだ記述が前の記述を置き換えるので、ファイルもこの順に読ませるのが基本です。</p>""")
  out = sdc_legend_sections()
  out.append(('guide', 'SDC の設定値の決め方', intro))
  for t in TOPICS:
    out.append((t.key, '  ' + t.title, topic_html(t)))
  out.append(('viewer', 'このビューアの設定 (sdcview.json)', viewer_html()))
  return out
