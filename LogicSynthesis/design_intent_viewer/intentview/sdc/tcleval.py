"""SDC evaluation with object queries against the RTL.

SDC is Tcl.  The constraint commands are recorded (with the file and line that
``info frame`` reports, like the UPF back-ends), and the object queries
(``get_ports``, ``get_pins``, ``get_cells``, ``get_nets``, ``get_clocks``,
``all_inputs`` ...) and collection commands (``foreach_in_collection``,
``sizeof_collection``, ``remove_from_collection`` ...) really run, against the
object tables built from the RTL, so scripts that compute with them work.

Back-ends: ``tkinter`` / ``tclsh`` (real Tcl, queries implemented in the Tcl
prelude below) and ``mini`` (the pure Python Tcl subset, queries implemented in
Python by :class:`intentview.sdc.objects.ObjectDB`).  Both follow the same
matching rules; the tests compare them.
"""

import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field

from ..upf.minitcl import MiniTcl, TclBreak, TclContinue, TclError, TclExit, TclReturn
from ..upf.tcllist import join_tcl_list, split_tcl_list
from .objects import ObjectDB, parse_object_list, tag, untag, pat2re

RECORD_SEP = '\x1e'
# natural bus naming: din[3], din[7:4], din[*] written without braces (Vivado / Quartus read them as bus bits)
BUS_INDEX_RE = re.compile(r'^(\d+|\*|\d+:\d+)$')

SDC_COMMANDS = sorted(set('''
create_clock create_generated_clock remove_clock remove_generated_clock
set_clock_groups set_clock_uncertainty set_clock_latency set_clock_transition set_propagated_clock
set_clock_sense set_sense set_clock_gating_check set_ideal_latency set_ideal_network set_ideal_transition
set_input_delay set_output_delay set_false_path set_multicycle_path set_max_delay set_min_delay
set_case_analysis set_disable_timing set_max_time_borrow set_data_check set_min_pulse_width
set_load set_driving_cell set_drive set_input_transition set_fanout_load set_port_fanout_number
set_max_transition set_max_capacitance set_min_capacitance set_max_fanout set_max_area
set_max_dynamic_power set_max_leakage_power set_operating_conditions set_wire_load_model
set_wire_load_mode set_wire_load_min_block_size set_wire_load_selection_group set_resistance
set_timing_derate set_logic_dc set_logic_one set_logic_zero set_units set_hierarchy_separator
set_voltage set_level_shifter_strategy set_level_shifter_threshold create_voltage_area
set_dont_touch set_dont_touch_network set_dont_use group_path set_clock_exclusivity
set_min_porosity set_rtl_load set_annotated_delay set_annotated_check set_annotated_transition
reset_path set_ideal_net set_input_delay_mode set_design_rule set_max_net_length set_disable_clock_gating_check
'''.split()))

QUERY_COMMANDS = ('get_ports', 'get_pins', 'get_cells', 'get_nets', 'get_clocks', 'get_generated_clocks',
                  'get_lib_cells', 'get_lib_pins', 'get_libs', 'all_inputs', 'all_outputs', 'all_clocks',
                  'all_registers', 'all_fanin', 'all_fanout', 'current_design', 'current_instance',
                  'get_designs')
COLLECTION_COMMANDS = ('foreach_in_collection', 'sizeof_collection', 'get_object_name', 'add_to_collection',
                       'remove_from_collection', 'filter_collection', 'index_collection', 'copy_collection',
                       'append_to_collection', 'sort_collection', 'query_objects', 'get_attribute', 'get_property')


@dataclass
class SdcRecord:
  """kind : CMD | UNKNOWN | BUSIDX | QUERY | ERROR | PUTS | VARS | SCOPE

  BUSIDX: an unbraced bus index such as din[3] (Tcl runs "3" as a command); name = the index.
  """
  kind: str
  name: str
  file: str
  line: int
  scope: str = ''
  args: list = field(default_factory=list)


