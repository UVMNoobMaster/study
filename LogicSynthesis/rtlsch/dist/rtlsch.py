#!/usr/bin/env python3
"""rtlsch : RTL / xrun log -> interactive RTL schematic (single HTML file).
The shell script rtlsch beside this file starts it; main() has the options."""
import argparse
import atexit
import copy
import difflib
import fnmatch
import glob
import hashlib
import json
import os
import re
import shlex
import shutil
import sys
import tempfile
import time
import zipfile

try:
  import pyslang
  from pyslang import ast
  from pyslang import driver as sdrv
except ImportError:
  sys.exit("rtlsch: pyslang is required (Python 3.11 or later): pip install pyslang")

import rtlsch_flow as flows
import rtlsch_uvm as uvm
from rtlsch_tcl import Tcl, TclJump, TCL_LIMIT, RE_ENV

VERSION = "0.10.1"
HERE = os.path.dirname(os.path.realpath(__file__))
UVM_PACK = "uvm-core.zip"
SK = ast.SymbolKind
EK = ast.ExpressionKind
STK = ast.StatementKind
RTL_EXT = (".sv", ".v", ".vp", ".svp")
HDR_EXT = (".svh", ".vh", ".h")
# attributes with which the RTL itself tells the synthesis what to do
MARKS = ("black_box", "syn_black_box", "blackbox", "box_type", "keep_hierarchy", "keep", "dont_touch")
RE_RST = re.compile(r"(^|_)(a|p|h|s|n|cpu|sys|core|por)*(rst|reset)(_?n|_?ni|_?b|_?x)?(_|$|\d)", re.I)
RE_PMU = re.compile(r"pmu|pwr|power|pcu|pmc|lpi|sleep|iso|scp|ppu", re.I)
# test inputs, which are inactive in the states of a running chip (see also upf.js)
RE_DFT = re.compile(r"(^|_)(scan|dft|atpg|[ml]?bist|te?st|tm|te)_?(mode|en|ena|enable|test|shift|i|in|n|b)*(_|$)", re.I)
RE_EVENT = re.compile(r"done|ack|ready|rdy|valid|vld|req|pass|fail|busy|start|finish", re.I)
RE_CLK = re.compile(r"(^|_)([a-z]{0,4})(clk|clock)(_?i|\d*)(_|$)", re.I)


# ---------------------------------------------------------------------------
# input collection : file lists and xrun logs
# ---------------------------------------------------------------------------
class Inputs:
  """Normalized compile inputs collected from arguments, file lists and logs."""

  def __init__(self):
    self.files = []
    self.incdirs = []
    self.defines = []
    self.libfiles = []
    self.libdirs = []
    self.libexts = []
    self.params = []
    self.tops = []
    self.ignored = []
    self.missing = []
    self.upf = []
    self.plus = []
    self.uvmhome = ""
    self.scanned = set()
    self.single_unit = False

  def add(self, attr, value):
    lst = getattr(self, attr)
    if( value not in lst ):
      lst.append(value)


# xrun options that take one following value and do not affect the netlist
OPT_WITH_VALUE = {
  "-l", "-logfile", "-input", "-access", "-timescale", "-nowarn", "-xmlibdirname", "-xmlibdirpath"
 ,"-snapshot", "-covfile", "-covdut", "-covoverwrite", "-cov_cgsample", "-svseed", "-seed", "-coverage"
 ,"-work", "-cdslib", "-hdlvar", "-uvmhome", "-errormax", "-override_timescale", "-loadpli1", "-loadvpi"
 ,"-sv_lib", "-status3", "-mccodegen", "-write_metrics", "-log_xmelab", "-log_xmvlog"
 ,"-abvevalnochange", "-libmap", "-reflib", "-name", "-history_file", "-xceligen", "-filemap", "-makelib"
 ,"-cds_implicit_tmpdir", "-ALLOWREDEFINITION_FILE", "-uvmnocdnsextra_dir", "-date_file"
}


def tokenize(text):
  """Split file list text into tokens, dropping comments."""
  text = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
  lines = []
  for line in text.splitlines():
    line = re.sub(r"(^|\s)(//|#).*$", "", line)
    lines.append(line)
  try:
    return shlex.split(" ".join(lines))
  except ValueError:
    return " ".join(lines).split()


def norm_path(base, path, remap):
  path = os.path.expandvars(path)
  for old, new in remap:
    if( path.startswith(old) ):
      path = new+path[len(old):]
      break
  if( not os.path.isabs(path) ):
    path = os.path.join(base, path)
  return os.path.normpath(path)


def consume(tokens, base, inp, remap, lists_expanded=False, depth=0):
  """Interpret xrun style tokens. lists_expanded: '-f' contents already follow."""
  i = 0
  n = len(tokens)
  while( i<n ):
    tok = tokens[i]
    nxt = tokens[i+1] if i+1<n else ""
    low = tok.lower()
    i += 1
    if( tok in ("-f", "-F", "-file") ):
      i += 1
      if( not lists_expanded ):
        path = norm_path(base, nxt, remap)
        if( not os.path.isfile(path) ):
          inp.add("missing", path)
        elif( depth<20 ):
          with open(path, encoding="utf-8", errors="replace") as fh:
            sub = tokenize(fh.read())
          sub_base = os.path.dirname(path) if tok=="-F" else base
          consume(sub, sub_base, inp, remap, False, depth+1)
      continue
    if( low.startswith("+incdir+") ):
      for part in tok[8:].split("+"):
        if( part ):
          inp.add("incdirs", norm_path(base, part, remap))
      continue
    if( low.startswith("+define+") ):
      for part in tok[8:].split("+"):
        if( part ):
          inp.add("defines", part)
      continue
    if( low.startswith("+libext+") ):
      for part in tok[8:].split("+"):
        if( part ):
          inp.add("libexts", part)
      continue
    if( low=="-incdir" ):
      inp.add("incdirs", norm_path(base, nxt, remap))
      i += 1
      continue
    if( low=="-define" ):
      inp.add("defines", nxt)
      i += 1
      continue
    if( tok=="-y" ):
      inp.add("libdirs", norm_path(base, nxt, remap))
      i += 1
      continue
    if( tok=="-v" ):
      inp.add("libfiles", norm_path(base, nxt, remap))
      i += 1
      continue
    if( low=="-top" ):
      name = re.sub(r":\w+$", "", nxt).split(".")[-1]
      inp.add("tops", name)
      i += 1
      continue
    if( low=="-lps_1801" ):
      inp.add("upf", norm_path(base, nxt, remap))
      i += 1
      continue
    if( low in ("-defparam", "-gpg", "-generic") ):
      inp.add("ignored", tok+" "+nxt)
      i += 1
      continue
    if( low=="-uvmhome" ):
      inp.uvmhome = os.path.expandvars(nxt)
    if( tok in OPT_WITH_VALUE ):
      i += 1
      continue
    if( re.match(r"\+\w", tok) ):
      # what a testbench reads with $value$plusargs and the UVM command line
      inp.add("plus", tok[1:])
      continue
    if( tok.startswith(("-", "+")) ):
      inp.add("ignored", tok)
      continue
    if( os.path.splitext(tok)[1].lower() in RTL_EXT+HDR_EXT ):
      inp.add("files", norm_path(base, tok, remap))
      continue
    if( os.path.isdir(norm_path(base, tok, remap)) ):
      scan_dir(norm_path(base, tok, remap), inp)
      continue
    inp.add("ignored", tok)


def parse_log(path, base, inp, remap):
  """Extract the compile inputs and the hierarchy summary from an xrun log."""
  with open(path, encoding="utf-8", errors="replace") as fh:
    lines = fh.read().splitlines()
  info = {"path": os.path.basename(path), "tool": "", "tops": [], "summary": {}, "units": [], "warn": 0, "err": 0, "msgs": []}
  args = []
  files = []
  state = ""
  for line in lines:
    strip = line.strip()
    m = re.match(r"^(?:TOOL:\s*)?(x(?:run|melab|mvlog)|irun|nc\w+)(?:\(64\))?[:\s]+(\d\d\.\d\d-\w+)", line)
    if( m and not info["tool"] ):
      info["tool"] = m.group(1)+" "+m.group(2)
      continue
    if( re.match(r"^(xrun|irun|ncverilog|xmverilog)\s*$", line) ):
      state = "args"
      continue
    if( re.match(r"^(xrun|irun)\s+[-+./\w]", line) and not args ):
      args += tokenize(line.split(None, 1)[1])
      state = "args"
      continue
    if( state=="args" ):
      if( re.match(r"^\s+\S", line) and not strip.startswith(("file:", "module ")) ):
        args += tokenize(strip)
        continue
      state = ""
    m = re.match(r"^\s*(?:file|Recompiling[^:]*):\s+(\S+)", line)
    if( m ):
      files.append(m.group(1))
      state = ""
      continue
    m = re.match(r"^\s*(module|interface|package|program|primitive)\s+(\w+)\.(\S+?):(\w+)", line)
    if( m ):
      info["units"].append([m.group(1), m.group(3)])
      continue
    if( strip.startswith("Top level design units") ):
      state = "tops"
      continue
    if( state=="tops" ):
      if( re.match(r"^[\w$\\]+$", strip) ):
        if( not strip.startswith("$unit") and strip not in info["tops"] ):
          info["tops"].append(strip)
        continue
      state = ""
    if( strip.startswith("Design hierarchy summary") ):
      state = "sum"
      continue
    if( state=="sum" ):
      m = re.match(r"^([A-Z][\w. ]+?):\s+(\d+)\s+(\d+|-)", strip)
      if( m ):
        info["summary"][m.group(1)] = [int(m.group(2)), m.group(3)]
        continue
      if( strip.startswith("Instances") ):
        continue
      state = ""
    m = re.match(r"^\w+: \*([EWF]),(\w+)", line)
    if( m ):
      info["warn" if m.group(1)=="W" else "err"] += 1
      if( len(info["msgs"])<200 ):
        info["msgs"].append(strip)
  consume(args, base, inp, remap, lists_expanded=True)
  for item in files:
    if( os.path.splitext(item)[1].lower() in RTL_EXT+HDR_EXT ):
      inp.add("files", norm_path(base, item, remap))
  if( not inp.tops ):
    for item in info["tops"]:
      inp.add("tops", item)
  return info


def scan_dir(path, inp):
  """Add every RTL file below a directory, and header directories as incdirs."""
  for root, dirs, names in os.walk(path):
    dirs.sort()
    for name in sorted(names):
      ext = os.path.splitext(name)[1].lower()
      if( ext in RTL_EXT ):
        item = os.path.normpath(os.path.join(root, name))
        inp.add("files", item)
        inp.scanned.add(item)
      elif( ext in HDR_EXT ):
        inp.add("incdirs", os.path.normpath(root))


def drop_included(inp):
  """Files of a folder that another file includes are no compile units of their
  own. The classes of a testbench are written that way."""
  wanted = {}
  for item in inp.files:
    if( item in inp.scanned ):
      wanted.setdefault(os.path.basename(item), []).append(item)
  if( not wanted ):
    return
  gone = set()
  for item in inp.files:
    for name in re.findall(r'^\s*`include\s+"([^"]+)"', read_text(item), re.M):
      for hit in wanted.get(os.path.basename(name), []):
        if( hit!=item ):
          gone.add(hit)
  for item in sorted(gone):
    inp.add("incdirs", os.path.dirname(item))
  inp.files = [f for f in inp.files if f not in gone]


def uvm_library(inp, home):
  """Add the UVM library when the files use it and nobody compiles it.
  Returns where it comes from, or "" without UVM."""
  texts = [read_text(f) for f in inp.files]
  own = next((f for f in inp.files if os.path.basename(f)=="uvm_pkg.sv"), None)
  if( own is not None ):
    inp.add("incdirs", os.path.dirname(own))
    return own
  if( not any(re.search(r'\buvm_pkg\b|uvm_macros\.svh', t) for t in texts) ):
    return ""
  places = [home, inp.uvmhome, os.environ.get("UVM_HOME", ""), os.environ.get("UVMHOME", "")]
  found = None
  for place in places:
    for tail in ("src", "sv/src", ""):
      path = os.path.join(place, tail, "uvm_pkg.sv") if place else ""
      hit = path and found is None and os.path.isfile(path)
      if( hit ):
        found = os.path.normpath(path)
  if( found is None ):
    if( home ):
      sys.exit("rtlsch: no uvm_pkg.sv below --uvm-home "+home)
    found = unpack_uvm()
  if( found is None ):
    return ""
  older_uvm(inp, texts, os.path.dirname(found))
  inp.add("incdirs", os.path.dirname(found))
  if( not any(re.search(r'`include\s+"uvm_pkg\.sv"', t) for t in texts) ):
    inp.files.insert(0, found)
  return found


# macros of UVM 1.0 and 1.1 that newer libraries lack, with what is left of them
OLD_MACROS = """`include "%s/uvm_macros.svh"
`ifndef uvm_sequence_utils
`define uvm_sequence_utils(TYPE, SQR) `uvm_object_utils(TYPE) `uvm_declare_p_sequencer(SQR)
`define uvm_sequence_utils_begin(TYPE, SQR) `uvm_declare_p_sequencer(SQR) `uvm_object_utils_begin(TYPE)
`define uvm_sequence_utils_end `uvm_object_utils_end
`endif
`ifndef uvm_sequencer_utils
`define uvm_sequencer_utils(TYPE) `uvm_component_utils(TYPE)
`define uvm_sequencer_utils_begin(TYPE) `uvm_component_utils_begin(TYPE)
`define uvm_sequencer_utils_end `uvm_component_utils_end
`define uvm_sequencer_param_utils(TYPE) `uvm_component_param_utils(TYPE)
`define uvm_sequencer_param_utils_begin(TYPE) `uvm_component_param_utils_begin(TYPE)
`define uvm_update_sequence_lib
`define uvm_update_sequence_lib_and_item(ITEM)
`endif
"""


def older_uvm(inp, texts, library):
  """Let a testbench for UVM 1.1 find its macros in a newer library."""
  used = any(re.search(r"`uvm_(sequence|sequencer)_(param_)?utils|`uvm_update_sequence_lib", t) for t in texts)
  if( not used ):
    return
  for root, _, names in os.walk(library):
    for name in names:
      known = name.endswith(".svh") and "sequence" in name and re.search(r"`define\s+uvm_sequence_utils\b", read_text(os.path.join(root, name)))
      if( known ):
        return
  folder = tempfile.mkdtemp(prefix="rtlsch_uvm_")
  atexit.register(shutil.rmtree, folder, True)
  save(os.path.join(folder, "uvm_macros.svh"), OLD_MACROS % library.replace(os.sep, "/"))
  # in front of the folder of the library
  inp.incdirs.insert(0, folder)


def unpack_uvm():
  """The library that comes with this tool: Accellera UVM, Apache License 2.0"""
  pack = next((p for p in (os.path.join(HERE, UVM_PACK), os.path.join(HERE, "..", "dist", UVM_PACK)) if os.path.isfile(p)), None)
  if( pack is None ):
    return None
  folder = tempfile.mkdtemp(prefix="rtlsch_uvm_")
  atexit.register(shutil.rmtree, folder, True)
  with zipfile.ZipFile(pack) as zf:
    zf.extractall(folder)
  return next((os.path.join(root, "uvm_pkg.sv") for root, _, names in os.walk(folder) if "uvm_pkg.sv" in names), None)


# ---------------------------------------------------------------------------
# texts : RTL, UPF and SDC files that are shown beside the schematic
# ---------------------------------------------------------------------------
# commands that read another file, up to the end of the command
READS = r"(?:load_upf(?:_protected)?|source|read_sdc|read_upf)"
RE_READ = re.compile(r"(?:^|[;{\[])[ \t]*"+READS+r"[ \t]+((?:\\\n|[^\n;])+)", re.M)
RE_SET = re.compile(r"^[ \t]*set[ \t]+(\w+)[ \t]+(\"[^\"\n]*\"|\{[^{}\n]*\}|\S+)[ \t]*(?:;|$)", re.M)
# options that name the control signals of switches, isolation and retention
RE_CONTROL = re.compile(r"-(control_port|isolation_signal|isolation_condition|save_signal|restore_signal|save_condition|restore_condition|retention_condition|logic_expr)\s+(\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}|\"[^\"\n]*\"|\[(?:\\.|\[[^\]]*\]|[^\]\\])*\]|\S+)")

TCL_WORDS = ("list", "lindex", "concat", "posedge", "negedge", "high", "low")


def short_names(files, library):
  """Names of the files for the page: from the folder that all have in common,
  those of the UVM library from its own"""
  paths = [os.path.abspath(f) for f in files]
  shelf = {p for p in paths if library and p.startswith(library+os.sep)}
  rest = [p for p in paths if p not in shelf]
  common = os.path.commonpath(rest) if rest else ""
  common = common if os.path.isdir(common) else os.path.dirname(common)
  return [os.path.join("uvm", os.path.relpath(p, library)) if p in shelf else os.path.relpath(p, common) for p in paths]


