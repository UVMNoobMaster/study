#!/usr/bin/env node
/* UPF, SDC and the Tcl in which they are written: what the page understands,
   what it draws from it, and how texts and figure lead to each other.
   usage: node tests/test_power.js */
'use strict';

var fs = require( 'fs' );
var path = require( 'path' );
var run = require( 'child_process' ).spawnSync;
var load = require( './load.js' );
var check = require( './drawing_rules.js' );
var T = load.counter();
var ok = T.ok;
var same = T.same;

// --------------------------------------------------------------------- Tcl
( function () {
  var file = path.join( __dirname, 'tcl_cases.tcl' );
  var text = fs.readFileSync( file, 'utf8' );
  var want = fs.readFileSync( path.join( __dirname, 'tcl_cases.txt' ), 'utf8' );
  var out = [];
  var tcl = new RT.Interp( [{ n: 'cases', t: text }], { call: function ( n, a ) {
    if( n==='emit' ) {
      out.push( a.join( '|' ) );
      return '';
    }
    return n==='subst_test' ? 'ok' : undefined;
  } } );
  var real;
  tcl.start();
  out = out.join( '\n' )+'\n';
  same( out.split( '\n' ).length, want.split( '\n' ).length, 'Tcl: number of results' );
  want.split( '\n' ).forEach( function ( line, i ) { same( out.split( '\n' )[i], line, 'Tcl: result '+( i+1 ) ); } );
  same( tcl.warns, [], 'Tcl: no message' );
  // the expected results themselves, where a Tcl shell is installed
  real = run( 'tclsh', [], { input: 'proc emit args { puts [join $args |] }\nproc subst_test {} { return ok }\nsource {'+file+'}\n', encoding: 'utf8' } );
  if( real.error ) {
    console.log( '  tclsh is not installed, compared with stored results only' );
  } else {
    ok( real.stdout===want, 'Tcl: the stored results are those of tclsh' );
  }
}() );

// ------------------------------------------------------ indexes of vectors
( function () {
  var CASES = [['', 8, '[7:0]'], ['[7:0]', 8, ''], ['[8:1]', 8, ''], ['[0:7]', 8, ''], ['[3:0][7:0]', 32, ''], ['[0:1][4:1]', 8, ''], ['', 1, '']];
  var bad = [];
  CASES.forEach( function ( q ) {
    var seen = {};
    var i;
    var t;
    for( i=0; i<q[1]; i++ ) {
      t = RF.index( q[0], q[1], i );
      seen[t] = 1;
      if( t!==''&&JSON.stringify( RF.bits( t, q[0], q[1] ) )!==JSON.stringify( { lo: i, w: 1 } ) ) {
        bad.push( q[0]+' '+i+' '+t );
      }
    }
    if( Object.keys( seen ).length!==q[1] ) {
      bad.push( q[0]+' not all different' );
    }
  } );
  same( bad, [], 'indexes: every bit has its own one, and leads back to it' );
  same( [RF.index( '[0:7]', 8, 0 ), RF.bits( '[0:2]', '[0:7]', 8 ), RF.bits( '[2]', '[3:0][7:0]', 32 ), RF.bits( '[1][7:4]', '[3:0][7:0]', 32 ), RF.bits( '[8]', '[7:0]', 8 )], ['[7]', { lo: 5, w: 3 }, { lo: 16, w: 8 }, { lo: 12, w: 4 }, false], 'indexes: ranges in both directions, and in two dimensions' );
}() );

// ------------------------------------- expressions of UPF and SystemVerilog
( function () {
  // operators from weak to strong (IEEE 1800, table 11-2)
  var OPS = [['?'], ['||'], ['&&'], ['|'], ['^', '~^'], ['&'], ['==', '!=']];
  var seed = 7;
  var wrong = [];
  var vague = 0;
  var k;

  function rnd( n ) {
    seed = ( seed*1103515245+12345 )%2147483648;
    return Math.floor( seed/65536 )%n;
  }
  function make( depth ) {
    var k = rnd( depth>3 ? 2 : 9 );
    if( k<2 ) {
      return k ? { t: 'n', n: 'abcd'[rnd( 4 )] } : { t: 'c', v: rnd( 2 ) };
    }
    if( k===2 ) {
      return { t: 'u', o: '!~'[rnd( 2 )], a: make( depth+1 ) };
    }
    k = rnd( OPS.length );
    return k ? { t: 'b', k: k, o: OPS[k][rnd( OPS[k].length )], a: make( depth+1 ), b: make( depth+1 ) } : { t: 'q', k: 0, c: make( depth+1 ), a: make( depth+1 ), b: make( depth+1 ) };
  }
  // only the parentheses that are needed
  function show( e, k ) {
    var s = '';
    if( e.t==='n' ) {
      return 'u_x/'+e.n+'_q[2]';
    }
    if( e.t==='c' ) {
      return "1'b"+e.v;
    }
    if( e.t==='u' ) {
      return e.o+show( e.a, 9 );
    }
    s = e.t==='q' ? show( e.c, 1 )+'?'+show( e.a, 0 )+' : '+show( e.b, 0 ) : show( e.a, e.k )+( rnd( 2 ) ? ' ' : '' )+e.o+( rnd( 2 ) ? ' ' : '' )+show( e.b, e.k+1 );
    return e.k<k ? '('+s+')' : s;
  }
  function calc( e, at ) {
    var a;
    var b;
    if( e.t==='n' ) {
      return at[e.n];
    }
    if( e.t==='c' ) {
      return e.v;
    }
    if( e.t==='u' ) {
      return 1-calc( e.a, at );
    }
    if( e.t==='q' ) {
      return calc( e.c, at ) ? calc( e.a, at ) : calc( e.b, at );
    }
    a = calc( e.a, at );
    b = calc( e.b, at );
    return { '||': a|b, '|': a|b, '&&': a&b, '&': a&b, '^': a^b, '~^': 1-( a^b ), '==': 1-( a^b ), '!=': a^b }[e.o];
  }
  function one( e, at ) {
    var text = show( e, 0 );
    var got = RU.logic( text, function ( n ) { return at[/\/(.)_q\[2\]$/.exec( n )[1]]; } );
    // all values that unknown signals can lead to
    var can = {};
    for( var i=0; i<16; i++ ) {
      can[calc( e, { a: at.a===null ? i&1 : at.a, b: at.b===null ? i>>1&1 : at.b, c: at.c===null ? i>>2&1 : at.c, d: at.d===null ? i>>3&1 : at.d } )] = 1;
    }
    can = Object.keys( can );
    if( got===null ? [at.a, at.b, at.c, at.d].indexOf( null )<0 : can.length>1||Number( can[0] )!==got ) {
      wrong.push( text+' '+JSON.stringify( at )+' = '+got+' instead of '+can );
    }
    vague += got===null&&can.length===1 ? 1 : 0;
  }
  function any() {
    return [0, 1, null][rnd( 3 )];
  }
  for( k=0; k<4000; k++ ) {
    one( make( 0 ), k%2 ? { a: rnd( 2 ), b: rnd( 2 ), c: rnd( 2 ), d: rnd( 2 ) } : { a: any(), b: any(), c: any(), d: any() } );
  }
  same( wrong.slice( 0, 3 ), [], 'expressions: precedence and unknown values' );
  ok( vague<200, 'expressions: rarely less precise than possible ('+vague+' of 4000)' );
  same( ['{a, b}', 'a + b', 'f(a)', 'a ? b', '', 'a b', '$isunknown(a)', '&{a, b}'].map( function ( t ) { return RU.logic( t, function () { return 1; } ); } ), [null, null, null, null, null, null, null, null], 'expressions: what is not understood is unknown' );
  same( [['st == OFF', 1], ['st_q != pkg::OFF', 0], ['!( st==ON )&&en', 1], ['st===OFF ? en : 1\'b0', 1]].filter( function ( q ) {
    return RU.logic( q[0], function ( n ) { return n==='en' ? 1 : null; }, function ( n, s ) { return /^st/.test( n ) ? ( s.split( '::' ).pop()==='OFF' ? 1 : 0 ) : null; } )!==q[1];
  } ), [], 'expressions: states of a machine' );
}() );

// ---------------------------------------------------- power intent, by style
var D = load.extract( ['--top', 'power_top', path.join( __dirname, 'power_cases.sv' ), '--upf', path.join( __dirname, 'power_controls.upf' )] );

function design( upf, sdc ) {
  var X = Object.assign( {}, D );
  X.upf = upf ? upf.map( function ( t, i ) { return typeof t==='string' ? { n: 'f'+i+'.upf', t: t } : t; } ) : undefined;
  X.sdc = sdc ? [{ n: 'top.sdc', t: sdc }] : undefined;
  return load.model( X );
}

/** Cells at the ports of a block: { port: 'ISO:name@side' } */
function cells( U, block ) {
  var c = U.cells( ['power_top'].concat( block.split( '/' ) ) );
  var out = {};
  Object.keys( c ).forEach( function ( p ) { out[p] = c[p].map( function ( q ) { return q.k+':'+q.s.n+'@'+q.side; } ).join( '+' ); } );
  return out;
}

function all( ports, text ) {
  var out = {};
  ports.forEach( function ( p ) { out[p] = text; } );
  return out;
}

/** Choice of a state of one machine, as the page makes it. */
function inState( m, i ) {
  var at = {};
  at[m.id] = i;
  return { t: 'fsm', at: at };
}