#------------------------------------------------------------------------------
# Tcl prelude (tkinter / tclsh)
#------------------------------------------------------------------------------
TCL_PRELUDE = r'''
namespace eval ::sdcview {
  variable records {}
  variable search_path {}
  variable scope ""
  variable clocks {}
  array set clk_src {}
  array set clk_attr {}
  array set names {}
}
proc ::sdcview::emit {kind name fr argv} {
  set f ""
  set l 0
  if {[dict exists $fr file]} { set f [dict get $fr file] }
  if {[dict exists $fr line]} { set l [dict get $fr line] }
  if {$f eq ""} { set f [info script] }
  lappend ::sdcview::records [concat [list $kind $name $f $l $::sdcview::scope] $argv]
}
proc ::sdcview::globals {} {
  set skip {env tcl_platform tcl_library tcl_version tcl_patchLevel tcl_pkgPath tcl_interactive auto_path
            auto_index argv argv0 argc errorInfo errorCode tcl_rcFileName tk_library tk_version tk_patchLevel}
  set out {}
  foreach v [lsort [info globals]] {
    if {[lsearch -exact $skip $v] >= 0} { continue }
    if {[array exists ::$v] || ![info exists ::$v]} { continue }
    set val [set ::$v]
    if {[string length $val] > 400} { set val "[string range $val 0 396]..." }
    lappend out $v $val
  }
  return $out
}
proc ::sdcview::dump {} {
  set out ""
  foreach r $::sdcview::records { append out $r "\x1e" }
  return $out
}
proc ::sdcview::resolve {f} {
  if {[file pathtype $f] ne "relative"} { return $f }
  set here [info script]
  if {$here ne ""} {
    set cand [file join [file dirname $here] $f]
    if {[file exists $cand]} { return [file normalize $cand] }
  }
  if {[file exists $f]} { return [file normalize $f] }
  foreach d $::sdcview::search_path {
    set cand [file join $d $f]
    if {[file exists $cand]} { return [file normalize $cand] }
  }
  return $f
}
proc ::sdcview::flatten {lst} {
  set out {}
  foreach w $lst {
    set w [string trim $w]
    if {$w eq ""} { continue }
    if {[regexp {\s} $w]} {
      foreach x [::sdcview::flatten $w] { lappend out $x }
    } else {
      lappend out $w
    }
  }
  return $out
}
proc ::sdcview::split_tag {o} {
  set i [string first : $o]
  if {$i > 0} {
    set k [string range $o 0 [expr {$i - 1}]]
    if {$k in {port pin cell net clock lib_cell design}} {
      return [list $k [string range $o [expr {$i + 1}] end]]
    }
  }
  return [list {} $o]
}
proc ::sdcview::name_of {o} {
  return [lindex [::sdcview::split_tag $o] 1]
}
proc ::sdcview::esc {s} {
  set out ""
  foreach c [split $s ""] {
    if {[string is alnum -strict $c] || $c eq "_"} { append out $c } else { append out "\\$c" }
  }
  return $out
}
proc ::sdcview::pat2re {pat hier regexp prefix} {
  if {$regexp} {
    set core $pat
  } else {
    set core ""
    foreach c [split $pat ""] {
      if {$c eq "*"} {
        append core {[^/]*}
      } elseif {$c eq "?"} {
        append core {[^/]}
      } else {
        append core [::sdcview::esc $c]
      }
    }
  }
  set re "^[::sdcview::esc $prefix]"
  if {$hier} { append re {(?:[^/]+/)*} }
  append re $core {$}
  return $re
}
proc ::sdcview::anyglob2re {pat} {
  set core ""
  foreach c [split $pat ""] {
    if {$c eq "*"} {
      append core {.*}
    } elseif {$c eq "?"} {
      append core {.}
    } else {
      append core [::sdcview::esc $c]
    }
  }
  return "^$core\$"
}
proc ::sdcview::info_of {kind name} {
  set arr ::sdcview::attr_$kind
  if {[info exists ${arr}($name)]} { return [set ${arr}($name)] }
  if {[regexp {^(.*)\[(\d+)\]$} $name -> base bit] && [info exists ${arr}($base)]} { return [set ${arr}($base)] }
  return {}
}
proc ::sdcview::bits {kind name sel} {
  lassign [set ::sdcview::attr_${kind}($name)] w msb lsb
  set lo [expr {min($msb, $lsb)}]
  set hi [expr {max($msb, $lsb)}]
  set sel [string trim $sel]
  if {$sel eq "*"} {
    if {$w > 1} { return [list $name] }
    return {}
  }
  if {[regexp {^(\d+)\s*:\s*(\d+)$} $sel -> a b]} {
    set a [scan $a %d]
    set b [scan $b %d]
    if {$w <= 1} { return {} }
    if {[expr {min($a, $b)}] == $lo && [expr {max($a, $b)}] == $hi} { return [list $name] }
    set out {}
    set i0 [expr {max(min($a, $b), $lo)}]
    set i1 [expr {min(max($a, $b), $hi)}]
    for {set i $i0} {$i <= $i1} {incr i} { lappend out "$name\[$i\]" }
    return $out
  }
  if {[regexp {^\d+$} $sel]} {
    set i [scan $sel %d]
    if {$w > 1 && $i >= $lo && $i <= $hi} { return [list "$name\[$i\]"] }
    return {}
  }
  if {$w <= 1} { return {} }
  set re [::sdcview::pat2re $sel 0 0 ""]
  set out {}
  for {set i $lo} {$i <= $hi} {incr i} {
    if {[regexp $re $i]} { lappend out "$name\[$i\]" }
  }
  return $out
}
proc ::sdcview::match {kind pattern hier regexp nocase} {
  set pat $pattern
  set sel ""
  set has_sel 0
  if {!$regexp} {
    if {$kind in {port pin net cell} && [regexp {^(.*)\[([^\[\]]*)\]$} $pat -> b s]} {
      set pat $b
      set sel $s
      set has_sel 1
    }
    regsub -all {\[[^\[\]]*\]/} $pat {/} pat
  }
  set prefix ""
  if {$::sdcview::scope ne "" && $kind ne "port"} { set prefix "$::sdcview::scope/" }
  set re [::sdcview::pat2re $pat [expr {$hier && !$regexp}] $regexp $prefix]
  if {![info exists ::sdcview::names($kind)]} { return {} }
  if {$nocase} {
    set hits [lsearch -all -inline -regexp -nocase $::sdcview::names($kind) $re]
  } else {
    set hits [lsearch -all -inline -regexp $::sdcview::names($kind) $re]
  }
  if {!$has_sel} { return $hits }
  set out {}
  foreach h $hits {
    foreach x [::sdcview::bits $kind $h $sel] { lappend out $x }
  }
  return $out
}
proc ::sdcview::attr_of {o attr} {
  lassign [::sdcview::split_tag $o] kind name
  set leaf [lindex [split $name /] end]
  if {$kind eq "clock"} {
    switch -- $attr {
      name - full_name { return $name }
      object_class { return clock }
      period {
        if {[info exists ::sdcview::clk_attr($name)]} { return [lindex $::sdcview::clk_attr($name) 0] }
        return ""
      }
      is_generated {
        if {[info exists ::sdcview::clk_attr($name)] && [lindex $::sdcview::clk_attr($name) 1]} { return true }
        return false
      }
      sources {
        if {[info exists ::sdcview::clk_src($name)]} { return $::sdcview::clk_src($name) }
        return ""
      }
    }
    return ""
  }
  set a [::sdcview::info_of $kind $name]
  switch -- $attr {
    name {
      if {$kind in {pin cell net}} { return $leaf }
      return $name
    }
    full_name { return $name }
    object_class { return $kind }
    direction - pin_direction - port_direction { return [lindex $a 3] }
    ref_name { return [lindex $a 4] }
    is_hierarchical {
      if {[lindex $a 5] eq "1"} { return true }
      return false
    }
    is_sequential - is_register {
      if {[lindex $a 4] eq "REG"} { return true }
      return false
    }
    is_clock_pin {
      if {[lindex $a 6] eq "clock"} { return true }
      return false
    }
    is_data_pin {
      if {[lindex $a 6] eq "data"} { return true }
      return false
    }
    width - bus_width {
      if {[llength $a]} { return [lindex $a 0] }
      return 1
    }
  }
  return ""
}
proc ::sdcview::fcmp {have op val} {
  switch -- $op {
    == { return [expr {$have eq $val}] }
    != { return [expr {$have ne $val}] }
    =~ { return [regexp [::sdcview::anyglob2re $val] $have] }
    !~ { return [expr {![regexp [::sdcview::anyglob2re $val] $have]}] }
  }
  if {![string is double -strict $have] || ![string is double -strict $val]} { return 0 }
  switch -- $op {
    < { return [expr {$have < $val}] }
    > { return [expr {$have > $val}] }
    <= { return [expr {$have <= $val}] }
    >= { return [expr {$have >= $val}] }
  }
  return 0
}
proc ::sdcview::filter_ok {o e} {
  set out ""
  set rest $e
  set re {([A-Za-z_][A-Za-z0-9_]*)\s*(==|!=|=~|!~|<=|>=|<|>)\s*("[^"]*"|[^\s&|()]+)}
  while {[regexp -indices $re $rest all a op v]} {
    append out [string range $rest 0 [expr {[lindex $all 0] - 1}]]
    set an [string range $rest {*}$a]
    set opn [string range $rest {*}$op]
    set vn [string range $rest {*}$v]
    if {[string index $vn 0] eq "\""} { set vn [string range $vn 1 end-1] }
    append out " [::sdcview::fcmp [::sdcview::attr_of $o $an] $opn $vn] "
    set rest [string range $rest [expr {[lindex $all 1] + 1}] end]
  }
  append out $rest
  if {[string trim $out] eq ""} { return 1 }
  if {[catch {expr $out} r]} { return 0 }
  if {$r} { return 1 }
  return 0
}
proc ::sdcview::opts {argv} {
  set o [dict create hier 0 regexp 0 nocase 0 quiet 0 filter "" of {} has_of 0 pats {} rest {}]
  for {set i 0} {$i < [llength $argv]} {incr i} {
    set a [lindex $argv $i]
    switch -- $a {
      -hierarchical - -hier - -h { dict set o hier 1 }
      -regexp { dict set o regexp 1 }
      -nocase { dict set o nocase 1 }
      -quiet - -q { dict set o quiet 1 }
      -exact - -leaf - -include_hierarchical - -physical_context - -segments - -top_net_of_hierarchical_group - -verbose { }
      -filter { incr i; dict set o filter [lindex $argv $i] }
      -of_objects - -of { incr i; dict set o of [::sdcview::flatten [lindex $argv $i]]; dict set o has_of 1 }
      default {
        if {[string index $a 0] eq "-" && ![string is double -strict $a]} {
          dict lappend o rest $a
        } else {
          foreach p [::sdcview::flatten $a] { dict lappend o pats $p }
        }
      }
    }
  }
  return $o
}
proc ::sdcview::of_objects {kind objs} {
  set out {}
  foreach item $objs {
    lassign [::sdcview::split_tag $item] k n
    regexp {^(.*)\[\d+\]$} $n -> n
    switch -- $kind {
      pin {
        if {$k eq "cell"} {
          foreach pin $::sdcview::names(pin) {
            if {[info exists ::sdcview::pin_cell($pin)] && $::sdcview::pin_cell($pin) eq $n
                && [lsearch -exact $out $pin] < 0} { lappend out $pin }
          }
        } elseif {$k eq "net" && [info exists ::sdcview::net_pins($n)]} {
          foreach pin $::sdcview::net_pins($n) { if {[lsearch -exact $out $pin] < 0} { lappend out $pin } }
        }
      }
      cell {
        if {$k eq "pin" && [info exists ::sdcview::pin_cell($n)]} {
          set c $::sdcview::pin_cell($n)
          if {[lsearch -exact $out $c] < 0} { lappend out $c }
        }
      }
      net {
        if {$k eq "pin" && [info exists ::sdcview::pin_nets($n)]} {
          foreach x $::sdcview::pin_nets($n) { if {[lsearch -exact $out $x] < 0} { lappend out $x } }
        } elseif {$k eq "port" && [lsearch -exact $::sdcview::names(net) $n] >= 0} {
          if {[lsearch -exact $out $n] < 0} { lappend out $n }
        }
      }
      port {
        if {$k eq "net" && [lsearch -exact $::sdcview::names(port) $n] >= 0} {
          if {[lsearch -exact $out $n] < 0} { lappend out $n }
        }
      }
    }
  }
  return $out
}
proc ::sdcview::query {cmd kind argv fr} {
  set o [::sdcview::opts $argv]
  set items {}
  set unmatched {}
  set pats [dict get $o pats]
  if {$::sdcview::unchecked} {
    foreach p $pats { lappend items "$kind:$p" }
  } elseif {[dict get $o has_of]} {
    foreach n [::sdcview::of_objects $kind [dict get $o of]] { lappend items "$kind:$n" }
  } elseif {[llength $pats] == 0} {
    if {$kind eq "port"} {
      foreach n $::sdcview::names(port) { lappend items "port:$n" }
    } else {
      set pre ""
      if {$::sdcview::scope ne ""} { set pre "$::sdcview::scope/" }
      foreach n $::sdcview::names($kind) {
        if {$pre ne "" && [string first $pre $n] != 0} { continue }
        set rest [string range $n [string length $pre] end]
        if {[dict get $o hier] || [string first / $rest] < 0} { lappend items "$kind:$n" }
      }
    }
  } else {
    foreach p $pats {
      set hits [::sdcview::match $kind $p [dict get $o hier] [dict get $o regexp] [dict get $o nocase]]
      if {[llength $hits] == 0} { lappend unmatched $p }
      foreach h $hits {
        if {[lsearch -exact $items "$kind:$h"] < 0} { lappend items "$kind:$h" }
      }
    }
  }
  set f [dict get $o filter]
  if {$f ne ""} {
    set keep {}
    foreach it $items { if {[::sdcview::filter_ok $it $f]} { lappend keep $it } }
    set items $keep
  }
  ::sdcview::emit QUERY $cmd $fr [list $kind $pats [llength $items] $unmatched [dict get $o quiet]]
  return $items
}
proc ::sdcview::clock_query {cmd argv fr} {
  set o [::sdcview::opts $argv]
  set items {}
  set unmatched {}
  set pats [dict get $o pats]
  if {[llength $pats] == 0} {
    foreach c $::sdcview::clocks { lappend items "clock:$c" }
  } else {
    foreach p $pats {
      set re [::sdcview::pat2re $p 0 [dict get $o regexp] ""]
      if {[dict get $o nocase]} {
        set hits [lsearch -all -inline -regexp -nocase $::sdcview::clocks $re]
      } else {
        set hits [lsearch -all -inline -regexp $::sdcview::clocks $re]
      }
      if {[llength $hits] == 0} { lappend unmatched $p }
      foreach h $hits { if {[lsearch -exact $items "clock:$h"] < 0} { lappend items "clock:$h" } }
    }
  }
  if {$cmd eq "get_generated_clocks"} {
    set keep {}
    foreach it $items { if {[::sdcview::attr_of $it is_generated] eq "true"} { lappend keep $it } }
    set items $keep
  }
  set f [dict get $o filter]
  if {$f ne ""} {
    set keep {}
    foreach it $items { if {[::sdcview::filter_ok $it $f]} { lappend keep $it } }
    set items $keep
  }
  ::sdcview::emit QUERY $cmd $fr [list clock $pats [llength $items] $unmatched [dict get $o quiet]]
  return $items
}
proc ::get_ports {args} { return [::sdcview::query get_ports port $args [info frame -1]] }
proc ::get_pins {args} { return [::sdcview::query get_pins pin $args [info frame -1]] }
proc ::get_cells {args} { return [::sdcview::query get_cells cell $args [info frame -1]] }
proc ::get_nets {args} { return [::sdcview::query get_nets net $args [info frame -1]] }
proc ::get_clocks {args} { return [::sdcview::clock_query get_clocks $args [info frame -1]] }
proc ::get_generated_clocks {args} { return [::sdcview::clock_query get_generated_clocks $args [info frame -1]] }
proc ::get_lib_cells {args} {
  set o [::sdcview::opts $args]
  set out {}
  foreach p [dict get $o pats] { lappend out "lib_cell:$p" }
  ::sdcview::emit QUERY get_lib_cells [info frame -1] [list lib_cell [dict get $o pats] [llength $out] {} 1]
  return $out
}
proc ::get_lib_pins {args} { return [::get_lib_cells {*}$args] }
proc ::get_libs {args} { return {} }
proc ::get_designs {args} { return [list "design:$::sdcview::top"] }
proc ::current_design {args} {
  if {[llength $args] && [lindex $args 0] ne $::sdcview::top} {
    ::sdcview::emit CMD current_design [info frame -1] $args
  }
  return $::sdcview::top
}
proc ::current_instance {args} {
  set p [lindex $args 0]
  if {[llength $args] == 0 || $p eq "" || $p eq "/"} {
    set ::sdcview::scope ""
  } elseif {$p eq ".."} {
    set i [string last / $::sdcview::scope]
    if {$i < 0} { set ::sdcview::scope "" } else { set ::sdcview::scope [string range $::sdcview::scope 0 [expr {$i - 1}]] }
  } else {
    set p [::sdcview::name_of $p]
    if {$::sdcview::scope ne ""} { set p "$::sdcview::scope/$p" }
    set ::sdcview::scope $p
  }
  ::sdcview::emit SCOPE current_instance [info frame -1] [list $::sdcview::scope]
  return $::sdcview::scope
}
proc ::sdcview::clock_sources {} {
  set out {}
  foreach c $::sdcview::clocks {
    if {[info exists ::sdcview::clk_src($c)]} {
      foreach s $::sdcview::clk_src($c) { lappend out [::sdcview::name_of $s] }
    }
  }
  return $out
}
proc ::all_inputs {args} {
  set o [::sdcview::opts $args]
  set no_clocks [expr {[lsearch -exact [dict get $o rest] -no_clocks] >= 0}]
  set srcs [::sdcview::clock_sources]
  set out {}
  foreach n $::sdcview::names(port) {
    set d [lindex $::sdcview::attr_port($n) 3]
    if {$d eq "out"} { continue }
    if {$no_clocks && [lsearch -exact $srcs $n] >= 0} { continue }
    lappend out "port:$n"
  }
  ::sdcview::emit QUERY all_inputs [info frame -1] [list port {} [llength $out] {} 1]
  return $out
}
proc ::all_outputs {args} {
  set out {}
  foreach n $::sdcview::names(port) {
    set d [lindex $::sdcview::attr_port($n) 3]
    if {$d eq "out" || $d eq "inout"} { lappend out "port:$n" }
  }
  ::sdcview::emit QUERY all_outputs [info frame -1] [list port {} [llength $out] {} 1]
  return $out
}
proc ::all_clocks {args} {
  set out {}
  foreach c $::sdcview::clocks { lappend out "clock:$c" }
  return $out
}
proc ::all_registers {args} {
  set clocks {}
  set mode cells
  set edge ""
  for {set i 0} {$i < [llength $args]} {incr i} {
    set a [lindex $args $i]
    switch -- $a {
      -clock { incr i; set clocks [::sdcview::flatten [lindex $args $i]] }
      -rise_clock { incr i; set clocks [::sdcview::flatten [lindex $args $i]]; set edge rise }
      -fall_clock { incr i; set clocks [::sdcview::flatten [lindex $args $i]]; set edge fall }
      -cells { set mode cells }
      -data_pins { set mode D }
      -clock_pins { set mode CK }
      -output_pins { set mode Q }
    }
  }
  set srcs {}
  foreach c $clocks {
    set c [::sdcview::name_of $c]
    if {[info exists ::sdcview::clk_src($c)]} {
      foreach s $::sdcview::clk_src($c) { lappend srcs [::sdcview::name_of $s] }
    }
  }
  set out {}
  foreach n $::sdcview::names(cell) {
    if {[lindex $::sdcview::attr_cell($n) 4] ne "REG"} { continue }
    if {[llength $clocks]} {
      set hit 0
      foreach s $srcs {
        if {[lsearch -exact $::sdcview::reg_clock_path($n) $s] >= 0} { set hit 1; break }
      }
      if {!$hit} { continue }
    }
    if {$mode eq "cells"} { lappend out "cell:$n" } else { lappend out "pin:$n/$mode" }
  }
  ::sdcview::emit QUERY all_registers [info frame -1] [list cell {} [llength $out] {} 1]
  return $out
}
proc ::all_fanin {args} {
  ::sdcview::emit UNKNOWN all_fanin [info frame -1] $args
  return {}
}
proc ::all_fanout {args} {
  ::sdcview::emit UNKNOWN all_fanout [info frame -1] $args
  return {}
}
# an alias (not a proc), so that the body keeps its file / line for info frame
interp alias {} ::foreach_in_collection {} ::foreach
proc ::sizeof_collection {coll} { return [llength [::sdcview::flatten $coll]] }
proc ::get_object_name {coll} {
  set out {}
  foreach o [::sdcview::flatten $coll] { lappend out [::sdcview::name_of $o] }
  if {[llength $out] == 1} { return [lindex $out 0] }
  return $out
}
proc ::query_objects {args} {
  set out {}
  foreach o [::sdcview::flatten [lindex $args end]] { lappend out [::sdcview::name_of $o] }
  return $out
}
proc ::add_to_collection {args} {
  set unique [expr {[lsearch -exact $args -unique] >= 0}]
  set rest {}
  foreach a $args { if {$a ne "-unique"} { lappend rest $a } }
  set out [::sdcview::flatten [lindex $rest 0]]
  foreach o [::sdcview::flatten [lindex $rest 1]] {
    if {$unique && [lsearch -exact $out $o] >= 0} { continue }
    lappend out $o
  }
  return $out
}
proc ::append_to_collection {args} {
  set unique [expr {[lsearch -exact $args -unique] >= 0}]
  set rest {}
  foreach a $args { if {$a ne "-unique"} { lappend rest $a } }
  upvar 1 [lindex $rest 0] v
  if {![info exists v]} { set v {} }
  foreach o [::sdcview::flatten [lindex $rest 1]] {
    if {$unique && [lsearch -exact $v $o] >= 0} { continue }
    lappend v $o
  }
  return $v
}
proc ::remove_from_collection {args} {
  set inter [expr {[lsearch -exact $args -intersect] >= 0}]
  set rest {}
  foreach a $args { if {$a ne "-intersect"} { lappend rest $a } }
  set drop [::sdcview::flatten [lindex $rest 1]]
  set out {}
  foreach o [::sdcview::flatten [lindex $rest 0]] {
    set hit [expr {[lsearch -exact $drop $o] >= 0}]
    if {$hit == $inter} { lappend out $o }
  }
  return $out
}
proc ::filter_collection {args} {
  set rest {}
  foreach a $args { if {$a ne "-regexp" && $a ne "-nocase"} { lappend rest $a } }
  set out {}
  foreach o [::sdcview::flatten [lindex $rest 0]] {
    if {[::sdcview::filter_ok $o [lindex $rest 1]]} { lappend out $o }
  }
  return $out
}
proc ::index_collection {coll i} { return [list [lindex [::sdcview::flatten $coll] $i]] }
proc ::copy_collection {coll} { return [::sdcview::flatten $coll] }
proc ::sort_collection {args} {
  set rest {}
  foreach a $args { if {[string index $a 0] ne "-"} { lappend rest $a } }
  return [lsort -dictionary [::sdcview::flatten [lindex $rest 0]]]
}
proc ::get_attribute {args} {
  set rest {}
  foreach a $args { if {$a ne "-quiet" && $a ne "-class"} { lappend rest $a } }
  set out {}
  foreach o [::sdcview::flatten [lindex $rest 0]] { lappend out [::sdcview::attr_of $o [lindex $rest 1]] }
  if {[llength $out] == 1} { return [lindex $out 0] }
  return $out
}
proc ::get_property {args} { return [::get_attribute {*}$args] }
proc ::sdcview::reg_clock {argv gen} {
  set name ""
  set period ""
  set srcs {}
  for {set i 0} {$i < [llength $argv]} {incr i} {
    set a [lindex $argv $i]
    switch -- $a {
      -name { incr i; set name [lindex $argv $i] }
      -period { incr i; set period [lindex $argv $i] }
      -waveform - -source - -master_clock - -divide_by - -multiply_by - -duty_cycle - -edges - -edge_shift -
      -comment - -pll_output - -pll_feedback { incr i }
      -add - -invert - -combinational - -preinvert - -quiet - -verbose { }
      default { foreach x [::sdcview::flatten $a] { lappend srcs $x } }
    }
  }
  if {$name eq "" && [llength $srcs]} { set name [::sdcview::name_of [lindex $srcs 0]] }
  if {$name eq ""} { return }
  if {[lsearch -exact $::sdcview::clocks $name] < 0} { lappend ::sdcview::clocks $name }
  set ::sdcview::clk_src($name) $srcs
  set ::sdcview::clk_attr($name) [list $period $gen]
}
foreach ::sdcview::c $::sdcview::sdc_cmds {
  proc ::$::sdcview::c {args} "::sdcview::emit CMD $::sdcview::c \[info frame -1\] \$args; return {}"
}
proc ::create_clock {args} {
  ::sdcview::emit CMD create_clock [info frame -1] $args
  ::sdcview::reg_clock $args 0
  return {}
}
proc ::create_generated_clock {args} {
  ::sdcview::emit CMD create_generated_clock [info frame -1] $args
  ::sdcview::reg_clock $args 1
  return {}
}
rename ::source ::sdcview::tcl_source
proc ::source {args} {
  set p [::sdcview::resolve [lindex $args end]]
  return [uplevel 1 [list ::sdcview::tcl_source {*}[lrange $args 0 end-1] $p]]
}
rename ::puts ::sdcview::tcl_puts
proc ::puts {args} {
  if {[lindex $args 0] eq "-nonewline"} { set args [lrange $args 1 end] }
  if {[llength $args] == 2} {
    set ch [lindex $args 0]
    if {$ch ne "stdout" && $ch ne "stderr"} {
      return [::sdcview::tcl_puts $ch [lindex $args 1]]
    }
  }
  ::sdcview::emit PUTS puts [info frame -1] [list [lindex $args end]]
  return ""
}
proc ::exit {args} { error "exit called from SDC" }
rename ::unknown ::sdcview::tcl_unknown
proc ::unknown {args} {
  set rc [catch {uplevel 1 [list ::sdcview::tcl_unknown {*}$args]} res opts]
  if {$rc == 0} { return $res }
  if {[string match "invalid command name*" $res]} {
    if {[llength $args] == 1 && [regexp {^([0-9]+|\*|[0-9]+:[0-9]+)$} [lindex $args 0]]} {
      ::sdcview::emit BUSIDX [lindex $args 0] [info frame -1] {}
      return "\[[lindex $args 0]\]"
    }
    ::sdcview::emit UNKNOWN [lindex $args 0] [info frame -1] [lrange $args 1 end]
    return ""
  }
  return -options $opts $res
}
'''