def read_text(path):
  """Text of a source file. Encrypted parts are left out, line numbers stay."""
  try:
    with open(path, encoding="utf-8", errors="replace", newline="") as fh:
      lines = fh.read().replace("\r\n", "\n").replace("\r", "\n").split("\n")
  except OSError:
    return None
  hidden = False
  for i, line in enumerate(lines):
    if( hidden and re.search(r"`\s*(pragma\s+protect\s+end_protected|endprotected)", line) ):
      hidden = False
    if( hidden ):
      lines[i] = ""
    elif( re.search(r"`\s*(pragma\s+protect\s+begin_protected|protected)\b", line) ):
      hidden = True
  return "\n".join(lines)


def expand(text, known, folder):
  """Replace the Tcl variables and file commands that name a path."""
  text = text.replace("[file dirname [info script]]", folder).replace("[info script]", folder+"/.")
  for _ in range(4):
    text = re.sub(r"\$(?:::)?env\((\w+)\)", lambda m: os.environ.get(m.group(1), m.group(0)), text)
    text = re.sub(r"\$\{?(?:::)?(\w+)\}?", lambda m: known.get(m.group(1), m.group(0)), text)
    text = re.sub(r"\[file join ([^\[\]]*)\]", lambda m: "/".join(m.group(1).split()), text)
  return text


SAID = set()


def warn(text):
  """A warning, once: several stages may read the same file."""
  if( text not in SAID ):
    SAID.add(text)
    print("rtlsch: warning: "+text, file=sys.stderr)


def gather(paths, folder="", remap=()):
  """UPF or SDC files and the files they read: [path, text, given by the user]
  folder: the one in which the simulator was started, when a log tells it"""
  given = [os.path.abspath(p) for p in paths]
  out = []
  lost = []

  def find(name):
    """A file or folder, looked for beside the file that names it, in the
    folders of the runs, and beside the files that were given."""
    folders = [os.path.dirname(p) for p in reader.reading[-1:]]+[os.getcwd(), os.path.abspath(folder)]+[os.path.dirname(p) for p in given]
    hits = [norm_path(f, name, remap) for f in folders]
    return next((p for p in hits if name and os.path.exists(p)), None)

  def add(path, own):
    """Remember a file and run it."""
    old = [q for q in out if q[0]==path]
    text = old[0][1] if old else read_text(path)
    if( text is None ):
      warn("not readable: "+path)
      return
    if( old ):
      old[0][2] = old[0][2] and own
    else:
      out.append([path, text, own])
    if( path not in reader.reading and runs ):
      reader.file(path, text)

  def read(name):
    path = find(name)
    if( path and os.path.isfile(path) ):
      add(path, False)
    elif( name not in lost ):
      lost.append(name)
      warn("not readable: "+name+" (named in "+os.path.basename(reader.reading[-1])+")")

  reader = Tcl(read, find)
  # a file that reads no other one need not be run
  runs = any(re.search(r"\b"+READS+r"\b", read_text(p) or "") for p in given)
  try:
    for path in given:
      if( path not in [q[0] for q in out] ):
        add(path, True)
  except TclJump:
    warn("stopped after %d Tcl commands" % TCL_LIMIT)
  except RecursionError:
    warn("the Tcl commands are nested too deeply")
  for name in sorted(reader.unset):
    warn("the environment variable "+name+" is not set, files that it names are not read")
  # commands that depend on the design, as in a loop over find_objects, were not
  # carried out: files that they name are found by the text
  known = {k: v for k, v in reader.globals.items() if isinstance(v, str)}
  runs = False
  for path, text, _ in out:
    reader.reading = [path]
    for words in RE_READ.findall(re.sub(r"(?m)^\s*#.*$", "", text)):
      for word in expand(words.replace("\\\n", " "), known, os.path.dirname(path)).split():
        word = word.strip('"{}[]')
        hit = find(word) if "." in word and not word.startswith("-") else None
        new = hit and os.path.isfile(hit) and hit not in [q[0] for q in out]
        if( new ):
          add(hit, False)
  return out


def common_folder(paths):
  return os.path.commonpath([os.path.dirname(p) for p in paths]) if paths else ""


def shown(items, base=None):
  """The texts for the page, with names that do not tell the whole path, and
  the environment variables that they use. base: folder where the names begin"""
  base = common_folder([q[0] for q in items]) if base is None else base
  out = []
  for path, text, given in items:
    env = {n: plain_value(os.environ[n], base) for n in sorted(set(RE_ENV.findall(text))) if n in os.environ}
    out.append({"n": os.path.relpath(path, base), "t": text, **({} if given else {"by": 1}), **({"env": env} if env else {})})
  return out


def plain_value(value, base):
  """Value of an environment variable. A path is told only as far as it is
  needed to find the files again: relative to them, or by its last part."""
  if( not os.path.isabs(value) or os.pathsep in value ):
    return value if os.sep not in value else os.path.basename(value.rstrip(os.sep))
  near = os.path.relpath(value, base)
  inside = not near.startswith("..") or re.match(r"\.\.(/\.\.)*$", near)
  return near if inside else os.path.basename(value.rstrip(os.sep))


def control_names(items):
  """Signals that control power, as far as the text tells them without a Tcl
  interpreter: {(block, signal)}. A part that is not known is *, and block is
  empty for a name without a path."""
  known = {}
  names = set()
  for _, text, _ in items:
    for name, value in RE_SET.findall(text):
      known[name] = value.strip('"{}')
    for option, value in RE_CONTROL.findall(text):
      value = re.sub(r"\$\{?[\w:]+\}?(\(\w+\))?", "*", expand(value, known, ""))
      words = [w for w in re.findall(r"[A-Za-z_*][\w*./\\\[\]]*", value) if w not in TCL_WORDS]
      if( option=="control_port" and len(words)>1 ):
        # the first word is the port of the switch
        words = words[1:]
      # without indexes and generate blocks
      paths = [[plain_name(p) for p in w.split("/")] for w in words]
      found = {(p[-2] if len(p)>1 else "", p[-1]) for p in paths}
      names |= {q for q in found if q[1]!="*"} or found
  return names


def plain_name(text):
  """Last part of a name, without an index: 'gen[1].iso\\[3\\]' -> 'iso'"""
  return re.sub(r"\\|\[[^\]]*\]?|\]", "", text).split(".")[-1]


# ---------------------------------------------------------------------------
# netlist extraction
# ---------------------------------------------------------------------------
DIR_MAP = {"In": "i", "Out": "o", "InOut": "io", "Ref": "io"}


def merge_ranges(items):
  """[[net,lo,w]...] -> sorted list without duplicates or contained ranges."""
  by_net = {}
  for net, lo, w in items:
    by_net.setdefault(net, []).append((lo, lo+w))
  out = []
  for net, spans in by_net.items():
    spans.sort()
    cur = list(spans[0])
    for lo, hi in spans[1:]:
      if( lo<=cur[1] ):
        cur[1] = max(cur[1], hi)
      else:
        out.append([net, cur[0], cur[1]-cur[0]])
        cur = [lo, hi]
    out.append([net, cur[0], cur[1]-cur[0]])
  return out


def bound(item):
  """Does a bind directive put this instance into its module?"""
  node = getattr(item, "syntax", None)
  while( node is not None and node.kind.name in ("HierarchicalInstance", "HierarchyInstantiation", "CheckerInstanceStatement", "CheckerInstantiation") ):
    node = node.parent
  return node is not None and node.kind.name=="BindDirective"