/** States of the domains for every state of the controller and every row. */
function states( U ) {
  var out = {};
  function doms( e ) {
    return Object.keys( e.dom ).map( function ( k ) { return U.doms[k].show+' '+e.dom[k]; } ).join( ', ' );
  }
  U.tabs.forEach( function ( t, i ) {
    t.rows.forEach( function ( r, j ) { out[t.n+':'+r.n] = doms( U.evaluate( { t: 'row', tab: i, row: j } ) ); } );
  } );
  U.fsm.forEach( function ( m ) {
    m.f.st.forEach( function ( s, i ) {
      var e = U.evaluate( inState( m, i ) );
      out[s[0]] = doms( e )+' = '+U.match( e ).map( function ( q ) { return q.n; } ).filter( RU.uniq ).join( ', ' );
    } );
  } );
  return out;
}

var INS = ['clk', 'rst_n', 'in_data', 'in_valid'];
var OUTS = ['out_data', 'out_valid'];

( function () {
  var M = design( [`
    upf_version 1.0
    create_power_domain PD_TOP
    create_power_domain PD_A -elements {u_a}
    create_power_domain PD_B -elements {u_b}
    foreach p {VDD VSS} {
      create_supply_port $p
      create_supply_net $p -domain PD_TOP
      connect_supply_net $p -ports $p
    }
    foreach {d n} {PD_A VDDA PD_B VDDB} {
      create_supply_net VSS -domain $d -reuse
      create_supply_net $n -domain $d
      set_domain_supply_net $d -primary_power_net $n -primary_ground_net VSS
    }
    set_domain_supply_net PD_TOP -primary_power_net VDD -primary_ground_net VSS
    create_power_switch SW_A -domain PD_A -input_supply_port {in VDD} -output_supply_port {out VDDA} -control_port {on u_ctl/pwr_a} -on_state {s_on in {on}} -off_state {s_off {!on}}
    create_power_switch SW_B -domain PD_B -input_supply_port {in VDD} -output_supply_port {out VDDB} -control_port {off_i u_ctl/pwr_b_n} -on_state {s_on in {!off_i}} -off_state {s_off {off_i}}
    set_isolation iso_a -domain PD_A -isolation_power_net VDD -isolation_ground_net VSS -clamp_value 0
    set_isolation_control iso_a -domain PD_A -isolation_signal u_ctl/iso_a_n -isolation_sense low -location parent
    set_isolation iso_b -domain PD_B -isolation_power_net VDD -clamp_value 1 -applies_to both
    set_isolation_control iso_b -domain PD_B -isolation_signal u_ctl/iso_b -isolation_sense high -location self
    set_retention ret_b -domain PD_B -retention_power_net VDD -elements {u_b/u_leaf}
    set_retention_control ret_b -domain PD_B -save_signal {u_ctl/save high} -restore_signal {u_ctl/restore high}
    add_port_state VDD -state {ON 1.0}
    add_port_state SW_A/out -state {ON 1.0} -state {OFF off}
    add_port_state SW_B/out -state {ON 1.0} -state {OFF off}
    create_pst pst -supplies {VDD VDDA VDDB}
    add_pst_state all_on  -pst pst -state {ON ON ON}
    add_pst_state a_off   -pst pst -state {ON OFF ON}
    add_pst_state all_off -pst pst -state {ON OFF OFF}
  `] );
  var U = M.U;
  var e;
  same( U.warns, [], 'UPF 1.0: read without a message' );
  same( cells( U, 'u_a' ), all( OUTS, 'ISO:iso_a@out' ), 'UPF 1.0: isolation of the outputs, in the parent' );
  same( cells( U, 'u_b' ), all( INS.concat( OUTS ), 'ISO:iso_b@in' ), 'UPF 1.0: both directions on request, inside the block' );
  same( cells( U, 'u_a/u_leaf' ), {}, 'no cells inside a domain' );
  same( Object.keys( U.keptIn( ['power_top'] ) ).map( function ( k ) { return U.keptIn( ['power_top'] )[k].w; } ), [16], 'UPF 1.0: 16 retained bits' );
  same( Object.keys( U.rails ).map( function ( k ) { return [U.rails[k].n, U.rails[k].v, U.rails[k].gnd]; } ).sort(), [['VDD', 1, false], ['VDDA', 1, false], ['VDDB', 1, false], ['VSS', null, true]], 'UPF 1.0: supplies and voltages' );
  same( states( U ), {
    'pst:all_on': 'PD_TOP on, PD_A on, PD_B on', 'pst:a_off': 'PD_TOP on, PD_A off, PD_B on', 'pst:all_off': 'PD_TOP on, PD_A off, PD_B off'
   ,S_ON: 'PD_TOP on, PD_A on, PD_B on = all_on', S_ISO: 'PD_TOP on, PD_A on, PD_B on = all_on', S_SAVE: 'PD_TOP on, PD_A on, PD_B on = all_on'
   ,S_OFF: 'PD_TOP on, PD_A off, PD_B off = all_off', S_UP: 'PD_TOP on, PD_A on, PD_B on = all_on', S_BACK: 'PD_TOP on, PD_A on, PD_B on = all_on'
  }, 'UPF 1.0: domains in all states of the table and of the RTL' );
  // control signals follow from the state, also through logic
  e = U.evaluate( inState( U.fsm[0], U.fsm[0].f.st.map( function ( s ) { return s[0]; } ).indexOf( 'S_SAVE' ) ) );
  same( e.sig, { 'power_top/u_ctl|pwr_a': 1, 'power_top/u_ctl|pwr_b_n': 0, 'power_top/u_ctl|iso_a_n': 0, 'power_top/u_ctl|iso_b': 1, 'power_top/u_ctl|save': 1, 'power_top/u_ctl|restore': 0 }, 'control signals in S_SAVE' );
  same( e.iso, { 'power_top/PD_A.iso_a': 1, 'power_top/PD_B.iso_b': 1 }, 'isolation active at low and at high level' );
  same( U.fsm[0].f.nx.map( function ( q ) { return q.map( function ( i ) { return U.fsm[0].f.st[i][0]; } ).join(); } ), ['S_ISO', 'S_SAVE', 'S_OFF', 'S_UP', 'S_BACK', 'S_ON'], 'order of the states' );
}() );

( function () {
  var M = design( [`
    upf_version 2.1
    foreach p {VDD VSS} {
      create_supply_port $p
      create_supply_net $p
      connect_supply_net $p -ports $p
    }
    create_supply_net VDDA
    create_supply_set SS_TOP -function {power VDD} -function {ground VSS}
    create_supply_set SS_A -function {power VDDA} -function {ground VSS}
    create_power_domain PD_TOP -include_scope -supply {primary SS_TOP}
    create_power_domain PD_A -elements {u_a} -supply {primary SS_A} -supply {default_isolation SS_TOP}
    create_power_domain PD_BL -elements {u_b/u_leaf} -supply {primary SS_A}
    create_power_switch SW_A -domain PD_TOP -input_supply_port {in VDD} -output_supply_port {out VDDA} -control_port {on u_ctl/pwr_a} -on_state {s_on in {on}} -off_state {s_off {!on}}
    set_isolation iso_a -domain PD_A -isolation_signal u_ctl/iso_a_n -isolation_sense low -clamp_value 0
    set_isolation iso_no -domain PD_A -elements {u_a/out_valid} -no_isolation
    set_isolation iso_bl -domain PD_BL -source SS_A -sink SS_TOP -isolation_signal u_ctl/iso_b -isolation_sense high -clamp_value 0 -isolation_supply_set SS_TOP -location parent
    set_retention ret_a -domain PD_A -retention_supply_set SS_TOP -save_signal {u_ctl/save posedge} -restore_signal {u_ctl/restore posedge} -exclude_elements {u_a/u_leaf/tmp_q}
    add_power_state SS_TOP -state {ON -supply_expr {power == {FULL_ON 0.8} && ground == {FULL_ON 0}}}
    add_power_state SS_A -state {ON -supply_expr {power == {FULL_ON 0.8}} -logic_expr {u_ctl/pwr_a}} -state {OFF -supply_expr {power == OFF} -logic_expr {!u_ctl/pwr_a} -simstate CORRUPT}
    add_power_state PD_TOP -state {RUN -logic_expr {SS_TOP == ON && SS_A == ON}} -state {SLEEP -logic_expr {SS_TOP == ON && SS_A == OFF}}
  `] );
  var U = M.U;
  var iso = U.iso.filter( function ( s ) { return s.n==='iso_a'; } )[0];
  var kept = U.keptIn( ['power_top'] );
  same( U.warns, [], 'UPF 2.1: read without a message' );
  same( cells( U, 'u_a' ), all( INS.concat( ['out_data'] ), 'ISO:iso_a@in' ), 'UPF 2.1: both directions by default, one port left out' );
  same( cells( U, 'u_b/u_leaf' ), { q: 'ISO:iso_bl@out' }, 'only from the source supply to the sink supply' );
  same( iso.rail.n, 'VDD', 'the default isolation supply of the domain' );
  same( Object.keys( kept ).map( function ( k ) { return kept[k].w; } ), [9], 'one register left out of the retention' );
  same( Object.keys( U.rails ).map( function ( k ) { return U.rails[k].n+' '+U.rails[k].v; } ).sort(), ['VDD 0.8', 'VDDA 0.8', 'VSS null'], 'voltages from the power states' );
  same( states( U ).S_OFF, 'PD_TOP on, PD_A off, PD_BL off = SLEEP', 'the state of the RTL is a state of the domain' );
  same( states( U )['PD_TOP:SLEEP'], 'PD_TOP on, PD_A off, PD_BL off', 'states that refer to states of supplies' );
}() );