def _driver_script( files, search_path, variables ):
  lines = ['set ::sdcview::search_path %s' % _tcl_quote_list(search_path)]
  for key, value in (variables or {}).items():
    lines.append('set %s %s' % (key, join_tcl_list([value])))
  for f in files:
    q = join_tcl_list([f])
    lines.append('set ::sdcview::scope ""')
    lines.append('set ::sdcview::rc [catch {::sdcview::tcl_source %s} ::sdcview::msg ::sdcview::opts]' % q)
    lines.append('if {$::sdcview::rc == 1} { ::sdcview::emit ERROR source [dict create file %s line 0] '
                 '[list $::sdcview::msg [dict get $::sdcview::opts -errorinfo]] }' % q)
  lines.append('::sdcview::emit VARS globals [dict create file {} line 0] [::sdcview::globals]')
  return '\n'.join(lines) + '\n'


def _tcl_quote_list( items ):
  return '[list %s]' % join_tcl_list(list(items))


def _parse_dump( data ):
  records = []
  for chunk in data.split(RECORD_SEP):
    if( not chunk.strip() ):
      continue
    items = split_tcl_list(chunk)
    if( len(items)<5 ):
      continue
    try:
      line = int(items[3])
    except ValueError:
      line = 0
    records.append(SdcRecord(items[0], items[1], items[2], line, items[4], items[5:]))
  return records