class Extractor:
  """Walks an elaborated slang design and emits one record per unique module."""

  def __init__(self, comp, sm, blackbox):
    self.comp = comp
    self.sm = sm
    self.blackbox = set(blackbox)
    self.mods = {}
    self.files = []
    self.file_ix = {}
    self.body = None
    self.prefix = ""
    self.ectx = None
    self.ifports = set()
    self.xmr = 0
    self.ifs = {}
    self.sigs = {}
    self.syms = {}
    self.machines = []
    # directions that a library tells of a cell without source: {pin: "i"}
    self.pins = lambda name: {}
    # interfaces that a testbench uses: {key of the module: {name: instance}}
    self.boxes = {}
    self.box = {}

  # ---- helpers ----
  def file(self, sym_loc):
    return self.file_index(self.sm.getFileName(sym_loc))

  def file_index(self, name):
    if( name not in self.file_ix ):
      self.file_ix[name] = len(self.files)
      self.files.append(name)
    return self.file_ix[name]

  def line(self, sym_loc):
    return self.sm.getLineNumber(sym_loc)

  def loc(self, sym_loc, node=None):
    """[file, line], or [file, first line, last line] of a syntax node."""
    here = [self.file(sym_loc), self.line(sym_loc)]
    if( node is None ):
      return here
    span = node.sourceRange
    first = self.line(span.start)
    last = self.line(span.end)
    # text that comes from a macro or an include file has no range here
    same = self.sm.getFileName(span.start)==self.files[here[0]] and self.sm.getFileName(span.end)==self.files[here[0]]
    if( not same or not first<=here[1]<=last ):
      return here
    return [here[0], first, last]

  def iface(self, defn):
    """Remember where an interface is defined."""
    if( defn is not None and defn.name not in self.ifs ):
      self.ifs[defn.name] = self.loc(defn.location, defn.syntax)

  @staticmethod
  def statement(sym):
    """Syntax of the whole statement that makes an instance."""
    node = sym.syntax
    up = node.parent if node is not None else None
    alone = up is not None and up.kind.name=="HierarchyInstantiation" and len([x for x in up.instances if x.kind.name=="HierarchicalInstance"])==1
    return up if alone else node

  def text(self, expr, limit=160):
    if( expr is None or expr.syntax is None ):
      return ""
    out = re.sub(r"\s+", " ", re.sub(r"//.*", "", str(expr.syntax))).strip()
    return out if len(out)<=limit else out[:limit]+" ..."

  def const(self, expr):
    val = expr.constant
    if( val is None or not val ):
      try:
        val = expr.eval(self.ectx)
      except Exception:
        return None
    try:
      if( val is None or not val ):
        return None
      return int(val.value)
    except Exception:
      return None

  @staticmethod
  def width(typ):
    try:
      return max(1, int(typ.selectableWidth))
    except Exception:
      return 1

  def sig_name(self, expr):
    """Module relative signal name of a value expression, or None."""
    sym = expr.symbol
    if( expr.kind==EK.HierarchicalValue or sym.kind==SK.ModportPort ):
      head = re.split(r"[.\s]", str(expr.syntax).strip(), maxsplit=1)[0]
      base = re.split(r"\[", head)[0]
      if( base in self.ifports ):
        return head
    if( sym.kind not in (SK.Net, SK.Variable, SK.ModportPort) ):
      return None
    path = sym.hierarchicalPath
    if( not path.startswith(self.prefix) ):
      self.xmr += 1
      return None
    name = path[len(self.prefix):]
    if( name in self.sigs ):
      return name
    # member of a local interface instance -> the interface itself
    head = name.rsplit(".", 1)[0]
    if( head in self.sigs and self.sigs[head].get("if") ):
      return head
    if( expr.kind==EK.HierarchicalValue ):
      self.xmr += 1
    return None

  def resolve(self, expr):
    """Expression -> (net, lo, width) when it is a plain (part of a) signal."""
    kind = expr.kind
    if( kind in (EK.NamedValue, EK.HierarchicalValue) ):
      name = self.sig_name(expr)
      if( name is None ):
        return None
      if( self.sigs.get(name, {}).get("if") or name.split("[")[0] in self.ifports ):
        return (name, 0, 1)
      return (name, 0, self.width(expr.type))
    if( kind==EK.ElementSelect ):
      base = self.resolve(expr.value)
      if( base is None or self.is_if(base[0]) ):
        return base
      idx = self.const(expr.selector)
      ew = self.width(expr.type)
      rng = expr.value.type.fixedRange if expr.value.type.hasFixedRange else None
      if( idx is None or rng is None ):
        return base
      off = (idx-min(rng.left, rng.right))*ew
      if( off<0 or off+ew>base[2] ):
        return base
      return (base[0], base[1]+off, ew)
    if( kind==EK.RangeSelect ):
      base = self.resolve(expr.value)
      if( base is None or self.is_if(base[0]) ):
        return base
      left = self.const(expr.left)
      right = self.const(expr.right)
      rng = expr.value.type.fixedRange if expr.value.type.hasFixedRange else None
      known = left is not None and right is not None and rng is not None
      if( not known ):
        return base
      total = self.width(expr.type)
      sel = expr.selectionKind.name
      low = min(rng.left, rng.right)
      if( sel=="Simple" ):
        count = abs(left-right)+1
        first = min(left, right)
      elif( sel=="IndexedUp" ):
        count = right
        first = left
      else:
        count = right
        first = left-right+1
      ew = total//max(1, count)
      off = (first-low)*ew
      if( off<0 or off+total>base[2] ):
        return base
      return (base[0], base[1]+off, total)
    if( kind==EK.MemberAccess ):
      base = self.resolve(expr.value)
      if( base is None or self.is_if(base[0]) ):
        return base
      if( expr.member.kind!=SK.Field ):
        return base
      w = self.width(expr.type)
      off = int(expr.member.bitOffset)
      if( off+w>base[2] ):
        return base
      return (base[0], base[1]+off, w)
    return None

  def is_if(self, name):
    return bool(self.sigs.get(name, {}).get("if")) or name.split("[")[0] in self.ifports

  def is_select(self, expr):
    return expr.kind in (EK.NamedValue, EK.HierarchicalValue, EK.ElementSelect, EK.RangeSelect, EK.MemberAccess)

  def dynamic(self, expr):
    """True when a select chain contains a run-time index."""
    while( expr.kind in (EK.ElementSelect, EK.RangeSelect, EK.MemberAccess) ):
      if( expr.kind==EK.ElementSelect and self.const(expr.selector) is None ):
        return True
      if( expr.kind==EK.RangeSelect and self.const(expr.left) is None ):
        return True
      expr = expr.value
    return False

  def pieces(self, expr):
    """Expression -> LSB first [(ref|None, width)], or None if it needs logic."""
    if( expr.kind==EK.Conversion ):
      inner = self.pieces(expr.operand)
      if( inner is None ):
        return None
      want = self.width(expr.type)
      out = []
      pos = 0
      for ref, w in inner:
        take = min(w, want-pos)
        if( take<=0 ):
          break
        out.append(((ref[0], ref[1], take) if ref else None, take))
        pos += take
      if( pos<want ):
        out.append((None, want-pos))
      return out
    if( self.is_select(expr) ):
      ref = self.resolve(expr)
      if( ref is None ):
        return None if expr.constant is None else [(None, self.width(expr.type))]
      if( self.dynamic(expr) ):
        return None
      return [(ref, ref[2])]
    if( expr.kind==EK.ConditionalOp ):
      live = self.live_branch(expr)
      return self.pieces(live) if live is not None else None
    if( expr.kind==EK.Concatenation ):
      out = []
      for item in reversed(list(expr.operands)):
        sub = self.pieces(item)
        if( sub is None ):
          return None
        out += sub
      return out
    if( expr.kind in (EK.IntegerLiteral, EK.UnbasedUnsizedIntegerLiteral) ):
      return [(None, self.width(expr.type))]
    return None

  def live_branch(self, expr):
    """Selected operand of ?: when the condition is an elaboration constant."""
    conds = list(expr.conditions)
    val = self.const(conds[0].expr) if len(conds)==1 else None
    if( val is None ):
      return None
    return expr.left if val!=0 else expr.right

  def refs(self, node, out):
    """Collect every signal read by an expression or statement."""
    def visit(n):
      if( isinstance(n, ast.Expression) and n.kind==EK.ConditionalOp ):
        live = self.live_branch(n)
        if( live is not None ):
          self.refs(live, out)
          return ast.VisitAction.Skip
      if( isinstance(n, ast.Expression) and self.is_select(n) ):
        ref = self.resolve(n)
        if( ref is not None ):
          out.append(list(ref))
        cur = n
        while( cur.kind in (EK.ElementSelect, EK.RangeSelect, EK.MemberAccess) ):
          if( cur.kind==EK.ElementSelect ):
            self.refs(cur.selector, out)
          elif( cur.kind==EK.RangeSelect ):
            self.refs(cur.left, out)
          cur = cur.value
        if( cur.kind not in (EK.NamedValue, EK.HierarchicalValue) ):
          self.refs(cur, out)
        return ast.VisitAction.Skip
      return ast.VisitAction.Advance
    if( node is not None ):
      node.visit(visit)

  def lhs(self, expr, outs, ins):
    """Collect assignment targets; run-time indices are inputs."""
    if( expr.kind==EK.Concatenation ):
      for item in expr.operands:
        self.lhs(item, outs, ins)
      return
    if( expr.kind==EK.Conversion ):
      self.lhs(expr.operand, outs, ins)
      return
    if( self.is_select(expr) ):
      ref = self.resolve(expr)
      if( ref is not None ):
        outs.append(list(ref))
      cur = expr
      while( cur.kind in (EK.ElementSelect, EK.RangeSelect, EK.MemberAccess) ):
        if( cur.kind==EK.ElementSelect ):
          self.refs(cur.selector, ins)
        cur = cur.value

  # ---- statements ----
  def assigns(self, stmt, conds, out):
    """Flatten a statement into (targets, inputs) with enclosing conditions."""
    kind = stmt.kind
    if( kind==STK.List ):
      for item in stmt.list:
        self.assigns(item, conds, out)
    elif( kind==STK.Block ):
      self.assigns(stmt.body, conds, out)
    elif( kind==STK.Timed ):
      self.assigns(stmt.stmt, conds, out)
    elif( kind==STK.Conditional ):
      cur = list(conds)
      items = list(stmt.conditions)
      val = self.const(items[0].expr) if len(items)==1 else None
      if( val is not None ):
        live = stmt.ifTrue if val!=0 else stmt.ifFalse
        if( live is not None ):
          self.assigns(live, conds, out)
        return
      for cond in items:
        self.refs(cond.expr, cur)
      self.assigns(stmt.ifTrue, cur, out)
      if( stmt.ifFalse is not None ):
        self.assigns(stmt.ifFalse, cur, out)
    elif( kind==STK.Case ):
      cur = list(conds)
      self.refs(stmt.expr, cur)
      for item in stmt.items:
        for label in item.expressions:
          self.refs(label, cur)
      for item in stmt.items:
        self.assigns(item.stmt, cur, out)
      if( stmt.defaultCase is not None ):
        self.assigns(stmt.defaultCase, cur, out)
    elif( kind in (STK.ForLoop, STK.RepeatLoop, STK.WhileLoop, STK.DoWhileLoop, STK.ForeverLoop, STK.ForeachLoop) ):
      self.assigns(stmt.body, conds, out)
    elif( kind==STK.ExpressionStatement ):
      expr = stmt.expr
      if( expr.kind==EK.Assignment ):
        outs = []
        ins = []
        self.lhs(expr.left, outs, ins)
        self.refs(expr.right, ins)
        out.append((outs, ins+conds))
      elif( expr.kind==EK.UnaryOp and "crement" in expr.op.name ):
        outs = []
        ins = []
        self.lhs(expr.operand, outs, ins)
        out.append((outs, outs+ins+conds))
      elif( expr.kind==EK.Call ):
        ins = []
        self.refs(expr, ins)
        out.append(([], ins+conds))

  def first_cond(self, stmt):
    """Signals of the first if condition of an edge triggered block."""
    while( stmt is not None ):
      if( stmt.kind==STK.Timed ):
        stmt = stmt.stmt
      elif( stmt.kind==STK.Block ):
        stmt = stmt.body
      elif( stmt.kind==STK.List ):
        items = [x for x in stmt.list if x.kind not in (STK.Empty, STK.VariableDeclaration)]
        stmt = items[0] if items else None
      elif( stmt.kind==STK.Conditional ):
        out = []
        for cond in stmt.conditions:
          self.refs(cond.expr, out)
        return {x[0] for x in out}
      else:
        return set()
    return set()

  def events(self, stmt):
    """[(net, edge)] of the sensitivity list, [] when not edge triggered."""
    while( stmt.kind==STK.Block ):
      stmt = stmt.body
    if( stmt.kind==STK.List and len(list(stmt.list))==1 ):
      stmt = list(stmt.list)[0]
    if( stmt.kind!=STK.Timed ):
      return []
    ctl = stmt.timing
    items = list(ctl.events) if ctl.kind.name=="EventList" else [ctl]
    out = []
    for item in items:
      if( item.kind.name!="SignalEvent" or item.edge.name=="None_" ):
        continue
      if( item.edge.name not in ("PosEdge", "NegEdge", "BothEdges") ):
        continue
      ref = self.resolve(item.expr)
      if( ref is not None ):
        out.append((list(ref), "p" if item.edge.name=="PosEdge" else "n"))
    return out

  # ---- module ----
  def if_dir(self, idef, modport, nm):
    """Direction of an interface port: o = initiator side, i = target side."""
    dirs = {}
    if( modport is not None ):
      for item in modport:
        if( item.kind==SK.ModportPort ):
          dirs[item.name.lower()] = DIR_MAP.get(item.direction.name, "io")
    for key in ("awvalid", "arvalid", "tvalid", "psel", "htrans", "valid", "vld", "req"):
      for name, d in dirs.items():
        if( name==key or name.endswith("_"+key) ):
          return "o" if d=="o" else "i"
    label = (modport.name if modport is not None else nm).lower()
    if( re.search(r"(mst|master|manager|initiator|source|src|tx|producer|requester)", label) or label=="m" ):
      return "o"
    if( re.search(r"(slv|slave|subordinate|target|sink|dst|rx|consumer|completer|mon)", label) or label=="s" ):
      return "i"
    outs = sum(1 for d in dirs.values() if d=="o")
    if( dirs and outs*2!=len(dirs) ):
      return "o" if outs*2>len(dirs) else "i"
    return "io"

  def key_of(self, inst):
    parts = [inst.definition.name]
    for par in inst.body.parameters:
      if( par.kind==SK.Parameter ):
        parts.append(par.name+"="+str(par.value))
      else:
        parts.append(par.name+"="+str(par.targetType.type) if hasattr(par, "targetType") else par.name)
    for port in inst.body.portList:
      if( port.kind==SK.InterfacePort ):
        conn = port.connection[0] if port.connection else None
        parts.append(port.name+":"+(self.if_sig(conn) if conn is not None else "?"))
    return "|".join(parts)

  @staticmethod
  def if_sig(conn):
    if( conn.kind!=SK.Instance ):
      return conn.kind.name
    vals = [par.name+"="+str(par.value) for par in conn.body.parameters if par.kind==SK.Parameter]
    return conn.definition.name+"("+",".join(vals)+")"

  def port_rec(self, port):
    if( port.kind==SK.InterfacePort ):
      idef = port.interfaceDef
      conn = port.connection if port.connection else (None, None)
      modport = conn[1] if conn[1] is not None and conn[1].kind==SK.Modport else None
      search = modport is None and conn[0] is not None and conn[0].kind==SK.Instance and port.modport
      if( search ):
        for item in conn[0].body:
          if( item.kind==SK.Modport and item.name==port.modport ):
            modport = item
      name = idef.name if idef is not None else "interface"
      self.iface(idef)
      rec = {"n": port.name, "l": self.line(port.location), "d": self.if_dir(idef, modport, port.name), "w": 1, "if": name, "mp": port.modport or ""}
      if( modport is not None ):
        rec["mem"] = [[x.name, DIR_MAP.get(x.direction.name, "io"), self.width(x.type)] for x in modport if x.kind==SK.ModportPort]
      return rec
    d = DIR_MAP.get(port.direction.name, "io")
    rec = {"n": port.name, "l": self.line(port.location), "d": d, "w": self.width(port.type) if port.kind==SK.Port else 1}
    if( port.kind==SK.Port ):
      typ = str(port.type)
      rng = self.ranges(port.type)
      if( rng ):
        rec["r"] = rng
      elif( typ not in ("logic", "wire", "reg", "bit") ):
        rec["t"] = typ[:80]
    return rec

  @staticmethod
  def ranges(typ):
    """Declared ranges of a vector, e.g. '[31:0]', '' for other types."""
    hit = re.match(r"^(?:logic|wire|reg|bit)((?:\[-?\d+:-?\d+\])+)$", str(typ))
    return hit.group(1) if hit else ""

  @staticmethod
  def par_list(body):
    """[[name, value]] of the parameters that can be set from outside"""
    pars = [p for p in body.parameters if p.kind==SK.Parameter and not p.isLocalParam]
    return [[p.name, re.sub(r"^\d+'s?d(\d+)$", r"\1", str(p.value))[:60]] for p in pars]

  def marks(self, item):
    """Attributes that tell the synthesis how to treat a module or an instance"""
    out = []
    for attr in self.comp.getAttributes(item):
      text = str(attr.syntax).strip() if attr.syntax is not None else attr.name
      value = text.partition("=")[2].strip().strip('"').lower()
      if( attr.name.lower() in MARKS and value not in ("0", "1'b0", "no", "false") ):
        out.append(attr.name+( ' = "'+value+'"' if value not in ("", "1", "1'b1", "true", "yes") else "" ))
    return out

  def module(self, inst):
    """Emit the record of an instance's module; returns its key."""
    key = self.key_of(inst)
    if( key in self.mods ):
      return key
    body = inst.body
    name = inst.definition.name
    rec = {"name": name, "loc": self.loc(inst.definition.location, inst.definition.syntax), "par": [], "ports": [], "insts": [], "regs": [], "comb": [], "alias": [], "sig": {}}
    self.mods[key] = rec
    told = self.marks(inst.definition)
    if( told ):
      rec["attr"] = told
    rec["par"] = self.par_list(body)
    for port in body.portList:
      rec["ports"].append(self.port_rec(port))
    if( name in self.blackbox ):
      rec["bb"] = 1
      return key
    saved = self.context()
    self.box = self.boxes.get(key, {})
    self.body = body
    self.prefix = inst.hierarchicalPath+"."
    self.ectx = ast.EvalContext(ast.ASTContext(body, ast.LookupLocation.max))
    self.ifports = {p.name for p in body.portList if p.kind==SK.InterfacePort}
    self.sigs = {}
    self.syms = {}
    kids = []
    procs = []
    try:
      self.scan(body, kids, procs)
      for port in rec["ports"]:
        if( "if" in port ):
          self.sigs[port["n"]] = {"w": 1, "if": port["if"], "l": port["l"]}
      regs = {}
      for item in procs:
        self.process(item, rec, regs)
      rec["regs"] = list(regs.values())
      for reg in rec["regs"]:
        reg["in"] = merge_ranges(reg["in"])
        reg["out"] = merge_ranges(reg["out"])
      machine = Machine(self, rec, procs)
      if( machine.names ):
        self.machines.append((machine, rec, self.context()))
      for item in kids:
        self.child(item, rec)
      for name_, (item, parts) in self.box.items():
        self.interface(name_, item, rec, parts)
      self.infer_unknown(rec)
      busy = {seg[2] for r in rec["insts"] for conn in r["c"].values() for seg in conn.get("p", [])}
      for sname, sval in self.sigs.items():
        if( "box" in sval and sname not in busy ):
          continue
        rec["sig"][sname] = [sval["w"], sval.get("if", ""), sval["l"]]
        # UPF and SDC use the declared index of a bit
        if( sval.get("r", "")!="" and sval["r"]!="["+str(sval["w"]-1)+":0]" ):
          rec["sig"][sname].append(sval["r"])
      done = [(irec, sub) for irec, sub in ((r, r.pop("_sub", None)) for r in rec["insts"]) if sub is not None]
    finally:
      (self.body, self.prefix, self.ectx, self.ifports, self.sigs, self.syms, self.box) = saved
    for irec, sub in done:
      irec["m"] = self.module(sub)
    return key

  def context(self):
    """What the helpers need to know about the module they work in."""
    return (self.body, self.prefix, self.ectx, self.ifports, self.sigs, self.syms, self.box)

  def named(self, names):
    """Nets for the names of control_names(): [(module, net)]"""
    def fits(want, name):
      return fnmatch.fnmatchcase(plain_name(name), want)

    out = []
    for block, net in sorted(names):
      nets = [(key, n) for key, rec in self.mods.items() for n in rec["sig"] if net!="*" and fits(net, n)]
      inside = {i["m"] for rec in self.mods.values() for i in rec["insts"] if block and fits(block, i["n"])}
      out += [q for q in nets if q[0] in inside] or nets
    return list(dict.fromkeys(out))

  def sources(self, names):
    """Modules in which the nets with these names have their source, with the
    nets by which they are entered: {id of the module: {nets}}"""
    out = {}
    todo = self.named(names)
    seen = set(todo)
    for key, net in todo:
      out.setdefault(id(self.mods[key]), set()).add(net)
    while( todo ):
      key, net = todo.pop()
      rec = self.mods[key]
      more = [(key, a[3]) for a in rec["alias"] if a[0]==net]
      more += [(key, i[0]) for c in rec["comb"] if any(o[0]==net for o in c["out"]) for i in c["in"]]
      for inst in rec["insts"]:
        ports = {p["n"] for p in self.mods[inst["m"]]["ports"] if p["d"]!="i"}
        below = [(inst["m"], p) for p, c in inst["c"].items() if p in ports and any(q[2]==net for q in c.get("p", []))]
        for sub, port in below:
          out.setdefault(id(self.mods[sub]), set()).add(port)
        more += below
      for item in more:
        if( item not in seen ):
          seen.add(item)
          todo.append(item)
    return out

  def walk_states(self, names):
    """Follow the state machines behind the given control signals, and those of
    modules whose names look like power control. Nothing else needs them."""
    wanted = self.sources(names)
    saved = self.context()
    skipped = []
    # statements that may be followed, so that every run gives the same result.
    # A controller of one domain takes about 1,000
    left = {True: 400000, False: 50000}
    most = {True: 300000, False: 10000}
    # a name that only Tcl can tell: every state machine may be the one
    vague = any(net=="*" for _, net in names)
    todo = [q for q in self.machines if vague or id(q[1]) in wanted or RE_PMU.search(q[1]["name"])]
    for machine, rec, ctx in sorted(todo, key=lambda q: 0 if id(q[1]) in wanted else 1):
      asked = id(rec) in wanted or vague
      machine.limit = min(left[asked], most[asked])
      if( machine.limit<=0 ):
        skipped.append(rec["name"])
        continue
      (self.body, self.prefix, self.ectx, self.ifports, self.sigs, self.syms, self.box) = ctx
      try:
        found = machine.run(self, wanted.get(id(rec)))
      except( RuntimeError, ValueError, AttributeError, TypeError ) as err:
        # a data type that slang cannot evaluate
        found = []
        skipped.append(rec["name"])
        if( os.environ.get("RTLSCH_DEBUG") ):
          print("rtlsch: states of "+rec["name"]+": "+repr(err), file=sys.stderr)
      if( found ):
        rec["fsm"] = found
      left[asked] -= machine.steps
    (self.body, self.prefix, self.ectx, self.ifports, self.sigs, self.syms, self.box) = saved
    return sorted(set(skipped))

  def scan(self, scope, kids, procs):
    """Collect signals, child instances and processes through generate scopes."""
    for item in scope:
      kind = item.kind
      if( kind in (SK.Net, SK.Variable) ):
        name = item.hierarchicalPath[len(self.prefix):]
        self.sigs[name] = {"w": self.width(item.type), "l": self.line(item.location), "r": self.ranges(item.type)}
        self.syms[name] = item
        init = item.initializer
        if( kind==SK.Net and init is not None ):
          procs.append(("init", item, init))
      elif( kind==SK.Instance ):
        if( item.isInterface ):
          name = item.hierarchicalPath[len(self.prefix):]
          self.sigs[name] = {"w": 1, "if": item.definition.name, "l": self.line(item.location)}
          self.iface(item.definition)
          if( name in self.box ):
            # its signals are drawn one by one, at a block for the interface
            for label, part in self.inside(item.body):
              self.sigs[name+"."+label] = {"w": self.width(part.type), "l": self.line(item.location), "r": self.ranges(part.type), "box": name}
        else:
          kids.append(item)
      elif( kind==SK.InstanceArray ):
        self.scan(item.elements, kids, procs)
      elif( kind==SK.GenerateBlockArray ):
        for block in item.entries:
          if( not block.isUninstantiated ):
            self.scan(block, kids, procs)
      elif( kind==SK.GenerateBlock ):
        if( not item.isUninstantiated ):
          self.scan(item, kids, procs)
      elif( kind==SK.UninstantiatedDef ):
        if( not item.isChecker ):
          kids.append(item)
      elif( kind==SK.ContinuousAssign ):
        procs.append(("assign", item, None))
      elif( kind==SK.ProceduralBlock ):
        procs.append(("proc", item, None))
      elif( kind==SK.PrimitiveInstance ):
        procs.append(("prim", item, None))

  def add_comb(self, rec, kind, ins, outs, sym, text):
    ins = merge_ranges(ins)
    outs = merge_ranges(outs)
    if( outs ):
      rec["comb"].append({"k": kind, "in": ins, "out": outs, "loc": self.loc(sym.location, sym.syntax), "tx": text})

  def wire(self, rec, left, right, sym):
    """Pure wiring assignment -> alias segments. False when it needs logic."""
    lp = self.pieces(left)
    rp = self.pieces(right)
    if( lp is None or rp is None ):
      return False
    if( any(ref is None for ref, _ in lp) or all(ref is None for ref, _ in rp) ):
      return False
    if( any(self.is_if(ref[0]) for ref, _ in lp+rp if ref) ):
      if( len(lp)==1 and len(rp)==1 ):
        self.add_comb(rec, "wire", [list(rp[0][0])], [list(lp[0][0])], sym, self.text(left)+" = "+self.text(right))
        return True
      return False
    li = 0
    lo = 0
    for ref, w in rp:
      done = 0
      while( done<w and li<len(lp) ):
        lref, lw = lp[li]
        take = min(w-done, lw-lo)
        if( ref is not None ):
          rec["alias"].append([lref[0], lref[1]+lo, take, ref[0], ref[1]+done])
        done += take
        lo += take
        if( lo==lw ):
          li += 1
          lo = 0
    return True

  def process(self, item, rec, regs):
    what, sym, extra = item
    if( what=="init" ):
      name = sym.hierarchicalPath[len(self.prefix):]
      ins = []
      self.refs(extra, ins)
      self.add_comb(rec, "assign", ins, [[name, 0, self.width(sym.type)]], sym, name+" = "+self.text(extra))
      return
    if( what=="assign" ):
      expr = sym.assignment
      if( expr.kind!=EK.Assignment or self.wire(rec, expr.left, expr.right, sym) ):
        return
      outs = []
      ins = []
      self.lhs(expr.left, outs, ins)
      self.refs(expr.right, ins)
      self.add_comb(rec, "assign" if ins else "const", ins, outs, sym, self.text(expr))
      return
    if( what=="prim" ):
      outs = []
      ins = []
      for idx, expr in enumerate(sym.portConnections):
        target = expr.left if expr is not None and expr.kind==EK.Assignment else None
        if( target is not None or idx==0 ):
          self.lhs(target if target is not None else expr, outs, ins)
        else:
          self.refs(expr, ins)
      self.add_comb(rec, "gate", ins, outs, sym, sym.primitiveType.name+" "+sym.name)
      return
    pk = sym.procedureKind.name
    if( pk=="Final" ):
      return
    flat = []
    self.assigns(sym.body, [], flat)
    evs = self.events(sym.body) if pk in ("Always", "AlwaysFF") else []
    if( not evs ):
      ins = []
      outs = []
      for o, i in flat:
        outs += o
        ins += i
      kind = {"AlwaysComb": "comb", "AlwaysLatch": "latch", "Initial": "initial"}.get(pk, "comb")
      # signals fully produced inside the block and read back are not inputs
      self.add_comb(rec, kind, ins, outs, sym, {"comb": "always_comb", "latch": "always_latch"}.get(kind, kind))
      return
    cond = self.first_cond(sym.body)
    rsts = [e for e in evs if e[0][0] in cond] if len(evs)>1 else []
    clks = [e for e in evs if e not in rsts]
    if( not clks ):
      clks = evs[:1]
      rsts = evs[1:]
    ctrl = {e[0][0] for e in rsts+clks}
    for outs, ins in flat:
      for net, lo, w in outs:
        if( self.is_if(net) ):
          self.add_comb(rec, "ff", ins, [[net, lo, w]], sym, "always_ff -> "+net)
          continue
        reg = regs.get(net)
        if( reg is None ):
          reg = {"n": net, "w": self.sigs[net]["w"], "ck": clks[0][0], "ce": clks[0][1], "in": [], "out": [], "loc": self.loc(sym.location, sym.syntax)}
          if( rsts ):
            reg["rs"] = rsts[0][0]
            reg["re"] = rsts[0][1]
          regs[net] = reg
        reg["out"].append([net, lo, w])
        reg["in"] += [x for x in ins if x[0] not in ctrl]

  def conn_rec(self, expr, direction):
    """Port connection -> {"p": [[plo,w,net,nlo]], "x"/"k"/"nc"}."""
    if( expr is not None and expr.kind==EK.Assignment ):
      expr = expr.left
    if( expr is None or expr.kind==EK.EmptyArgument ):
      return {"nc": 1}
    segs = self.pieces(expr)
    if( segs is not None ):
      pos = 0
      out = []
      for ref, w in segs:
        if( ref is not None ):
          out.append([pos, w, ref[0], ref[1]])
        pos += w
      if( not out ):
        return {"k": self.text(expr, 40), "p": []}
      return {"p": out, "w": pos}
    items = []
    if( direction=="o" ):
      self.lhs(expr, items, [])
    else:
      self.refs(expr, items)
    w = self.width(expr.type) if expr.type is not None else 1
    if( not items ):
      return {"k": self.text(expr, 40), "p": []}
    return {"p": [[0, w, net, lo, nw] for net, lo, nw in merge_ranges(items)], "x": self.text(expr), "w": w}

  def child(self, item, rec):
    name = item.hierarchicalPath[len(self.prefix):]
    irec = {"n": name, "loc": self.loc(item.location, self.statement(item)), "c": {}}
    if( bound(item) ):
      irec["b"] = 1
    told = self.marks(item)
    if( told ):
      irec["attr"] = told
    if( item.kind==SK.UninstantiatedDef ):
      ports = []
      known = self.pins(item.definitionName)
      for idx, expr in enumerate(item.portConnections):
        pname = item.portNames[idx] if idx<len(item.portNames) else ""
        pname = pname or "#"+str(idx)
        way = known.get(pname, "u")
        inner = getattr(expr, "expr", None)
        conn = {"nc": 1}
        if( inner is not None and not inner.bad ):
          if( inner.kind==EK.ArbitrarySymbol ):
            conn = {"nc": 1}
          else:
            conn = self.conn_rec(inner, way)
        ports.append({"n": pname, "l": irec["loc"][1], "d": way, "w": conn.get("w", 1)})
        irec["c"][pname] = conn
      key = "?"+item.definitionName
      if( key not in self.mods ):
        self.mods[key] = {"name": item.definitionName, "loc": irec["loc"], "par": [], "ports": [], "insts": [], "regs": [], "comb": [], "alias": [], "sig": {}, "bb": 1, "unk": 1}
      have = {p["n"] for p in self.mods[key]["ports"]}
      self.mods[key]["ports"] += [p for p in ports if p["n"] not in have]
      irec["m"] = key
      rec["insts"].append(irec)
      return
    for pc in item.portConnections:
      port = pc.port
      if( port.kind==SK.InterfacePort ):
        target = pc.ifaceConn[0]
        label = ""
        if( target is not None ):
          path = target.hierarchicalPath
          if( path.startswith(self.prefix) and path[len(self.prefix):] in self.sigs ):
            label = path[len(self.prefix):]
          elif( pc.expression is not None and pc.expression.syntax is not None ):
            head = re.split(r"\.", str(pc.expression.syntax).strip())[0]
            if( head.split("[")[0] in self.ifports ):
              label = head
        irec["c"][port.name] = {"p": [[0, 1, label, 0]], "w": 1} if label else {"nc": 1}
        continue
      if( port.kind!=SK.Port ):
        continue
      irec["c"][port.name] = self.conn_rec(pc.expression, DIR_MAP.get(port.direction.name, "io"))
    irec["_sub"] = item
    rec["insts"].append(irec)

  def inside(self, body, start=""):
    """[(name, signal)] of an interface and of the interfaces in it"""
    for part in body:
      if( part.kind in (SK.Net, SK.Variable) ):
        yield start+part.name, part
      elif( part.kind==SK.Instance and part.isInterface ):
        yield from self.inside(part.body, start+part.name+".")

  def interface(self, name, item, rec, parts):
    """A block for an interface that a testbench uses. Its pins are the signals
    that the module around it uses, or the interface as a whole where a port
    takes it, and one pin for the virtual interface. parts: '' for that, or the
    names of interfaces in it that a testbench uses, with their types"""
    drives = set()
    reads = set()
    for irec in rec["insts"]:
      sub = irec.get("_sub")
      ways = {p.name: DIR_MAP.get(p.direction.name, "io") for p in sub.body.portList if p.kind==SK.Port} if sub is not None else {}
      for pname, conn in irec["c"].items():
        nets = {seg[2] for seg in conn.get("p", [])}
        if( ways.get(pname, "i")!="i" ):
          drives |= nets
        if( ways.get(pname, "o")!="o" ):
          reads |= nets
    for comb in rec["comb"]:
      drives |= {o[0] for o in comb["out"]}
      reads |= {i[0] for i in comb["in"]}
    for reg in rec["regs"]:
      drives |= {o[0] for o in reg["out"]}
      reads |= {i[0] for i in reg["in"]}|{reg["ck"][0]}|({reg["rs"][0]} if "rs" in reg else set())
    for dst, _, _, src, _ in rec["alias"]:
      drives.add(dst)
      reads.add(src)
    conns = {}
    for pc in item.portConnections:
      if( pc.port.kind==SK.Port ):
        conns[pc.port.name] = self.conn_rec(pc.expression, DIR_MAP.get(pc.port.direction.name, "io"))
        for seg in conns[pc.port.name].get("p", []):
          reads.add(seg[2])
    ports = [self.port_rec(p) for p in item.body.portList if p.kind==SK.Port]
    for port in ports:
      # u_if.clk used outside is the signal that comes in at that port
      net = name+"."+port["n"]
      if( net in reads ):
        rec["alias"] += [[net, seg[0], seg[1], seg[2], seg[3]] for seg in conns.get(port["n"], {}).get("p", [])]
    irec = {"n": name, "loc": self.loc(item.location, self.statement(item)), "c": conns}
    known = {p["n"] for p in ports}
    for label, part in self.inside(item.body):
      net = name+"."+label
      used = label not in known and (net in drives or net in reads)
      if( used ):
        port = {"n": label, "l": self.line(part.location), "d": "i" if net in drives else "o", "w": self.width(part.type)}
        rng = self.ranges(part.type)
        if( rng ):
          port["r"] = rng
        ports.append(port)
        conns[label] = {"p": [[0, port["w"], net, 0]], "w": port["w"]}
    defn = item.definition
    line = self.line(defn.location)
    whole = [p for r in rec["insts"] if "_sub" in r for p in map(self.port_rec, r["_sub"].body.portList) if "if" in p and any(seg[2]==name for seg in r["c"].get(p["n"], {}).get("p", []))]
    if( whole ):
      # named by the modport, when it is a single one
      ways = {p["mp"] for p in whole}
      label = ways.pop() if len(ways)==1 else ""
      label = label if label and label not in {p["n"] for p in ports} else "interface"
      ports.append({"n": label, "l": line, "d": "i" if all(p["d"]=="o" for p in whole) else "o", "w": 1, "if": defn.name, "mp": ""})
      conns[label] = {"p": [[0, 1, name, 0]], "w": 1}
    for sub, typ in sorted(parts.items()):
      label = "virtual "+sub if sub else "virtual"
      ports.append({"n": label, "l": line, "d": "i", "w": 1, "if": typ, "mp": "", "k": "vif"})
      conns[label] = {"p": [[0, 1, "virtual "+name+( "."+sub if sub else "" ), 0]], "w": 1}
    box = {
      "name": defn.name, "loc": self.loc(defn.location, defn.syntax), "par": self.par_list(item.body), "ports": ports
     ,"insts": [], "regs": [], "comb": [], "alias": [], "sig": {}, "u": {"k": "iface", "o": self.box_origin(defn)}
    }
    text = json.dumps(box, sort_keys=True)
    irec["m"] = "if:"+hashlib.md5(text.encode()).hexdigest()
    self.mods.setdefault(irec["m"], box)
    rec["insts"].append(irec)

  box_origin = staticmethod(lambda defn: "own")

  def infer_unknown(self, rec):
    """Guess port directions of modules without source from the other drivers."""
    driven = {}

    def mark(net, lo, w):
      driven.setdefault(net, []).append((lo, lo+w))

    for port in rec["ports"]:
      if( port["d"]!="o" ):
        mark(port["n"], 0, 1<<30)
    for reg in rec["regs"]:
      for net, lo, w in reg["out"]:
        mark(net, lo, w)
    for comb in rec["comb"]:
      for net, lo, w in comb["out"]:
        mark(net, lo, w)
    for dst, lo, w, _, _ in rec["alias"]:
      mark(dst, lo, w)
    for irec in rec["insts"]:
      sub = irec.get("_sub")
      if( sub is None ):
        continue
      for port in sub.body.portList:
        if( port.kind==SK.Port and port.direction.name!="In" ):
          for seg in irec["c"].get(port.name, {}).get("p", []):
            mark(seg[2], seg[3], seg[1])
    dark = [irec for irec in rec["insts"] if "_sub" not in irec and "u" not in self.mods[irec["m"]]]
    for irec in dark:
      # outputs that a library tells
      for port in self.mods[irec["m"]]["ports"]:
        if( port["d"] in ("o", "io") and "g" not in port ):
          for seg in irec["c"].get(port["n"], {}).get("p", []):
            mark(seg[2], seg[3], seg[1])
    for irec in dark:
      for port in self.mods[irec["m"]]["ports"]:
        if( port["d"]!="u" ):
          continue
        conn = irec["c"].get(port["n"])
        if( conn is None or conn.get("nc") ):
          continue
        hit = "x" in conn or "k" in conn
        for seg in conn.get("p", []):
          for lo, hi in driven.get(seg[2], []):
            hit = hit or (lo<seg[3]+seg[1] and seg[3]<hi)
        port["d"] = "i" if hit else "o"
        port["g"] = 1
        if( port["d"]=="o" ):
          for seg in conn.get("p", []):
            mark(seg[2], seg[3], seg[1])


