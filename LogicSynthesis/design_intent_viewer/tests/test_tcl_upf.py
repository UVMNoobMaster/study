import os

import pytest

from conftest import TOP_UPF
from intentview.upf.backends import evaluate_upf, find_tclsh
from intentview.upf.builder import UpfBuilder, load_upf
from intentview.upf.tcllist import join_tcl_list, split_tcl_list

TRICKY = r'''
set a 3
set lst {x {y z} "w v"}
puts "len=[llength $lst] second=[lindex $lst 1] last=[lindex $lst end]"
foreach {k v} {a 1 b 2} { puts "$k=$v" }
proc add {x {y 10} args} { return [expr {$x + $y + [llength $args]}] }
puts [add 1] ; puts [add 1 2 3 4]
if {$a > 5} { puts big } elseif {$a == 3} { puts three } else { puts other }
puts [expr {max(2, 7) * 2 + (5 % 3) - 2**3}]
puts [string toupper abc][string length "hello"][string map {a A} banana]
set arr(one) 1
set arr(two) 2
puts [lsort [array names arr]]
puts [file tail [file join dir sub file.upf]]
proc setg {} { global G ; set G 42 }
setg
puts $G
puts [catch {error boom} msg]$msg
switch -glob -- abc { a* { puts glob_a } default { puts nomatch } }
puts [lmap x {1 2 3} {expr {$x * $x}}]
puts [dict get [dict create p 1 q 2] q]
set s ""
for {set i 0} {$i < 3} {incr i} { append s $i }
puts $s
puts [join [split a,b,c ,] -]
puts [format "%03d-%s" 7 ok]
set n 0
while {$n < 5} { incr n ; if {$n == 2} continue ; if {$n == 4} break }
puts n=$n
puts [regexp {(\d+)_(\w+)} "12_ab" all num word]$num$word
puts [lsearch -exact {a b c} c]
create_power_domain PD_X -elements [list u_a u_b] \
  -supply {primary SS_X}
'''


def test_tcl_list_roundtrip():
  items = ['a', 'b c', '', '{x}', 'q"r', 'back\\slash', '$v', '[cmd]']
  assert split_tcl_list(join_tcl_list(items))==items
  assert split_tcl_list('ON vin {sw_en && !x}')==['ON', 'vin', 'sw_en && !x']
  assert split_tcl_list('a \\\n b')==['a', 'b']


def _puts( records ):
  return [r.args[0] for r in records if r.kind=='PUTS']


def test_minitcl_matches_tclsh( tmp_path ):
  path = tmp_path / 'tricky.upf'
  path.write_text(TRICKY)
  mini, _ = evaluate_upf(str(path), backend='mini')
  out = _puts(mini)
  assert out[:3]==['len=3 second=y z last=w v', 'a=1', 'b=2']
  assert 'three' in out and '42' in out and '1boom' in out and 'n=4' in out
  cmds = [r for r in mini if r.kind=='CMD']
  assert cmds[0].name=='create_power_domain' and cmds[0].args[2]=='u_a u_b'
  if( find_tclsh() is None ):
    pytest.skip('tclsh not installed')
  real, _ = evaluate_upf(str(path), backend='tclsh')
  assert _puts(real)==out
  assert [(r.kind, r.name, r.line, r.args) for r in real if r.kind=='CMD'] == \
         [(r.kind, r.name, r.line, r.args) for r in cmds]


def test_backends_identical_on_demo():
  mini, _ = evaluate_upf(TOP_UPF, backend='mini')
  if( find_tclsh() is None ):
    pytest.skip('tclsh not installed')
  real, _ = evaluate_upf(TOP_UPF, backend='tclsh')
  assert [(r.kind, r.name, r.line, r.args) for r in mini]==[(r.kind, r.name, r.line, r.args) for r in real]


def test_demo_model( pi ):
  assert list(pi.domains)==['PD_AON', 'PD_CPU', 'u_dsp_core/PD_DSP']
  assert pi.domains['u_dsp_core/PD_DSP'].roots()==['u_dsp_core']
  assert pi.domains['PD_CPU'].supply['primary']=='SS_CPU'
  sw = pi.switches['SW_CPU']
  assert sw.control_ports=={'sw_en': 'u_pmu/cpu_sw_en'}
  assert sw.ack_ports==[('sw_ack', 'cpu_pwr_ack', 'sw_en')]
  iso = pi.isolations['u_dsp_core/PD_DSP:ISO_DSP_OUT']
  assert iso.signal=='u_dsp_core/isolate_DSP_CORE' and iso.location=='self' and iso.lib_cells==['ISO_AND_LV_X1']
  assert pi.isolations['PD_CPU:ISO_CPU_IRQ'].elements==['u_cpu_core/cpu_irq_n']
  assert pi.psts['PST_LP_DEMO'].states['SLEEP']==['ON', 'OFF', 'OFF']
  names = [(p.obj, p.name) for p in pi.power_states]
  assert ('SS_CPU', 'ON') in names and ('PD_CPU', 'SHUTDOWN') in names
  assert not [m for m in pi.messages if m.severity!='info']


def test_scope_and_power_state_forms( tmp_path ):
  blk = tmp_path / 'blk.upf'
  blk.write_text('create_power_domain PD_B -include_scope\n'
                 'set_isolation ISO_B -domain PD_B -isolation_signal iso -clamp_value 1 -applies_to outputs\n')
  top = tmp_path / 'top.upf'
  top.write_text('create_power_domain PD_T -include_scope\n'
                 'load_upf blk.upf -scope {u_a u_b}\n'
                 'set_scope u_c\n'
                 'create_power_domain PD_C -elements {.}\n'
                 'set_scope /\n'
                 'create_supply_set SS1 -function {power VDD1} -function {ground VSS}\n'
                 'add_power_state SS1 -state ON {-supply_expr {power == FULL_ON}} -state {OFF -supply_expr {power == OFF}}\n')
  pi = load_upf(str(top), backend='mini')
  assert set(pi.domains)=={'PD_T', 'u_a/PD_B', 'u_b/PD_B', 'u_c/PD_C'}
  assert pi.domains['u_c/PD_C'].roots()==['u_c']
  assert pi.isolations['u_b/PD_B:ISO_B'].signal=='u_b/iso'
  states = {(p.obj, p.name): p.supply_expr for p in pi.power_states}
  assert states[('SS1', 'ON')]=='power == FULL_ON' and states[('SS1', 'OFF')]=='power == OFF'


def test_unknown_and_error_reported( tmp_path ):
  f = tmp_path / 'bad.upf'
  f.write_text('create_power_domain PD\nmy_vendor_cmd -x 1\nset_isolation I -domain PD -isolation_signal $undefined_var\n')
  records, _ = evaluate_upf(str(f), backend='mini')
  pi = UpfBuilder().build(records, str(f), 'mini')
  texts = ' '.join(m.text for m in pi.messages)
  assert 'my_vendor_cmd' in texts and 'undefined_var' in texts
  assert os.path.basename(pi.top_file)=='bad.upf'