def _prelude( db ):
  head = 'namespace eval ::sdcview { variable sdc_cmds %s }\n' % _tcl_quote_list(
    [c for c in SDC_COMMANDS if c not in ('create_clock', 'create_generated_clock')])
  return head + TCL_PRELUDE + 'namespace eval ::sdcview {}\n' + db.tcl_data()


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


def run_tkinter( files, db, search_path, variables ):
  import tkinter
  interp = tkinter.Tcl()
  interp.eval(_prelude(db))
  interp.eval(_driver_script(files, search_path, variables))
  return _parse_dump(interp.eval('::sdcview::dump'))


def run_tclsh( files, db, search_path, variables, tclsh=None ):
  tclsh = tclsh or find_tclsh()
  if( tclsh is None ):
    raise RuntimeError('tclsh not found')
  script = _prelude(db) + _driver_script(files, search_path, variables)
  script += 'fconfigure stdout -translation lf -encoding utf-8\n'
  script += '::sdcview::tcl_puts -nonewline stdout [::sdcview::dump]\n'
  fd, tmp = tempfile.mkstemp(suffix='.tcl', prefix='sdcview_')
  try:
    with os.fdopen(fd, 'w', encoding='utf-8') as fh:
      fh.write(script)
    proc = subprocess.run([tclsh, tmp], stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=600)
  finally:
    os.unlink(tmp)
  if( proc.returncode!=0 ):
    raise RuntimeError('tclsh failed: %s' % proc.stderr.decode('utf-8', 'replace'))
  return _parse_dump(proc.stdout.decode('utf-8', 'replace'))