( function () {
  var block = { n: 'blk.upf', by: 1, t: `
    create_power_domain PD_BLK
    foreach p {VDD_AON VSS} {
      create_supply_port $p
      create_supply_net $p
      connect_supply_net $p -ports $p
    }
    create_supply_net VDD_SW
    create_logic_port pwr_en -direction in
    create_logic_port iso_en -direction in
    create_supply_set SS_SW -function {power VDD_SW} -function {ground VSS}
    create_supply_set SS_ON -function {power VDD_AON} -function {ground VSS}
    associate_supply_set SS_SW -handle PD_BLK.primary
    create_power_switch SW -domain PD_BLK -input_supply_port {in VDD_AON} -output_supply_port {out VDD_SW} -control_port {en pwr_en} -on_state {on in {en}} -off_state {off {!en}}
    set_isolation ISO -domain PD_BLK -applies_to outputs -isolation_supply_set SS_ON -isolation_signal iso_en -isolation_sense high -clamp_value 0 -location self
    set_level_shifter LS -domain PD_BLK -applies_to inputs -rule both -location self
    add_power_state PD_BLK.primary -state {ON -supply_expr {power == {FULL_ON 0.7}}} -state {OFF -supply_expr {power == {OFF}} -simstate CORRUPT}
    add_power_state PD_BLK -state {RUN -logic_expr {primary == ON}} -state {SHUTDOWN -logic_expr {primary == OFF}}
  ` };
  var M = design( [`
    upf_version 2.0
    create_power_domain PD_TOP -elements {.}
    foreach p {VDD VSS} {
      create_supply_port $p
      create_supply_net $p
      connect_supply_net $p -ports $p
    }
    create_supply_set PD_TOP.primary -function {power VDD} -function {ground VSS} -update
    foreach b {u_a u_b} {
      load_upf blk.upf -scope $b
      connect_supply_net VDD -ports $b/VDD_AON
      connect_supply_net VSS -ports $b/VSS
      connect_logic_net u_ctl/iso_b -ports $b/iso_en
    }
    connect_logic_net u_ctl/pwr_a -ports u_a/pwr_en
    # block b is switched on while block a is saving
    connect_logic_net u_ctl/save -ports u_b/pwr_en
  `, block] );
  var U = M.U;
  var s = states( U );
  same( U.warns, [], 'hierarchical UPF: read without a message' );
  same( Object.keys( U.doms ).map( function ( k ) { return U.doms[k].show; } ), ['PD_TOP', 'u_a/PD_BLK', 'u_b/PD_BLK'], 'equal names of two instances are told apart' );
  same( Object.keys( U.rails ).map( function ( k ) { return U.rails[k].show; } ).sort(), ['VDD', 'VSS', 'u_a/VDD_SW', 'u_b/VDD_SW'], 'also those of their supplies' );
  same( cells( U, 'u_a' ), Object.assign( all( INS, 'LS:LS@in' ), all( OUTS, 'ISO:ISO@in' ) ), 'cells of a block with its own UPF' );
  same( s.S_ON, 'PD_TOP on, u_a/PD_BLK on, u_b/PD_BLK off = RUN, SHUTDOWN', 'the same port name, two different signals: S_ON' );
  same( s.S_OFF, 'PD_TOP on, u_a/PD_BLK off, u_b/PD_BLK off = SHUTDOWN', 'S_OFF' );
  same( s.S_SAVE, 'PD_TOP on, u_a/PD_BLK on, u_b/PD_BLK on = RUN', 'S_SAVE' );
}() );

