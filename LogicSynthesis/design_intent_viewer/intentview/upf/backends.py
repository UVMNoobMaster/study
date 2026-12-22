"""UPF evaluation back-ends.

A UPF file is a Tcl script.  Every back-end runs the script and returns the
same flat list of ``UpfRecord`` objects (one per UPF command, plus PUSH/POP
records for ``load_upf -scope``).  The records are then turned into the power
intent model by :mod:`intentview.upf.builder`, so scope handling is identical
whichever Tcl engine was used.

Back-ends (``auto`` tries them in this order):

* ``tkinter`` : real Tcl inside the Python process (needs the tkinter module)
* ``tclsh``   : real Tcl via a ``tclsh`` sub-process (common on EDA servers)
* ``mini``    : the built-in pure-Python Tcl subset (:mod:`intentview.upf.minitcl`)
"""

import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field

from .minitcl import MiniTcl, TclError, TclExit, TclReturn
from .tcllist import join_tcl_list, split_tcl_list

RECORD_SEP = '\x1e'

KNOWN_UPF_COMMANDS = sorted(set('''
add_domain_elements add_parameter add_port_state add_power_state add_pst_state
add_state_transition add_supply_state apply_power_model associate_supply_set
begin_power_model bind_checker connect_logic_net connect_supply_net connect_supply_set
create_composite_domain create_hdl2upf_vct create_logic_net create_logic_port
create_power_domain create_power_state_group create_power_switch create_pst
create_supply_net create_supply_port create_supply_set create_upf2hdl_vct
define_always_on_cell define_diode_clamp define_isolation_cell define_level_shifter_cell
define_power_model define_power_switch_cell define_retention_cell describe_state_transition
end_power_model find_objects load_simstate_behavior load_upf_protected
map_isolation_cell map_level_shifter_cell map_power_switch map_repeater_cell
map_retention_cell merge_power_domains name_format
query_cell_instances query_cell_mapped query_composite_domain query_isolation
query_level_shifter query_port_state query_power_domain query_power_switch query_pst
query_pst_state query_retention query_supply_net query_supply_port query_supply_set query_upf
save_upf set_correlated set_design_attributes set_design_top set_domain_supply_net
set_equivalent set_isolation set_isolation_control set_level_shifter
set_partial_on_translation set_pin_related_supply set_port_attributes set_power_switch
set_repeater set_retention set_retention_control set_retention_elements set_scope
set_simstate_behavior set_variation upf_version use_interface_cell
sim_assertion_control sim_corruption_control sim_replay_control
'''.split()))


@dataclass
class UpfRecord:
  """One evaluated UPF-level event.

  kind : CMD | UNKNOWN | PUSH | POP | ERROR | PUTS | VARS
  name : command name (CMD/UNKNOWN), scope (PUSH/POP), origin (ERROR/PUTS)
  VARS : args = name, value, name, value ... of the global scalar variables
         at the end of the evaluation (to explain which if-branch was taken)
  """
  kind: str
  name: str
  file: str
  line: int
  args: list = field(default_factory=list)


