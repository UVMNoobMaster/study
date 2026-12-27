#!/usr/bin/env python3
"""rtlsch : RTL / xrun log -> interactive RTL schematic (single HTML file).
The shell script rtlsch beside this file starts it; main() has the options."""
import argparse
import atexit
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

import rtlsch_uvm as uvm

VERSION = "0.7.0"
HERE = os.path.dirname(os.path.realpath(__file__))
UVM_PACK = "uvm-core.zip"
SK = ast.SymbolKind
EK = ast.ExpressionKind
STK = ast.StatementKind
RTL_EXT = (".sv", ".v", ".vp", ".svp")
HDR_EXT = (".svh", ".vh", ".h")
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
# Tcl : which files does a UPF or SDC file read?
# ---------------------------------------------------------------------------
TCL_ESCAPE = {"n": "\n", "t": "\t", "r": "\r", "a": "\a", "b": "\b", "f": "\f", "v": "\v"}
TCL_LIMIT = 300000  # commands, so that an endless loop ends
RE_INT = re.compile(r"[+-]?(\d+|0[xX][0-9a-fA-F]+|0[bB][01]+|0[oO][0-7]+)$")
RE_FLOAT = re.compile(r"[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$")
RE_NAME = re.compile(r"(?:::)?\w+(?:::\w+)*")
RE_ENV = re.compile(r"\benv\((\w+)\)")
RE_SKIP = re.compile(r"[\s\\]*")
TCL_TRUTH = {"true": True, "yes": True, "on": True, "false": False, "no": False, "off": False}
# operators from weak to strong
TCL_LEVELS = (("||",), ("&&",), ("|",), ("^",), ("&",), ("==", "!=", "eq", "ne", "in", "ni"), ("<=", ">=", "<", ">"), ("<<", ">>"), ("+", "-"), ("*", "/", "%"), ("**",))


class TclError(Exception):
  """A command that cannot be carried out."""


class TclJump(Exception):
  """return, break, continue, or the end of everything (limit)."""

  def __init__(self, kind, value=""):
    super().__init__(kind)
    self.kind = kind
    self.value = value


def tcl_braces(text, i):
  """Position after the brace that closes the one at position i."""
  depth = 0
  while( i<len(text) ):
    if( text[i]=="\\" ):
      i += 1
    elif( text[i] in "{}" ):
      depth += 1 if text[i]=="{" else -1
      if( depth==0 ):
        return i+1
    i += 1
  raise TclError("missing close-brace")


def tcl_quotes(text, i):
  """Position after the quote that closes the one at position i."""
  i += 1
  while( i<len(text) ):
    if( text[i]=='"' ):
      return i+1
    if( text[i]=="[" ):
      i = tcl_brackets(text, i)
    else:
      i += 2 if text[i]=="\\" else 1
  raise TclError("missing quote")


def tcl_brackets(text, i):
  """Position after the bracket that closes the one at position i."""
  i += 1
  while( i<len(text) ):
    starts = text[i-1].isspace() or text[i-1] in "[;"
    if( text[i]=="]" ):
      return i+1
    if( text[i]=="[" ):
      i = tcl_brackets(text, i)
    elif( text[i]=="{" and starts ):
      i = tcl_braces(text, i)
    elif( text[i]=='"' and starts ):
      i = tcl_quotes(text, i)
    else:
      i += 2 if text[i]=="\\" else 1
  raise TclError("missing close-bracket")


def tcl_plain(text):
  """Text without the backslashes of a list element."""
  return re.sub(r"\\(.)", lambda m: TCL_ESCAPE.get(m.group(1), m.group(1)), text, flags=re.S)


def tcl_list(text):
  """Elements of a Tcl list."""
  out = []
  i = 0
  n = len(text)
  while( True ):
    while( i<n and text[i].isspace() ):
      i += 1
    if( i>=n ):
      return out
    j = i
    if( text[i]=="{" ):
      j = tcl_braces(text, i)
      out.append(text[i+1:j-1])
    elif( text[i]=='"' ):
      j += 1
      while( j<n and text[j]!='"' ):
        j += 2 if text[j]=="\\" else 1
      out.append(tcl_plain(text[i+1:j]))
      j += 1
    else:
      while( j<n and not text[j].isspace() ):
        j += 2 if text[j]=="\\" else 1
      out.append(tcl_plain(text[i:j]))
    i = j


def tcl_join(items):
  """A Tcl list of texts."""
  out = []
  for item in items:
    if( item=="" ):
      out.append("{}")
    elif( not re.search(r"[\s{}\"\\$\[\];]", item) ):
      out.append(item)
    else:
      try:
        whole = tcl_braces("{"+item+"}", 0)==len(item)+2
      except TclError:
        whole = False
      out.append("{"+item+"}" if whole else re.sub(r"([\s{}\"\\$\[\];])", r"\\\1", item))
  return " ".join(out)


def tcl_number(text):
  """int or float for a text that is a number, else None."""
  text = text.strip()
  if( RE_INT.match(text) ):
    return int(text, 10) if re.match(r"[+-]?\d+$", text) else int(text, 0)
  return float(text) if RE_FLOAT.match(text) else None


def tcl_text(value):
  """Text of a value of an expression."""
  return str(int(value)) if isinstance(value, bool) else str(value)


