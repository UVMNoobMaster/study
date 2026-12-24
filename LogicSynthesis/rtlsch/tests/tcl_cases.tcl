emit a [expr 1+2*3] [expr {7/2}] [expr {-7/2}] [expr {7%3}] [expr {-7%3}] [expr 7/2.0] [expr 1000.0/800] [expr {2**10}] [expr {2**0.5}] [expr {1<2&&3>2||0}] [expr {!1}] [expr {~5}]
set x 5
set y "v $x [expr $x+1] \$x \[x\]"
emit $y {no $x} ${x}z "a\tb"
set arr(a) 1; set arr(b,2) 2
set k b
emit $arr(a) $arr($k,2) [lsort [array names arr]] [array size arr]
foreach {p q} {1 2 3 4 5} { emit fe $p $q }
foreach a {1 2} b {x y z} { emit two $a $b }
for {set i 0} {$i<3} {incr i} { if {$i==1} { continue }; emit for $i }
set i 0
while {1} { incr i 2; if {$i>5} break }
emit w $i
proc f {a {b 7} args} { return "$a-$b-$args" }
emit [f 1] [f 1 2] [f 1 2 3 4]
proc g {} { global x; incr x; upvar 1 y z; return "$x $z" }
emit [g] $x
emit [list a {b c} "" {d} "x{y" {$q} {[z]}] [llength {a {b c} d}] [lindex {a {b c} d} 1] [lindex {a b c} end] [lindex {a b c} end-1] [lrange {a b c d e} 1 3]
emit [join {a b c} ,] [split a/b//c /] [split abc ""] [concat {a b} {c d} e]
emit [string match u_*_x u_ab_x] [string match {a[0-9]} a5] [string range hello 1 3] [string toupper abc] [string map {a 1 bc 2} abcabc] [string trim "  x "] [string trimright u_a_b _b] [string first l hello] [string length hello] [string index hello end]
emit [format "%5.2f|%03d|%s|%-5s|%x|%%" 3.14159 7 abc ab 255]
emit [regexp {^u_(\w+)_(\d+)$} u_abc_12 all n d] $all $n $d [regsub -all {_} a_b_c - r] $r [regexp -inline {b.} abc]
switch -glob u_img_ss { u_cpu* { emit cpu } u_img* { emit img } default { emit none } }
switch x { a - x { emit ax } default { emit d } }
emit [lsort -integer {10 9 2 33}] [lsort {b a c}] [lsort -unique {b a b}] [lsort -dictionary {a10 a9 a1}] [lsort -decreasing -real {1.5 2.5 0.1}] [lsearch {a b c} b] [lsearch -all -inline {ab ac bd} a*]
emit [catch {error boom} msg] $msg [catch {expr 1+1} msg] $msg
emit [info exists x] [info exists nope] [info exists arr(a)] [info exists arr(zz)] [info exists arr]
lappend L a "b c" d; emit $L [llength $L]
append S abc def; emit $S
set cmd "emit"; $cmd dyn {*}{e1 e2 {e 3}}
emit [eval list a b {c d}]
emit [expr {$x>3 ? "big" : "small"}] [expr {"abc" eq "abc"}] [expr {"a" in {a b}}] [expr {max(1,5,3)}] [expr {min(2.5,1)}] [expr {round(2.5)}] [expr {int(3.9)}] [expr {abs(-4)}] [expr {double(3)}] [expr {ceil(1.2)}] [expr {floor(-1.2)}] [expr {pow(2,3)}] [expr {sqrt(16)}] [expr {fmod(7,3)}]
emit [expr {0.1+0.2}] [expr {1.0*3}] [expr {1e3}] [expr {1.5e-9}] [expr {100/3.0}] [expr 0x1F] [expr {1.0/3}]
set a 1 ; # comment here
# comment with { unbalanced
emit after \
  continued \
  line
dict set D k1 v1; dict set D k2 {a b}; emit $D [dict get $D k2] [dict exists $D k3] [dict keys $D]
if {0} { emit no } elseif {$x==6} { emit elseif } else { emit else }
if 1 then { emit then }
emit [lassign {1 2 3} m n] $m $n [lreverse {1 2 3}] [linsert {a b} 1 x] [lreplace {a b c d} 1 2 y] [lrepeat 3 z]
emit [string is integer 5] [string is double 5.5] [string is integer abc] [string equal a a] [string compare a b] [string repeat ab 3]
emit [file dirname a/b/c.t] [file tail a/b/c.t] [file rootname a/c.t] [file extension a/c.t] [file join a b /c d]
set s {a b
c}
emit [llength $s] [string length $s]
emit "nested [list [expr {[llength {1 2}]+1}] "q r"]"
emit [expr {1 ? 2 : 3 ? 4 : 5}] [expr {(1+2)*3}] [expr {1+2<<1}] [expr {1<<3|1}] [expr {5&3}] [expr {5^3}] [expr {-2**2}]
emit [expr {1 || [error x]}] [expr {0 && [error x]}]
namespace eval foo { emit ns }
emit [subst_test]