# ---------------------------------------------------------------------------
# state machines : value of the control signals in every state
# ---------------------------------------------------------------------------
class Machine:
  """Walks through the state machines of one module, statement by statement.

  slang evaluates the expressions. Inputs and wide registers are unknown (x),
  and a condition that is unknown is followed both ways, so that every state
  that can be reached is found together with the control signals in it. Every
  state register is followed on its own, with the 1 bit registers around it;
  other state machines of the module count as unknown.
  """

  PATHS = 64      # branches followed in one clock step
  VISITS = 400    # combinations of register values looked at
  AROUND = 24     # 1 bit registers followed together with a state
  BITS = 64       # widest vector of which the bits are recorded

  def __init__(self, ext, rec, procs):
    self.rec = rec
    self.syms = dict(ext.syms)
    self.ctx = ast.EvalContext(ast.ASTContext(ext.body, ast.LookupLocation.max), ast.EvalFlags.IsScript)
    self.ctx.pushEmptyFrame()
    self.now = {}
    self.comb = []
    self.seq = []
    self.over = False
    self.steps = 0
    self.limit = 0
    self.regs = {r["n"]: r for r in rec["regs"] if r["n"] in self.syms}
    self.procs = procs
    self.names = self.labels(ext)

  # ---- preparation ----
  def labels(self, ext):
    """{state register: {value: name}} from enum types and case labels."""
    out = {}
    self.cases = set()
    for name, reg in self.regs.items():
      typ = self.syms[name].type.canonicalType
      if( typ.kind==SK.EnumType and 1<reg["w"]<=16 ):
        out[name] = {self.bits(v.value): v.name for v in typ}
    found = {}

    def visit(node):
      if( isinstance(node, ast.Statement) and node.kind==STK.Case ):
        ref = ext.resolve(node.expr) if ext.is_select(node.expr) else None
        if( ref is not None ):
          self.cases.add(ref[0])
        whole = ref is not None and ref[0] in self.syms and ref[2]==self.width(ref[0]) and 1<ref[2]<=6
        if( whole ):
          for item in node.items:
            for label in item.expressions:
              val = label.eval(self.ctx)
              if( val and not val.hasUnknown() ):
                found.setdefault(ref[0], {})[self.bits(val).zfill(ref[2])[-ref[2]:]] = ext.text(label, 40)
      return ast.VisitAction.Advance

    for what, sym, _ in self.procs:
      if( what=="proc" ):
        sym.body.visit(visit)
    for name, vals in found.items():
      # numbers alone are data, a state machine has names
      real = name in self.regs and name not in out and len(vals)>1 and all(re.match(r"[A-Za-z_]", t) for t in vals.values())
      if( real ):
        out[name] = vals
    return out

  def width(self, name):
    return Extractor.width(self.syms[name].type)

  @staticmethod
  def bits(val):
    """Constant -> text of 0, 1 and x, highest bit first."""
    num = val.value
    text = num.toString(pyslang.LiteralBase.Binary, False)
    if( text.startswith("-") ):
      text = "".join(str(num[i]) for i in range(num.bitWidth-1, -1, -1))
    return text.replace("z", "x").rjust(num.bitWidth, "0")

  def value(self, text):
    return pyslang.ConstantValue(pyslang.SVInt(str(len(text))+"'b"+text))

  def unknown(self, name):
    typ = self.syms[name].type
    return pyslang.ConstantValue(pyslang.SVInt.createFillX(self.width(name), False)) if typ.isIntegral else typ.defaultValue

  def collect(self, ext):
    """Processes of the module with what they set and what they read."""
    self.logic = []
    self.clocks = []
    for item in self.procs:
      what, sym, extra = item
      outs = []
      ins = []
      clocked = what=="proc" and sym.procedureKind.name in ("Always", "AlwaysFF") and bool(ext.events(sym.body))
      if( what=="init" ):
        outs = [[sym.hierarchicalPath[len(ext.prefix):]]]
        ext.refs(extra, ins)
      elif( what=="assign" and sym.assignment.kind==EK.Assignment ):
        ext.lhs(sym.assignment.left, outs, ins)
        ext.refs(sym.assignment.right, ins)
      elif( what=="proc" and sym.procedureKind.name not in ("Final", "Initial") ):
        flat = []
        ext.assigns(sym.body, [], flat)
        for o, i in flat:
          outs += o
          ins += i
      rec = (item, {x[0] for x in outs}, {x[0] for x in ins})
      if( clocked ):
        self.clocks.append(rec)
      elif( outs and all(n in self.syms for n in rec[1]) ):
        self.logic.append(rec)
    self.resets = {r["rs"][0]: "0" if r["re"]=="n" else "1" for r in self.regs.values() if "rs" in r and r["rs"][2]==1}
    if( not self.resets ):
      for port in self.rec["ports"]:
        single = port["d"]=="i" and port["w"]==1
        if( single and RE_RST.search(port["n"]) ):
          self.resets[port["n"]] = "0" if re.search(r"(n|b|x|n_?i)$", port["n"], re.I) else "1"
    self.resets = {n: v for n, v in self.resets.items() if n in self.syms}
    self.calm = {}
    for port in self.rec["ports"]:
      name = port["n"]
      single = port["d"]=="i" and port["w"]==1 and name in self.syms and name not in self.resets
      test = RE_DFT.search(name) and not RE_EVENT.search(name)
      if( single and test ):
        self.calm[name] = "1" if re.search(r"(_n|_b|_x|_n_?i)$", name, re.I) else "0"

  def reach(self, names, back=False):
    """Signals behind (or before) others through combinational logic."""
    live = set(names)
    grown = True
    while( grown ):
      grown = False
      for _, outs, ins in self.logic:
        near, far = (outs, ins) if back else (ins, outs)
        if( near & live and not far<=live ):
          live |= far
          grown = True
    return live

  def plan(self, reg):
    """What is followed for one state register: the 1 bit registers that depend
    on it, and those that it depends on. All others are unknown."""
    one = {n for n, r in self.regs.items() if r["w"]==1}
    live = self.reach({reg})
    after = {n for n in one if any(x[0] in live for x in self.regs[n]["in"])}
    before = self.reach({x[0] for x in self.regs[reg]["in"]}, True) & one
    near = [n for n in self.regs if n in after]+[n for n in self.regs if n in before-after]
    if( len(near)>self.AROUND ):
      near = near[:self.AROUND]
      self.over = True
    self.keep = [n for n in self.regs if n==reg or n in near]
    # what decides about the next step; only there two ways are worth following
    self.need = set(self.keep) | self.reach({x[0] for n in self.keep for x in self.regs[n]["in"]}, True)
    live = self.reach(self.keep)
    comb = [c for c in self.logic if c[2] & live]
    self.seq = [c for c in self.clocks if c[1] & set(self.keep)]
    # in the order of the flow
    self.comb = []
    while( comb ):
      waits = set().union(*(c[1] for c in comb))
      ready = [c for c in comb if not (c[2]-c[1]) & waits] or comb[:1]
      self.comb += ready
      comb = [c for c in comb if c not in ready]
    self.used = set(self.keep) | set(self.resets)
    for _, outs, ins in self.comb+self.seq:
      self.used |= {n for n in outs|ins if n in self.syms}
    made = {n for c in self.comb for n in c[1]} | set(self.keep)
    # in the order of their weight for the next state: all signals before the
    # registers, those directly before the state, and the next state itself
    self.reg = reg
    self.mind = sorted(n for n in self.used & self.need & made if self.syms[n].type.isIntegral)
    direct = {x[0] for x in self.regs[reg]["in"]}
    self.core = [n for n in self.mind if n in direct]
    self.next = [n for n in self.core if self.width(n)==self.width(reg)]
    self.watch = []
    for name in sorted(n for n in live if n in self.syms):
      width = self.width(name)
      state = name in self.names or self.syms[name].type.canonicalType.kind==SK.EnumType
      vector = width<=self.BITS and not state and self.syms[name].type.isIntegral
      if( width==1 ):
        self.watch.append((name, name, 0))
      elif( vector ):
        # control signals of several domains are often bits of one vector
        self.watch += [(name+"["+str(i)+"]", name, i) for i in range(width)]
    for name in list(self.now):
      self.ctx.deleteLocal(self.syms[name])
    self.now = {}

  # ---- evaluation ----
  def load(self, env):
    for name, val in env.items():
      if( self.now.get(name) is not val ):
        sym = self.syms[name]
        if( name in self.now ):
          self.ctx.deleteLocal(sym)
        self.ctx.createLocal(sym, val)
        self.now[name] = val

  def read(self, name):
    # findLocal() only lends the value, the next assignment would change it
    plain = self.syms[name].type.isIntegral
    val = pyslang.ConstantValue(self.ctx.findLocal(self.syms[name]).value) if plain else self.unknown(name)
    if( plain ):
      self.now[name] = val
    else:
      self.load({name: val})
    return val

  def truth(self, expr, env):
    self.load(env)
    val = expr.eval(self.ctx)
    if( not val ):
      return None
    if( val.isTrue() ):
      return True
    return None if val.hasUnknown() else False

  def assume(self, expr, truth, env):
    """The same unknown signal has the same value in the rest of the step."""
    while( expr.kind==EK.Conversion ):
      expr = expr.operand
    if( expr.kind==EK.UnaryOp and expr.op.name in ("LogicalNot", "BitwiseNot") ):
      return self.assume(expr.operand, not truth, env)
    if( expr.kind==EK.BinaryOp and expr.op.name in ("LogicalAnd", "BinaryAnd", "LogicalOr", "BinaryOr") ):
      # both sides are known only for a true AND and a false OR
      if( ( "And" in expr.op.name )==truth ):
        env = self.assume(expr.left, truth, env)
        env = self.assume(expr.right, truth, env)
      return env
    name = self.ext.sig_name(expr) if expr.kind==EK.NamedValue else ""
    open_bit = name in env and self.syms.get(name) is not None and self.width(name)==1 and env[name].hasUnknown()
    if( open_bit ):
      env = dict(env)
      env[name] = self.value("1" if truth else "0")
    return env

  def thin(self, paths):
    """Too many ways: those with the same results become one, and if that is
    not enough, those that lead to the same next state. What differs between
    them is unknown afterwards, so a value that is known is always right."""
    keys = [
      lambda env, nba: (*(str(env[n]) for n in self.mind), *(str(nba.get(n)) for n in self.keep))
     ,lambda env, nba: (*(str(env[n]) for n in self.core), *(str(nba.get(n)) for n in self.keep))
     ,lambda env, nba: (*(str(env[n]) for n in self.next), str(nba.get(self.reg)))
    ]
    while( len(paths)>self.PATHS and keys ):
      key = keys.pop(0)
      out = {}
      for path in paths:
        k = key(*path)
        out[k] = self.unite(out[k], path) if k in out else path
      paths = list(out.values())
    if( len(paths)>self.PATHS ):
      self.over = True
    return paths[:self.PATHS]

  def unite(self, one, two):
    """Two ways as one."""
    (a, x), (b, y) = one, two
    late = {n: self.blur(n, x.get(n, a[n]), y.get(n, b[n])) for n in {**x, **y}}
    return ({n: self.blur(n, v, b.get(n, v)) for n, v in a.items()}, late)

  def blur(self, name, a, b):
    """The common part of two values."""
    if( a is b ):
      return a
    if( not self.syms[name].type.isIntegral ):
      return self.unknown(name)
    if( str(a)==str(b) ):
      return a
    return self.value("".join(p if p==q else "x" for p, q in zip(self.bits(a), self.bits(b))))

  def follow(self, stmt, path):
    """Run a statement. path: (signals, values assigned with <=)"""
    kind = stmt.kind
    self.steps += 1
    env, nba = path
    if( kind==STK.Timed ):
      return self.follow(stmt.stmt, path)
    if( kind==STK.Block ):
      return self.follow(stmt.body, path)
    if( kind==STK.List ):
      paths = [path]
      for item in stmt.list:
        paths = self.thin([q for p in paths for q in self.follow(item, p)])
      return paths
    if( kind==STK.Conditional ):
      items = list(stmt.conditions)
      known = self.truth(items[0].expr, env) if len(items)==1 else None
      out = []
      for truth, branch in ((True, stmt.ifTrue), (False, stmt.ifFalse)):
        if( known is None or known==truth ):
          here = (self.assume(items[0].expr, truth, env) if len(items)==1 else env, nba)
          out += [here] if branch is None else self.follow(branch, here)
      return out
    if( kind==STK.Case ):
      return self.choose(stmt, path)
    if( kind==STK.Empty ):
      return [path]
    if( self.is_choice(stmt.expr if kind==STK.ExpressionStatement else None) ):
      late = stmt.expr.isNonBlocking
      name = self.ext.sig_name(stmt.expr.left)
      return [(here, {**nba, name: val}) if late else ({**here, name: val}, nba) for here, val in self.outcomes(stmt.expr.right, env, self.width(name))]
    return [self.assign(stmt, path)]

  @staticmethod
  def bare(expr):
    """An expression without the conversions around it."""
    while( expr.kind==EK.Conversion ):
      expr = expr.operand
    return expr

  def is_choice(self, expr):
    """Is it an assignment 'signal = condition ? a : b' to a whole signal?"""
    other = expr is None or expr.kind!=EK.Assignment or expr.isCompound or self.bare(expr.right).kind!=EK.ConditionalOp
    if( other ):
      return False
    left = expr.left
    name = self.ext.sig_name(left) if left.kind==EK.NamedValue else None
    return name in self.syms and name in self.need and left.symbol.type.isIntegral

  def outcomes(self, expr, env, width):
    """[(signals, value)] of an expression. A ?: with an unknown condition is
    followed both ways, unless both ways give the same."""
    node = self.bare(expr)
    self.steps += 1
    if( node.kind!=EK.ConditionalOp or len(node.conditions)!=1 ):
      self.load(env)
      val = expr.eval(self.ctx)
      text = self.bits(val) if val and hasattr(val.value, "bitWidth") else "x"*width
      return [(env, self.value(text.rjust(width, "0")[-width:]))]
    cond = node.conditions[0].expr
    known = self.truth(cond, env)
    out = []
    for truth, branch in ((True, node.left), (False, node.right)):
      if( known is None or known==truth ):
        out += self.outcomes(branch, self.assume(cond, truth, env), width)
    return [(env, out[0][1])] if len({self.bits(v) for _, v in out})==1 else out[:self.PATHS]

  def choose(self, stmt, path):
    """Branches of a case statement that can be taken."""
    env, nba = path
    self.load(env)
    val = stmt.expr.eval(self.ctx)
    text = self.bits(val) if val and stmt.condition.name!="Inside" else ""
    out = []
    for item in stmt.items:
      hit = False
      for label in item.expressions:
        want = label.eval(self.ctx)
        vague = not text or not want or not hasattr(want.value, "bitWidth")
        if( vague ):
          hit = None
          continue
        want = self.bits(want).rjust(len(text), "0")
        pairs = [(a, b) for a, b in zip(text, want[-len(text):]) if b!="x"]
        if( all(a==b for a, b in pairs) ):
          hit = True
          break
        if( all(a in (b, "x") for a, b in pairs) ):
          hit = None
      if( hit is not False ):
        out += self.follow(item.stmt, path)
      if( hit ):
        return out
    out += [path] if stmt.defaultCase is None else self.follow(stmt.defaultCase, path)
    return out

  def assign(self, stmt, path):
    """An assignment, a loop, or anything else without branches of interest."""
    env, nba = path
    flat = []
    self.ext.assigns(stmt, [], flat)
    names = {o[0] for outs, _ in flat for o in outs if o[0] in self.syms}
    late = stmt.kind==STK.ExpressionStatement and stmt.expr.kind==EK.Assignment and stmt.expr.isNonBlocking
    late = late or ( stmt.kind!=STK.ExpressionStatement and self.clocked )
    self.load(env)
    if( late ):
      # the old values are read, the new ones are kept until the end
      for name in names & set(nba):
        self.load({name: nba[name]})
    stmt.eval(self.ctx)
    new = {name: self.read(name) for name in names}
    if( late ):
      return (env, {**nba, **new})
    return ({**env, **new}, nba)

  def settle(self, env):
    """All values the combinational logic can take."""
    paths = [(env, {})]
    self.clocked = False
    for (what, sym, extra), outs, _ in self.comb:
      if( what=="proc" ):
        paths = [q for p in paths for q in self.follow(sym.body, p)]
      else:
        expr = sym.assignment if what=="assign" else extra
        out = []
        for here, nba in paths:
          name = next(iter(outs))
          if( what=="assign" and self.is_choice(expr) ):
            out += [({**env, name: val}, nba) for env, val in self.outcomes(expr.right, here, self.width(name))]
            continue
          self.load(here)
          val = expr.eval(self.ctx)
          if( what=="init" ):
            out.append(({**here, name: val or self.unknown(name)}, nba))
          else:
            out.append(({**here, **{n: self.read(n) for n in outs}}, nba))
        paths = out
      paths = self.thin(paths)
    return paths

  def clock(self, path):
    """Register values after the next clock edge."""
    paths = [path]
    self.clocked = True
    for (_, sym, _), _, _ in self.seq:
      paths = self.thin([q for p in paths for q in self.follow(sym.body, p)])
    out = {}
    for env, nba in paths:
      key = tuple(self.bits(nba.get(n, env[n])) for n in self.keep)
      out[key] = 1
    return list(out)

  # ---- search ----
  def run(self, ext, nets):
    """[{r, st: [[name, bits]], sig: [names], v: [values per state], nx: [[next]], rst}]
    nets: control signals, only state machines that lead to them are followed"""
    self.ext = ext
    self.collect(ext)
    out = []
    todo = []
    for reg in sorted(self.names, key=lambda n: n not in self.cases):
      self.over = False
      self.plan(reg)
      leads = not nets or nets & self.reach(self.keep)
      if( self.seq and leads ):
        todo.append(reg)
    total = self.limit
    for k, reg in enumerate(todo):
      # everyone gets an equal share of the statements that are left
      self.limit = self.steps+(total-self.steps)//(len(todo)-k)
      self.over = False
      self.plan(reg)
      if( self.limit>self.steps ):
        out.append(self.walk(reg))
    return [f for f in out if f["st"]]

  def walk(self, reg):
    blank = {n: self.value(self.calm[n]) if n in self.calm else self.unknown(n) for n in self.used}
    first = {}
    for env, _ in self.settle({**blank, **{n: self.value(v) for n, v in self.resets.items()}}):
      env = {**env, **{n: self.value(v) for n, v in self.resets.items()}}
      for key in self.clock((env, {})):
        first[key] = 1
    unsure = not self.resets or len(first)!=1 or "x" in next(iter(first))[self.keep.index(reg)]
    if( unsure ):
      # no usable reset: every state may be the first one
      first = {tuple(val if n==reg else "x"*self.width(n) for n in self.keep): 1 for val in self.names[reg]}
    start = next(iter(first)) if len(first)==1 else None
    queue = list(first)
    seen = set(queue)
    quiet = {n: self.value("1" if v=="0" else "0") for n, v in self.resets.items()}
    table = {}
    while( queue ):
      if( len(seen)>self.VISITS or self.steps>self.limit ):
        self.over = True
        break
      key = queue.pop(0)
      regs = dict(zip(self.keep, key))
      env = {**blank, **quiet, **{n: self.value(v) for n, v in regs.items()}}
      ends = {}
      paths = self.settle(env)
      for path in paths:
        for nxt in self.clock(path):
          ends[nxt] = 1
        row = table.setdefault(regs[reg], ({}, set()))
        text = {name: self.bits(path[0][name]) for name in {q[1] for q in self.watch}}
        for label, name, bit in self.watch:
          row[0].setdefault(label, set()).add(text[name][-1-bit])
      for nxt in [q for e in ends for q in self.settled(reg, e)]:
        table[regs[reg]][1].add(nxt[self.keep.index(reg)])
        if( nxt not in seen ):
          seen.add(nxt)
          queue.append(nxt)
    return self.record(reg, table, dict(zip(self.keep, start))[reg] if start else None)

  def settled(self, reg, key):
    """A next state of which some bits are unknown can be every state that has
    the known ones."""
    at = self.keep.index(reg)
    if( "x" not in key[at] ):
      return [key]
    fits = [v for v in self.names[reg] if all(p in ("x", q) for p, q in zip(key[at], v))]
    return [key[:at]+(v,)+key[at+1:] for v in fits] or [key]

  def record(self, reg, table, start):
    names = self.names[reg]
    states = [v for v in table if "x" not in v]
    label = [names.get(v, "'b"+v) for v in states]
    rows = []
    sigs = []
    for name, _, _ in self.watch:
      col = ["".join(sorted(table[v][0][name])) if len(table[v][0][name])==1 else "x" for v in states]
      if( any(c!="x" for c in col) ):
        sigs.append(name)
        rows.append(col)
    out = {
      "r": reg
     ,"st": [[label[i], v] for i, v in enumerate(states)]
     ,"sig": sigs
     ,"v": ["".join(col[i] for col in rows) for i in range(len(states))]
     ,"nx": [[k for k, v in enumerate(states) if v in table[s][1] and v!=s] for s in states]
     ,"rst": states.index(start) if start in states else -1
    }
    calm = [[n, int(v)] for n, v in self.calm.items() if n in self.used]
    if( calm ):
      out["as"] = calm
    unseen = [t for v, t in names.items() if v not in states]
    if( unseen ):
      out["un"] = unseen
    if( self.over ):
      out["cut"] = 1
    return out