// ------------------------------------------------ files that load other files
( function () {
  // every block has a file of the same name, and names itself as its top
  var blk = { n: 'ip/blk/upf/design_rtl.upf', by: 1, t: `
    upf_version 2.1
    set_design_top blk
    create_supply_port VDDB
    create_supply_net VDDB
    connect_supply_net VDDB -ports VDDB
    create_power_domain PD_BLK
    set_domain_supply_net PD_BLK -primary_power_net VDDB -primary_ground_net VDDB
    load_upf leaf.upf -scope u_leaf
    set_scope u_leaf
    set_scope /
    create_supply_net VDD_INNER
  ` };
  var leaf = { n: 'ip/blk/upf/leaf.upf', by: 1, t: 'create_power_domain PD_LEAF' };
  var other = { n: 'ip/top/upf/leaf.upf', by: 1, t: 'create_power_domain PD_WRONG' };
  var text = `
    upf_version 2.1
    set_design_top power_top
    create_supply_port VDD
    create_supply_net VDD
    connect_supply_net VDD -ports VDD
    create_power_domain PD_TOP
    set_domain_supply_net PD_TOP -primary_power_net VDD -primary_ground_net VDD
    set ip [file dirname [info script]]/../..
    foreach {name inst} {blk u_a blk u_b} {
      load_upf $ip/$name/upf/design_rtl.upf -scope $inst
      connect_supply_net VDD -ports $inst/VDDB
    }
    set_isolation ISO -domain u_a/PD_BLK -isolation_signal u_ctl/iso_a_n -isolation_sense low -applies_to outputs -isolation_supply_set PD_TOP.primary
  `;
  var DOMS = ['PD_TOP: power_top', 'u_a/PD_BLK: power_top/u_a', 'u_a/u_leaf/PD_LEAF: power_top/u_a/u_leaf', 'u_b/PD_BLK: power_top/u_b', 'u_b/u_leaf/PD_LEAF: power_top/u_b/u_leaf'];

  function doms( U ) {
    return Object.keys( U.doms ).map( function ( k ) { return U.doms[k].show+': '+U.doms[k].els.map( RU.join ).join( ' ' ); } );
  }
  /** The files of the design, read by a file of a testbench. */
  function bench( lines, dut ) {
    return design( [{ n: 'verif/upf/testbench.upf', t: lines.join( '\n' ), env: { IP_ROOT: '..' } }, dut||{ n: 'ip/top/upf/design_rtl.upf', by: 1, t: text }, other, blk, leaf] ).U;
  }
  var U = design( [{ n: 'ip/top/upf/design_rtl.upf', t: text }, other, blk, leaf] ).U;
  var V;
  same( U.warns, [], 'load_upf: files of the same name in different folders' );
  same( doms( U ), DOMS, 'load_upf: set_design_top of a loaded file keeps to its instance' );
  same( Object.keys( U.nets ).filter( function ( k ) { return /INNER/.test( k ); } ), ['power_top/u_a/VDD_INNER', 'power_top/u_b/VDD_INNER'], 'load_upf: / is the block a file was loaded for' );
  same( [U.at, U.F.top], [null, ['power_top']], 'load_upf: the top of the figure is as before' );
  same( Object.keys( U.rails ).map( function ( k ) { return U.rails[k]; } ).filter( function ( r ) { return r.pads.length; } ).map( function ( r ) { return r.n+' '+r.pads; } ), ['VDD p:power_top/VDD'], 'load_upf: only the terminals of the chip' );

  [
    [['load_upf $env(IP_ROOT)/ip/top/upf/design_rtl.upf -scope hw_top/u_dut'], 'hw_top/u_dut']
   ,[['load_upf ../../ip/top/upf/design_rtl.upf -scope u_dut'], 'u_dut']
   ,[['set_design_top tb_top', 'load_upf ../../ip/top/upf/design_rtl.upf -scope /hw_top/u_dut'], 'hw_top/u_dut']
   ,[['set_design_top top/chip_tb_inst', 'load_upf $env(IP_ROOT)/ip/top/upf/design_rtl.upf -scope u_chip', 'set_partial_on_translation OFF'], 'u_chip']
   ,[['set_design_top -testbench TESTBENCH', 'load_upf ../../ip/top/upf/design_rtl.upf -scope TESTBENCH/DUT'], 'TESTBENCH/DUT']
   ,[['set_scope hw_top', 'load_upf ../../ip/top/upf/design_rtl.upf -scope i_chip'], 'hw_top/i_chip']
   ,[['set_scope hw_top/i_chip', 'load_upf ../../ip/top/upf/design_rtl.upf'], 'hw_top/i_chip']
   ,[['set_scope hw_top/u_pmic', 'set_scope ..', 'load_upf ../../ip/top/upf/design_rtl.upf -scope u_dut', 'set_scope ..'], 'hw_top/u_dut']
   ,[['foreach s {u_pmic hw_top/u_dut} {', '  if { $s ne "u_pmic" } { load_upf ../../ip/top/upf/design_rtl.upf -scope $s }', '}', 'load_upf pmic.upf -scope hw_top/u_pmic'], 'hw_top/u_dut']
  ].forEach( function ( q ) {
    V = bench( q[0] );
    same( [doms( V ), ( V.at||[] ).join( '/' )], [DOMS, q[1]], 'testbench: '+q[0].join( '; ' ) );
    same( V.warns, [], 'testbench: nothing is missing' );
    same( Object.keys( V.cells( ['power_top', 'u_a'] ) ), Object.keys( U.cells( ['power_top', 'u_a'] ) ), 'testbench: the same cells' );
  } );

  // a testbench with supplies and a domain of its own, and ways through scopes
  V = bench( ['create_power_domain PD_TB', 'create_supply_net VBOARD', 'set_scope hw_top', 'create_supply_net VREG', 'set old [set_scope u_dut]', 'create_supply_net INSIDE'
   ,'set_scope ..', 'create_supply_net AGAIN', 'set_scope u_dut/u_a', 'create_supply_net DEEP', 'set_scope $old', 'load_upf ../../ip/top/upf/design_rtl.upf -scope u_dut'
   ,'connect_supply_net VREG -ports u_dut/VDD', 'connect_supply_net VREG -ports u_pmic/VOUT', 'set_scope /', 'create_supply_net ROOT', 'set_scope /hw_top/u_dut/u_b', 'create_supply_net LAST'] );
  same( V.warns, [], 'testbench: names outside of the figure are no fault' );
  same( doms( V ), DOMS, 'testbench: its own domain is no part of the figure' );
  same( Object.keys( V.nets ).filter( function ( k ) { return !/VDD/.test( k ); } ), ['../VBOARD', '../hw_top/VREG', 'power_top/INSIDE', '../hw_top/AGAIN', 'power_top/u_a/DEEP', '../ROOT', 'power_top/u_b/LAST'], 'testbench: set_scope into the design and out of it' );
  same( Object.keys( V.rails ).map( function ( k ) { return V.rails[k]; } ).filter( function ( r ) { return r.pads.length; } ).map( function ( r ) { return r.n+' '+r.mem.length; } ), ['VDD 7'], 'testbench: a terminal keeps the name it has in the design' );

  V = design( [{ n: 'verif/upf/testbench.upf', t: `
    create_power_domain PD_TB
    foreach n {VBOARD VOFF VIO} { create_supply_net $n }
    set_domain_supply_net PD_TB -primary_power_net VIO -primary_ground_net VIO
    create_power_switch SW_TB -domain PD_TB -input_supply_port {i VBOARD} -output_supply_port {o VOFF} -control_port {c en} -on_state {on i {c}}
    set_isolation ISO_TB -domain PD_TB -isolation_signal en -clamp_value 0
    set_retention RET_TB -domain PD_TB -save_signal {en high} -restore_signal {en low}
    set_level_shifter LS_TB -domain PD_TB
    load_upf ../../ip/top/upf/design_rtl.upf -scope hw_top/u_dut
    connect_supply_net VOFF -ports hw_top/u_dut/VDD
    set_level_shifter LS_DUT -domain hw_top/u_dut/u_a/PD_BLK -location self
    create_pst PST_TB -supplies {VIO}
    add_pst_state ON -pst PST_TB -state {ON}
    create_pst PST_ALL -supplies {VOFF hw_top/u_dut/u_a/VDDB}
    add_pst_state RUN -pst PST_ALL -state {ON ON}
  ` }, { n: 'ip/top/upf/design_rtl.upf', by: 1, t: text }, other, blk, leaf] );
  ( function () {
    var S = Object.assign( RC.defaults( V.D ), { upf: true, sup: true, gnd: true, depth: 3 } );
    var W = RC.build( V, S );
    var T = V.U;
    var html = RP.power( V, S );
    same( [doms( T ), T.warns], [DOMS, []], 'testbench: domains of the figure' );
    same( [T.sw, T.iso, T.ret, T.ls].map( function ( q ) { return q.map( function ( s ) { return s.n; } ).join(); } ), ['', 'ISO', '', 'LS_DUT'], 'testbench: only the cells of the design' );
    same( T.tabs.map( function ( t ) { return t.n; } ), ['PST_ALL'], 'testbench: only state tables that tell something about the design' );
    ok( /hw_top\/u_dut/.test( html )&&!/_TB/.test( html ), 'testbench: nothing else in the panel' );
    T.stmts.forEach( function ( s ) { RK.onto( W, V, S, 'upf', [s.id] ); } );
    ok( T.stmts.length>40, 'testbench: every statement can be followed ('+T.stmts.length+')' );
  }() );

  // a block that this design does not have is no testbench
  V = design( [`
    create_power_domain PD_TOP
    create_power_domain PD_A -elements {u_a}
    set_isolation i -domain PD_A -isolation_signal u_ctl/iso_a_n
    load_upf phy.upf -scope u_phy
    connect_supply_net VDD -ports u_phy/VDD
    create_supply_net VDD
  `, { n: 'phy.upf', by: 1, t: 'create_power_domain PD_PHY\ncreate_supply_port VDD' }] ).U;
  same( [V.at, doms( V )], [null, ['PD_TOP: power_top', 'PD_A: power_top/u_a']], 'a missing block' );
  ok( V.warns.some( function ( w ) { return w.m==='設計に見つかりません: u_phy'; } ), 'a missing block is reported' );
  V = design( ['load_upf phy.upf -scope u_phy', { n: 'phy.upf', by: 1, t: 'set_design_top phy\ncreate_power_domain PD_PHY' }] ).U;
  same( [V.at, doms( V )], [null, []], 'a missing block, also where nothing else is said' );
  V = design( ['load_upf chip.upf -scope tb/i_chip', { n: 'chip.upf', by: 1, t: 'create_power_domain PD_CHIP' }] ).U;
  same( [V.at, doms( V )], [['tb', 'i_chip'], ['PD_CHIP: power_top']], 'a testbench that says as little' );
  V = design( ['load_upf $env(NOPE)/phy.upf -scope u_a', { n: 'phy.upf', by: 1, t: 'create_power_domain PD_PHY' }] ).U;
  same( V.warns.map( function ( w ) { return w.a+' '+w.m; } ), ['1 環境変数が決まっていません: NOPE (値を設定してから、この HTML を作り直してください)'], 'an environment variable without a value' );
  V = design( ['load_upf a.upf', { n: 'a.upf', by: 1, t: 'load_upf a.upf\ncreate_power_domain PD_X' }] ).U;
  same( [doms( V ), V.warns.length], [['PD_X: power_top'], 1], 'a file that loads itself' );

  // the figure has several top modules, and the first one is another
  ( function () {
    var X = Object.assign( {}, D );
    var other = Object.keys( D.mods ).filter( function ( k ) { return D.mods[k].name==='leaf'; } )[0];
    X.tops = [['leaf', other], D.tops[0]];
    [
      [{ n: 'top.upf', t: text.replace( '../..', 'ip' ) }]
     ,[{ n: 'verif/upf/testbench.upf', t: 'load_upf ../../ip/top/upf/design_rtl.upf -scope /power_top' }, { n: 'ip/top/upf/design_rtl.upf', by: 1, t: text }]
     ,[{ n: 'verif/upf/testbench.upf', t: 'load_upf ../../ip/top/upf/design_rtl.upf -scope hw_top/u_dut' }, { n: 'ip/top/upf/design_rtl.upf', by: 1, t: text }]
    ].forEach( function ( files, i ) {
      X.upf = files.concat( [other, blk, leaf].slice( 1 ) );
      V = load.model( X ).U;
      same( [doms( V ), V.F.root, V.warns, V.at], [DOMS, ['power_top'], [], i>1 ? ['hw_top', 'u_dut'] : null], 'several top modules, form '+( i+1 ) );
    } );
    X.upf = [{ n: 'a.upf', t: 'create_power_domain PD_LEAF' }];
    same( doms( load.model( X ).U ), ['PD_LEAF: leaf'], 'several top modules: the first one, where nothing tells more' );
  }() );

  // the block has no RTL, as an IP that is delivered without it
  V = load.model( Object.assign( load.extract( ['--top', 'power_top', '--blackbox', 'blk', path.join( __dirname, 'power_cases.sv' )] ), { upf: [{ n: 'ip/top/upf/design_rtl.upf', t: text }, blk, leaf] } ) ).U;
  same( [doms( V ), V.warns.map( function ( w ) { return w.m; } ).filter( function ( m, i, all ) { return all.indexOf( m )===i; } )], [DOMS.filter( function ( t ) { return !/leaf/.test( t ); } ), ['設計に見つかりません: u_leaf (u_a の RTL を読んでいないため)', '設計に見つかりません: u_leaf (u_b の RTL を読んでいないため)']], 'a block without RTL has its domain, and a reason for what is missing' );

  // one command for two blocks, and supplies that only the blocks have
  V = design( [{ n: 'top.upf', t: 'load_upf ip/blk/upf/design_rtl.upf -scope {u_a u_b}\ncreate_power_domain PD_TOP' }, blk, leaf] ).U;
  same( [doms( V ).sort(), V.warns], [DOMS.slice().sort(), []], 'load_upf: a list of scopes' );
  same( Object.keys( V.rails ).map( function ( k ) { return V.rails[k].pads.join(); } ).filter( Boolean ), ['p:power_top/u_a/VDDB', 'p:power_top/u_b/VDDB'], 'load_upf: the terminals of the outermost blocks that have any' );
  // what a file changes for itself ends with it
  V = design( [`
    upf_version 2.1
    create_power_domain PD_TOP
    set name PD_A
    load_upf_protected old.upf -scope u_a
    create_power_domain $name -elements {u_a}
    load_upf old.upf -scope u_b
    set_isolation NEW -domain PD_A -isolation_signal u_ctl/iso_a_n
    create_supply_net /N_$name
    load_upf self.upf -scope u_a
    create_supply_net /N_TOP
  `, { n: 'old.upf', by: 1, t: 'upf_version 1.0\nset name PD_OLD\ncreate_power_domain $name -elements u_leaf\nset_isolation OLD -domain $name -isolation_signal rst_n' }, { n: 'self.upf', by: 1, t: 'load_upf self.upf -scope u_leaf\nset_scope u_leaf' }] ).U;
  same( V.iso.map( function ( s ) { return s.n+' '+s.old; } ), ['OLD true', 'OLD true', 'NEW false'], 'load_upf: each file has its own version' );
  same( Object.keys( V.nets ), ['power_top/N_PD_OLD', 'power_top/N_TOP'], 'load_upf: names begin at the top again, and load_upf_protected keeps the variables' );
  same( [doms( V ), V.warns.length], [['PD_TOP: power_top', 'u_a/PD_OLD: power_top/u_a/u_leaf', 'PD_A: power_top/u_a', 'u_b/PD_OLD: power_top/u_b/u_leaf'], 1], 'load_upf: a file that loads itself below' );

  // a name that only the design tells, and the loaded file is listed first
  V = design( [{ n: 'u_a.upf', t: 'create_power_domain PD_A' }, { n: 'top.upf', t: 'create_power_domain PD_TOP\nforeach i [find_objects . -pattern u_a -object_type inst] { load_upf $i.upf -scope $i }' }] ).U;
  same( [doms( V ), V.warns], [['PD_TOP: power_top', 'PD_A: power_top/u_a'], []], 'a file that is loaded is no start of its own, also if its name is computed from the design' );

  // SDC files read others in the same ways
  V = load.model( Object.assign( {}, D, { sdc: [{ n: 'c/top.sdc', t: 'source $env(SDC_DIR)/names.tcl\nread_sdc -echo [file dirname [info script]]/clocks.sdc\nread_sdc nowhere.sdc\nset_input_delay 1 -clock $ck [get_ports sleep]', env: { SDC_DIR: 'c/util' } }
   ,{ n: 'c/util/names.tcl', by: 1, t: 'set ck CLK' }, { n: 'c/clocks.sdc', by: 1, t: 'create_clock -name $ck -period 2 [get_ports clk]' }] } ) ).C;
  same( [Object.keys( V.clocks ), V.warns.map( function ( w ) { return w.a+' '+w.m; } )], [['CLK'], ['3 読み込むファイルがありません: nowhere.sdc']], 'SDC files that read others' );

  // what is said about a block that this design does not have stays outside
  V = design( [`
    create_power_domain PD_TOP
    create_power_domain PD_A -elements {u_a}
    set_isolation i -domain PD_A -isolation_signal u_ctl/iso_a_n
    set back [set_scope u_phy]
    load_upf phy.upf
    create_supply_net VPHY
    create_power_domain PD_LOST -elements {u_core}
    set_scope u_sub
    create_supply_net VSUB
    set_scope ..
    create_supply_net VAGAIN
    set_scope ..
    create_supply_net VTOP
    set_scope u_phy
    set_scope $back
    create_supply_net VBACK
    set_scope u_a/u_none
    set_scope ..
    create_supply_net VA
    set_scope /u_b
    create_supply_net VB
  `, { n: 'phy.upf', by: 1, t: 'create_power_domain PD_PHY\nset_isolation p -domain PD_PHY -isolation_signal u_pmu/iso' }] ).U;
  same( [V.at, doms( V ).filter( function ( t ) { return !/: $/.test( t ); } )], [null, ['PD_TOP: power_top', 'PD_A: power_top/u_a']], 'a missing block: its power intent changes nothing in the figure' );
  same( Object.keys( V.nets ), ['../u_phy/VPHY', '../u_phy/u_sub/VSUB', '../u_phy/VAGAIN', 'power_top/VTOP', 'power_top/VBACK', 'power_top/u_a/VA', 'power_top/u_b/VB'], 'a missing block: the way back into the design' );
  same( V.warns.map( function ( w ) { return w.a+' '+w.m; } ), ['5 設計に見つかりません: u_phy', '15 設計に見つかりません: u_phy', '18 設計に見つかりません: u_a/u_none'], 'a missing block: told once' );

  // a missing block, and a file that says little about the rest
  [
    ['create_power_domain PD_TOP\nset_scope u_phy\nload_upf phy.upf\nset_scope /\ncreate_power_domain PD_A -elements {u_a}', ['PD_TOP: power_top', 'PD_A: power_top/u_a'], ['2 設計に見つかりません: u_phy']]
   ,['set_design_top power_top\ncreate_power_domain PD_TOP\nset_scope u_phy\nload_upf phy.upf', ['PD_TOP: power_top'], ['3 設計に見つかりません: u_phy']]
   ,['set_design_top power_top\ncreate_power_domain PD_TOP\nload_upf phy.upf -scope u_phy\nload_upf phy.upf -scope u_a', ['PD_TOP: power_top', 'PD_PHY: power_top/u_a'], ['3 設計に見つかりません: u_phy']]
   ,['create_power_domain PD_TOP\nset_scope u_a\nset_scope /\ncreate_power_domain PD_B -elements u_b\nset_scope hw_top/u_none\nset_scope /\ncreate_power_domain PD_C -elements u_ctl', ['PD_TOP: power_top', 'PD_B: power_top/u_b', 'PD_C: power_top/u_ctl'], ['5 設計に見つかりません: hw_top/u_none']]
  ].forEach( function ( q, i ) {
    V = design( [{ n: 'top.upf', t: q[0] }, { n: 'phy.upf', by: 1, t: 'create_power_domain PD_PHY\nset_isolation p -domain PD_PHY -isolation_signal rst_n' }] ).U;
    same( [V.at, doms( V ), V.warns.map( function ( w ) { return w.a+' '+w.m; } )], [null, q[1], q[2]], 'a missing block is no testbench, form '+( i+1 ) );
  } );
  // from inside of the design to the top of the testbench
  V = bench( ['set_scope hw_top/u_dut', 'create_supply_net IN', 'set_scope /', 'create_supply_net OUT', 'load_upf ../../ip/top/upf/design_rtl.upf -scope hw_top/u_dut'] );
  same( [Object.keys( V.nets ).slice( 0, 2 ), doms( V ), V.warns], [['power_top/IN', '../OUT'], DOMS, []], 'testbench: / is the top of the testbench' );

  // files that are chosen in the page come without folders and environment
  same( RT.inner( [{ n: 'leaf.upf', t: '' }, { n: 'top.upf', t: 'foreach b {leaf} { load_upf -scope u_$b $b.upf }\nsource -echo more.tcl' }, { n: 'more.tcl', t: 'set nope $x' }, { n: 'free.upf', t: '' }], /^load_upf$/ ), [0, 2], 'files that are no start of their own' );
  same( RT.tails( ['a/upf/x.upf', 'b/upf/x.upf', 'b/y.upf', 'x.upf', 'z.upf', 'z.upf'] ), ['a/upf/x.upf', 'b/upf/x.upf', 'y.upf', 'x.upf', 'z.upf', 'z.upf'], 'names of files are as short as they are different' );
  same( RT.folders( 'load_upf $env(A_B)/x.upf\nif { $env(MODE) } { load_upf ${::env(C)}/y.upf }' ), { A_B: 'A_B', C: 'C' }, 'environment variables that name a folder' );
}() );