def tcl_like(pattern):
  """Pattern of 'string match' as a regular expression."""
  out = re.sub(r"\\(.)|(\*)|(\?)|(\[[^\]]*\])|(.)", lambda m: ".*" if m.group(2) else ( "." if m.group(3) else ( m.group(4) or re.escape(m.group(1) or m.group(5)) ) ), pattern, flags=re.S)
  return re.compile(out+r"\Z", re.S)


class Tcl:
  """Runs the Tcl of UPF and SDC files as far as it decides which files they
  read: variables, lists, conditions, loops, procedures and file names. The
  commands of the tools, and all that would act on the computer, do nothing
  and return nothing."""

  def __init__(self, read, find):
    self.read = read  # read(name): run the file of that name
    self.find = find  # find(name): path of a file or folder, or None
    self.globals = {"env": dict(os.environ)}
    self.frames = [(self.globals, {})]
    self.procs = {}
    self.reading = []
    self.unset = set()  # environment variables that were used without a value
    self.count = 0

  # ---- text of a file ----
  def file(self, path, text):
    """Run a file. An error ends one command, not the file."""
    i = 0
    self.reading.append(path)
    try:
      while( i<len(text) ):
        words, i = self.command(text, i)
        try:
          self.step(words)
        except TclError:
          pass
        except TclJump as jump:
          if( jump.kind=="limit" ):
            raise
          if( jump.kind=="return" ):
            break
    except TclError:
      pass
    finally:
      self.reading.pop()

  @staticmethod
  def command(text, i):
    """Words of the next command from position i on, and the position after
    it. A word is (text, to be substituted, a list of words)."""
    n = len(text)
    words = []
    while( i<n ):
      c = text[i]
      if( text.startswith("\\\n", i) ):
        i += 2
      elif( c in "\n;" ):
        i += 1
        if( words ):
          break
      elif( c.isspace() ):
        i += 1
      elif( c=="#" and not words ):
        while( i<n and text[i]!="\n" ):
          i += 2 if text[i]=="\\" else 1
      else:
        many = text.startswith("{*}", i) and i+3<n and not text[i+3].isspace()
        i += 3 if many else 0
        a = i
        if( text[i]=="{" ):
          i = tcl_braces(text, i)
          words.append((re.sub(r"\\\n[ \t]*", " ", text[a+1:i-1]), False, many))
        elif( text[i]=='"' ):
          i = tcl_quotes(text, i)
          words.append((text[a+1:i-1], True, many))
        else:
          i = Tcl.bare(text, i)
          words.append((text[a:i], True, many))
    return words, i

  @staticmethod
  def bare(text, i):
    """Position after a word without braces or quotes around it."""
    n = len(text)
    while( i<n ):
      ends = text[i].isspace() or text[i]==";" or text.startswith("\\\n", i)
      if( ends ):
        return i
      if( text[i]=="[" ):
        i = tcl_brackets(text, i)
      elif( text.startswith("${", i) ):
        i = text.find("}", i)+1 or n
      else:
        i += 2 if text[i]=="\\" else 1
    return n

  def step(self, words):
    """Carry out one command and return its result."""
    args = []
    if( not words ):
      return ""
    self.count += 1
    if( self.count>TCL_LIMIT ):
      raise TclJump("limit")
    for text, active, many in words:
      value = self.subst(text) if active else text
      args += tcl_list(value) if many else [value]
    name = re.sub(r"^::", "", args[0]) if args else ""
    if( name in self.procs ):
      return self.call(name, args[1:])
    todo = getattr(self, "do_"+name, None)
    if( todo is None ):
      return ""
    try:
      return tcl_text(todo(args[1:]) or "")
    except (IndexError, ValueError, TypeError, ZeroDivisionError, OverflowError, re.error) as err:
      raise TclError(str(err)) from None

  def run(self, text):
    """Carry out a script and return the result of its last command."""
    out = ""
    i = 0
    while( i<len(text) ):
      words, i = self.command(text, i)
      if( words ):
        out = self.step(words)
    return out

  def call(self, name, args):
    names, body = self.procs[name]
    own = {}
    if( len(self.frames)>60 ):
      raise TclError("too many nested calls")
    for k, item in enumerate(names):
      item = tcl_list(item)
      if( item[0]=="args" and k==len(names)-1 ):
        own["args"] = tcl_join(args[k:])
      elif( k<len(args) ):
        own[item[0]] = args[k]
      elif( len(item)>1 ):
        own[item[0]] = item[1]
      else:
        raise TclError("wrong # args")
    self.frames.append((own, {}))
    try:
      return self.run(body)
    except TclJump as jump:
      if( jump.kind!="return" ):
        raise
      return jump.value
    finally:
      self.frames.pop()

  # ---- variables ----
  def home(self, name):
    """Table and key of a variable, and its index: name, ::name, name(index)"""
    m = re.match(r"([^(]*)\((.*)\)$", name, re.S)
    base, index = m.groups() if m else (name, None)
    if( base.startswith("::") ):
      return self.globals, base[2:], index
    table, links = self.frames[-1]
    table, base = links.get(base, (table, base))
    return table, base, index

  def look(self, name):
    """Value of a variable, None without one."""
    table, key, index = self.home(name)
    value = table.get(key)
    if( index is not None ):
      value = value.get(index) if isinstance(value, dict) else None
    return value if isinstance(value, str) else None

  def get(self, name):
    value = self.look(name)
    if( value is None ):
      self.unset.update(RE_ENV.findall(name))
      raise TclError("can't read "+name)
    return value

  def put(self, name, value):
    table, key, index = self.home(name)
    if( index is None ):
      table[key] = value
    else:
      if( not isinstance(table.get(key), dict) ):
        table[key] = {}
      table[key][index] = value
    return value

  def variable(self, text, i):
    """Value of $name, ${name} or $name(index) at position i, and the position
    after it."""
    if( text.startswith("${", i) ):
      j = text.find("}", i)
      if( j<0 ):
        raise TclError("missing close-brace")
      return self.get(text[i+2:j]), j+1
    m = RE_NAME.match(text, i+1)
    if( not m ):
      return "$", i+1
    j = m.end()
    if( text[j:j+1]!="(" ):
      return self.get(m.group(0)), j
    depth = 0
    for k in range(j, len(text)):
      depth += {"(": 1, ")": -1}.get(text[k], 0)
      if( depth==0 ):
        return self.get(m.group(0)+"("+self.subst(text[j+1:k])+")"), k+1
    raise TclError("missing )")

  def subst(self, text):
    """Text with its variables, commands and backslashes replaced."""
    out = []
    i = 0
    n = len(text)
    if( not re.search(r"[\\$\[]", text) ):
      return text
    while( i<n ):
      if( text.startswith("\\\n", i) ):
        out.append(" ")
        i += 2
        while( i<n and text[i] in " \t" ):
          i += 1
      elif( text[i]=="\\" ):
        out.append(TCL_ESCAPE.get(text[i+1:i+2], text[i+1:i+2] or "\\"))
        i += 2
      elif( text[i]=="$" ):
        value, i = self.variable(text, i)
        out.append(value)
      elif( text[i]=="[" ):
        j = tcl_brackets(text, i)
        out.append(self.run(text[i+1:j-1]))
        i = j
      else:
        out.append(text[i])
        i += 1
    return "".join(out)

  # ---- expressions ----
  def expr(self, text):
    """Value of an expression: int, float, bool or str. A side of && || ?:
    that does not count is read but not computed (live is False)."""
    at = 0

    def skip():
      nonlocal at
      at = RE_SKIP.match(text, at).end()

    def take(options):
      nonlocal at
      skip()
      for op in options:
        after = text[at+len(op):at+len(op)+1]
        longer = after.isalnum() if op.isalpha() else ( op in "|&*<>" and after==op ) or ( op in "<>" and after=="=" )
        if( text.startswith(op, at) and not longer ):
          at += len(op)
          return op
      return ""

    def num(value):
      number = tcl_number(value) if isinstance(value, str) else value
      if( number is None ):
        raise TclError("not a number: "+str(value))
      return number

    def choice(live):
      a = level(0, live)
      if( not take(("?",)) ):
        return a
      yes = live and self.truth(a)
      b = choice(live and yes)
      take((":",))
      c = choice(live and not yes)
      return b if yes else c

    def level(k, live):
      if( k==len(TCL_LEVELS) ):
        return unary(live)
      a = level(k+1, live)
      op = take(TCL_LEVELS[k])
      while( op ):
        if( op in ("&&", "||") ):
          known = live and self.truth(a)==( op=="||" )
          b = level(k+1, live and not known)
          a = ( op=="||" if known else self.truth(b) ) if live else 0
        else:
          b = level(k if op=="**" else k+1, live)
          a = compute(op, a, b) if live else 0
        op = take(TCL_LEVELS[k])
      return a

    def compute(op, a, b):
      if( op in ("eq", "ne") ):
        return ( tcl_text(a)==tcl_text(b) )==( op=="eq" )
      if( op in ("in", "ni") ):
        return ( tcl_text(a) in tcl_list(tcl_text(b)) )==( op=="in" )
      if( op in ("==", "!=", "<", ">", "<=", ">=") ):
        x, y = [tcl_number(v) if isinstance(v, str) else v for v in (a, b)]
        if( x is None or y is None ):
          x, y = tcl_text(a), tcl_text(b)
        return {"==": x==y, "!=": x!=y, "<": x<y, ">": x>y, "<=": x<=y, ">=": x>=y}[op]
      x, y = num(a), num(b)
      whole = isinstance(x, int) and isinstance(y, int)
      if( op in ("|", "^", "&", "<<", ">>") ):
        return {"|": lambda: x|y, "^": lambda: x^y, "&": lambda: x&y, "<<": lambda: x<<min(y, 999), ">>": lambda: x>>y}[op]()
      if( op=="**" and y>999 ):
        raise TclError("too large")
      return {"+": lambda: x+y, "-": lambda: x-y, "*": lambda: x*y, "/": lambda: x//y if whole else x/y, "%": lambda: x%y, "**": lambda: x**y}[op]()

    def unary(live):
      op = take(("!", "~", "-", "+"))
      if( not op ):
        return primary(live)
      a = unary(live)
      if( not live ):
        return 0
      return not self.truth(a) if op=="!" else {"~": lambda: ~num(a), "-": lambda: -num(a), "+": lambda: num(a)}[op]()

    def primary(live):
      nonlocal at
      skip()
      c = text[at:at+1]
      a = at
      if( c=="(" ):
        at += 1
        value = choice(live)
        if( not take((")",)) ):
          raise TclError("missing )")
        return value
      if( c=="$" ):
        if( live ):
          value, at = self.variable(text, at)
          return value
        at = Tcl.bare(text, at) if text.startswith("${", at) else RE_NAME.match(text, at+1).end()
        if( text[at:at+1]=="(" ):
          at = text.index(")", at)+1
        return 0
      if( c=="[" ):
        at = tcl_brackets(text, at)
        return self.run(text[a+1:at-1]) if live else 0
      if( c=='"' ):
        at = tcl_quotes(text, at)
        return self.subst(text[a+1:at-1]) if live else 0
      if( c=="{" ):
        at = tcl_braces(text, at)
        return text[a+1:at-1]
      m = re.compile(r"0[xX][0-9a-fA-F]+|0[bB][01]+|(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?|\w+").match(text, at)
      if( not m ):
        raise TclError("syntax error in expression")
      at = m.end()
      word = m.group(0)
      if( tcl_number(word) is not None ):
        return tcl_number(word)
      if( take(("(",)) ):
        args = [choice(live)]
        while( take((",",)) ):
          args.append(choice(live))
        take((")",))
        return function(word, [num(v) for v in args]) if live else 0
      if( word.lower() not in TCL_TRUTH ):
        raise TclError("invalid bareword "+word)
      return word

    def function(name, args):
      table = {"int": int, "entier": int, "wide": int, "double": float, "round": lambda v: int(v+( 0.5 if v>=0 else -0.5 )), "abs": abs, "min": min, "max": max, "bool": bool}
      if( name not in table ):
        raise TclError("unknown function "+name)
      return table[name](*args) if len(args)>1 or name not in ("min", "max") else args[0]

    value = choice(True)
    skip()
    if( at<len(text) ):
      raise TclError("syntax error in expression")
    return value

  @staticmethod
  def truth(value):
    number = tcl_number(value) if isinstance(value, str) else value
    if( number is None ):
      word = value.strip().lower()
      if( word not in TCL_TRUTH ):
        raise TclError("expected boolean value but got "+value)
      return TCL_TRUTH[word]
    return number!=0

  # ---- commands: variables and lists ----
  def do_set(self, a):
    return self.put(a[0], a[1]) if len(a)>1 else self.get(a[0])

  def do_unset(self, a):
    for name in a:
      table, key, index = self.home(name)
      if( index is None ):
        table.pop(key, None)
      elif( isinstance(table.get(key), dict) ):
        table[key].pop(index, None)

  def do_append(self, a):
    return self.put(a[0], ( self.look(a[0]) or "" )+"".join(a[1:]))

  def do_lappend(self, a):
    return self.put(a[0], " ".join(t for t in (self.look(a[0]) or "", tcl_join(a[1:])) if t))

  def do_incr(self, a):
    return self.put(a[0], str(int(self.look(a[0]) or "0")+int(a[1] if len(a)>1 else "1")))

  def do_list(self, a):
    return tcl_join(a)

  def do_concat(self, a):
    return " ".join(t.strip() for t in a if t.strip())

  def do_llength(self, a):
    return str(len(tcl_list(a[0])))

  @staticmethod
  def place(text, size):
    """Position in a list or text: 3, end, end-1"""
    m = re.match(r"(end|-?\d+)(?:([+-])(\d+))?$", text)
    base = size-1 if m.group(1)=="end" else int(m.group(1))
    return base+int(( m.group(2) or "+" )+( m.group(3) or "0" ))

  def span(self, items, first, last):
    a = max(0, self.place(first, len(items)))
    b = min(len(items)-1, self.place(last, len(items)))
    return items[a:b+1]

  def do_lindex(self, a):
    out = a[0]
    for index in ( tcl_list(" ".join(a[1:])) ):
      items = tcl_list(out)
      k = self.place(index, len(items))
      out = items[k] if 0<=k<len(items) else ""
    return out

  def do_lrange(self, a):
    return tcl_join(self.span(tcl_list(a[0]), a[1], a[2]))

  def do_lreverse(self, a):
    return tcl_join(reversed(tcl_list(a[0])))

  def do_lassign(self, a):
    items = tcl_list(a[0])
    for k, name in enumerate(a[1:]):
      self.put(name, items[k] if k<len(items) else "")
    return tcl_join(items[len(a)-1:])

  def do_lsort(self, a):
    items = tcl_list(a[-1])
    number = "-integer" in a or "-real" in a
    items.sort(key=( lambda t: tcl_number(t) or 0 ) if number else ( lambda t: [int(p) if p.isdigit() else p for p in re.split(r"(\d+)", t)] if "-dictionary" in a else t ), reverse="-decreasing" in a)
    return tcl_join(dict.fromkeys(items) if "-unique" in a else items)

  def do_lsearch(self, a):
    items = tcl_list(a[-2])
    fits = re.compile(a[-1]).search if "-regexp" in a else ( a[-1].__eq__ if "-exact" in a else tcl_like(a[-1]).match )
    hits = [k for k, t in enumerate(items) if bool(fits(t))!=( "-not" in a )]
    if( "-inline" in a ):
      return tcl_join([items[k] for k in hits]) if "-all" in a else ( items[hits[0]] if hits else "" )
    return " ".join(str(k) for k in hits) if "-all" in a else str(hits[0] if hits else -1)

  def do_join(self, a):
    return ( a[1] if len(a)>1 else " " ).join(tcl_list(a[0]))

  def do_split(self, a):
    marks = a[1] if len(a)>1 else " \t\n\r"
    return tcl_join(re.split("["+re.escape(marks)+"]", a[0]) if marks else list(a[0])) if a[0] else ""

  def do_array(self, a):
    table, key, _ = self.home(a[1])
    own = table.get(key) if isinstance(table.get(key), dict) else None
    names = [n for n in own or {} if tcl_like(a[2]).match(n)] if len(a)>2 and a[0]!="set" else list(own or {})
    if( a[0]=="set" ):
      items = tcl_list(a[2])
      for name, value in zip(items[::2], items[1::2]):
        self.put(a[1]+"("+name+")", value)
      return ""
    if( a[0]=="unset" ):
      for name in names:
        del own[name]
      return ""
    return {"exists": str(int(own is not None)), "size": str(len(names)), "names": tcl_join(names), "get": tcl_join([t for n in names for t in (n, own[n])])}.get(a[0], "")

  def do_dict(self, a):
    if( a[0] in ("set", "create", "exists", "get", "keys", "values", "for") ):
      if( a[0]=="create" ):
        return tcl_join(a[1:])
      if( a[0]=="set" ):
        items = tcl_list(self.look(a[1]) or "")
        table = dict(zip(items[::2], items[1::2]))
        table[a[2]] = a[3]
        return self.put(a[1], tcl_join([t for q in table.items() for t in q]))
      items = tcl_list(a[2] if a[0]=="for" else a[1])
      table = dict(zip(items[::2], items[1::2]))
      if( a[0]=="for" ):
        return self.do_foreach([a[1], a[2], a[3]])
      if( a[0]=="exists" ):
        return str(int(a[2] in table))
      if( a[0]=="get" ):
        return table[a[2]] if len(a)>2 and a[2] in table else ( tcl_join(items) if len(a)<3 else self.get("") )
      return tcl_join(table if a[0]=="keys" else table.values())
    return ""

  # ---- commands: control ----
  def do_expr(self, a):
    return tcl_text(self.expr(" ".join(a)))

  def do_if(self, a):
    i = 0
    while( i<len(a) ):
      if( a[i]=="else" ):
        return self.run(a[i+1])
      if( a[i]=="elseif" ):
        i += 1
      elif( i ):
        return self.run(a[i])
      yes = self.truth(self.expr(a[i]))
      i += 2 if a[i+1]=="then" else 1
      if( yes ):
        return self.run(a[i])
      i += 1
    return ""

  def again(self, body):
    """One round of a loop. False when it ends the loop."""
    self.count += 1
    if( self.count>TCL_LIMIT ):
      raise TclJump("limit")
    try:
      self.run(body)
    except TclJump as jump:
      if( jump.kind not in ("break", "continue") ):
        raise
      return jump.kind=="continue"
    return True

  def do_while(self, a):
    while( self.truth(self.expr(a[0])) and self.again(a[1]) ):
      pass

  def do_for(self, a):
    self.run(a[0])
    while( self.truth(self.expr(a[1])) and self.again(a[3]) ):
      self.run(a[2])

  def do_foreach(self, a):
    lists = [(tcl_list(a[k]), tcl_list(a[k+1])) for k in range(0, len(a)-1, 2)]
    rounds = max(-(-len(items)//len(names)) for names, items in lists)
    for r in range(rounds):
      for names, items in lists:
        for k, name in enumerate(names):
          at = r*len(names)+k
          self.put(name, items[at] if at<len(items) else "")
      if( not self.again(a[-1]) ):
        break

  def do_switch(self, a):
    kind = "-exact"
    while( a[0].startswith("-") and len(a)>2 ):
      kind = a[0] if a[0]!="--" else kind
      a = a[1:]
    pairs = tcl_list(a[1]) if len(a)==2 else a[1:]
    for k in range(0, len(pairs)-1, 2):
      fits = {"-glob": lambda p: tcl_like(p).match(a[0]), "-regexp": lambda p: re.search(p, a[0])}.get(kind, lambda p: p==a[0])
      chosen = ( pairs[k]=="default" and k==len(pairs)-2 ) or fits(pairs[k])
      if( chosen ):
        while( pairs[k+1]=="-" and k+3<len(pairs) ):
          k += 2
        return self.run(pairs[k+1])
    return ""

  def do_break(self, a):
    raise TclJump("break")

  def do_continue(self, a):
    raise TclJump("continue")

  def do_return(self, a):
    raise TclJump("return", a[-1] if a and not ( len(a)%2==0 and a[-2].startswith("-") ) else "")

  def do_exit(self, a):
    raise TclJump("return")

  def do_error(self, a):
    raise TclError(a[0])

  def do_catch(self, a):
    out = ""
    code = 0
    try:
      out = self.run(a[0])
    except TclError as err:
      out = str(err)
      code = 1
    except TclJump as jump:
      if( jump.kind=="limit" ):
        raise
      out = jump.value
      code = {"return": 2, "break": 3, "continue": 4}[jump.kind]
    if( len(a)>1 ):
      self.put(a[1], out)
    return str(code)

  def do_proc(self, a):
    self.procs[re.sub(r"^::", "", a[0])] = (tcl_list(a[1]), a[2])

  def do_eval(self, a):
    return self.run(self.do_concat(a) if len(a)>1 else a[0])

  def do_uplevel(self, a):
    count = re.match(r"#?\d+$", a[0])
    saved = self.frames
    self.frames = saved[:1] if a[0].startswith("#") else saved[:max(1, len(saved)-int(a[0] if count else 1))]
    try:
      return self.do_eval(a[1:] if count else a)
    finally:
      self.frames = saved

  def do_namespace(self, a):
    return self.run(a[2]) if a[0]=="eval" else ""

  def do_global(self, a):
    if( len(self.frames)>1 ):
      for name in a:
        self.frames[-1][1][name] = (self.globals, re.sub(r"^::", "", name))

  def do_variable(self, a):
    self.do_global(a[:1])
    if( len(a)>1 ):
      self.globals[a[0]] = a[1]

  def do_upvar(self, a):
    count = re.match(r"#?\d+$", a[0]) and len(a)%2
    up = self.frames[0 if a[0].startswith("#") else max(0, len(self.frames)-1-int(a[0] if count else 1))]
    a = a[1:] if count else a
    for far, near in zip(a[::2], a[1::2]):
      self.frames[-1][1][near] = up[1].get(far, (up[0], far))

  # ---- commands: texts ----
  def do_string(self, a):
    text = a[-1]
    if( a[0] in ("equal", "compare") ):
      x, y = [t.lower() for t in a[-2:]] if "-nocase" in a else a[-2:]
      return str(int(x==y) if a[0]=="equal" else ( x>y )-( x<y ))
    if( a[0]=="match" ):
      x, y = [t.lower() for t in a[-2:]] if "-nocase" in a else a[-2:]
      return str(int(bool(tcl_like(x).match(y))))
    if( a[0] in ("first", "last") ):
      return str(a[2].find(a[1]) if a[0]=="first" else a[2].rfind(a[1]))
    if( a[0]=="index" ):
      return "".join(self.span(a[1], a[2], a[2]))
    if( a[0]=="range" ):
      return "".join(self.span(a[1], a[2], a[3]))
    if( a[0]=="map" ):
      pairs = tcl_list(a[-2])
      table = dict(reversed(list(zip(pairs[::2], pairs[1::2]))))
      return re.sub("|".join(re.escape(t) for t in pairs[::2] if t), lambda m: table[m.group(0)], text) if any(pairs[::2]) else text
    if( a[0]=="repeat" ):
      return a[1]*min(int(a[2]), 10000)
    if( a[0]=="is" ):
      number = tcl_number(text)
      return str(int({"integer": isinstance(number, int), "double": number is not None, "alpha": text.isalpha(), "digit": text.isdigit(), "alnum": text.isalnum(), "boolean": text.lower() in TCL_TRUTH or text in ("0", "1")}.get(a[1], False)))
    if( a[0] in ("trim", "trimleft", "trimright") ):
      marks = a[2] if len(a)>2 else None
      return {"trim": a[1].strip, "trimleft": a[1].lstrip, "trimright": a[1].rstrip}[a[0]](marks)
    return {"length": lambda: str(len(text)), "tolower": text.lower, "toupper": text.upper, "totitle": text.capitalize, "reverse": lambda: text[::-1], "cat": lambda: "".join(a[1:])}[a[0]]()

  def do_format(self, a):
    values = iter(a[1:])

    def one(m):
      kind = m.group(0)[-1]
      if( kind=="%" ):
        return "%"
      value = next(values, "")
      number = tcl_number(value)
      return m.group(0) % ( value if kind=="s" else ( float(number) if kind in "feEgG" else int(number) ) )
    return re.sub(r"%[-+ 0#]*\d*(?:\.\d+)?[%sdiouxXfeEgGc]", one, a[0])

  @staticmethod
  def pattern(a):
    """Options of regexp and regsub, and the other arguments."""
    options = []
    while( a and a[0].startswith("-") ):
      options.append(a[0])
      a = a[1:]
      if( options[-1]=="--" ):
        break
    return options, a

  def do_regexp(self, a):
    options, a = self.pattern(a)
    m = re.compile(a[0], re.I if "-nocase" in options else 0).search(a[1])
    found = [m.group(0)]+[g or "" for g in m.groups()] if m else []
    if( "-inline" in options ):
      return tcl_join(found)
    for k, name in enumerate(a[2:] if m else []):
      self.put(name, found[k] if k<len(found) else "")
    return str(int(bool(m)))

  def do_regsub(self, a):
    options, a = self.pattern(a)

    def by(m):
      return re.sub(r"\\(\d)|&", lambda q: ( m.group(int(q.group(1))) or "" ) if q.group(1) else m.group(0), a[2])
    out, count = re.compile(a[0], re.I if "-nocase" in options else 0).subn(by, a[1], count=0 if "-all" in options else 1)
    if( len(a)>3 ):
      self.put(a[3], out)
      return str(count)
    return out

  # ---- commands: files and information ----
  def do_info(self, a):
    if( a[0]=="exists" ):
      table, key, index = self.home(a[1])
      return str(int(self.look(a[1]) is not None or ( index is None and isinstance(table.get(key), dict) )))
    if( a[0]=="script" ):
      return self.reading[-1] if self.reading else ""
    if( a[0] in ("commands", "procs") ):
      own = [n[3:] for n in dir(self) if n.startswith("do_")] if a[0]=="commands" else []
      fits = tcl_like(re.sub(r"^::", "", a[1]) if len(a)>1 else "*")
      return tcl_join([n for n in list(self.procs)+own if fits.match(n)])
    return "8.6" if a[0]=="tclversion" else ""

  def do_file(self, a):
    path = a[1] if len(a)>1 else ""
    if( a[0]=="join" ):
      return os.path.join(*a[1:])
    if( a[0] in ("exists", "isfile", "isdirectory", "readable") ):
      hit = self.find(path)
      return str(int(hit is not None and {"isfile": os.path.isfile, "isdirectory": os.path.isdir}.get(a[0], os.path.exists)(hit)))
    return {
      "dirname": lambda: os.path.dirname(path.rstrip("/")) or ( "/" if path.startswith("/") else "." )
     ,"tail": lambda: os.path.basename(path.rstrip("/"))
     ,"rootname": lambda: os.path.splitext(path)[0]
     ,"extension": lambda: os.path.splitext(path)[1]
     ,"normalize": lambda: os.path.abspath(path)
     ,"nativename": lambda: path
     ,"split": lambda: tcl_join(( ["/"] if path.startswith("/") else [] )+[t for t in path.split("/") if t])
    }.get(a[0], lambda: "")()

  def do_glob(self, a):
    folder = ""
    tails = "-tails" in a
    while( a and a[0].startswith("-") ):
      word = a[0]
      a = a[1:]
      if( word=="--" ):
        break
      if( word in ("-directory", "-dir", "-path", "-types") ):
        folder = a[0] if word in ("-directory", "-dir") else folder
        a = a[1:]
    out = []
    for item in a:
      for base in ( [folder] if folder else [os.path.dirname(self.reading[-1]), os.getcwd()] ):
        hits = sorted(glob.glob(os.path.join(base, item)))
        out += [os.path.relpath(p, folder) if tails and folder else p for p in hits if p not in out]
        if( hits ):
          break
    return tcl_join(out)

  def do_pwd(self, a):
    return os.getcwd()

  def do_load_upf(self, a):
    names = []
    k = 0
    while( k<len(a) ):
      if( a[k].startswith("-") ):
        k += 1 if a[k]=="-hide_globals" else 2
      else:
        names.append(a[k])
        k += 1
    self.read(names[0] if names else "")
    return "1"

  def do_load_upf_protected(self, a):
    """The variables of the loaded file stay in it."""
    was = {k: dict(v) if isinstance(v, dict) else v for k, v in self.globals.items()}
    try:
      return self.do_load_upf(a)
    finally:
      self.globals.clear()
      self.globals.update(was)

  def do_source(self, a):
    names = [t for t in a if not t.startswith("-") and t!="utf-8"]
    self.read(names[-1] if names else "")

  do_read_sdc = do_source
  do_read_upf = do_source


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
      print("rtlsch: warning: not readable: "+path, file=sys.stderr)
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
      print("rtlsch: warning: not readable: "+name+" (named in "+os.path.basename(reader.reading[-1])+")", file=sys.stderr)

  reader = Tcl(read, find)
  # a file that reads no other one need not be run
  runs = any(re.search(r"\b"+READS+r"\b", read_text(p) or "") for p in given)
  try:
    for path in given:
      if( path not in [q[0] for q in out] ):
        add(path, True)
  except TclJump:
    print("rtlsch: warning: stopped after %d Tcl commands" % TCL_LIMIT, file=sys.stderr)
  except RecursionError:
    print("rtlsch: warning: the Tcl commands are nested too deeply", file=sys.stderr)
  for name in sorted(reader.unset):
    print("rtlsch: warning: the environment variable "+name+" is not set, files that it names are not read", file=sys.stderr)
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


def shown(items):
  """The texts for the page, with names that do not tell the whole path, and
  the environment variables that they use."""
  paths = [q[0] for q in items]
  base = os.path.commonpath([os.path.dirname(p) for p in paths]) if paths else ""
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

  def module(self, inst):
    """Emit the record of an instance's module; returns its key."""
    key = self.key_of(inst)
    if( key in self.mods ):
      return key
    body = inst.body
    name = inst.definition.name
    rec = {"name": name, "loc": self.loc(inst.definition.location, inst.definition.syntax), "par": [], "ports": [], "insts": [], "regs": [], "comb": [], "alias": [], "sig": {}}
    self.mods[key] = rec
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
    if( item.kind==SK.UninstantiatedDef ):
      ports = []
      for idx, expr in enumerate(item.portConnections):
        pname = item.portNames[idx] if idx<len(item.portNames) else ""
        pname = pname or "#"+str(idx)
        inner = getattr(expr, "expr", None)
        conn = {"nc": 1}
        if( inner is not None and not inner.bad ):
          if( inner.kind==EK.ArbitrarySymbol ):
            conn = {"nc": 1}
          else:
            conn = self.conn_rec(inner, "u")
        ports.append({"n": pname, "l": irec["loc"][1], "d": "u", "w": conn.get("w", 1)})
        irec["c"][pname] = conn
      key = "?"+item.definitionName
      if( key not in self.mods ):
        self.mods[key] = {"name": item.definitionName, "loc": irec["loc"], "par": [], "ports": [], "insts": [], "regs": [], "comb": [], "alias": [], "sig": {}, "bb": 1, "unk": 1}
      known = {p["n"] for p in self.mods[key]["ports"]}
      self.mods[key]["ports"] += [p for p in ports if p["n"] not in known]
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
    for irec in rec["insts"]:
      if( "_sub" in irec or "u" in self.mods[irec["m"]] ):
        continue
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
# front end driver
# ---------------------------------------------------------------------------
def quote(arg):
  return '"'+arg.replace("\\", "\\\\").replace('"', '\\"')+'"'


def elaborate(inp, args):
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
  cmd += ["--ignore-unknown-modules", "--allow-toplevel-iface-ports", "--timescale", "1ns/1ps", "--error-limit", "0"]
  if( not drv.parseCommandLine(" ".join(cmd)) or not drv.processOptions() ):
    sys.exit("rtlsch: could not process the input options")
  drv.parseAllSources()
  comp = drv.createCompilation()
  root = comp.getRoot()
  return drv, comp, root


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
      where = os.path.basename(sm.getFileName(diag.location))+":"+str(sm.getLineNumber(diag.location))
      out["msgs"].append(where+": "+eng.formatMessage(diag))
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
  par.add_argument("--top", action="append", help="top module (default: from the log, else modules nobody instantiates)")
  par.add_argument("--blackbox", action="append", default=[], metavar="MODULE", help="do not read the contents of this module")
  par.add_argument("-G", action="append", metavar="NAME=VALUE", help="override a top level parameter")
  par.add_argument("--if-def", help="JSON file with additional interface grouping rules")
  par.add_argument("--upf", action="append", default=[], metavar="FILE", help="power intent (IEEE 1801); a file named in the log by -lps_1801 is read without this option")
  par.add_argument("--sdc", action="append", default=[], metavar="FILE", help="timing constraints of the top module")
  par.add_argument("--test", action="append", metavar="NAME", help="UVM test to put into the page, may be given several times (default: up to %d tests, beginning with the one of +UVM_TESTNAME, of the log or of run_test)" % MOST_TESTS)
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
  if( not args.upf ):
    # power intent that only the log names
    inp.missing += [p for p in inp.upf if not os.path.isfile(p)]
  headers = [f for f in inp.files if f.lower().endswith(HDR_EXT)]
  if( len(headers)<len(inp.files) and log is None ):
    inp.files = [f for f in inp.files if f not in headers]
  drop_included(inp)
  home = uvm_library(inp, args.uvm_home)
  for item in inp.missing:
    print("rtlsch: warning: not readable: "+item, file=sys.stderr)
  if( not inp.files ):
    print("rtlsch: error: no readable RTL file.", file=sys.stderr)
    if( log is not None ):
      print("  An xrun log lists files and design units but holds no connections, so the RTL itself is needed.", file=sys.stderr)
      print("  Give the RTL directory as well, or use --log-cwd / --path-map OLD=NEW.", file=sys.stderr)
    return 2
  drv, comp, root = elaborate(inp, args)
  tops = list(root.topInstances)
  if( not tops ):
    print("rtlsch: error: no top module found; use --top", file=sys.stderr)
    return 2
  ext = Extractor(comp, drv.sourceManager, args.blackbox)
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
  roots = []
  if( bench is not None ):
    bench.tops = top_keys
    bench.carry()
    bench.find_dut()
    roots = bench.roots()
  for item in args.upf+args.sdc:
    if( not os.path.isfile(item) ):
      par.error("not readable: "+item)
  upf = gather(args.upf or [p for p in inp.upf if os.path.isfile(p)], base, remap)
  sdc = gather(args.sdc, base, remap)
  skipped = ext.walk_states(control_names(upf))
  for pkg in comp.getPackages():
    if( pkg.name!="std" and pkg.name not in uvm.LIBRARY ):
      ext.file(pkg.location)
  diag = diagnostics(drv, comp)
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
  design = {
    "fmt": "rtlsch-1"
   ,"tops": [[uvm.ROOT, ids[roots[0]]]] if roots else [[n, ids[k]] for n, k in top_keys]
   ,"mods": {ids[k]: v for k, v in ext.mods.items()}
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
  for msg in diag["msgs"][:10]:
    print("  "+msg)
  if( design["meta"]["unknown"] ):
    print("  no source (drawn as blackbox): "+", ".join(design["meta"]["unknown"]))
  if( log is not None and "Modules" in log["summary"] ):
    ref = log["summary"]["Modules"][0]
    print("  xrun log: Modules %d instances, this tool: %d (%s)" % (ref, resolved, "match" if ref==resolved else "differs"))
  return 0


if( __name__=="__main__" ):
  sys.exit(main())