def classify(mods, tops):
  """Mark clock / reset signals and propagate them through the hierarchy."""
  clk = {k: set() for k in mods}
  rst = {k: set() for k in mods}
  # the names of a testbench say nothing about clocks
  design = {k: m for k, m in mods.items() if m.get("u", {}).get("k", "iface")=="iface"}
  for key, mod in design.items():
    for reg in mod["regs"]:
      clk[key].add(reg["ck"][0])
      if( "rs" in reg ):
        rst[key].add(reg["rs"][0])
    names = {p["n"]: p["w"] for p in mod["ports"]}
    names.update({s: v[0] for s, v in mod["sig"].items() if not v[1]})
    for sname, w in names.items():
      tail = sname.split(".")[-1]
      if( w!=1 or re.search(r"(en|gate|sel|req|ack|cnt|valid|done|lock)(_?[io])?$", tail, re.I) ):
        continue
      if( RE_RST.search(tail) ):
        rst[key].add(sname)
      elif( RE_CLK.search(tail) ):
        clk[key].add(sname)
  changed = True
  while( changed ):
    changed = False
    for key, mod in design.items():
      for table in (clk, rst):
        size = len(table[key])
        for dst, dlo, w, src, slo in mod["alias"]:
          if( w==1 and mod["sig"].get(dst, [1])[0]==1 ):
            if( dst in table[key] and mod["sig"].get(src, [1])[0]==1 ):
              table[key].add(src)
            elif( src in table[key] ):
              table[key].add(dst)
        for inst in mod["insts"]:
          sub = table[inst["m"]]
          for pname, conn in inst["c"].items():
            for seg in conn.get("p", []):
              one = mod["sig"].get(seg[2], [1])[0]==1
              if( "x" in conn or not one ):
                continue
              if( pname in sub ):
                table[key].add(seg[2])
        changed = changed or len(table[key])!=size
  for table in (clk, rst):
    # a cell without source has a clock where every instance of it gets one
    ends = {}
    for key, mod in design.items():
      for inst in mod["insts"]:
        for pname, conn in inst["c"].items() if mods[inst["m"]].get("unk") else ():
          one = "x" not in conn and all(mod["sig"].get(seg[2], [1])[0]==1 for seg in conn.get("p", []))
          ends.setdefault((inst["m"], pname), []).extend(one and seg[2] in table[key] for seg in conn.get("p", []))
    for (key, pname), hits in ends.items():
      if( all(hits) and hits ):
        table[key].add(pname)
  for key, mod in mods.items():
    mod["clk"] = sorted(clk[key])
    mod["rst"] = sorted(rst[key]-clk[key])