( function () {
  var M = design( [`
    create_power_domain PD_TOP
    create_power_domain PD_A -elements {u_a u_zzz}
    set_domain_supply_net PD_A -primary_power_net VDDX -primary_ground_net VSS
    set_isolation iso -domain PD_Q -isolation_signal u_ctl/nope
    some_vendor_command -foo bar
    load_upf missing.upf
    create_pst p -supplies {VDDX}
    add_pst_state x -pst p -state {ON OFF}
    if { $undefined } { puts hello }
    create_power_domain PD_Z -elements {u_a}
    set_port_attributes -ports {din} -receiver_supply PD_A.primary
  `] );
  var said = M.U.warns.map( function ( w ) { return w.a+' '+w.m; } );
  ['3 設計に見つかりません: u_zzz', '4 電源ネットが見つかりません: VDDX', '5 電源ドメインが見つかりません: PD_Q', '5 制御信号が見つかりません: u_ctl/nope', '6 対応していないコマンド: some_vendor_command'
   ,'7 読み込むファイルがありません: missing.upf', '9 状態の数 (2) が表の列数 (1) と違います', '10 変数が決まっていません: undefined', '11 u_a は PD_A と PD_Z の両方に入っています'].forEach( function ( t ) {
    ok( said.indexOf( t )>=0, 'message with its line: '+t+' in '+JSON.stringify( said ) );
  } );
  ok( !said.some( function ( t ) { return /set_port_attributes/.test( t ); } ), 'known commands without a place in the figure are no fault' );
  same( design( [''] ).U.stmts.length, 0, 'an empty file' );
  // level shifters stand only where the voltage changes the way of the rule
  function shifted( volts, options ) {
    var U = design( [`
      upf_version 2.1
      create_power_domain PD_TOP
      create_power_domain PD_A -elements u_a
      foreach {net volt} {VDD ${volts[0]} VDDA ${volts[1]}} {
        create_supply_port $net
        create_supply_net $net
        connect_supply_net $net -ports $net
        add_port_state $net -state "ON $volt"
      }
      create_supply_set SS_TOP -function {power VDD}
      create_supply_set SS_A -function {power VDDA}
      associate_supply_set SS_TOP -handle PD_TOP.primary
      associate_supply_set SS_A -handle PD_A.primary
      set_level_shifter LS -domain PD_A -applies_to both -location parent ${options}
    `] ).U;
    same( U.warns, [], 'level shifter: read without a message, '+options );
    return cells( U, 'u_a' );
  }
  same( shifted( [0.9, 0.7], '-rule both' ), all( INS.concat( OUTS ), 'LS:LS@out' ), 'level shifters in both directions' );
  same( shifted( [0.9, 0.7], '-rule low_to_high' ), all( OUTS, 'LS:LS@out' ), 'only from the low to the high voltage' );
  same( shifted( [0.9, 0.7], '-rule high_to_low' ), all( INS, 'LS:LS@out' ), 'only from the high to the low voltage' );
  same( shifted( [0.9, 0.9], '-rule both' ), {}, 'none between equal voltages' );
  same( Object.keys( shifted( [0.9, 0.9], '-force_shift' ) ).length, 6, 'unless they are forced' );
  same( shifted( [0.9, 0.85], '-threshold 0.1' ), {}, 'none below the threshold' );
  // the rules without upf_version follow from the commands
  M = design( ['create_power_domain PD_T\ncreate_power_domain PD_A -elements u_a\nset_isolation i -domain PD_A\nset_isolation_control i -domain PD_A -isolation_signal u_ctl/iso_b'] );
  same( Object.keys( cells( M.U, 'u_a' ) ), OUTS, 'old commands: outputs only' );
  M = design( ['create_power_domain PD_T\ncreate_power_domain PD_A -elements u_a\nset_isolation i -domain PD_A -isolation_signal u_ctl/iso_b'] );
  same( Object.keys( cells( M.U, 'u_a' ) ).length, 6, 'new commands: both directions' );
  // the most specific strategy wins
  M = design( ['create_power_domain PD_T\ncreate_power_domain PD_L -elements u_b/u_leaf\nset_isolation one -domain PD_L -elements u_b/u_leaf/q -isolation_signal u_ctl/iso_b -location other\nset_isolation all -domain PD_L -isolation_signal u_ctl/iso_b -location self'] );
  same( cells( M.U, 'u_b/u_leaf' ), { clk: 'ISO:all@in', rst_n: 'ISO:all@in', d: 'ISO:all@in', q: 'ISO:one@out' }, 'a named port goes before the whole domain' );
}() );