#------------------------------------------------------------------------------
# MiniTcl back-end: the same queries in Python
#------------------------------------------------------------------------------
class _MiniSdc:

  def __init__( self, db, search_path ):
    self.db = db
    self.search_path = list(search_path)
    self.records = []
    self.scope = ''
    self.clocks = []
    self.clk_src = {}
    self.clk_attr = {}
    self.interp = MiniTcl(command_hook=self.hook, puts_hook=self.puts, path_resolver=self.resolve)
    for name in QUERY_COMMANDS + COLLECTION_COMMANDS:
      fn = getattr(self, '_q_' + name, None)
      if( fn is not None ):
        self.interp.builtins[name] = fn

  # ----- plumbing ------------------------------------------------------------------------
  def where( self ):
    return self.interp.current_frame_file, self.interp.cur_line

  def emit( self, kind, name, args, file=None, line=None ):
    f, ln = self.where()
    self.records.append(SdcRecord(kind, name, f if file is None else file, ln if line is None else line,
                                  self.scope, list(args)))

  def resolve( self, path, current ):
    if( os.path.isabs(path) ):
      return path
    if( current ):
      cand = os.path.join(os.path.dirname(current), path)
      if( os.path.exists(cand) ):
        return os.path.normpath(os.path.abspath(cand))
    if( os.path.exists(path) ):
      return os.path.normpath(os.path.abspath(path))
    for d in self.search_path:
      cand = os.path.join(d, path)
      if( os.path.exists(cand) ):
        return os.path.normpath(os.path.abspath(cand))
    return path

  def puts( self, text ):
    self.emit('PUTS', 'puts', [text.rstrip('\n')])

  def hook( self, name, args, file, line ):
    if( name in ('create_clock', 'create_generated_clock') ):
      self.records.append(SdcRecord('CMD', name, file, line, self.scope, list(args)))
      self.reg_clock(args, name=='create_generated_clock')
      return ''
    if( name in SDC_COMMANDS ):
      self.records.append(SdcRecord('CMD', name, file, line, self.scope, list(args)))
      return ''
    if( not args and BUS_INDEX_RE.match(name) ):
      self.records.append(SdcRecord('BUSIDX', name, file, line, self.scope, []))
      return '[%s]' % name
    self.records.append(SdcRecord('UNKNOWN', name, file, line, self.scope, list(args)))
    return ''

  def reg_clock( self, args, gen ):
    name = ''
    period = ''
    srcs = []
    i = 0
    with_value = ('-waveform', '-source', '-master_clock', '-divide_by', '-multiply_by', '-duty_cycle', '-edges',
                  '-edge_shift', '-comment', '-pll_output', '-pll_feedback')
    while( i<len(args) ):
      a = args[i]
      if( a=='-name' ):
        i += 1
        name = args[i] if i<len(args) else ''
      elif( a=='-period' ):
        i += 1
        period = args[i] if i<len(args) else ''
      elif( a in with_value ):
        i += 1
      elif( a in ('-add', '-invert', '-combinational', '-preinvert', '-quiet', '-verbose') ):
        pass
      else:
        srcs.extend(parse_object_list(a))
      i += 1
    if( not name and srcs ):
      name = untag(srcs[0])[1]
    if( not name ):
      return
    if( name not in self.clocks ):
      self.clocks.append(name)
    self.clk_src[name] = srcs
    self.clk_attr[name] = {'period': period, 'generated': gen, 'sources': srcs}

  # ----- options ----------------------------------------------------------------------------
  @staticmethod
  def opts( args ):
    o = {'hier': False, 'regexp': False, 'nocase': False, 'quiet': False, 'filter': '', 'of': None, 'pats': [],
         'rest': []}
    args = [str(a) for a in args]
    i = 0
    while( i<len(args) ):
      a = args[i]
      if( a in ('-hierarchical', '-hier', '-h') ):
        o['hier'] = True
      elif( a=='-regexp' ):
        o['regexp'] = True
      elif( a=='-nocase' ):
        o['nocase'] = True
      elif( a in ('-quiet', '-q') ):
        o['quiet'] = True
      elif( a in ('-exact', '-leaf', '-include_hierarchical', '-physical_context', '-segments',
                  '-top_net_of_hierarchical_group', '-verbose') ):
        pass
      elif( a=='-filter' ):
        i += 1
        o['filter'] = args[i] if i<len(args) else ''
      elif( a in ('-of_objects', '-of') ):
        i += 1
        o['of'] = parse_object_list(args[i]) if i<len(args) else []
      elif( a.startswith('-') and not _is_number(a) ):
        o['rest'].append(a)
      else:
        o['pats'].extend(parse_object_list(a))
      i += 1
    return o

  def _query( self, cmd, kind, args ):
    o = self.opts(args)
    items, unmatched = self.db.query(kind, o['pats'], o['hier'], o['regexp'], o['nocase'], self.scope, o['of'],
                                     o['filter'], self.clk_attr)
    self.emit('QUERY', cmd, [kind, join_tcl_list(o['pats']), str(len(items)), join_tcl_list(unmatched),
                             '1' if o['quiet'] else '0'])
    return join_tcl_list(items)

  def _clock_query( self, cmd, args ):
    import re
    o = self.opts(args)
    items = []
    unmatched = []
    if( not o['pats'] ):
      items = [tag('clock', c) for c in self.clocks]
    else:
      for p in o['pats']:
        rx = re.compile(pat2re(p, False, o['regexp']), re.I if o['nocase'] else 0)
        hits = [c for c in self.clocks if rx.match(c)]
        if( not hits ):
          unmatched.append(p)
        for h in hits:
          if( tag('clock', h) not in items ):
            items.append(tag('clock', h))
    if( cmd=='get_generated_clocks' ):
      items = [it for it in items if self.clk_attr.get(untag(it)[1], {}).get('generated')]
    if( o['filter'] ):
      items = [it for it in items if self.db.filter_ok(it, o['filter'], self.clk_attr)]
    self.emit('QUERY', cmd, ['clock', join_tcl_list(o['pats']), str(len(items)), join_tcl_list(unmatched),
                             '1' if o['quiet'] else '0'])
    return join_tcl_list(items)

  # ----- queries ------------------------------------------------------------------------------
  def _q_get_ports( self, args ):
    return self._query('get_ports', 'port', args)

  def _q_get_pins( self, args ):
    return self._query('get_pins', 'pin', args)

  def _q_get_cells( self, args ):
    return self._query('get_cells', 'cell', args)

  def _q_get_nets( self, args ):
    return self._query('get_nets', 'net', args)

  def _q_get_clocks( self, args ):
    return self._clock_query('get_clocks', args)

  def _q_get_generated_clocks( self, args ):
    return self._clock_query('get_generated_clocks', args)

  def _q_get_lib_cells( self, args ):
    o = self.opts(args)
    out = [tag('lib_cell', p) for p in o['pats']]
    self.emit('QUERY', 'get_lib_cells', ['lib_cell', join_tcl_list(o['pats']), str(len(out)), '', '1'])
    return join_tcl_list(out)

  def _q_get_lib_pins( self, args ):
    return self._q_get_lib_cells(args)

  def _q_get_libs( self, args ):
    return ''

  def _q_get_designs( self, args ):
    return join_tcl_list([tag('design', self.db.top)])

  def _q_current_design( self, args ):
    args = [str(a) for a in args]
    if( args and args[0]!=self.db.top ):
      self.emit('CMD', 'current_design', args)
    return self.db.top

  def _q_current_instance( self, args ):
    args = [str(a) for a in args]
    p = args[0] if args else ''
    if( p in ('', '/') ):
      self.scope = ''
    elif( p=='..' ):
      self.scope = self.scope.rsplit('/', 1)[0] if '/' in self.scope else ''
    else:
      p = untag(p)[1]
      self.scope = (self.scope + '/' + p) if self.scope else p
    self.emit('SCOPE', 'current_instance', [self.scope])
    return self.scope

  def _clock_sources( self ):
    out = []
    for c in self.clocks:
      out.extend(untag(s)[1] for s in self.clk_src.get(c, []))
    return out

  def _q_all_inputs( self, args ):
    args = [str(a) for a in args]
    srcs = self._clock_sources() if '-no_clocks' in args else []
    out = [tag('port', n) for n, d in self.db.objs['port'].items() if d.get('direction')!='out' and n not in srcs]
    self.emit('QUERY', 'all_inputs', ['port', '', str(len(out)), '', '1'])
    return join_tcl_list(out)

  def _q_all_outputs( self, args ):
    out = [tag('port', n) for n, d in self.db.objs['port'].items() if d.get('direction') in ('out', 'inout')]
    self.emit('QUERY', 'all_outputs', ['port', '', str(len(out)), '', '1'])
    return join_tcl_list(out)

  def _q_all_clocks( self, args ):
    return join_tcl_list([tag('clock', c) for c in self.clocks])

  def _q_all_registers( self, args ):
    args = [str(a) for a in args]
    clocks = []
    mode = 'cells'
    i = 0
    while( i<len(args) ):
      a = args[i]
      if( a in ('-clock', '-rise_clock', '-fall_clock') ):
        i += 1
        clocks = parse_object_list(args[i]) if i<len(args) else []
      elif( a=='-cells' ):
        mode = 'cells'
      elif( a=='-data_pins' ):
        mode = 'D'
      elif( a=='-clock_pins' ):
        mode = 'CK'
      elif( a=='-output_pins' ):
        mode = 'Q'
      i += 1
    srcs = []
    for c in clocks:
      srcs.extend(untag(s)[1] for s in self.clk_src.get(untag(c)[1], []))
    out = []
    for n, d in self.db.objs['cell'].items():
      if( d.get('ref')!='REG' ):
        continue
      if( clocks and not any(s in self.db.reg_clock_path.get(n, ()) for s in srcs) ):
        continue
      out.append(tag('cell', n) if mode=='cells' else tag('pin', '%s/%s' % (n, mode)))
    self.emit('QUERY', 'all_registers', ['cell', '', str(len(out)), '', '1'])
    return join_tcl_list(out)

  def _q_all_fanin( self, args ):
    self.emit('UNKNOWN', 'all_fanin', [str(a) for a in args])
    return ''

  def _q_all_fanout( self, args ):
    self.emit('UNKNOWN', 'all_fanout', [str(a) for a in args])
    return ''

  # ----- collections ----------------------------------------------------------------------------
  def _q_foreach_in_collection( self, args ):
    if( len(args)!=3 ):
      raise TclError('wrong # args: should be "foreach_in_collection var collection body"')
    items = parse_object_list(str(args[1]))
    return self.interp._foreach_impl([args[0], join_tcl_list(items), args[2]], False)

  def _q_sizeof_collection( self, args ):
    return str(len(parse_object_list(str(args[0])))) if args else '0'

  def _q_get_object_name( self, args ):
    out = [untag(o)[1] for o in parse_object_list(str(args[0]))] if args else []
    return out[0] if len(out)==1 else join_tcl_list(out)

  def _q_query_objects( self, args ):
    return join_tcl_list([untag(o)[1] for o in parse_object_list(str(args[-1]))]) if args else ''

  def _q_add_to_collection( self, args ):
    args = [str(a) for a in args]
    unique = '-unique' in args
    rest = [a for a in args if a!='-unique']
    out = parse_object_list(rest[0]) if rest else []
    for o in (parse_object_list(rest[1]) if len(rest)>1 else []):
      if( unique and o in out ):
        continue
      out.append(o)
    return join_tcl_list(out)

  def _q_append_to_collection( self, args ):
    args = [str(a) for a in args]
    unique = '-unique' in args
    rest = [a for a in args if a!='-unique']
    var = rest[0]
    cur = parse_object_list(self.interp.get_var(var)) if self.interp.var_exists(var) else []
    for o in (parse_object_list(rest[1]) if len(rest)>1 else []):
      if( unique and o in cur ):
        continue
      cur.append(o)
    self.interp.set_var(var, join_tcl_list(cur))
    return join_tcl_list(cur)

  def _q_remove_from_collection( self, args ):
    args = [str(a) for a in args]
    inter = '-intersect' in args
    rest = [a for a in args if a!='-intersect']
    drop = set(parse_object_list(rest[1])) if len(rest)>1 else set()
    out = [o for o in parse_object_list(rest[0]) if (o in drop)==inter] if rest else []
    return join_tcl_list(out)

  def _q_filter_collection( self, args ):
    args = [str(a) for a in args if str(a) not in ('-regexp', '-nocase')]
    if( len(args)<2 ):
      return args[0] if args else ''
    return join_tcl_list([o for o in parse_object_list(args[0]) if self.db.filter_ok(o, args[1], self.clk_attr)])

  def _q_index_collection( self, args ):
    items = parse_object_list(str(args[0]))
    try:
      return join_tcl_list([items[int(str(args[1]))]])
    except (IndexError, ValueError):
      return ''

  def _q_copy_collection( self, args ):
    return join_tcl_list(parse_object_list(str(args[0]))) if args else ''

  def _q_sort_collection( self, args ):
    rest = [str(a) for a in args if not str(a).startswith('-')]
    return join_tcl_list(sorted(parse_object_list(rest[0]), key=_dict_key)) if rest else ''

  def _q_get_attribute( self, args ):
    rest = [str(a) for a in args if str(a) not in ('-quiet', '-class')]
    if( len(rest)<2 ):
      return ''
    out = []
    for o in parse_object_list(rest[0]):
      k, n = untag(o)
      out.append(self.db.attribute(k, n, rest[1], self.clk_attr))
    return out[0] if len(out)==1 else join_tcl_list(out)

  def _q_get_property( self, args ):
    return self._q_get_attribute(args)

  # ----- run ----------------------------------------------------------------------------------------
  def run( self, files, variables ):
    for key, value in (variables or {}).items():
      self.interp.set_var(key, str(value))
    for f in files:
      self.scope = ''
      try:
        self.interp.eval_file(f)
      except (TclExit, TclReturn):
        pass
      except (TclBreak, TclContinue):
        pass
      except TclError as exc:
        self.records.append(SdcRecord('ERROR', 'source', f, self.interp.cur_line, '', [str(exc), '']))
    pairs = []
    for key in sorted(self.interp.global_frame.vars):
      value = self.interp.global_frame.vars[key]
      if( key in ('env', 'tcl_version', 'tcl_platform') or isinstance(value, dict) ):
        continue
      value = str(value)
      if( len(value)>400 ):
        value = value[:397] + '...'
      pairs.extend([key, value])
    self.records.append(SdcRecord('VARS', 'globals', '', 0, '', pairs))
    return self.records