def count_instances(mods, key, memo, unknown):
  """Module instances below and including key; unknown=0 skips source-less ones."""
  if( key not in memo ):
    own = 0 if "u" in mods[key] else unknown if mods[key].get("unk") else 1
    memo[key] = own+sum(count_instances(mods, i["m"], memo, unknown) for i in mods[key]["insts"])
  return memo[key]


# ---------------------------------------------------------------------------
# UVM testbench around the design
# ---------------------------------------------------------------------------
MOST_TESTS = 12


class Testbench:
  """Joins the components of the tests to the modules of the design."""

  def __init__(self, bench, ext, tops):
    self.bench = bench
    self.ext = ext
    self.tops = tops
    self.plan = uvm.Drawing(bench, ext)
    self.done = []
    self.device = []
    ext.box_origin = lambda defn: "vip" if uvm.is_vip(defn.name, "", bench.sm.getFileName(defn.location)) else "own"

  def look(self, name, sim=None):
    """Elaborate one test and keep what belongs to it."""
    bench = self.bench
    if( bench.elaborate(name) is None ):
      return False
    added = bench.complete(sim["rows"]) if sim is not None else None
    got = self.plan.test(name)
    got.update(name=name, cfg=self.plan.config(), seq=self.plan.sequences(), over=self.plan.overrides(), reg=self.plan.registers(), msg=self.plan.checks(got["comps"], got["uses"]))
    if( added is not None ):
      got["sim"] = added
    self.done.append(got)
    return True

  @staticmethod
  def around(sym):
    """Instance that holds this one"""
    body = sym.parentScope.containingInstance
    return body.parentInstance if body is not None else None

  def boxes(self):
    """Interfaces that get a block of their own, by the module that holds them:
    {module: {instance: (symbol, {'' or the name of an interface in it: type})}}"""
    out = {}
    for path in sorted({p for got in self.done for p in got["ends"]}):
      iface = self.bench.ifaces.get(path)
      sym = iface.sym if iface is not None and iface.body is not None else None
      up = self.around(sym) if sym is not None else None
      while( up is not None and up.isInterface ):
        sym = up
        up = self.around(sym)
      if( up is not None ):
        whole = sym.hierarchicalPath
        have = out.setdefault(self.ext.key_of(up), {}).setdefault(whole[len(up.hierarchicalPath)+1:], (sym, {}))
        have[1][path[len(whole)+1:]] = iface.type
    return out

  def carry(self):
    """Give every module on the way to such an interface a port for it. It is
    called 'virtual u_if', since u_if is the net on the side of the design."""
    for path in sorted({p for got in self.done for p in got["ends"]}):
      typ = self.bench.ifaces[path].type if path in self.bench.ifaces else "interface"
      way, name = self.levels(path)
      if( way ):
        self.unknown_box(way[-1], typ)
      for key, inst in reversed(way):
        rec = self.ext.mods[key]
        irec = next(i for i in rec["insts"] if i["n"]==inst)
        line = irec["loc"][1]
        net = "virtual "+(inst+"."+name if name else inst)
        if( name ):
          irec["c"]["virtual "+name] = {"p": [[0, 1, net, 0]], "w": 1}
        rec["sig"].setdefault(net, [1, typ, line, "", "vif"])
        if( net not in [p["n"] for p in rec["ports"]] ):
          rec["ports"].append({"n": net, "l": line, "d": "i", "w": 1, "if": typ, "mp": "", "k": "vif", "g": 1})
        name = net[len("virtual "):]

  def unknown_box(self, at, typ):
    """An interface without source came as a module that nobody knows."""
    key, inst = at
    irec = next(i for i in self.ext.mods[key]["insts"] if i["n"]==inst)
    sub = self.ext.mods[irec["m"]]
    if( not sub.get("unk") ):
      return
    if( "u" not in sub ):
      sub["u"] = {"k": "iface", "o": "vip" if uvm.is_vip(sub["name"], "", "") else "own", "gone": 1}
      sub["ports"].append({"n": "virtual", "l": 0, "d": "i", "w": 1, "if": typ, "mp": "", "k": "vif"})
    irec["c"]["virtual"] = {"p": [[0, 1, "virtual "+inst, 0]], "w": 1}

  def levels(self, path):
    """([(module, instance in it), ...] from the top module down to the block
    of an interface, the name of an interface inside of that)"""
    parts = path.split(".")
    top = next((k for n, k in self.tops if n==parts[0]), None)
    out = []
    rest = parts[1:]
    key = top
    while( key is not None and rest ):
      rec = self.ext.mods[key]
      hit = next((i for i in rec["insts"] if ".".join(rest[:i["n"].count(".")+1])==i["n"]), None)
      if( hit is None ):
        # the way ends at the block, which holds the rest
        return (out, ".".join(rest)) if out and self.ext.mods[key].get("u") else ([], "")
      out.append((key, hit["n"]))
      rest = rest[hit["n"].count(".")+1:]
      key = hit["m"]
    return out, ""

  def roots(self):
    """One record for everything above the design, for every test"""
    out = []
    for got in self.done:
      insts = []
      nets = {n: [1, typ if kind=="vif" else "", 1, "", kind] for n, (kind, typ, _) in got["nets"].items()}
      for name, key, pins, loc in got["kids"]:
        insts.append({"n": name, "loc": loc or [0, 1], "c": {p: {"p": [[0, 1, n, 0] for n in q], "w": 1} for p, q in pins.items()}, "m": key})
      for name, key in self.tops:
        rec = self.ext.mods[key]
        conn = {}
        for path, label in got["ends"].items():
          if( path.split(".")[0]==name ):
            conn["virtual "+path.split(".", 1)[1]] = {"p": [[0, 1, label, 0]], "w": 1}
        for port in rec["ports"]:
          conn.setdefault(port["n"], {"nc": 1})
        insts.append({"n": name, "loc": rec["loc"][:2], "c": conn, "m": key})
      key = "root:"+got["name"]
      self.ext.mods[key] = {"name": uvm.ROOT, "loc": [0, 1], "par": [], "ports": [], "insts": insts, "regs": [], "comb": [], "alias": [], "sig": nets, "u": {"k": "root", "o": "own"}}
      out.append(key)
    return out

  def find_dut(self):
    """Path of the design under test: the largest module at the interfaces"""
    memo = {}
    best = []
    for name, key in self.tops:
      for irec in self.ext.mods[key]["insts"]:
        sub = self.ext.mods[irec["m"]]
        if( "u" in sub ):
          continue
        nets = {seg[2].split(".")[0] for c in irec["c"].values() for seg in c.get("p", [])}
        near = any("u" in self.ext.mods[i["m"]] and i["n"] in nets for i in self.ext.mods[key]["insts"])
        best.append((near, count_instances(self.ext.mods, irec["m"], memo, 1), [name, irec["n"]]))
    self.device = max(best, key=lambda q: q[:2])[2] if best else [self.tops[0][0]]

  def record(self, home, ids, roots, others):
    """What the page knows about the testbench"""
    tests = []
    for got, key in zip(self.done, roots):
      rec = {"n": got["name"], "top": ids[key], "comps": got["infos"]}
      rec.update({k: got[k] for k in ("cfg", "seq", "over", "reg", "msg", "sim") if got.get(k)})
      tests.append(rec)
    return {"lib": self.bench.version(), "from": home, "tests": tests, "more": others, "pool": self.plan.pool, "dut": self.device}


def read_bench(args, inp, drv, comp, root, ext, sim):
  """The tests of a UVM testbench, None for a design without one"""
  bench = uvm.Bench(comp, root, drv.sourceManager, inp.plus)
  names = bench.tests()
  if( not names ):
    return None, []
  given = args.test or [p[len("UVM_TESTNAME="):] for p in inp.plus if p.startswith("UVM_TESTNAME=")]
  told = not given and sim is not None and sim["test"]
  if( told ):
    given = [sim["test"]]
  for name in args.test or []:
    if( name not in names ):
      sys.exit("rtlsch: no test "+name+"; found: "+", ".join(names))
  if( not given ):
    bench.begin()
    bench.initial_blocks()
    given = [bench.asked] if bench.asked in names else []
  order = [n for n in dict.fromkeys(given) if n in names]
  if( not args.test ):
    # a class that other tests are made of comes last
    order += sorted((n for n in names if n not in order), key=lambda n: (bench.is_base(n), n))
  todo = order if args.test else order[:MOST_TESTS]
  tops = [[t.name, None] for t in root.topInstances]
  out = Testbench(bench, ext, tops)
  for name in todo:
    out.look(name, sim if sim is not None and sim["test"]==name else None)
  return out, order[len(todo):]


# ---------------------------------------------------------------------------
# stages of the flow
# ---------------------------------------------------------------------------
class Step(argparse.Action):
  """--stage, --sdc, --upf and --mmmc: their order on the command line counts"""

  def __call__(self, par, args, value, option=None):
    args.steps = (args.steps or [])+[(self.dest, value)]


class Template(argparse.Action):
  """--flow-template"""

  def __call__(self, par, args, value, option=None):
    print(flows.TEMPLATE, end="")
    par.exit()


def read_flow(args, folder, remap):
  """The stages of the definition files and of the command line, else None.
  What stands before the first --stage becomes args.sdc and args.upf."""
  first = next((i for i, q in enumerate(args.steps) if q[0]=="stage"), len(args.steps))
  args.upf = [v for k, v in args.steps[:first] if k=="upf"]
  args.sdc = [v for k, v in args.steps[:first] if k=="sdc"]
  own = [v for k, v in args.steps[:first] if k=="mmmc"]
  alone = first==len(args.steps) and not args.flow and not own
  if( alone ):
    return None

  def find(name, here):
    """A file, looked for beside the one that names it, in the folders of the
    runs and beside the definition files"""
    places = [here, os.getcwd(), os.path.abspath(folder)]+[os.path.dirname(os.path.abspath(p)) for p in args.flow]
    return next((p for p in (norm_path(f, name, remap) for f in places) if name and os.path.exists(p)), None)

  flow = flows.Flow(read_text, find, warn)
  for name in args.flow:
    flow.define(os.path.abspath(name))
  for name in own:
    flow.script(name)
  for kind, value in args.steps[first:]:
    if( kind=="stage" ):
      key, _, mode = value.partition(":")
      flow.stage = flow.begin(key)
      flow.mode = flow.mode_of(mode, flow.stage.at) if mode else None
    elif( kind=="mmmc" ):
      flow.script(value)
    elif( kind=="upf" ):
      flow.add(flow.stage.upf, [value])
    else:
      flow.constrain([], [value])
  flow.stage = flow.mode = None
  flow.finish()
  return flow


class Plan:
  """The stages for the page: texts are stored once, however often they are read"""

  def __init__(self, flow, library, args, folder, remap):
    self.flow = flow
    self.library = library
    self.files = {}   # {kind and paths as given: result of gather}
    for stage in flow.stages:
      # a stage without files of its own takes those that hold for all
      stage.upf = stage.upf or [os.path.abspath(p) for p in args.upf]
      self.take(stage.upf, folder, remap)
      for mode in stage.modes:
        mode.sdc = mode.sdc or [os.path.abspath(p) for p in args.sdc]
        self.take(mode.sdc, folder, remap)
    self.root = common_folder(sorted({q[0] for items in self.files.values() for q in items}))
    self.texts = []
    self.at = {}      # {path: number of the text}
    self.sets = []    # [[number of a text, 1 when another file reads it], ...]
    self.known = {}   # {paths: number of the set}

  def take(self, paths, folder, remap):
    if( paths and tuple(paths) not in self.files ):
      self.files[tuple(paths)] = gather(paths, folder, remap)

  def power(self):
    """All UPF files, for the names of the control signals"""
    return [q for stage in self.flow.stages if stage.upf for q in self.files[tuple(stage.upf)]]

  def set(self, paths):
    """Number of a set of files, -1 for none"""
    key = tuple(paths)
    if( not key ):
      return -1
    if( key not in self.known ):
      items = self.files[key]
      own = []
      for item, text in zip(items, shown(items, self.root)):
        if( item[0] not in self.at ):
          self.at[item[0]] = len(self.texts)
          self.texts.append({k: v for k, v in text.items() if k!="by"})
        own.append([self.at[item[0]]]+([1] if "by" in text else []))
      self.known[key] = len(self.sets)
      self.sets.append(own)
    return self.known[key]

  @staticmethod
  def place(at):
    return os.path.basename(at[0])+":"+str(at[1]) if at and at[0] else ""

  def record(self, mods, variants):
    """What the page knows. variants: {macros: result of other_rtl}"""
    flow = self.flow
    names = {m["name"] for m in mods.values()}
    lib = {n: self.library.kind(n) for n in sorted(names) if self.library.kind(n)}
    stages = []
    for stage in flow.stages:
      rec = {"id": stage.key, "n": stage.title, "at": self.place(stage.at), "upf": self.set(stage.upf), "modes": []}
      rec.update({k: v for k, v in (("kind", stage.kind()), ("tool", stage.tool), ("note", stage.note), ("defs", stage.defines)) if v})
      if( tuple(stage.defines) in variants ):
        rec["rtl"] = variants[tuple(stage.defines)]
      for mode in stage.modes:
        rec["modes"].append({"id": mode.key, "n": mode.title, "at": self.place(mode.at), "sdc": self.set(mode.sdc), **({"views": mode.views} if mode.views else {})})
      stages.append(rec)
    out = {"from": [os.path.basename(p) for p in sorted(flow.own)], "stages": stages, "texts": self.texts, "sets": self.sets}
    if( flow.rules ):
      out["rules"] = [{"k": r.kind, "n": r.names, "at": self.place(r.at), **{k: v for k, v in (("to", r.cell), ("note", r.note), ("st", r.stages)) if v}} for r in flow.rules]
    if( lib ):
      out["lib"] = lib
    if( flow.missing ):
      out["miss"] = flow.missing
    for mod in mods.values():
      told = self.library.tests(mod["name"])
      for port in mod["ports"]:
        if( port["n"] in told ):
          port["tp"] = told[port["n"]]
    return out

  def tests(self):
    """What the definition files say about signals and blocks of the test"""
    more = lambda r: {k: v for k, v in (("k", r.kind), ("m", r.modules), ("note", r.note), ("st", r.stages), ("by", r.by), ("q", int(r.shared))) if v}
    return [{"w": r.what, "n": r.names, "at": self.place(r.at), **more(r)} for r in self.flow.tests]


