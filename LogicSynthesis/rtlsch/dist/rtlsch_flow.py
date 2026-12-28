"""rtlsch_flow : the stages of a design flow, from logic synthesis to timing sign-off.

A definition file (Tcl) tells which SDC and UPF files are read at which stage and
in which mode, and what the synthesis makes of the modules: wrappers of standard
cells, hard macros such as SRAM, parts that are not synthesized.

  set dir ../sdc
  stdcell {prim_clk_gate prim_sync2}
  macro   {sram_*}
  exclude {sva_*}
  stage syn {Logic synthesis} {
    define SYNTHESIS
    upf ../upf/soc_top.upf
    mode func {Functional} {
      sdc $dir/clocks.sdc $dir/io.sdc $dir/exceptions.sdc
    }
  }
  stage pnr {Place and route} {
    source ../innovus/mmmc.tcl
  }

A stage can read the scripts of the tools with source. Their commands that name
constraints, power intent, macros of the RTL and libraries are understood
(create_constraint_mode, create_analysis_view, set_analysis_view, read_sdc,
read_power_intent, read_hdl, create_library_set, ...), all others are skipped.

Circuits and signals of the test (DFT: design for testability) are named with
dft_signal, dft_block and dft_ignore. The commands that tell a DFT tool about
them are understood, too: define_test_signal, define_scan_chain, set_dft_signal."""
import glob
import gzip
import mmap
import os
import re

from rtlsch_tcl import Tcl, TclError, TclJump, TCL_LIMIT, tcl_list

# usual names of stages and modes, and their titles in the page
TITLES = {
  "syn": "論理合成", "synth": "論理合成", "synthesis": "論理合成", "dft": "DFT", "scan": "DFT", "atpg": "ATPG"
 ,"pnr": "P&R", "par": "P&R", "floorplan": "フロアプラン", "place": "配置", "cts": "CTS", "route": "配線"
 ,"sta": "STA", "signoff": "サインオフ", "eco": "ECO", "sim": "シミュレーション", "lp": "低電力検証", "mmmc": "MMMC"
}
MODES = {
  "func": "通常動作", "functional": "通常動作", "test": "テスト", "scan": "スキャン", "shift": "スキャンシフト", "scan_shift": "スキャンシフト"
 ,"capture": "スキャンキャプチャ", "scan_capture": "スキャンキャプチャ", "atspeed": "実速度キャプチャ", "mbist": "MBIST", "jtag": "JTAG"
}
# what a stage is, by its name, its title or its tool. It decides what the page
# looks at: P&R before the clock tree (pre), with it (post), or not said (pnr)
KINDS = tuple((k, re.compile(r, re.I)) for k, r in (
  ("pnr", r"pnr|p&r$|place_?(and)?_?route|配置配線|(^|[^a-z])par($|[^a-z])|mmmc")
 ,("sta", r"(^|[^a-z])sta($|[^a-z])|sign_?-?off|サインオフ|tempus|primetime")
 ,("dft", r"dft|scan|スキャン")
 ,("syn", r"syn|genus|合成|design compiler")
 ,("pre", r"pre_?-?cts|cts *前|place|floor|配置|フロアプラン")
 ,("post", r"cts|route|配線")
 ,("sim", r"(^|[^a-z])sim|xcelium|シミュレーション")
 ,("pnr", r"innovus|p&r|icc|layout|レイアウト")
))
# commands that say what becomes of modules
RULES = {"stdcell": "cell", "macro": "macro", "exclude": "out", "blackbox": "box", "keep": "keep"}
# commands about the test, and what they are about: signals, blocks, no test
TESTS = {"dft_signal": "sig", "dft_block": "box", "dft_ignore": "no"}
# the words of -kind, and what the page calls them
SIGNALS = {"mode": "mode", "scan_enable": "se", "scan_data": "data", "clock": "clk", "reset": "rst", "jtag": "jtag", "bist": "bist", "other": "etc"}
BLOCKS = {
  "compression": "comp", "occ": "occ", "wrapper": "wrap", "mux": "mux", "scan_ff": "sff", "lockup": "lock"
 ,"jtag": "tap", "bscan": "bscan", "bist": "bist", "bist_interface": "coll", "other": "etc"
}
OWN = ("stage", "mode", "tool", "note", "define", "sdc", "upf", "library")+tuple(RULES)+tuple(TESTS)+("dft_base",)
# commands of the tools that are understood
TOOLS = (
  "create_constraint_mode", "update_constraint_mode", "create_analysis_view", "set_analysis_view", "init_design"
 ,"create_mode", "current_mode", "set_mode", "create_scenario", "current_scenario"
 ,"read_sdc", "read_power_intent", "read_upf", "load_upf", "read_hdl", "analyze"
 ,"create_library_set", "read_libs", "set_dont_touch", "read_mmmc", "read_view_definition", "source"
 ,"define_test_signal", "define_shift_enable", "define_test_mode", "define_scan_chain", "define_dft"
 ,"set_dft_signal", "set_scan_signal"
)
# what a DFT tool uses a signal for, and its kind here. Clocks and resets are
# mostly those of the normal operation, so these commands say nothing about them
USES = tuple((re.compile(r), k) for r, k in (
  (r"clock|clk|oscillator|reset|set_?reset", "")
 ,(r"compress|bypass|mode|constant|control", "mode")
 ,(r"shift_?en|scan_?en|enable", "se")
 ,(r"data|scan_?(in|out)|sd[io]", "data")
))
# those of them without which a stage lacks files: a mistake in them is told
# in the scripts of the tools, too
NEEDED = (
  "create_constraint_mode", "update_constraint_mode", "create_analysis_view", "read_sdc", "read_power_intent"
 ,"read_upf", "load_upf", "read_mmmc", "read_view_definition", "source"
)
# beginnings of commands of the tools that say nothing about files or modules
SILENT = re.compile(
  r"(create|set|update|delete|init|read|write|report|get|define|check|commit|elaborate|syn|place|route|opt|time|link"
  r"|compile|current|add|all|remove|redirect|suppress|puts|date|exec|exit|win|gui|save|load|restore|enc|if)(_|$)"
)
# the line of a command is kept as a first argument that nobody writes: -@12
RE_MARK = re.compile(r" -@(\d+)")
RE_BEFORE = re.compile(r"(?:\s|;|#[^\n]*)*")  # what stands in front of a command
RE_HEAD = re.compile(r"[ \t]*(?:\}[ \t]*)?(?:"+"|".join(OWN+TOOLS)+r")(?=[ \t]+\S)")
RE_BODY = re.compile(r"(?:^|[\s;{])(?:"+"|".join(OWN+TOOLS)+r")[ \t]+\S")
RE_CELL = re.compile(rb"(?:^|[\n;{}])[ \t]*cell[ \t]*\([ \t]*\"?([\w$]+)\"?[ \t]*\)")
RE_MACRO = re.compile(rb"is_macro_cell[ \t]*:[ \t]*\"?true|[\n;{][ \t]*memory[ \t]*\(")
RE_LEF = re.compile(rb"(?:^|\n)[ \t]*MACRO[ \t]+([\w$]+)([\s\S]*?)(?=\n[ \t]*END[ \t]+\1)")
RE_CLASS = re.compile(rb"\n[ \t]*CLASS[ \t]+(\w+)")
RE_MODULE = re.compile(rb"(?:^|\n)[ \t]*module[ \t]+([\w$]+)")
RE_PIN = re.compile(rb"(?<![\w])(?:pin|bus|bundle)[ \t]*\([ \t]*\"?([\w$]+)[^)]*\)\s*\{")
RE_LEF_PIN = re.compile(rb"\n[ \t]*PIN[ \t]+([\w$]+)")
RE_TEST_CELL = re.compile(rb"(?<![\w])test_cell[ \t]*\(")
RE_TEST_TYPE = re.compile(rb"signal_type[ \t]*:[ \t]*\"?test_scan_(in|out|enable)")
RE_TEST_GATE = re.compile(rb"clock_gate_test_pin[ \t]*:[ \t]*\"?true")
RE_FUNCTION = re.compile(rb"(?<![\w])function[ \t]*:")
RE_WAY = re.compile(rb"direction[ \t]*:?[ \t]*\"?(input|output|inout)", re.I)
WAYS = {b"input": "i", b"output": "o", b"inout": "io"}