// ------------------------------------------------------- timing constraints
( function () {
  var C = design( null, `
    create_clock -name CLK -period 2 [get_ports clk]
    create_clock -name SLOW -period 100 -waveform {0 30} [get_ports clk_slow]
    create_clock -name VIRT -period 10
    create_generated_clock -name DIV -source [get_ports clk] -divide_by 2 [get_pins clk_div_reg/Q]
    create_generated_clock -name LEAF -source [get_ports clk] -master_clock CLK [get_nets clk_leaf]
    set_clock_groups -name g1 -asynchronous -group {CLK DIV LEAF} -group SLOW
    set_input_delay 0.5 -clock CLK [all_inputs -no_clocks]
    set_input_delay 0.1 -clock CLK -min [get_ports din*]
    set_output_delay -clock VIRT -max 3 [get_ports {dout[0] dout[1]}]
    set_false_path -from [get_ports rst_n]
    set_false_path -through [get_pins u_a/out_data] -to [get_cells u_b/u_leaf/keep_q_reg[*]]
    set_multicycle_path 2 -setup -from [get_clocks DIV] -to [get_clocks CLK]
    set_max_delay 1.5 -from [get_cells u_ctl/state_q_reg*] -to [get_ports led*]
    set_case_analysis 0 [get_ports scan_en]
    foreach_in_collection p [get_ports d*] { set_load 0.01 $p }
    set_clock_uncertainty 0.1 [get_clocks *]
    set_multicycle_path 1 -hold -from [get_clocks DIV] -to [get_clocks CLK]
    set_dont_touch [get_cells u_ctl]
  ` ).C;
  var P = ['power_top'];
  function io( name ) {
    return ( C.io['port|power_top|'+name]||[] ).map( function ( q ) { return [q.dir, q.clk, q.min, q.max]; } );
  }
  function rel( a, b ) {
    return C.relation( a, b ).map( function ( q ) { return q.k+( q.v||'' ); } );
  }
  function edges( x ) {
    return Object.keys( C.path( C.exc[x] )||{} );
  }
  var M;
  var V;
  same( C.warns, [], 'SDC: read without a message' );
  same( Object.keys( C.clocks ).map( function ( n ) { return [n, C.clocks[n].per, C.clocks[n].wave[1]]; } ), [['CLK', 2, 1], ['SLOW', 100, 30], ['VIRT', 10, 5], ['DIV', 4, 2], ['LEAF', 2, 1]], 'periods and falling edges' );
  same( C.at( P.concat( 'u_a', 'u_leaf' ), 'clk' ), ['CLK'], 'clock of a block two levels down' );
  same( C.at( P.concat( 'u_b' ), 'clk' ), ['LEAF'], 'a derived clock takes the place of those before it' );
  same( C.at( P, 'clk_div' ), ['DIV'], 'clock of a divider' );
  same( [rel( 'CLK', 'SLOW' ), rel( 'SLOW', 'DIV' ), rel( 'DIV', 'CLK' ), rel( 'CLK', 'DIV' )], [['async'], ['async'], ['mcp2', 'mcp1'], []], 'relations of the clocks' );
  same( io( 'din' ), [['in', 'CLK', null, 0.5], ['in', 'CLK', 0.1, null]], 'a later minimum replaces only the minimum' );
  same( io( 'clk' ), [], 'all_inputs -no_clocks' );
  same( C.io['port|power_top|dout'].map( function ( q ) { return q.b.lo; } ), [0, 1], 'delays of single bits' );
  ok( edges( 1 ).indexOf( 'power_top#12' )>=0&&edges( 1 ).every( function ( k ) { return !/u_ctl/.test( k ); } ), 'false path through a pin: only the wires on the way' );
  same( C.path( C.exc[2] ), null, 'exceptions between clocks have no single path' );
  same( [edges( 3 ).length, C.stmts[C.exc[3].st].bad], [0, ['当てはまる経路が設計にありません']], 'an exception without any path is reported' );
  same( C.stmts.filter( function ( s ) { return s.n==='set_load'; } ).length, 4, 'a loop over a collection' );
  ok( /u_ctl/.test( C.stmts[C.stmts.length-1].say ), 'set_dont_touch without a value' );
  // other units and other ways to say the same
  C = design( null, `
    set_units -time ps
    create_clock clk -period 500
    create_clock -period 1000 [get_ports clk_slow] -name S
    set_false_path -from [get_clocks S] -to [get_clocks clk]
    set_input_delay 100 -clock clk din
    set_input_delay 200 -clock clk -add_delay din
    set_multicycle_path 3 -to [remove_from_collection [get_cells -hier *keep_q_reg*] [get_cells u_a/u_leaf/keep_q_reg*]]
    set_false_path -from [get_ports nope] -to [get_ports led]
    if {[sizeof_collection [get_ports d*]]>2} { set_max_delay 2000 -to [get_ports dout_valid] }
    set_clock_groups -physically_exclusive -group clk -group S
    read_file x
  ` ).C;
  same( [C.clocks.clk.per, C.clocks.S.per, C.exc[3].v], [0.5, 1, 2], 'times in ps' );
  same( io( 'din' ), [['in', 'clk', 0.1, 0.1], ['in', 'clk', 0.2, 0.2]], '-add_delay keeps the first one' );
  same( C.exc[1].to.map( function ( o ) { return o.p.slice( 1 ).join( '/' )+'/'+o.n; } ), ['u_b/u_leaf/keep_q'], 'search in all levels, and a collection without another' );
  same( edges( 2 ), [], 'an end that is not found leaves no path' );
  same( rel( 'S', 'clk' ), ['excl', 'fp'], 'clocks that never run together' );
  same( C.warns.map( function ( w ) { return w.a+' '+w.m; } ), ['9 設計に見つかりません: nope', '12 対応していないコマンド: read_file', '8 hold の指定がありません。このままだと hold の確認も 2 サイクル後ろへずれます。ふつうは、同じ経路に -hold 2 も書きます'], 'messages with their lines' );
  // what is often forgotten
  function hints( text ) {
    return design( null, text ).C.warns.map( function ( w ) { return w.a+' '+w.m.split( ' ' )[0]; } );
  }
  same( hints( 'set_multicycle_path 2 -setup -from [get_cells u_a/u_leaf/keep_q_reg*]\nset_multicycle_path 1 -hold -from [get_cells u_b/u_leaf/keep_q_reg*]' ), ['1 hold'], 'the hold of another path is none' );
  same( hints( 'set_multicycle_path 2 -from [get_cells u_a/u_leaf/keep_q_reg*]\nset_multicycle_path -hold 1 -from [get_cells u_a/u_leaf/keep_q_reg*]' ), [], 'setup and hold' );
  same( hints( 'set_multicycle_path 1 -hold -from [get_cells u_a/u_leaf/keep_q_reg*]' ), [], 'hold alone' );
  same( hints( 'set_false_path -from [get_pins u_a/out_data]\nset_multicycle_path 1 -hold -from [get_pins u_a/out_data]' ), ['1 -from', '2 -from'], 'an output of a block is no start of a path' );
  same( hints( 'set_false_path -through [get_pins u_a/out_data]\nset_max_delay 1 -from [get_pins u_a/out_data]\nset_false_path -from [get_cells u_a]\nset_false_path -from [get_ports rst_n]' ), [], 'on the way, for a delay, as a block, and at the chip it is allowed' );
  // a constant chooses the clock at a multiplexer
  function chosen( text ) {
    C = design( null, 'create_clock -name CLK -period 2 [get_ports clk]\ncreate_generated_clock -name DIV -source [get_ports clk] -divide_by 2 [get_pins clk_div_reg/Q]\n'+text ).C;
    same( C.warns, [], 'case analysis: read without a message, '+text );
    return C.at( P.concat( 'u_b' ), 'clk' );
  }
  same( [chosen( '' ), chosen( 'set_case_analysis 0 scan_en' ), chosen( 'set_case_analysis 1 [get_ports scan_en]' ), chosen( 'set_case_analysis rising scan_en' )], [['CLK', 'DIV'], ['DIV'], ['CLK'], ['CLK', 'DIV']], 'clock behind a multiplexer: both, or the one that a constant chooses' );
  // between pins of blocks, written at the wire between them
  M = design( null, `
    create_clock -name CLK -period 2 [get_ports clk]
    set_max_delay 1.2 -from [get_pins u_a/out_data] -to [get_pins u_b/in_data]
    set_false_path -through [get_pins -hierarchical out_valid]
  ` );
  V = RC.build( M, Object.assign( RC.defaults( M.D ), { sdc: true } ) );
  same( M.C.warns, [], 'delay between pins: read without a message' );
  same( V.ports['power_top/u_b|in_data'].note, '⟨max 1.2 ns⟩', 'delay between pins: written at the wire' );
  same( M.C.exc[1].thr[0].map( function ( o ) { return o.p.slice( 1 ).join( '/' )+'/'+o.n; } ), ['u_a/out_valid', 'u_b/out_valid'], 'pins of all levels by their name' );
  same( V.edges.filter( function ( e ) { return e.cut; } ).map( function ( e ) { return Object.keys( e.nets ).join(); } ).sort(), ['dout_valid', 'mid_valid'], 'false path through pins: both wires are dashed' );
}() );