# comments that synthesis tools understand
PRAGMAS = tuple(w+",translate_off,translate_on" for w in ("synopsys", "synthesis", "pragma", "cadence"))


def other_rtl(args, inp, macros, ext, mods, names):
  """The RTL once more, as a stage with macros of its own reads it. Records that
  are the same share the module. Returns its top and its number of errors."""
  own = copy.copy(inp)
  given = {m.split("=")[0] for m in macros}
  own.defines = [d for d in inp.defines if d.split("=")[0] not in given]+list(macros)
  drv, comp, root = elaborate(own, args, PRAGMAS)
  new = Extractor(comp, drv.sourceManager, args.blackbox)
  new.files, new.file_ix, new.ifs, new.pins = ext.files, ext.file_ix, ext.ifs, ext.pins
  tops = [[t.name, new.module(t)] for t in root.topInstances]
  if( not tops ):
    return None
  new.walk_states(names)
  classify(new.mods, tops)
  pool = {json.dumps(m, sort_keys=True, default=str): k for k, m in mods.items()}
  done = {}

  def place(key):
    """Number of a module; its children come first"""
    if( key not in done ):
      rec = new.mods[key]
      for inst in rec["insts"]:
        inst["m"] = place(inst["m"])
      text = json.dumps(rec, sort_keys=True, default=str)
      if( text not in pool ):
        pool[text] = "m"+str(len(mods))
        mods[pool[text]] = rec
      done[key] = pool[text]
    return done[key]

  return {"top": place(tops[0][1]), "err": diagnostics(drv, comp)["err"]}


# ---------------------------------------------------------------------------
# the RTL before the insertion of the test circuits
# ---------------------------------------------------------------------------
LIST_EXT = (".f", ".lst", ".list", ".flist", ".vc")


def older_rtl(args, asked, remap):
  """The inputs of the RTL before the insertion, or None. asked: [(files,
  folders and lists as on the command line, the folder where their paths
  begin), ...]"""
  inp = Inputs()
  for words, folder in asked:
    tokens = []
    for word in words:
      path = norm_path(folder, word, remap)
      if( re.search(r"[*?]", word) and not word.startswith(("-", "+")) ):
        tokens += sorted(glob.glob(path)) or [word]
      elif( word.lower().endswith(LIST_EXT) and tokens[-1:] not in (["-f"], ["-F"]) ):
        # paths in a list begin at the list itself
        tokens += ["-F", word]
      else:
        tokens.append(word)
    consume(tokens, folder, inp, remap)
  bad = [f for f in inp.files if not os.path.isfile(f)]
  for item in inp.missing+bad+[w for w in inp.ignored if not w.startswith(("-", "+"))]:
    warn("RTL before the DFT insertion, not readable: "+item)
  inp.files = [f for f in inp.files if f not in bad and not f.lower().endswith(HDR_EXT)]
  drop_included(inp)
  return inp if inp.files else None


def older_mods(args, inp, macros):
  """Its modules and its top, read with these macros: ({key: record}, key)"""
  own = copy.copy(args)
  own.top = inp.tops or args.top
  old = copy.copy(inp)
  given = {m.split("=")[0] for m in macros}
  old.defines = [d for d in inp.defines if d.split("=")[0] not in given]+list(macros)
  drv, comp, root = elaborate(old, own, PRAGMAS if macros else ())
  tops = list(root.topInstances)
  if( not tops ):
    names = Names(comp)
    for text in ["-top %s: %s" % (n, names.says(n, "-top")) for n in own.top or []] or ["no top module found: "+names.none()]:
      warn("RTL before the DFT insertion, "+text)
    return None
  ext = Extractor(comp, drv.sourceManager, args.blackbox)
  top = ext.module(tops[0])
  return ext.mods, top


def added(mods, top, old, base):
  """What the insertion has added: {number of a module: {"p": ports, "i":
  instances, "s": signals}}. Blocks are compared with what was at their place,
  because the tools give new names to modules."""
  out = {}
  todo = [(top, base)]
  # a new top around the old one: begin where the old one is
  if( mods[top]["name"]!=old[base]["name"] ):
    seen = [top]
    for key in seen:
      hit = next((i for i in mods[key]["insts"] if mods[i["m"]]["name"]==old[base]["name"]), None)
      if( hit ):
        todo = [(hit["m"], base)]
        out[key] = {"i": [i["n"] for i in mods[key]["insts"] if i is not hit]}
        break
      seen += [i["m"] for i in mods[key]["insts"] if i["m"] not in seen]
  while( todo ):
    key, was = todo.pop()
    if( key in out ):
      continue
    mod, ref = mods[key], old[was]
    here = {i["n"]: i["m"] for i in ref["insts"]}
    names = {i["n"] for i in mod["insts"]}
    # blocks that the synthesis has dissolved: their cells carry their names
    gone = tuple(n for n in here if n not in names)
    # logic that has become cells has other names than the RTL
    mapped = len(mod["regs"])+len(mod["comb"])<len(ref["regs"])+len(ref["comb"])
    known = {p["n"] for p in ref["ports"]} | set(ref["sig"])
    own = {p["n"] for p in mod["ports"]}
    new = []
    for inst in mod["insts"]:
      # a cell that stands for logic of before, or for a part of a block
      cell = mapped and not mods[inst["m"]]["insts"]
      part = bool(gone) and inst["n"].lstrip("\\").startswith(gone)
      if( inst["n"] in here ):
        todo.append((inst["m"], here[inst["n"]]))
      elif( not cell and not part ):
        new.append(inst["n"])
    out[key] = {
      "p": sorted(own-known)
     ,"i": new
     ,"s": [] if mapped or gone else [n for n in mod["sig"] if n not in known and n not in own]
    }
  return {k: {w: names for w, names in rec.items() if names} for k, rec in out.items() if any(rec.values())}


def inserted(args, flow, mods, tops, remap):
  """What the DFT insertion has added, for the page: {"n": inputs, "all":
  numbers of ports, instances and signals, "mods": see added()}, else None.
  tops: {macros: number of the top module}, the RTL as it is first, because
  the stages can read it with macros of their own"""
  asked = [(shlex.split(v), os.getcwd()) for v in args.dft_base]+[q[:2] for q in ( flow.before if flow else [] )]
  inp = older_rtl(args, asked, remap) if asked else None
  parts = []
  if( inp is None ):
    return None
  for macros, top in tops.items():
    old = older_mods(args, inp, macros)
    if( old is None ):
      return None
    parts.append(added(mods, top, *old))
  return {
    "n": " ".join(w for words, _ in asked for w in words)
   ,"all": [sum(len(r.get(k, [])) for r in parts[0].values()) for k in "pis"]
   ,"mods": {k: v for part in reversed(parts) for k, v in part.items()}
  }


# ---------------------------------------------------------------------------
# front end driver
# ---------------------------------------------------------------------------
def quote(arg):
  return '"'+arg.replace("\\", "\\\\").replace('"', '\\"')+'"'


def elaborate(inp, args, skip=()):
  """skip: comments that begin and end code to be left out"""
  drv = sdrv.Driver()
  drv.addStandardArgs()
  cmd = ["rtlsch"]
  for item in inp.files:
    cmd.append(quote(item))
  for item in inp.incdirs:
    cmd += ["-I", quote(item)]
  for item in inp.defines:
    cmd += ["-D", quote(item)]
  for item in inp.libfiles:
    cmd += ["-v", quote(item)]
  for item in inp.libdirs:
    cmd += ["-y", quote(item)]
  for item in inp.libexts:
    cmd += ["-Y", quote(item)]
  for item in args.G or []:
    cmd += ["-G", quote(item)]
  tops = args.top or inp.tops
  for item in tops:
    cmd += ["--top", quote(item)]
  if( inp.single_unit ):
    cmd.append("--single-unit")
  for item in skip:
    cmd += ["--translate-off-format", quote(item)]
  cmd += ["--ignore-unknown-modules", "--allow-toplevel-iface-ports", "--timescale", "1ns/1ps", "--error-limit", "0"]
  if( not drv.parseCommandLine(" ".join(cmd)) or not drv.processOptions() ):
    sys.exit("rtlsch: could not process the input options")
  drv.parseAllSources()
  comp = drv.createCompilation()
  root = comp.getRoot()
  return drv, comp, root


# ---------------------------------------------------------------------------
# names on the command line: a module is wanted, something else was given
# ---------------------------------------------------------------------------
KINDS = {"ModuleDeclaration": "module", "ProgramDeclaration": "program", "InterfaceDeclaration": "interface", "PackageDeclaration": "package", "ClassDeclaration": "class"}


class Names:
  """What the names in the sources stand for. The sources are walked only when
  a name of the command line is not understood."""

  def __init__(self, comp):
    self.kinds = {}   # {name: kind of its definition}
    self.unset = {}   # {module: its parameters without a value}
    self.insts = []   # (module around it, name of the instance, its module)
    for tree in comp.getSyntaxTrees():
      tree.root.visit(self.visit)
    self.modules = sorted(n for n, k in self.kinds.items() if k in ("module", "program"))
    self.used = {m for _, _, m in self.insts}
    self.free = [n for n in self.modules if n not in self.used]

  def visit(self, node):
    kind = getattr(node.kind, "name", "")
    if( kind=="ClassDeclaration" ):
      self.kinds.setdefault(node.name.valueText, "class")
      return ast.VisitAction.Skip
    if( kind in KINDS ):
      name = node.header.name.valueText
      self.kinds[name] = KINDS[kind]
      self.unset[name] = self.no_value(node.header.parameters)
      return ast.VisitAction.Advance
    if( kind=="HierarchyInstantiation" ):
      ends = tuple(KINDS)+("BindDirective",)
      up = node.parent
      while( up is not None and up.kind.name not in ends ):
        up = up.parent
      around = up.header.name.valueText if up is not None and up.kind.name in KINDS else ""
      self.insts += [(around, q.decl.name.valueText, node.type.valueText) for q in node.instances if q.kind.name=="HierarchicalInstance" and q.decl is not None]
      return ast.VisitAction.Skip
    if( kind.endswith(("Statement", "Expression", "Block")) and kind!="GenerateBlock" ):
      return ast.VisitAction.Skip
    return ast.VisitAction.Advance

  @staticmethod
  def no_value(ports):
    """Parameters of a header that have no value of their own, a type as
    "type T". The commas of a list are among its items, too."""
    out = []
    for line in ports.declarations if ports is not None else []:
      for item in getattr(line, "declarators", []):
        bare = hasattr(item, "name") and getattr(item, "initializer", None) is None and getattr(item, "assignment", None) is None
        if( bare ):
          out.append(("" if hasattr(item, "initializer") else "type ")+item.name.valueText)
    return out

  def of(self, path):
    """Modules of the instances that a name, or a path such as
    soc_top.u_a.u_b or u_a/u_b, stands for."""
    up = set()
    found = []
    for i, part in enumerate(re.split(r"[./]", path)):
      part = re.sub(r"(\[[^\]]*\])+$", "", part)
      if( i==0 and part in self.modules ):
        up = {part}
        continue
      found = sorted({m for around, name, m in self.insts if name==part and (not up or not around or around in up)})
      # the name of a generate block says nothing about modules
      up = set(found) or up
    return found

  def says(self, name, option):
    """Why the name is not the module that an option wants, and what to write.
    A blackbox needs no source, a top does."""
    last = re.split(r"[./]", name)[-1]
    top = option!="--blackbox"
    kind = self.kinds.get(name, "")
    found = self.of(name)
    real = [m for m in found if m in self.modules or not top and m not in self.kinds]
    if( top and any(n.startswith("type ") for n in self.unset.get(name, [])) ):
      return "this module cannot be the top, it needs a type for a parameter"
    if( top and self.unset.get(name) ):
      return "its parameter %s has no value. Add %s" % (self.unset[name][0], " ".join("-G %s=VALUE" % n for n in self.unset[name]))
    if( name in self.modules ):
      return "this module cannot be the top"
    if( len(real)==1 ):
      return "this is an instance of the module %s. Write %s %s" % (real[0], option, real[0])
    if( real ):
      return "instances of several modules have this name. Write %s with one of them: %s" % (option, ", ".join(real))
    if( found ):
      other = self.kinds.get(found[0])
      return "this is an instance of "+("the %s %s, not of a module" % (other, found[0]) if other else "the module %s, and the files do not hold its source" % found[0])
    if( last!=name and last in self.modules ):
      return "write the name of the module alone, %s %s" % (option, last)
    if( kind ):
      return "this is %s %s, not a module" % ("an" if kind=="interface" else "a", kind)
    if( name in self.used ):
      return "the files do not hold the source of this module"
    low = {n.lower(): n for n in self.modules}
    near = difflib.get_close_matches(last.lower(), low, 3, 0.7)
    if( near ):
      return "no module has this name. Did you mean %s?" % " or ".join(low[n] for n in near)
    more = ", ..." if len(self.free)>8 else ""
    return "no module has this name"+(". Modules that nobody instantiates: "+", ".join(self.free[:8])+more if self.free and top else "")

  def none(self):
    """Why no module can be the top, when none was named."""
    if( not self.modules ):
      return "the files hold no module"
    for name in self.free:
      if( self.unset[name] ):
        return "%s: %s" % (name, self.says(name, "--top"))
    return "every module is instantiated by another one: "+", ".join(self.modules[:8])


def lost_tops(comp):
  """Names of --top or of the log that are no module that can be a top."""
  return [str(d.args[0]) for d in comp.getAllDiagnostics() if d.code==pyslang.Diags.InvalidTopModule]


def check_names(args, comp, ext, tops, others):
  """Say so when a module or a parameter of the command line does not exist:
  nothing else would show that the option did nothing. others: more RTL is
  read later, where a module may exist."""
  if( args.blackbox ):
    have = {m["name"] for m in ext.mods.values()}|{d.name for d in comp.getDefinitions()}
    lost = [n for n in args.blackbox if n not in have]
    names = Names(comp) if lost else None
    for name in lost:
      # a block that is switched off, or without source, may be named, too
      wrong = name not in names.used and (not others or len(names.of(name))>0)
      if( wrong ):
        warn("--blackbox %s: %s" % (name, names.says(name, "--blackbox")))
  for item in args.G or []:
    name = item.split("=")[0]
    known = {p.name for t in tops for p in t.body.parameters if not p.isLocalParam}
    if( "." not in name and name not in known ):
      warn("-G %s: %s has no parameter %s that can be set" % (item, " and ".join(t.name for t in tops), name))


def ring(mods, key):
  """Names of modules that hold one another without an end, else nothing."""
  done = set()
  path = []

  def walk(k):
    if( k in path ):
      return path[path.index(k):]+[k]
    if( k in done ):
      return []
    path.append(k)
    for inst in mods[k]["insts"]:
      got = walk(inst["m"])
      if( got ):
        return got
    path.pop()
    done.add(k)
    return []

  return [mods[k]["name"] for k in walk(key)]


def diagnostics(drv, comp):
  """Error / warning counts and readable text of the first messages."""
  sm = drv.sourceManager
  eng = pyslang.DiagnosticEngine(sm)
  out = {"err": 0, "warn": 0, "msgs": []}
  for diag in comp.getAllDiagnostics():
    sev = eng.getSeverity(diag.code, diag.location).name
    if( sev not in ("Error", "Fatal", "Warning") ):
      continue
    out["warn" if sev=="Warning" else "err"] += 1
    if( sev!="Warning" and len(out["msgs"])<100 ):
      name = os.path.basename(sm.getFileName(diag.location))
      where = name+":"+str(sm.getLineNumber(diag.location))+": " if name else ""
      out["msgs"].append(where+eng.formatMessage(diag))
  return out