# A definition file to begin with: what is usually read at which stage
TEMPLATE = """\
# どの段階で、どの SDC と UPF を読むか。モジュールを論理合成でどう扱うか (rtlsch 用、Tcl)
#
#   rtlsch rtl/ --flow my_flow.tcl -o my_top.html
#
# ファイル名を自分の設計に合わせ、使わない段階とモードは消してください。
# 相対パスは、このファイルのフォルダから数えます。* と ? も使えます。
set sdc sdc
set upf upf

# ---------------------------------------------------------------- モジュールの扱い
# stdcell    中身が標準セルになるラッパー (クロックゲート、クロックの切り替え、同期化など)
# macro      合成しないで、できあがったものを置く (SRAM、PLL、PHY など)
# exclude    合成の対象から外す (SVA、性能の測定、デバッグ用など)
# blackbox   別に合成し、ここでは箱として扱うブロック
# keep       最適化で変えない
# 名前はモジュール名で、* が使えます。u_a/u_b のように / を含む名前だけは、トップから見た
# インスタンスの場所になります (トップの直下は /u_a)。
# -cell は置き換わる標準セルの名前、-note は図の詳細に出す説明で、どちらも省略できます。
stdcell prim_clk_gate -cell EX_ICG_X4 -note {クロックゲート}
macro   sram_*        -note {メモリコンパイラで作る}
exclude sva_*         -note {検証用}

# 標準セルとマクロのライブラリ (.lib、.lib.gz、.lef、.v)。名前から扱いを判断します
# library lib/*.lib

# 論理合成で定義するマクロ。`ifdef と translate_off で消えるブロックも分かります
define SYNTHESIS

# ---------------------------------------------------------------- テスト回路 (DFT)
# テスト用の信号とテスト回路は、SDC のモードの違い、名前、セルのピン、つながりから見つけます。
# それで決まらないものを、ここで補います。
# dft_signal テスト用の信号。-kind は mode scan_enable scan_data clock reset jtag bist other
# dft_block  テスト回路のモジュールかインスタンス
# dft_ignore テスト用ではないもの。scan や test が別の意味で名前に入っているとき
# dft_base   DFT 挿入前の RTL。挿入で増えたポートとインスタンスが分かります。トップは -top モジュール名
# dft_signal pad_sel -kind mode
# dft_ignore scan_line_*
# dft_base   ../rtl_before_dft

# ---------------------------------------------------------------- モードの名前
mode func         {通常動作}
mode scan_shift   {スキャンシフト}
mode scan_capture {スキャンキャプチャ}

# ---------------------------------------------------------------- 段階
# 論理合成
#   SDC  クロック、入出力遅延、例外。クロックは理想とし、遅延とスキューは見込みで与える
#   UPF  電源ドメイン、アイソレーション、リテンション。電源の端子とネットまで書いたものを、
#        ここから読む流れもある
stage syn {論理合成} {
  tool Genus
  upf $upf/top.upf
  mode func {
    sdc $sdc/clocks.sdc $sdc/io.sdc $sdc/exceptions.sdc
    sdc $sdc/syn.sdc
  }
}

# DFT 挿入
#   SDC  スキャンのモードが増える。テストのクロックと、set_case_analysis による固定値
#   UPF  論理合成と同じ
stage dft {DFT 挿入} {
  tool Genus
  upf $upf/top.upf
  sdc -mode func         $sdc/clocks.sdc $sdc/io.sdc $sdc/exceptions.sdc $sdc/syn.sdc
  sdc -mode scan_shift   $sdc/scan_shift.sdc   $sdc/syn.sdc
  sdc -mode scan_capture $sdc/scan_capture.sdc $sdc/syn.sdc
}

# P&R
#   SDC  通常動作が中心で、必要ならスキャンのモードも加える。CTS の前は理想クロック、
#        CTS のあとは set_propagated_clock とし、uncertainty からスキューの分を除く
#   UPF  電源の端子、ネット、スイッチまで書いたもの
# create_constraint_mode のある MMMC ファイルは、source でそのまま読めます
stage place {P&R (CTS 前)} {
  tool Innovus
  upf $upf/top_impl.upf
  source innovus/mmmc.tcl
}
stage route {P&R (CTS 後)} {
  tool Innovus
  upf $upf/top_impl.upf
  source innovus/mmmc_post_cts.tcl
}

# STA
#   SDC  すべてのモード。set_propagated_clock と、サインオフの余裕
#   UPF  P&R と同じ
stage sta {STA} {
  tool Tempus
  upf $upf/top_impl.upf
  sdc -mode func         $sdc/clocks.sdc $sdc/io.sdc $sdc/exceptions.sdc $sdc/signoff.sdc
  sdc -mode scan_shift   $sdc/scan_shift.sdc   $sdc/signoff.sdc
  sdc -mode scan_capture $sdc/scan_capture.sdc $sdc/signoff.sdc
}
"""