// ------------------------------------------------- what is drawn, and links
( function () {
  var S0 = load.sample();
  var M = load.model( S0 );
  var U = M.U;
  var C = M.C;
  var img = ['soc_top', 'u_img_ss'];

  function view( o ) {
    return RC.build( M, Object.assign( RC.defaults( S0 ), o ) );
  }
  function ids( V, kind ) {
    return V.order.filter( function ( id ) { return V.nodes[id].kind===kind; } );
  }
  function line( T, file, n ) {
    return T.stmts.filter( function ( st ) { return T.files[st.f].n===file&&st.a===n; } ).map( function ( st ) { return st.id; } );
  }
  function text( T, i ) {
    return T.stmts[i].n+' '+T.files[T.stmts[i].f].n+':'+T.stmts[i].a;
  }
  var V;
  var plain = view( {} );
  var outs;
  var r;
  var S;
  same( [U.warns, C.warns], [[], []], 'sample: read without a message' );
  // cells stand in the wires, and every signal is still there
  V = view( { upf: true } );
  function nets( W ) {
    var out = {};
    W.edges.forEach( function ( e ) {
      if( !e.upf ) {
        Object.keys( e.nets ).forEach( function ( n ) { out[W.nodes[e.box].path.join( '/' )+'|'+n] = 1; } );
      }
    } );
    return Object.keys( out ).sort();
  }
  same( nets( plain ).filter( function ( n ) { return nets( V ).indexOf( n )<0; } ), [], 'no signal gets lost when cells are drawn' );
  outs = M.mod( M.at( ['soc_top', 'u_cpu_ss'] ).mid ).ports.filter( function ( p ) { return p.d==='o'; } ).map( function ( p ) { return p.n; } ).sort();
  same( ids( V, 'iso' ).filter( function ( id ) { return /u_cpu_ss/.test( id ); } ).reduce( function ( a, id ) { return a.concat( V.nodes[id].hits[0].list ); }, [] ).sort(), outs, 'every output of the CPU block goes through isolation' );
  ids( V, 'iso' ).forEach( function ( id ) {
    var n = V.nodes[id];
    var at = V.edges.filter( function ( e ) { return n.ports.indexOf( e.a )>=0||n.ports.indexOf( e.b )>=0; } );
    var ctl = at.filter( function ( e ) { return e.upf==='ctl'; } );
    ok( at.some( function ( e ) { return !e.upf&&( e.a===n.at||e.b===n.at ); } ), 'a cell is wired to the port it belongs to: '+id );
    ok( ctl.length===( n.hits.some( function ( h ) { return h.k==='ISO'; } ) ? 1 : 0 ), 'the control signal of an isolation cell: '+id );
  } );
  same( ids( V, 'ret' ).length, 1, 'retention is drawn' );
  same( V.nodes['soc_top/u_img_ss'].pd.n, 'PD_IMG', 'domain of a block' );
  ok( check( V, geometry( V, {} ) ).length===0, 'the drawing obeys the rules' );
  // supplies: from every terminal to every block
  V = view( { upf: true, sup: 'only' } );
  same( V.nodes.soc_top.ports.filter( function ( p ) { return V.ports[p].upf==='pwr'; } ).map( function ( p ) { return V.ports[p].name; } ).sort(), ['VDD_AON 0.75 V', 'VDD_CORE 0.75 V', 'VDD_HSIF 0.9 V'], 'the terminals of the chip' );
  ids( V, 'inst' ).filter( function ( id ) { return id!=='soc_top'; } ).forEach( function ( id ) {
    var d = U.domainOf( V.nodes[id].path );
    ok( feeds( V, id ).indexOf( d.rail.n )>=0||feeds( V, id ).length>0, 'supplied: '+id );
    same( source( V, id, d.rail.id ), 'soc_top', 'its supply comes from a terminal: '+id );
  } );
  function feeds( W, id ) {
    return W.edges.filter( function ( e ) { return e.upf==='pwr'&&W.ports[e.b].node===id; } ).map( function ( e ) { return Object.keys( e.nets )[0]; } );
  }
  /** Follow a supply against its direction. */
  function source( W, id, rail ) {
    var e = W.edges.filter( function ( q ) { return q.rail===rail&&W.ports[q.b].node===id; } )[0];
    var n = e ? W.nodes[W.ports[e.a].node] : null;
    if( n&&n.kind==='psw' ) {
      return source( W, n.id, W.edges.filter( function ( q ) { return q.upf==='pwr'&&W.ports[q.b].node===n.id; } )[0].rail );
    }
    return n ? n.id : '';
  }
  // a state colours the figure, nothing else
  V = view( { upf: true, sup: 'add', pw: { t: 'row', tab: 0, row: 2 } } );
  same( ids( V, 'inst' ).filter( function ( id ) { return V.nodes[id].pw==='off'; } ), ['soc_top/u_img_ss'], 'IMG_OFF: one block without power' );
  same( ids( V, 'psw' ).map( function ( id ) { return V.nodes[id].name+' '+V.nodes[id].on; } ), ['SW_CPU on', 'SW_IMG off'], 'the switches' );
  same( V.edges.filter( function ( e ) { return e.pw==='off'; } ).map( function ( e ) { return Object.keys( e.nets )[0]; } ), ['VDD_IMG_SW'], 'the supply behind the open switch' );
  S = { upf: true, sup: 'add', gnd: true, sdc: true };
  r = [null].concat( U.tabs[0].rows.map( function ( q, i ) { return { t: 'row', tab: 0, row: i }; } ), U.fsm[1].f.st.map( function ( q, i ) { return inState( U.fsm[1], i ); } ) ).map( function ( pw ) {
    var W = view( Object.assign( { pw: pw }, S ) );
    return JSON.stringify( [W.order, Object.keys( W.ports ), W.edges.map( function ( e ) { return [e.id, e.a, e.b]; } ), W.order.map( function ( id ) { return RC.title( W.nodes[id], true ).map( RC.cols ); } )] );
  } );
  same( r.filter( RU.uniq ).length, 1, 'no state changes what is drawn or the room it needs ('+r.length+' states)' );
  // constraints
  V = view( { sdc: true } );
  function note( pid ) {
    return V.ports[pid].note||'';
  }
  same( [note( 'soc_top|clk_ref' ), note( 'soc_top/u_periph_ss|clk' ), note( 'soc_top/u_periph_ss|{s_apb}' ), note( 'soc_top|test_mode' )], ['⟨400 MHz⟩', '', '⟨MCP 4⟩', '⟨=0 固定⟩'], 'notes at the ports' );
  r = V.edges.filter( function ( e ) { return e.cut; } ).map( function ( e ) { return e.b; } );
  same( r.filter( function ( p ) { return !/wake_|{img}|{cpu}|Q-Channel/.test( p ); } ), [], 'dashed: only the crossings between the clocks' );
  same( r.length, 6, 'all six of them' );

  // ---- texts and figure lead to each other
  [{}, { upf: true, sup: 'add', sdc: true }, { upf: true, sdc: true, depth: 2, clk: 'line' }, { root: img, upf: true, depth: 2, reg: 'all', comb: true }].forEach( function ( o ) {
    var name = JSON.stringify( o );
    var W = view( o );
    var St = Object.assign( RC.defaults( S0 ), o );
    var hits = [];
    var lost = [];
    W.order.forEach( function ( id ) {
      hits.push( { t: 'n', id: id } );
      W.nodes[id].ports.forEach( function ( p ) {
        if( W.ports[p].kind!=='pin' ) {
          hits.push( { t: 'p', id: p } );
        }
      } );
    } );
    W.edges.forEach( function ( e ) { hits.push( { t: 'e', id: e.id } ); } );
    // what the figure finds in a text leads back to the same place
    ['upf', 'sdc'].forEach( function ( k ) {
      var memo = {};
      hits.forEach( function ( h ) {
        RK.from( W, M, St, k, h ).strong.forEach( function ( i ) {
          var st = ( k==='upf' ? U : C ).stmts[i];
          var t = memo[i] = memo[i]||RK.onto( W, M, St, k, [i] );
          var table = { n: t.n, p: t.p, e: t.e }[h.t];
          var near = h.t==='e' ? W.edges.filter( function ( e ) { return e.id===h.id; } )[0] : null;
          var hit = table[h.id]||( near&&( t.p[near.a]||t.p[near.b]||t.n[W.ports[near.a].node]||t.n[W.ports[near.b].node] ) );
          var inside = h.t==='n'&&W.nodes[h.id].kind==='inst'&&( Object.keys( t.p ).concat( Object.keys( t.n ) ).some( function ( q ) { return q.indexOf( h.id )===0; } )||t.far.some( function ( f ) { return f.p.join( '/' ).indexOf( W.nodes[h.id].path.join( '/' ) )===0; } ) );
          var block = h.t==='p'&&t.n[W.ports[h.id].node];
          // a domain is shown by its outermost blocks
          var above = h.t==='n'&&Object.keys( t.n ).some( function ( q ) { return h.id.indexOf( q+'/' )===0||h.id.indexOf( q+'~' )===0; } );
          // limits of the whole design highlight nothing, groups of clocks
          // the wires between them
          var wide = st.cat==='global'||st.n==='set_clock_groups';
          var unlinked = !hit&&!inside&&!block&&!above&&!wide;
          if( unlinked ) {
            lost.push( k+' '+h.t+' '+h.id+' <-> '+text( k==='upf' ? U : C, i ) );
          }
        } );
      } );
    } );
    same( lost.slice( 0, 5 ), [], 'statement of an element leads back to it, '+name+' ('+hits.length+' elements)' );
    // every element of the RTL finds its lines
    lost = hits.filter( function ( h ) {
      var e = h.t==='e' ? W.edges.filter( function ( q ) { return q.id===h.id; } )[0] : null;
      var p = h.t==='p' ? W.ports[h.id] : null;
      var power = ( e&&e.upf==='pwr' )||( p&&p.upf==='pwr' );
      return !power&&!RK.code( W, M, h ).length;
    } );
    same( lost.slice( 0, 5 ), [], 'every element has lines in the RTL, '+name );
  } );
  V = view( {} );
  S = RC.defaults( S0 );
  r = RK.from( V, M, S, 'upf', { t: 'n', id: 'soc_top/u_cpu_ss' } );
  same( [r.strong.map( text.bind( null, U ) ), r.weak.map( text.bind( null, U ) )], [['create_power_domain soc_top.upf:26'], ['set_isolation soc_top.upf:58']], 'the CPU block in the UPF' );
  r = RK.from( V, M, S, 'sdc', { t: 'p', id: 'soc_top/u_periph_ss|clk' } );
  same( r.strong.map( function ( i ) { return C.stmts[i].n; } ), ['create_generated_clock', 'set_clock_uncertainty', 'set_clock_transition', 'set_clock_groups'], 'a clock port: only statements about its clock' );
  r = RK.from( V, M, S, 'sdc', { t: 'e', id: V.edges.filter( function ( e ) { return /{m_apb_per}/.test( e.a ); } )[0].id } );
  same( r.strong.map( text.bind( null, C ) ), ['set_multicycle_path soc_top.sdc:62', 'set_multicycle_path soc_top.sdc:63'], 'the slow APB and its exceptions' );
  // from a statement to things that are not on display
  r = RK.onto( V, M, S, 'upf', line( U, 'img_ss.upf', 44 ) );
  same( [Object.keys( r.n ), r.far.map( function ( f ) { return f.p.slice( 1 ).join( '/' ); } )], [['soc_top/u_img_ss'], ['u_img_ss/u_img_csr']], 'retention of a hidden block: the block around it, and what is hidden' );
  // from a word of the RTL
  r = S0.files.indexOf( 'soc_top.sv' );
  outs = [];
  ( function walk( p, mid ) {
    outs.push( { path: p, mid: mid } );
    M.mod( mid ).insts.forEach( function ( i ) { walk( p.concat( [i.n] ), i.m ); } );
  }( ['soc_top'], S0.tops[0][1] ) );
  function word( file, find, w ) {
    var lines = S0.src[S0.files.indexOf( file )].split( '\n' );
    var l = lines.map( function ( t ) { return t.indexOf( find )>=0; } ).indexOf( true )+1;
    var q = RK.word( V, M, S0.files.indexOf( file ), l, w, null, outs );
    return [q.say, Object.keys( q.n ), Object.keys( q.p ).sort(), q.far.length];
  }
  same( word( 'soc_top.sv', 'u_cpu_ss (', '' ).slice( 0, 2 ), word( 'soc_top.sv', 'u_cpu_ss (', 'u_cpu_ss' ).slice( 0, 2 ), 'line and name of an instance' );
  same( word( 'soc_top.sv', 'u_cpu_ss (', 'u_cpu_ss' ).slice( 0, 2 ), ['ブロック u_cpu_ss', ['soc_top/u_cpu_ss']], 'an instance' );
  same( word( 'soc_top.sv', 'irq_per;', 'irq_per' ).slice( 0, 3 ), ['信号 irq_per', [], ['soc_top/u_cpu_ss|irq', 'soc_top/u_periph_ss|irq', 'soc_top/u_pmu|wake_cpu']], 'a signal' );
  same( word( 'img_csr.sv', 'always_ff', '' ), ['FF ctrl_q, range_q', ['soc_top/u_img_ss'], [], 2], 'registers of a block that is closed' );
  same( word( 'cpu_ss.sv', 'module cpu_ss', 'cpu_ss' ).slice( 0, 2 ), ['module cpu_ss', ['soc_top/u_cpu_ss']], 'a module' );
}() );