#------------------------------------------------------------------------------
# Tcl prelude shared by the tkinter and tclsh back-ends
#------------------------------------------------------------------------------
TCL_PRELUDE = r'''
namespace eval ::upfview {
  variable records {}
  variable search_path {}
}
proc ::upfview::emit {kind name fr argv} {
  set f ""
  set l 0
  if {[dict exists $fr file]} { set f [dict get $fr file] }
  if {[dict exists $fr line]} { set l [dict get $fr line] }
  if {$f eq ""} { set f [info script] }
  lappend ::upfview::records [concat [list $kind $name $f $l] $argv]
}
proc ::upfview::globals {} {
  set skip {env tcl_platform tcl_library tcl_version tcl_patchLevel tcl_pkgPath tcl_interactive auto_path
            auto_index argv argv0 argc errorInfo errorCode tcl_rcFileName tk_library tk_version tk_patchLevel}
  set out {}
  foreach v [lsort [info globals]] {
    if {[lsearch -exact $skip $v] >= 0} { continue }
    if {[string match upfview* $v]} { continue }
    if {[array exists ::$v] || ![info exists ::$v]} { continue }
    lappend out $v [set ::$v]
  }
  return $out
}
proc ::upfview::dump {} {
  set out ""
  foreach r $::upfview::records { append out $r "\x1e" }
  return $out
}
proc ::upfview::resolve {f} {
  if {[file pathtype $f] ne "relative"} { return $f }
  set here [info script]
  if {$here ne ""} {
    set cand [file join [file dirname $here] $f]
    if {[file exists $cand]} { return [file normalize $cand] }
  }
  if {[file exists $f]} { return [file normalize $f] }
  foreach d $::upfview::search_path {
    set cand [file join $d $f]
    if {[file exists $cand]} { return [file normalize $cand] }
  }
  return $f
}
foreach ::upfview::c $::upfview::upf_cmds {
  proc ::$::upfview::c {args} "::upfview::emit CMD $::upfview::c \[info frame -1\] \$args; return {}"
}
rename ::source ::upfview::tcl_source
proc ::source {args} {
  set p [::upfview::resolve [lindex $args end]]
  return [uplevel 1 [list ::upfview::tcl_source {*}[lrange $args 0 end-1] $p]]
}
proc ::load_upf {args} {
  set fr [info frame -1]
  set scopes {}
  set rest {}
  for {set i 0} {$i < [llength $args]} {incr i} {
    set a [lindex $args $i]
    if {$a eq "-scope"} { incr i; set scopes [lindex $args $i]; continue }
    if {$a eq "-version" || $a eq "-parameters"} { incr i; continue }
    if {$a eq "-hide_globals"} { continue }
    lappend rest $a
  }
  if {[llength $scopes] == 0} { set scopes [list {}] }
  set f [lindex $rest 0]
  set p [::upfview::resolve $f]
  ::upfview::emit CMD load_upf $fr $args
  foreach sc $scopes {
    ::upfview::emit PUSH $sc $fr [list $p]
    if {[file exists $p]} {
      set rc [catch {uplevel #0 [list ::upfview::tcl_source $p]} msg opts]
      if {$rc == 1} { ::upfview::emit ERROR load_upf $fr [list $msg [dict get $opts -errorinfo]] }
    } else {
      ::upfview::emit ERROR load_upf $fr [list "UPF file not found: $f"]
    }
    ::upfview::emit POP $sc $fr {}
  }
  return ""
}
rename ::puts ::upfview::tcl_puts
proc ::puts {args} {
  if {[lindex $args 0] eq "-nonewline"} { set args [lrange $args 1 end] }
  if {[llength $args] == 2} {
    set ch [lindex $args 0]
    if {$ch ne "stdout" && $ch ne "stderr"} {
      return [::upfview::tcl_puts $ch [lindex $args 1]]
    }
  }
  ::upfview::emit PUTS puts [info frame -1] [list [lindex $args end]]
  return ""
}
proc ::exit {args} { error "exit called from UPF" }
rename ::unknown ::upfview::tcl_unknown
proc ::unknown {args} {
  set rc [catch {uplevel 1 [list ::upfview::tcl_unknown {*}$args]} res opts]
  if {$rc == 0} { return $res }
  if {[string match "invalid command name*" $res]} {
    ::upfview::emit UNKNOWN [lindex $args 0] [info frame -1] [lrange $args 1 end]
    return ""
  }
  return -options $opts $res
}
'''


def _driver_script( top_file, search_path, variables ):
  lines = ['set ::upfview::search_path %s' % _tcl_quote_list(search_path)]
  for key, value in (variables or {}).items():
    lines.append('set %s %s' % (key, join_tcl_list([value])))
  lines.append('set ::upfview::rc [catch {::upfview::tcl_source %s} ::upfview::msg ::upfview::opts]'
               % join_tcl_list([top_file]))
  lines.append('if {$::upfview::rc == 1} { ::upfview::emit ERROR source [dict create file %s line 0] '
               '[list $::upfview::msg [dict get $::upfview::opts -errorinfo]] }' % join_tcl_list([top_file]))
  lines.append('::upfview::emit VARS globals [dict create file {} line 0] [::upfview::globals]')
  return '\n'.join(lines) + '\n'


def _tcl_quote_list( items ):
  return '[list %s]' % join_tcl_list(list(items))


def _parse_dump( data ):
  records = []
  for chunk in data.split(RECORD_SEP):
    if( not chunk.strip() ):
      continue
    items = split_tcl_list(chunk)
    if( len(items)<4 ):
      continue
    try:
      line = int(items[3])
    except ValueError:
      line = 0
    records.append(UpfRecord(items[0], items[1], items[2], line, items[4:]))
  return records


def _prelude_with_cmds():
  return 'namespace eval ::upfview { variable upf_cmds %s }\n' % _tcl_quote_list(KNOWN_UPF_COMMANDS) + TCL_PRELUDE


#------------------------------------------------------------------------------
# back-ends
#------------------------------------------------------------------------------
def tkinter_available():
  try:
    import tkinter  # noqa: F401
    return True
  except ImportError:
    return False


def find_tclsh():
  for name in ('tclsh', 'tclsh8.6', 'tclsh9.0', 'tclsh8.5'):
    path = shutil.which(name)
    if( path ):
      return path
  return None


def run_tkinter( top_file, search_path, variables ):
  import tkinter
  interp = tkinter.Tcl()
  interp.eval(_prelude_with_cmds())
  interp.eval(_driver_script(top_file, search_path, variables))
  data = interp.eval('::upfview::dump')
  return _parse_dump(data)