def render(design, title):
  """Embed the design in the viewer page."""
  path = os.path.join(HERE, "rtlsch_viewer.html")
  if( not os.path.isfile(path) ):
    path = os.path.join(HERE, "..", "dist", "rtlsch_viewer.html")
  with open(path, encoding="utf-8") as fh:
    page = fh.read()
  data = json.dumps(design, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
  safe = title.replace("&", "&amp;").replace("<", "&lt;")
  page = page.replace("<title>RTL Schematic Viewer</title>", "<title>"+safe+"</title>", 1)
  return page.replace('<script type="application/json" id="design">null</script>', '<script type="application/json" id="design">'+data+"</script>", 1)


def read_view(par, path):
  """A view that was saved in the page: its state, and what was open around it."""
  try:
    with open(path, encoding="utf-8") as fh:
      data = json.load(fh)
  except( OSError, ValueError ) as err:
    par.error("--view: "+str(err))
  good = isinstance(data, dict) and data.get("fmt")=="rtlsch-view-1" and isinstance(data.get("state"), dict)
  if( not good ):
    par.error("--view needs a view saved in the page: "+path)
  return data


def read_rules(par, name):
  """Grouping rules of the user for --if-def, checked before the page is made."""
  try:
    with open(name, encoding="utf-8") as fh:
      data = json.load(fh)
  except( OSError, ValueError ) as err:
    par.error("--if-def: "+str(err))

  def texts(item):
    return isinstance(item, list) and len(item)>0 and all(isinstance(t, str) for t in item)

  known = isinstance(data, dict) and any(isinstance(data.get(k), list) for k in ("protocols", "families"))
  if( not known ):
    par.error("--if-def: needs \"protocols\" or \"families\": "+name)
  for item in data.get("protocols", []):
    good = isinstance(item, dict) and isinstance(item.get("id"), str) and texts(item.get("sig")) and texts(item.get("need"))
    if( not good or not texts(item.get("initiator", ["-"])) ):
      par.error("--if-def: a protocol needs \"id\", \"sig\" and \"need\" (lists of names): "+json.dumps(item, ensure_ascii=False)[:120])
  for item in data.get("families", []):
    good = isinstance(item, dict) and isinstance(item.get("id"), str) and isinstance(item.get("re"), str)
    if( not good ):
      par.error("--if-def: a family needs \"id\" and \"re\": "+json.dumps(item, ensure_ascii=False)[:120])
  return data


def save(path, text):
  """Write a text file; a missing folder is made."""
  try:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
      fh.write(text)
  except OSError as err:
    sys.exit("rtlsch: cannot write "+path+": "+str(err.strerror))


USAGE = """rtlsch [options] INPUT ... [-o OUTPUT.html]"""

HELP = """
INPUT, in any number and order:
  FILE                     RTL file (.sv .v .svp .vp .svh .vh .h)
  FOLDER                   every RTL file below it
  -f LIST                  file list; its paths begin where the command runs
  -F LIST                  file list; its paths begin at the list itself
  +incdir+DIR[+DIR]        folders of `include, also as -incdir DIR
  +define+NAME[=VALUE]     macro, also as -define NAME[=VALUE]
  -v FILE, -y DIR          library file, library folder
  +libext+.v[+.sv]         endings of the files in library folders
  +UVM_TESTNAME=NAME       and other plusargs of a testbench
  other options of xrun    are skipped, so that a command line of xrun works

examples:
  rtlsch --top soc_top rtl/ -o soc.html
  rtlsch --top soc_top -f rtl.f -o soc.html
  rtlsch --log xrun.log -o soc.html
  rtlsch --log xrun.log rtl/ --top soc_top -o soc.html
  rtlsch --top soc_top rtl/ --upf soc_top.upf --sdc soc_top.sdc -o soc.html
  rtlsch -F design.f -F testbench.f --test my_test -o tb.html
"""


def guard(argv):
  """Options of xrun that begin like -h or -o, such as -history_file and
  -override_timescale, must not reach the argument parser as ours."""
  return ["\0"+t if re.match(r"-(h\w|over)", t) else t for t in argv]


def main(argv=None):
  argv = sys.argv[1:] if argv is None else argv
  par = argparse.ArgumentParser(prog="rtlsch", usage=USAGE, description="RTL files and/or an xrun log -> interactive RTL schematic (one HTML file)", epilog=HELP, formatter_class=argparse.RawDescriptionHelpFormatter, allow_abbrev=False)
  par.add_argument("--log", help="xrun log (irun / xmelab logs are accepted too)")
  par.add_argument("--log-cwd", help="directory xrun was started in (default: directory of the log)")
  par.add_argument("--path-map", action="append", default=[], metavar="OLD=NEW", help="replace a path prefix found in the log or file lists")
  par.add_argument("--top", action="append", metavar="MODULE", help="top module: the name after the keyword module, such as soc_top, not the name of an instance, such as u_soc_top; may be given several times (default: from the log, else modules nobody instantiates)")
  par.add_argument("--blackbox", action="append", default=[], metavar="MODULE", help="module whose contents are not read: its name, not the name of an instance; may be given several times")
  par.add_argument("-G", action="append", metavar="NAME=VALUE", help="value of a parameter of the top module")
  par.add_argument("--if-def", help="JSON file with additional interface grouping rules")
  par.add_argument("--upf", action=Step, metavar="FILE", help="power intent (IEEE 1801); a file named in the log by -lps_1801 is read without this option")
  par.add_argument("--sdc", action=Step, metavar="FILE", help="timing constraints of the top module")
  par.add_argument("--flow", action="append", default=[], metavar="FILE", help="definition file (Tcl): SDC and UPF of every stage and mode, and modules that are not synthesized; an MMMC file works, too")
  par.add_argument("--dft-base", action="append", default=[], metavar="RTL", help="RTL before the insertion of the test circuits (file, folder, file list, or several words in quotes): what it did not have is marked as part of the test")
  par.add_argument("--flow-template", action=Template, nargs=0, help="print a definition file to begin with, and what is usually read at which stage")
  par.add_argument("--stage", action=Step, metavar="NAME[:MODE]", help="the --sdc, --upf and --mmmc after this option belong to the stage, such as syn, dft, pnr or sta, and to its mode")
  par.add_argument("--mmmc", action=Step, metavar="FILE", help="modes of the stage, from a file with create_constraint_mode")
  par.add_argument("--test", action="append", metavar="NAME", help="UVM test to put into the page, the name of its class; may be given several times (default: up to %d tests, beginning with the one of +UVM_TESTNAME, of the log or of run_test)" % MOST_TESTS)
  par.add_argument("--uvm-home", default="", metavar="DIR", help="folder of the UVM library (default: UVM_HOME, else the library that comes with this tool)")
  par.add_argument("--no-uvm", action="store_true", help="show the modules only, without the components of a UVM testbench")
  par.add_argument("--no-source", action="store_true", help="do not store the RTL text in the HTML")
  par.add_argument("--view", help="view saved in the page (JSON): open with its bundles, colours and levels")
  par.add_argument("-o", "--output", default="schematic.html", help="output HTML")
  par.add_argument("--json", help="also write the extracted design as JSON")
  par.add_argument("--title", help="page title")
  par.add_argument("--version", action="version", version="rtlsch "+VERSION)
  if( not argv ):
    par.print_help(sys.stderr)
    return 2
  par.set_defaults(steps=[])
  args, rest = par.parse_known_args(guard(argv))
  rest = [t.lstrip("\0") for t in rest]
  view = read_view(par, args.view) if args.view else None
  rules = read_rules(par, args.if_def) if args.if_def else None
  remap = []
  for item in args.path_map:
    old, sep, new = item.partition("=")
    if( not sep ):
      par.error("--path-map needs OLD=NEW")
    remap.append((old, new))
  for item in args.flow+[v for k, v in args.steps if k!="stage"]:
    if( not os.path.isfile(item) ):
      par.error("not readable: "+item)
  inp = Inputs()
  start = time.time()
  log = None
  base = ""
  if( args.log ):
    if( not os.path.isfile(args.log) ):
      par.error("log not found: "+args.log)
    base = args.log_cwd or os.path.dirname(os.path.abspath(args.log))
    log = parse_log(args.log, base, inp, remap)
    inp.single_unit = True
  if( any(t in ("-f", "-F") for t in rest) ):
    inp.single_unit = True
  consume(rest, os.getcwd(), inp, remap)
  if( log is not None and rest ):
    # files given in addition to the log replace unreadable log entries
    have = {os.path.basename(f) for f in inp.files if os.path.isfile(f)}
    inp.files = [f for f in inp.files if os.path.isfile(f) or os.path.basename(f) not in have]
  gone = [f for f in inp.files if not os.path.isfile(f)]
  inp.files = [f for f in inp.files if os.path.isfile(f)]
  inp.missing += gone
  flow = read_flow(args, base, remap)
  if( not args.upf ):
    # power intent that only the log names
    inp.missing += [p for p in inp.upf if not os.path.isfile(p)]
  headers = [f for f in inp.files if f.lower().endswith(HDR_EXT)]
  if( len(headers)<len(inp.files) and log is None ):
    inp.files = [f for f in inp.files if f not in headers]
  drop_included(inp)
  home = uvm_library(inp, args.uvm_home)
  for item in inp.missing:
    warn("not readable: "+item)
  if( not inp.files ):
    print("rtlsch: error: no readable RTL file.", file=sys.stderr)
    if( log is not None ):
      print("  An xrun log lists files and design units but holds no connections, so the RTL itself is needed.", file=sys.stderr)
      print("  Give the RTL directory as well, or use --log-cwd / --path-map OLD=NEW.", file=sys.stderr)
    return 2
  drv, comp, root = elaborate(inp, args)
  tops = list(root.topInstances)
  wanted = args.top or inp.tops
  option = "--top" if args.top else "-top"
  head = "top module %s of the log: " if log is not None and not args.top else option+" %s: "
  if( not tops ):
    names = Names(comp)
    for text in [head % n+names.says(n, option) for n in wanted] or ["no top module found: "+names.none()]:
      print("rtlsch: error: "+text, file=sys.stderr)
    return 2
  ext = Extractor(comp, drv.sourceManager, args.blackbox)
  library = flows.Library(flow.libraries if flow else [])
  ext.pins = library.pins
  bench = None
  others = []
  if( home and not args.no_uvm ):
    for item in tops:
      # the text of a testbench begins with its top modules
      ext.file(item.definition.location)
    sim = uvm.read_topology(args.log) if args.log else None
    bench, others = read_bench(args, inp, drv, comp, root, ext, sim)
  if( bench is not None ):
    ext.boxes = bench.boxes()
  top_keys = [[t.name, ext.module(t)] for t in tops]
  for _, key in top_keys:
    loop = ring(ext.mods, key)
    if( loop ):
      print("rtlsch: error: modules that instantiate one another without an end: "+" > ".join(loop), file=sys.stderr)
      return 2
  roots = []
  if( bench is not None ):
    bench.tops = top_keys
    bench.carry()
    bench.find_dut()
    roots = bench.roots()
  args.upf = args.upf or [p for p in inp.upf if os.path.isfile(p)]
  upf = gather(args.upf, base, remap)
  sdc = gather(args.sdc, base, remap)
  plan = Plan(flow, library, args, base, remap) if flow else None
  controls = control_names(upf+(plan.power() if plan else []))
  skipped = ext.walk_states(controls)
  for pkg in comp.getPackages():
    if( pkg.name!="std" and pkg.name not in uvm.LIBRARY ):
      ext.file(pkg.location)
  diag = diagnostics(drv, comp)
  lost = lost_tops(comp)
  names = Names(comp) if lost else None
  for item in lost:
    warn(head % item+names.says(item, option))
  check_names(args, comp, ext, tops, bool(args.dft_base or flow and (flow.before or any(s.defines for s in flow.stages))))
  classify(ext.mods, top_keys)
  memo = {}
  total = sum(count_instances(ext.mods, k, memo, 1) for _, k in top_keys)
  memo = {}
  resolved = sum(count_instances(ext.mods, k, memo, 0) for _, k in top_keys)
  ids = {k: "m"+str(i) for i, k in enumerate(ext.mods)}
  for mod in ext.mods.values():
    for inst in mod["insts"]:
      inst["m"] = ids[inst["m"]]
  body = json.dumps([top_keys, list(ext.mods.values())], sort_keys=True, default=str)
  mods = {ids[k]: v for k, v in ext.mods.items()}
  variants = {}
  for macros in sorted({tuple(s.defines) for s in flow.stages if s.defines}) if flow else []:
    if( roots ):
      warn("define of a stage: not used in a design with a UVM testbench")
      break
    variants[macros] = other_rtl(args, inp, macros, ext, mods, controls)
  variants = {k: v for k, v in variants.items() if v}
  design = {
    "fmt": "rtlsch-1"
   ,"tops": [[uvm.ROOT, ids[roots[0]]]] if roots else [[n, ids[k]] for n, k in top_keys]
   ,"mods": mods
   ,"files": short_names(ext.files, os.path.dirname(os.path.abspath(home)) if home else "")
   ,"meta": {
      "tool": "rtlsch "+VERSION
     ,"sig": hashlib.md5(body.encode()).hexdigest()[:12]
     ,"slang": str(pyslang.__version__)
     ,"instances": total
     ,"resolved": resolved
     ,"unknown": sorted({m["name"] for m in ext.mods.values() if m.get("unk")})
     ,"diag": diag
     ,"xmr": ext.xmr
     ,"nofsm": skipped
     ,"log": log
     ,"missing": [os.path.basename(f) for f in inp.missing]
     ,"ignored": inp.ignored[:80]
    }
  }
  if( roots ):
    where = "bundled" if home.startswith(tempfile.gettempdir()+os.sep+"rtlsch_uvm_") else home
    design["uvm"] = bench.record(where, ids, roots, others)
  if( ext.ifs ):
    design["ifs"] = ext.ifs
  if( not args.no_source ):
    design["src"] = [read_text(f) for f in ext.files]
  if( upf ):
    design["upf"] = shown(upf)
  if( sdc ):
    design["sdc"] = shown(sdc)
  if( plan ):
    design["flow"] = plan.record(mods, variants)
  told = plan.tests() if plan else []
  before = inserted(args, flow, mods, {(): ids[top_keys[0][1]], **{k: v["top"] for k, v in variants.items()}}, remap)
  if( told or before ):
    design["dft"] = {"rules": told, **({"base": before} if before else {})}
  if( rules ):
    design["ifdefs"] = rules
  if( view ):
    design["view"] = view["state"]
    if( isinstance(view.get("ui"), dict) ):
      design["desk"] = view["ui"]
  if( args.json ):
    save(args.json, json.dumps(design, ensure_ascii=False, separators=(",", ":")))
  save(args.output, render(design, args.title or tops[0].name+" schematic"))
  print("rtlsch: top=%s, %d module instances, %d unique, %d errors, %.1f s -> %s" % (",".join(t.name for t in tops), total, len(ext.mods), diag["err"], time.time()-start, args.output))
  if( bench is not None ):
    for got in bench.done:
      comps = [c for c in got["comps"].values() if not c.port]
      bad = sum(1 for m in got["msg"] if m["sev"]=="error")
      print("  UVM test %s: %d components, %d interfaces, %d sequences%s" % (got["name"], len(comps), len(got["ends"]), len(got["seq"]), ", %d problems" % bad if bad else ""))
    if( others ):
      print("  not read, use --test NAME: "+", ".join(others))
  if( upf or sdc ):
    print("  "+", ".join("%s %d file%s" % (n, len(q), "" if len(q)==1 else "s") for n, q in (("UPF", upf), ("SDC", sdc)) if q))
  for stage in flow.stages if flow else []:
    parts = ["UPF %d" % len(plan.files[tuple(stage.upf)])] if stage.upf else []
    parts += ["SDC "+(m.key+" " if m.key else "")+str(len(plan.files[tuple(m.sdc)])) for m in stage.modes if m.sdc]
    parts += ["RTL with "+" ".join(stage.defines)+(", %d errors" % variants[tuple(stage.defines)]["err"] if variants[tuple(stage.defines)]["err"] else "")] if tuple(stage.defines) in variants else []
    print("  stage %s: %s" % (stage.key, ", ".join(parts) or "no UPF, no SDC"))
  if( before ):
    print("  compared with %s: %d ports, %d instances, %d signals added" % (before["n"], *before["all"]))
  for msg in diag["msgs"][:10]:
    print("  "+msg)
  told = [n for n in design["meta"]["unknown"] if library.kind(n)]
  dark = [n for n in design["meta"]["unknown"] if n not in told]
  if( told ):
    print("  no source, but in the library: "+", ".join(told[:8])+( ", ... %d in all" % len(told) if len(told)>8 else "" ))
  if( dark ):
    print("  no source (drawn as blackbox): "+", ".join(dark))
  if( log is not None and "Modules" in log["summary"] ):
    ref = log["summary"]["Modules"][0]
    print("  xrun log: Modules %d instances, this tool: %d (%s)" % (ref, resolved, "match" if ref==resolved else "differs"))
  return 0


if( __name__=="__main__" ):
  sys.exit(main())