class Mode:
  """The constraints of one mode, and the analysis views that use it"""

  def __init__(self, key, at):
    self.key = key
    self.at = at          # (path, line)
    self.title = ""
    self.sdc = []         # paths
    self.views = []       # [name, corner, "setup hold"]


class Stage:
  """What one stage reads. sdc is read in all of its modes."""

  def __init__(self, key, at):
    self.key = key
    self.at = at
    self.title = ""
    self.tool = ""
    self.note = ""
    self.defines = []
    self.upf = []
    self.sdc = []
    self.modes = []

  def kind(self):
    """syn, dft, pre, post, pnr, sta, sim, or nothing when it cannot be told"""
    for text in (self.key, self.title, self.tool):
      hit = next((k for k, r in KINDS if r.search(text)), "")
      if( hit ):
        return hit
    return ""


class Rule:
  """What becomes of the modules or instances with these names"""

  def __init__(self, kind, names, at):
    self.kind = kind      # cell, macro, out, box, keep
    self.names = names    # patterns; a name with a / is the path of an instance
    self.at = at
    self.cell = ""        # library cell that stands in the end
    self.note = ""
    self.stages = []      # keys of the stages, none for all


class Test:
  """Signals or blocks that belong to the test, or that do not"""

  def __init__(self, what, names, at):
    self.what = what      # sig, box, no
    self.names = names    # patterns; a name with a / is a path below the top
    self.at = at
    self.kind = ""        # one of SIGNALS or BLOCKS
    self.modules = []     # only in these
    self.note = ""
    self.stages = []
    self.by = ""          # command of a DFT tool that says so
    self.shared = False   # the pin can have a use in the normal operation, too