def run_tclsh( top_file, search_path, variables, tclsh=None ):
  tclsh = tclsh or find_tclsh()
  if( tclsh is None ):
    raise RuntimeError('tclsh not found')
  script = _prelude_with_cmds() + _driver_script(top_file, search_path, variables)
  script += 'fconfigure stdout -translation lf -encoding utf-8\n'
  script += '::upfview::tcl_puts -nonewline stdout [::upfview::dump]\n'
  fd, tmp = tempfile.mkstemp(suffix='.tcl', prefix='upfview_')
  try:
    with os.fdopen(fd, 'w', encoding='utf-8') as fh:
      fh.write(script)
    proc = subprocess.run([tclsh, tmp], stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=300)
  finally:
    os.unlink(tmp)
  if( proc.returncode!=0 ):
    raise RuntimeError('tclsh failed: %s' % proc.stderr.decode('utf-8', 'replace'))
  return _parse_dump(proc.stdout.decode('utf-8', 'replace'))


def run_mini( top_file, search_path, variables ):
  records = []

  def resolve( path, current ):
    if( os.path.isabs(path) ):
      return path
    if( current ):
      cand = os.path.join(os.path.dirname(current), path)
      if( os.path.exists(cand) ):
        return os.path.normpath(os.path.abspath(cand))
    if( os.path.exists(path) ):
      return os.path.normpath(os.path.abspath(path))
    for d in search_path:
      cand = os.path.join(d, path)
      if( os.path.exists(cand) ):
        return os.path.normpath(os.path.abspath(cand))
    return path

  interp = None

  def load_upf( args, file, line ):
    scopes = ['']
    rest = []
    i = 0
    while( i<len(args) ):
      a = args[i]
      if( a=='-scope' ):
        i += 1
        scopes = split_tcl_list(args[i]) or ['']
      elif( a in ('-version', '-parameters') ):
        i += 1
      elif( a!='-hide_globals' ):
        rest.append(a)
      i += 1
    target = rest[0] if rest else ''
    path = resolve(target, interp.current_script)
    records.append(UpfRecord('CMD', 'load_upf', file, line, list(args)))
    for sc in scopes:
      records.append(UpfRecord('PUSH', sc, file, line, [path]))
      if( os.path.isfile(path) ):
        try:
          interp.eval_file(path)
        except TclError as exc:
          records.append(UpfRecord('ERROR', 'load_upf', file, line, [str(exc), '']))
      else:
        records.append(UpfRecord('ERROR', 'load_upf', file, line, ['UPF file not found: %s' % target, '']))
      records.append(UpfRecord('POP', sc, file, line, []))
    return ''

  def hook( name, args, file, line ):
    if( name=='load_upf' ):
      return load_upf(args, file, line)
    if( name in KNOWN_UPF_COMMANDS ):
      records.append(UpfRecord('CMD', name, file, line, list(args)))
      return ''
    records.append(UpfRecord('UNKNOWN', name, file, line, list(args)))
    return ''

  def puts( text ):
    records.append(UpfRecord('PUTS', 'puts', interp.current_frame_file, interp.cur_line, [text.rstrip('\n')]))

  interp = MiniTcl(command_hook=hook, puts_hook=puts, path_resolver=resolve)
  for key, value in (variables or {}).items():
    interp.set_var(key, str(value))
  try:
    interp.eval_file(top_file)
  except (TclExit, TclReturn):
    pass
  except TclError as exc:
    records.append(UpfRecord('ERROR', 'source', top_file, interp.cur_line, [str(exc), '']))
  pairs = []
  for key in sorted(interp.global_frame.vars):
    value = interp.global_frame.vars[key]
    if( key in ('env', 'tcl_version', 'tcl_platform') or isinstance(value, dict) ):
      continue
    pairs.extend([key, str(value)])
  records.append(UpfRecord('VARS', 'globals', '', 0, pairs))
  return records


def evaluate_upf( top_file, backend='auto', search_path=None, variables=None ):
  """Evaluate a UPF file; returns (records, backend_name)."""
  search_path = list(search_path or [])
  top_file = os.path.abspath(top_file)
  order = [backend] if backend!='auto' else ['tkinter', 'tclsh', 'mini']
  last_error = None
  for name in order:
    try:
      if( name=='tkinter' ):
        if( not tkinter_available() ):
          continue
        return run_tkinter(top_file, search_path, variables), 'tkinter'
      if( name=='tclsh' ):
        if( find_tclsh() is None ):
          continue
        return run_tclsh(top_file, search_path, variables), 'tclsh'
      if( name=='mini' ):
        return run_mini(top_file, search_path, variables), 'mini'
    except Exception as exc:  # fall back to the next engine
      last_error = exc
      if( backend!='auto' ):
        raise
  raise RuntimeError('no UPF back-end could evaluate %s: %s' % (top_file, last_error))