// ----------------------------- one state machine per domain, control vectors
( function () {
  var X = load.extract( ['--top', 'vector_top', path.join( __dirname, 'power_vector.sv' ), '--upf', path.join( __dirname, 'power_vector.upf' )] );
  var M = load.model( X );
  var U = M.U;
  var S = Object.assign( RC.defaults( X ), { upf: true } );
  var V = RC.build( M, S );
  var want = {};
  var got = {};
  var lines;
  same( U.warns, [], 'vectors: read without a message' );
  same( U.fsm.map( function ( m ) { return m.n; } ), [0, 1, 2].map( function ( i ) { return 'u_pmu/u_dom_ctl.gen_dom['+i+'].state_q'; } ), 'vectors: a machine for each domain, in order, and not the one without control signals' );
  same( U.fsm.map( function ( m ) { return m.f.st.map( function ( s ) { return s[0]; } ).join(); } ), ['P_ON,P_ISO,P_OFF,P_UP', 'P_ON,P_ISO,P_OFF,P_UP', 'P_ON,P_ISO,P_OFF,P_UP'], 'vectors: all states' );
  // each machine switches and isolates its own domain, whatever way the bits take
  U.fsm.forEach( function ( m, i ) {
    m.f.st.forEach( function ( s, k ) {
      var e = U.evaluate( inState( m, k ) );
      got[i+s[0]] = [Object.keys( e.dom ).filter( function ( d ) { return e.dom[d]==='off'; } ).map( function ( d ) { return U.doms[d].n; } ).join(), Object.keys( e.iso ).filter( function ( d ) { return e.iso[d]===1; } ).join(), Object.keys( e.iso ).every( function ( d ) { return e.iso[d]!==null; } )];
      want[i+s[0]] = [s[0]==='P_OFF' ? 'PD_'+i : '', s[0]==='P_ON' ? '' : 'vector_top/PD_'+i+'.ISO_'+i, true];
    } );
  } );
  same( got, want, 'vectors: the domain and the isolation of every state' );
  same( U.assumed(), { scan_mode: 0 }, 'a test input is inactive' );
  ok( /scan_mode = 0/.test( RP.power( M, S ) )&&!/見つからない制御信号/.test( RP.power( M, S ) ), 'vectors: said in the tab' );
  // a signal leads only to the statements that use the same bit
  function used( hit ) {
    return RK.from( V, M, S, 'upf', hit ).strong.map( function ( i ) { return U.stmts[i].say.split( ':' )[0]; } );
  }
  lines = V.edges.filter( function ( e ) { return e.upf==='ctl'; } );
  same( lines.map( function ( e ) { return Object.keys( e.nets ).join()+' > '+V.nodes[V.ports[e.b].node].name; } ).sort(), ['iso[3] > ISO_2', 'iso_en_n[0] > ISO_0', 'iso_n > ISO_1'], 'vectors: control signals of the cells' );
  got = RP.control( M, V, lines.filter( function ( e ) { return e.nets['iso_en_n[0]']; } )[0].sig );
  ok( /u_dom_ctl\.gen_dom\[0\]\.state_q/.test( got )&&/iso\[g\]\|\|scan_mode/.test( got )&&/vector_top\/u_pmu\.iso_en_n\[0\]/.test( got ), 'vectors: what makes a control signal '+got );
  lines.forEach( function ( e ) {
    same( used( { t: 'e', id: e.id } ), ['アイソレーション '+V.nodes[V.ports[e.b].node].name], 'vectors: '+Object.keys( e.nets ).join()+' and its statement' );
  } );
  U.stmts.filter( function ( s ) { return s.n==='set_isolation'; } ).forEach( function ( s, i ) {
    var r = RK.onto( V, M, S, 'upf', [s.id] );
    same( lines.filter( function ( e ) { return r.e[e.id]; } ).map( function ( e ) { return V.nodes[V.ports[e.b].node].name; } ), ['ISO_'+i], 'vectors: statement '+i+' and its control signal' );
  } );
}() );

// ------------------------- one control signal from two state machines
( function () {
  var upf = path.join( __dirname, 'state_cases.upf' );
  var U = load.model( load.extract( ['--top', 'shared_ctl', path.join( __dirname, 'state_cases.sv' ), '--upf', upf] ) ).U;
  var got = [];
  same( U.warns, [], 'two machines: read without a message' );
  same( U.fsm.map( function ( m ) { return m.f.r; } ), ['a_q', 'b_q'], 'two machines: both are found' );
  U.fsm[0].f.st.forEach( function ( a, i ) {
    U.fsm[1].f.st.forEach( function ( b, j ) {
      var at = {};
      var e;
      at[U.fsm[0].id] = i;
      at[U.fsm[1].id] = j;
      e = U.evaluate( { t: 'fsm', at: at } );
      got.push( [a[0], b[0], e.sig['shared_ctl|pwr_shared'], e.sig['shared_ctl|both_off'], e.rail[U.sw[0].outs[0].k]] );
    } );
  } );
  same( got.filter( function ( q ) { return q[0]==='ST_OFF'&&q[1]==='ST_OFF'; } ), [['ST_OFF', 'ST_OFF', 0, 1, 'off']], 'two machines: off when both are off' );
  same( got.filter( function ( q ) { return q[2]===1&&q[3]===0&&q[4]==='on'; } ).length, 8, 'two machines: on in the other eight combinations '+JSON.stringify( got ) );
}() );

function geometry( V, S ) {
  var s = Object.assign( { name: true, width: true, hName: {}, hWidth: {}, lay: { gap: 1 }, strict: '' }, S );
  var g = RL.search( V, s, 0, { seed: 1, effort: 0.2 } );
  var r = g.next();
  while( !r.done ) {
    r = g.next();
  }
  return RL.draw( V, s, 0, r.value[0] );
}
T.done( 'test_power' );