class Flow(Tcl):
  """Runs a definition file. read(path) gives a text, find(name, folder) the path
  of a file, warn(text) tells about a problem."""

  def __init__(self, read, find, warn):
    super().__init__(self.script, lambda name: find(name, self.folder()))
    self.text_of = read
    self.look_for = find
    self.warn = warn
    self.own = set()       # the definition files: they are looked at strictly
    self.stages = []
    self.rules = []
    self.tests = []
    self.before = []       # RTL before the DFT insertion: (words, folder, place)
    self.libraries = []    # paths
    self.missing = []      # (stage, mode, name)
    self.shared = Stage("", ("", 0))
    self.titles = {}       # titles of the modes for all stages
    self.stage = None
    self.mode = None
    self.near = 0          # line of the last command with a known place
    self.spot = ("", 0, 0) # text that is run, position of the command, line of the text

  # ---- running ----
  def folder(self):
    return os.path.dirname(self.reading[-1]) if self.reading else os.getcwd()

  def define(self, path):
    """Read one definition file."""
    text = self.text_of(path)
    if( text is None ):
      self.warn("not readable: "+path)
      return
    self.own.add(path)
    try:
      self.file(path, text)
    except TclJump:
      self.warn("stopped after %d Tcl commands" % TCL_LIMIT)
    except RecursionError:
      self.warn("the Tcl commands are nested too deeply")

  def file(self, path, text):
    if( path in self.reading ):
      return
    self.reading.append(path)
    was = self.near
    self.near = 1
    try:
      self.body(self.marked(text))
    except TclJump as jump:
      if( jump.kind=="limit" ):
        raise
    finally:
      self.near = was
      self.reading.pop()

  @staticmethod
  def marked(text):
    """Put the number of the line behind the commands that need it"""
    out = []
    for i, line in enumerate(text.split("\n")):
      head = RE_HEAD.match(line)
      out.append(head.group(0)+" -@"+str(i+1)+line[head.end():] if head else line)
    return "\n".join(out)

  def body(self, text):
    """Commands one after the other: an error ends only the one that has it."""
    first = self.near
    i = 0
    while( i<len(text) ):
      spot = (text, i, first)
      try:
        words, i = self.command(text, i)
      except TclError as err:
        # a brace or a quote is missing: nothing can be read from here on
        self.complain(str(err), spot)
        return
      self.spot = spot
      try:
        self.step(words)
      except TclError as err:
        self.complain(str(err), spot, bool(words) and words[0][0] in NEEDED)

  def step(self, words):
    look = bool(words) and self.strict() and words[0][1] is not False
    if( look ):
      name = re.sub(r"^::", "", words[0][0])
      known = name in self.procs or hasattr(self, "do_"+name) or SILENT.match(name) or "$" in name or "[" in name
      if( not known ):
        self.complain("unknown command "+name, self.spot)
        return ""
    return super().step(words)

  def strict(self):
    return bool(self.reading) and self.reading[-1] in self.own

  def complain(self, text, spot, always=False):
    """Tell about a mistake in a definition file, with always also in another
    one. The line is counted from the last mark in front of the command, or
    from the beginning of the text."""
    quiet = not self.reading or not ( always or self.strict() )
    if( quiet ):
      return
    body, at, line = spot
    at = RE_BEFORE.match(body, at).end()
    marks = list(RE_MARK.finditer(body, 0, at))
    if( marks ):
      line = int(marks[-1].group(1))
    line += body.count("\n", marks[-1].end() if marks else 0, at)
    self.warn("%s:%d: %s" % (os.path.basename(self.reading[-1]), line, text))

  def parts(self, a, valued=()):
    """(place, options, other words) of a command. valued: options with a
    value; the tools take a shorter form, too, when it can only mean one"""
    if( a and a[0].startswith("-@") ):
      self.near = int(a[0][2:])
      a = a[1:]
    opts = {}
    rest = []
    i = 0
    while( i<len(a) ):
      name = a[i]
      if( name not in valued and len(name)>2 ):
        full = [v for v in valued if v.startswith(name)]
        name = full[0] if len(full)==1 else name
      if( name in valued and i+1<len(a) ):
        opts.setdefault(name, []).append(a[i+1])
        i += 1
      elif( re.match(r"-[A-Za-z_\d]", a[i]) ):
        opts.setdefault(a[i], [])
      else:
        rest.append(a[i])
      i += 1
    return (self.reading[-1] if self.reading else "", self.near), opts, rest

  @staticmethod
  def words(items):
    return [w for t in items for w in tcl_list(t)]

  # ---- stages and modes ----
  def begin(self, key, at=None):
    """The stage of that name, a new one if there is none yet"""
    item = next((s for s in self.stages if s.key==key), None)
    if( item is None ):
      item = Stage(key, at or (self.reading[-1] if self.reading else "", self.near))
      self.stages.append(item)
    return item

  def here(self):
    """The stage of a command of a tool: outside of all stages, as in an MMMC
    file that is read alone, there is one of its own."""
    return self.stage or self.begin("mmmc")

  def mode_of(self, key, at):
    stage = self.here()
    item = next((m for m in stage.modes if m.key==key), None)
    if( item is None ):
      item = Mode(key, at)
      stage.modes.append(item)
    return item

  @staticmethod
  def named(rest):
    """name ?title? ?body? of a stage or a mode"""
    if( not rest ):
      raise TclError("a name is missing")
    more = rest[1:]
    body = more.pop() if more and ( len(more)>1 or RE_BODY.search(more[-1]) or not more[-1].strip() ) else ""
    return rest[0], more[0] if more else "", body

  def do_stage(self, a):
    at, opts, rest = self.parts(a, ("-title", "-tool", "-note"))
    key, title, body = self.named(rest)
    item = self.begin(key, at)
    item.title = opts.get("-title", [title or item.title])[-1]
    item.tool = opts.get("-tool", [item.tool])[-1]
    item.note = opts.get("-note", [item.note])[-1]
    was = self.stage, self.mode
    self.stage, self.mode = item, None
    try:
      self.body(body)
    finally:
      self.stage, self.mode = was
      # what a script has set up for one stage is not meant for the next one
      for name in ("vars", "init_mmmc_file"):
        self.globals.pop(name, None)

  def do_mode(self, a):
    at, opts, rest = self.parts(a, ("-title",))
    key, title, body = self.named(rest)
    title = opts.get("-title", [title])[-1]
    if( self.stage is None ):
      self.titles[key] = title
      if( body ):
        self.complain("mode "+key+" { ... } belongs into a stage", self.spot)
      return
    item = self.mode_of(key, at)
    item.title = title or item.title
    was = self.mode
    self.mode = item
    try:
      self.body(body)
    finally:
      self.mode = was

  def do_tool(self, a):
    _, _, rest = self.parts(a)
    ( self.stage or self.shared ).tool = " ".join(rest)

  def do_note(self, a):
    _, _, rest = self.parts(a)
    ( self.stage or self.shared ).note = " ".join(rest)

  def do_define(self, a):
    _, _, rest = self.parts(a)
    self.macros(self.words(rest))

  def macros(self, names):
    out = ( self.stage or self.shared ).defines
    for name in names:
      for part in re.sub(r"^\+define\+", "", name).split("+"):
        if( part and part not in out ):
          out.append(part)

  # ---- files ----
  def add(self, out, names, quiet=False):
    """Put the paths of files into a list. Names may hold * and ?."""
    for name in names:
      hit = self.find(name)
      hits = [hit] if hit and os.path.isfile(hit) else []
      if( not hits and re.search(r"[*?]", name) ):
        hits = sorted(p for p in glob.glob(os.path.join(self.folder(), name)) if os.path.isfile(p))
      if( not hits and not quiet ):
        self.missing.append((self.stage.key if self.stage else "", self.mode.key if self.mode else "", name))
        self.warn("%s:%d: not readable: %s" % (os.path.basename(self.reading[-1]) if self.reading else "", self.near, name))
      out += [p for p in hits if p not in out]

  def constrain(self, modes, names):
    """Constraints of these modes, or of what is open: a mode, a stage, all"""
    was = self.mode
    for mode in modes or [was]:
      self.mode = mode
      self.add(( mode or self.stage or self.shared ).sdc, names)
    self.mode = was

  def do_sdc(self, a):
    at, opts, rest = self.parts(a, ("-mode",))
    self.constrain([self.mode_of(k, at) for k in self.words(opts.get("-mode", []))], self.words(rest))

  def do_upf(self, a):
    _, _, rest = self.parts(a)
    self.add(( self.stage or self.shared ).upf, self.words(rest))

  def do_library(self, a):
    _, _, rest = self.parts(a)
    self.add(self.libraries, self.words(rest))

  def script(self, name):
    """source: a script of a tool, or a file of constraints or power intent"""
    path = self.find(name)
    if( not path or not os.path.isfile(path) ):
      self.add([], [name])
    elif( path.lower().endswith(".sdc") ):
      self.constrain([], [name])
    elif( path.lower().endswith(".upf") ):
      self.add(( self.stage or self.shared ).upf, [name])
    else:
      text = self.text_of(path) or ""
      self.file(path, text)
      own = self.globals.get("vars")
      if( isinstance(own, dict) and own.get("constraint_modes") ):
        was = self.near
        self.near = text.count("\n", 0, max(0, text.find("(constraint_modes)")))+1
        self.reading.append(path)
        self.foundation(own)
        self.reading.pop()
        self.near = was

  def foundation(self, own):
    """Modes and views in the setup of the Innovus foundation flow. It keeps
    them in the array vars, with other constraints before and after the CTS."""
    stage = self.here()
    at = (self.reading[-1], self.near)
    order = ("post", "pre") if stage.kind() in ("post", "sta") else ("pre", "post")
    for name in tcl_list(own["constraint_modes"]):
      item = self.mode_of(name, at)
      item.sdc = []
      files = [own[k] for k in (name+","+o+"_cts_sdc" for o in order) if own.get(k)]
      self.constrain([item], tcl_list(files[0]) if files else [])
      item.views = []
      for view in tcl_list(own.get("analysis_views", "")):
        used = [k for k in ("setup", "hold") if view in tcl_list(own.get("active_"+k+"_views", ""))]
        if( own.get(view+",constraint_mode")==name ):
          item.views.append([view, own.get(view+",delay_corner", ""), " ".join(used)])

  def do_source(self, a):
    _, _, rest = self.parts(a, ("-encoding",))
    if( rest ):
      self.script(rest[-1])

  # ---- what becomes of modules ----
  def rule(self, kind, a):
    at, opts, rest = self.parts(a, ("-cell", "-note", "-stage"))
    names = self.words(rest)
    if( not names ):
      raise TclError("names of modules are missing")
    item = Rule(kind, names, at)
    item.cell = opts.get("-cell", [""])[-1]
    item.note = opts.get("-note", [""])[-1]
    item.stages = self.words(opts.get("-stage", [])) or ( [self.stage.key] if self.stage else [] )
    self.rules.append(item)

  def do_stdcell(self, a):
    self.rule("cell", a)

  def do_macro(self, a):
    self.rule("macro", a)

  def do_exclude(self, a):
    self.rule("out", a)

  def do_blackbox(self, a):
    self.rule("box", a)

  def do_keep(self, a):
    self.rule("keep", a)

  # ---- circuits and signals of the test ----
  def test(self, what, a):
    kinds = {"sig": SIGNALS, "box": BLOCKS, "no": {}}[what]
    at, opts, rest = self.parts(a, ("-kind", "-module", "-note", "-stage"))
    names = self.words(rest)
    if( not names ):
      raise TclError("names are missing")
    item = Test(what, names, at)
    word = opts.get("-kind", [""])[-1]
    if( word and word not in kinds ):
      raise TclError("unknown kind "+word+( ", known are "+" ".join(kinds) if kinds else "" ))
    item.kind = kinds.get(word, "")
    item.modules = self.words(opts.get("-module", []))
    item.note = opts.get("-note", [""])[-1]
    item.stages = self.words(opts.get("-stage", [])) or ( [self.stage.key] if self.stage else [] )
    self.tests.append(item)

  def do_dft_signal(self, a):
    self.test("sig", a)

  def do_dft_block(self, a):
    self.test("box", a)

  def do_dft_ignore(self, a):
    self.test("no", a)

  def do_dft_base(self, a):
    if( a and a[0].startswith("-@") ):
      self.near = int(a[0][2:])
      a = a[1:]
    if( not a ):
      raise TclError("the RTL before the insertion is missing")
    self.before.append(([w for t in a for w in tcl_list(t)], self.folder(), (self.reading[-1], self.near)))

  def used(self, at, use, names, by, shared=False):
    """A DFT tool uses these ports or pins of the design for something."""
    kind = next((k for r, k in USES if r.search(use.lower())), "")
    names = ["/"+n.lstrip("/") for n in self.words(names)]
    if( kind and names ):
      item = Test("sig", names, at)
      item.kind = kind
      item.by = by
      # pins of the scan data are often those of the normal operation
      item.shared = shared or kind=="data"
      self.tests.append(item)

  def do_define_test_signal(self, a):
    valued = ("-function", "-active", "-name", "-hookup_pin", "-hookup_polarity", "-period", "-divide_period", "-rise", "-fall", "-divide_rise", "-divide_fall", "-test_mode")
    at, opts, rest = self.parts(a, valued)
    use = opts.get("-function", [""])[-1]
    self.used(at, use, rest, "define_test_signal -function "+use)

  def do_define_shift_enable(self, a):
    at, _, rest = self.parts(a, ("-name", "-active", "-hookup_pin", "-hookup_polarity"))
    self.used(at, "shift_enable", rest, "define_shift_enable")

  def do_define_test_mode(self, a):
    at, _, rest = self.parts(a, ("-name", "-active", "-hookup_pin", "-hookup_polarity"))
    self.used(at, "test_mode", rest, "define_test_mode")

  def do_define_scan_chain(self, a):
    at, opts, _ = self.parts(a, ("-name", "-sdi", "-sdo", "-shift_enable", "-domain", "-edge", "-hookup_pin_sdi", "-hookup_pin_sdo", "-max_length"))
    self.used(at, "sdi", opts.get("-sdi", []), "define_scan_chain -sdi")
    self.used(at, "sdo", opts.get("-sdo", []), "define_scan_chain -sdo")

  def do_define_dft(self, a):
    """define_dft shift_enable ...: the older form of define_shift_enable ..."""
    marks = [w for w in a if w.startswith("-@")]
    words = [w for w in a if not w.startswith("-@")]
    kind = next((w for w in words if hasattr(self, "do_define_"+w)), "")
    if( kind ):
      words.remove(kind)
      getattr(self, "do_define_"+kind)(marks+words)

  def do_set_dft_signal(self, a):
    valued = ("-view", "-type", "-port", "-hookup_pin", "-hookup_sense", "-active_state", "-timing", "-test_mode", "-usage", "-associated_internal_clocks", "-ctrl_bits", "-pll_clock", "-ate_clock")
    at, opts, _ = self.parts(a, valued)
    use = opts.get("-type", [""])[-1]
    self.used(at, use, opts.get("-port", []), "set_dft_signal -type "+use)

  def do_set_scan_signal(self, a):
    at, opts, rest = self.parts(a, ("-port", "-hookup", "-chain", "-sense"))
    use = rest[0] if rest else ""
    self.used(at, use, opts.get("-port", []), "set_scan_signal "+use)

  # ---- commands of the tools: modes and views ----
  @staticmethod
  def given(opts, *names):
    """Values of options that a command must have"""
    for name in names:
      if( not opts.get(name) ):
        raise TclError("the option "+name+" is missing")
    return [opts[n][-1] for n in names]

  def do_create_constraint_mode(self, a):
    at, opts, _ = self.parts(a, ("-name", "-sdc_files", "-ilm_sdc_files", "-tcl_variables"))
    item = self.mode_of(self.given(opts, "-name")[0], at)
    if( "-sdc_files" in opts ):
      item.sdc = []
      self.constrain([item], self.words(opts["-sdc_files"]))

  do_update_constraint_mode = do_create_constraint_mode

  def do_create_analysis_view(self, a):
    at, opts, _ = self.parts(a, ("-name", "-constraint_mode", "-delay_corner", "-power_modes", "-latency_file"))
    name, mode = self.given(opts, "-name", "-constraint_mode")
    self.mode_of(mode, at).views.append([name, opts.get("-delay_corner", [""])[-1], ""])

  def do_set_analysis_view(self, a):
    kinds = ("setup", "hold", "leakage", "dynamic", "drv")
    _, opts, _ = self.parts(a, tuple("-"+k for k in kinds))
    for view in [v for m in self.here().modes for v in m.views]:
      view[2] = " ".join(k for k in kinds if view[0] in self.words(opts.get("-"+k, [])))

  def do_init_design(self, a):
    """Reads the MMMC file that a variable names, and chooses views"""
    self.parts(a)
    name = self.globals.get("init_mmmc_file", "")
    if( isinstance(name, str) and name ):
      self.script(name)
    if( any(re.match(r"-(setup|hold)", t) for t in a) ):
      self.do_set_analysis_view(a)

  def do_read_mmmc(self, a):
    _, _, rest = self.parts(a)
    for name in self.words(rest):
      self.script(name)

  do_read_view_definition = do_read_mmmc

  def do_create_mode(self, a):
    at, opts, rest = self.parts(a, ("-name", "-design"))
    for name in self.words(opts.get("-name", rest)):
      self.mode_of(name, at)

  def do_create_scenario(self, a):
    at, opts, rest = self.parts(a, ("-name", "-mode", "-corner"))
    name = ( self.words(opts.get("-name", rest))+[""] )[0]
    if( not name ):
      raise TclError("the name of the scenario is missing")
    if( "-mode" in opts ):
      self.mode_of(opts["-mode"][-1], at).views.append([name, opts.get("-corner", [""])[-1], ""])
    else:
      self.mode = self.mode_of(name, at)

  def do_current_mode(self, a):
    at, _, rest = self.parts(a)
    if( rest and self.words(rest) ):
      self.mode = self.mode_by(self.words(rest)[0], at)
    return self.mode.key if self.mode else ""

  do_set_mode = do_current_mode
  do_current_scenario = do_current_mode

  def mode_by(self, name, at):
    """A mode by its own name or by that of one of its views"""
    hit = next((m for m in self.here().modes if name in [v[0] for v in m.views]), None)
    return hit or self.mode_of(name, at)

  # ---- commands of the tools: files ----
  def do_read_sdc(self, a):
    kinds = ("-mode", "-modes", "-view", "-views", "-scenario", "-scenarios", "-constraint_mode")
    at, opts, rest = self.parts(a, kinds+("-version", "-syntax"))
    names = [w for k in kinds for w in self.words(opts.get(k, []))]
    self.constrain([self.mode_by(n, at) for n in names], self.words(rest))

  def do_read_power_intent(self, a):
    _, opts, rest = self.parts(a, ("-version", "-module", "-scope", "-supplemental", "-file"))
    if( "-cpf" not in opts ):
      self.add(( self.stage or self.shared ).upf, self.words(opts.get("-file", rest))[-1:])

  do_read_upf = do_read_power_intent
  do_load_upf = do_read_power_intent

  def do_read_hdl(self, a):
    _, opts, rest = self.parts(a, ("-define", "-library", "-lib", "-work", "-format", "-vcs"))
    self.macros(self.words(opts.get("-define", []))+[w for w in rest if w.startswith("+define+")])

  do_analyze = do_read_hdl

  def do_create_library_set(self, a):
    _, opts, _ = self.parts(a, ("-name", "-timing", "-si", "-aocv", "-socv"))
    # libraries often lie elsewhere: only those that are there help
    self.add(self.libraries, self.words(opts.get("-timing", [])), True)

  def do_read_libs(self, a):
    _, _, rest = self.parts(a, ("-max_libs", "-min_libs"))
    self.add(self.libraries, self.words(rest), True)

  def do_set_dont_touch(self, a):
    at, _, rest = self.parts(a)
    if( rest and rest[-1] not in ("false", "0") ):
      self.rules.append(Rule("keep", self.words(rest[:1]), at))
      self.rules[-1].stages = [self.stage.key] if self.stage else []

  def do_get_cells(self, a):
    return " ".join(w for w in a if not w.startswith("-"))

  do_get_designs = do_get_cells
  do_get_modules = do_get_cells
  do_get_ports = do_get_cells
  do_get_pins = do_get_cells

  # ---- the result ----
  def finish(self):
    """Titles, and what holds for all stages."""
    for stage in self.stages:
      stage.title = stage.title or TITLES.get(stage.key.lower(), stage.key)
      stage.defines = self.shared.defines+[d for d in stage.defines if d not in self.shared.defines]
      stage.upf = self.shared.upf+[p for p in stage.upf if p not in self.shared.upf]
      stage.sdc = self.shared.sdc+[p for p in stage.sdc if p not in self.shared.sdc]
      stage.modes = stage.modes or [Mode("", stage.at)]
      for mode in stage.modes:
        mode.title = mode.title or self.titles.get(mode.key) or MODES.get(mode.key.lower(), mode.key)
        mode.sdc = stage.sdc+[p for p in mode.sdc if p not in stage.sdc]