def _is_number( text ):
  try:
    float(text)
    return True
  except ValueError:
    return False


def _dict_key( text ):
  import re
  return [int(x) if x.isdigit() else x for x in re.split(r'(\d+)', text)]


def run_mini( files, db, search_path, variables ):
  return _MiniSdc(db, search_path).run(files, variables)


def evaluate_sdc( files, db=None, backend='auto', search_path=None, variables=None ):
  """Evaluate SDC files in order (one interpreter, like read_sdc a.sdc b.sdc); returns (records, backend)."""
  db = db or ObjectDB()
  files = [os.path.abspath(f) for f in files]
  search_path = list(search_path or [])
  order = [backend] if backend!='auto' else ['tkinter', 'tclsh', 'mini']
  last_error = None
  for name in order:
    try:
      if( name=='tkinter' ):
        if( not tkinter_available() ):
          last_error = last_error or 'Python tkinter is not installed'
          continue
        return run_tkinter(files, db, search_path, variables), 'tkinter'
      if( name=='tclsh' ):
        if( find_tclsh() is None ):
          last_error = last_error or 'tclsh is not on PATH'
          continue
        return run_tclsh(files, db, search_path, variables), 'tclsh'
      if( name=='mini' ):
        return run_mini(files, db, search_path, variables), 'mini'
    except Exception as exc:
      last_error = exc
      if( backend!='auto' ):
        raise
  raise RuntimeError('Tcl back-end %s cannot be used: %s (use --sdc-backend auto or mini)' % (backend, last_error))