class Library:
  """The cells of library files: Liberty, LEF or Verilog. The files can be very
  large: they are looked through once, for the places of the cells, and the
  pins of a cell are read when somebody asks for them."""

  def __init__(self, paths):
    self.paths = paths
    self.cells = None     # {name: (kind, contents of the file, begin, end, form)}

  @staticmethod
  def contents(path):
    """Bytes of a file, or a view of it on the disk"""
    try:
      with ( gzip.open if path.endswith(".gz") else open )(path, "rb") as fh:
        return fh.read() if path.endswith(".gz") else mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ)
    except (OSError, EOFError, ValueError):
      return b""

  def load(self):
    self.cells = {}
    for path in self.paths:
      data = self.contents(path)
      name = re.sub(r"\.gz$", "", path.lower())
      if( name.endswith((".v", ".sv", ".vg")) ):
        found = [(m.group(1), "cell", m.end(), m.end(), "") for m in RE_MODULE.finditer(data)]
      elif( name.endswith((".lef", ".tlef")) ):
        found = [(m.group(1), self.outline(data, m), m.start(2), m.end(2), "lef") for m in RE_LEF.finditer(data)]
      else:
        hits = list(RE_CELL.finditer(data))
        ends = [m.start() for m in hits[1:]]+[len(data)]
        found = [(m.group(1), "macro" if RE_MACRO.search(data, m.end(), end) else "cell", m.end(), end, "lib") for m, end in zip(hits, ends)]
      for cell, kind, begin, end, form in found:
        self.cells.setdefault(cell.decode(), (kind, data, begin, end, form))

  @staticmethod
  def outline(data, hit):
    """What the class of a LEF macro says"""
    word = RE_CLASS.search(data, hit.start(2), hit.end(2))
    return "cell" if word is None or word.group(1)==b"CORE" else "macro"

  def cell(self, name):
    if( self.cells is None ):
      self.load()
    return self.cells.get(name)

  def kind(self, name):
    """cell, macro, or nothing for a module that is not in the library"""
    hit = self.cell(name)
    return hit[0] if hit else ""

  def pins(self, name):
    """{pin: "i", "o" or "io"} of a cell; the bits of a bus are one pin"""
    hit = self.cell(name)
    out = {}
    if( not hit or not hit[4] ):
      return out
    text = hit[1][hit[2]:hit[3]]
    heads = list(( RE_LEF_PIN if hit[4]=="lef" else RE_PIN ).finditer(text))
    for m, end in zip(heads, [n.start() for n in heads[1:]]+[len(text)]):
      way = RE_WAY.search(text, m.end(), end)
      way = WAYS.get(way.group(1).lower()) if way else None
      if( way ):
        out.setdefault(m.group(1).decode(), way)
    return out

  def tests(self, name):
    """{pin: "si", "se" or "so"} of the pins of a Liberty cell that are there
    for the scan test: the group test_cell names them, and a clock gate marks
    its own. An output that also has a function is the one of the flip-flop."""
    hit = self.cell(name)
    out = {}
    if( not hit or hit[4]!="lib" ):
      return out
    text = hit[1][hit[2]:hit[3]]
    inner = RE_TEST_CELL.search(text)
    heads = list(RE_PIN.finditer(text))
    for m, end in zip(heads, [n.start() for n in heads[1:]]+[len(text)]):
      pin = m.group(1).decode()
      use = RE_TEST_TYPE.search(text, m.end(), end) if inner and m.start()>inner.start() else None
      use = use.group(1) if use else b""
      both = use==b"out" and RE_FUNCTION.search(text, m.end(), end) is not None
      if( use and not both ):
        out[pin] = {b"in": "si", b"out": "so", b"enable": "se"}[use]
      elif( RE_TEST_GATE.search(text, m.end(), end) ):
        out[pin] = "se"
    return out
