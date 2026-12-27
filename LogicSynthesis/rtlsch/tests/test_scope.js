#!/usr/bin/env node
/* UPF files that load other files: random programs with set_scope and load_upf
   against a model of their own, and files for a testbench against those of the
   design.
   usage: node tests/test_scope.js [programs] [seed] */
'use strict';

var path = require( 'path' );
var load = require( './load.js' );
var T = load.counter();
var D = load.extract( ['--top', 'power_top', path.join( __dirname, 'power_cases.sv' )] );
var M = new RC.Model( D );
var N = Number( process.argv[2]||4000 );
var seed = Number( process.argv[3]||1 );
// the blocks of the design, and its place in the testbench
var TREE = { u_ctl: {}, u_a: { u_leaf: {} }, u_b: { u_leaf: {} } };
var DUT = ['hw_top', 'u_dut'];

function rnd( n ) {
  seed = ( seed*1103515245+12345 )%2147483648;
  return Math.floor( seed/65536 )%n;
}

function pick( list ) {
  return list[rnd( list.length )];
}

function split( name ) {
  return name.split( '/' ).filter( Boolean );
}

/** Path in the design, null for what lies outside of it. */
function inside( whole, bench ) {
  var at = TREE;
  var own = bench ? whole.slice( DUT.length ) : whole;
  var there = !bench||DUT.every( function ( p, i ) { return p===whole[i]; } );
  own.forEach( function ( p ) { at = at&&at[p]; } );
  return there&&at ? own : null;
}

/** Random files, with the place of every net and domain in them. */
function program( bench ) {
  var NAMES = ['u_a', 'u_b', 'u_ctl', 'u_leaf', 'u_x', 'u_a/u_leaf', 'u_b/u_leaf', 'u_a/u_x', 'u_x/u_y'];
  var FAR = ['hw_top', 'hw_top/u_dut', 'u_dut', 'hw_top/u_dut/u_a', 'hw_top/u_pmic', 'u_dut/u_b'];
  var out = { files: [], nets: [], doms: [] };
  var count = 0;

  function name() {
    return bench&&rnd( 3 )===0 ? pick( FAR ) : pick( NAMES );
  }
  /** base: where names with / in front begin, scope: the present one */
  function write( base, scope, depth ) {
    var file = { n: 'f'+out.files.length+'.upf', t: '', by: out.files.length ? 1 : undefined };
    var text = [];
    var saved = [];
    var left = 3+rnd( 8 );

    function move() {
      var to = pick( ['/', '..', '.', '', '', '', '/+'] );
      var id = 's'+( count++ );
      to = to===''||to==='/+' ? to.slice( 0, 1 )+name() : to;
      text.push( 'set '+id+' [set_scope '+to+']' );
      saved.push( [id, scope] );
      if( to==='..' ) {
        scope = scope.length>base.length ? scope.slice( 0, -1 ) : base;
      } else if( to!=='.' ) {
        scope = ( to[0]==='/' ? base : scope ).concat( split( to ) );
      }
    }
    function back() {
      var one = pick( saved );
      if( one ) {
        text.push( 'set_scope $'+one[0] );
        scope = one[1];
      }
    }
    function net() {
      var id = 'N'+( count++ );
      text.push( 'create_supply_net '+id );
      out.nets.push( [id, inside( scope, bench )] );
    }
    function domain() {
      var id = 'D'+( count++ );
      var of = name();
      text.push( 'create_power_domain '+id+' -elements {'+of+'}' );
      out.doms.push( [id, inside( scope, bench ), inside( scope.concat( split( of ) ), bench )] );
    }
    function other() {
      var next = 'f'+out.files.length+'.upf';
      var to = rnd( 3 ) ? name() : '';
      var whole = scope.concat( split( to ) );
      if( depth>2 ) {
        return;
      }
      text.push( 'load_upf '+next+( to ? ' -scope '+to : '' ) );
      if( !to ) {
        // as if the text stood here
        write( base, scope, depth+1 );
      } else if( inside( whole, bench ) ) {
        write( whole, whole, depth+1 );
      } else {
        out.files.push( { n: next, by: 1, t: 'create_supply_net LOST' } );
      }
    }
    out.files.push( file );
    while( left-- ) {
      pick( [move, move, back, net, domain, other, other] )();
    }
    file.t = text.join( '\n' );
  }
  write( [], [], 0 );
  return out;
}

function full( own, name ) {
  return ['power_top'].concat( own, name||[] ).join( '/' );
}

/** What the page makes of a program that it should not. */
function compare( p, bench ) {
  var U = new RU.Power( M, p.files, { root: 'power_top', at: bench ? DUT : null } );
  var nets = {};
  var doms = {};
  var wrong = [];
  Object.keys( U.nets ).forEach( function ( k ) { nets[k.split( '/' ).pop()] = k; } );
  p.nets.forEach( function ( q ) {
    var got = nets[q[0]]||'';
    var good = q[1] ? got===full( q[1], q[0] ) : got.slice( 0, 3 )==='../';
    if( !good ) {
      wrong.push( q[0]+' is '+got );
    }
  } );
  U.complete();
  Object.keys( U.doms ).forEach( function ( k ) { doms[U.doms[k].n] = U.doms[k].els.map( RU.join ).join( ' ' ); } );
  p.doms.forEach( function ( q ) {
    var want = q[1] ? ( q[2] ? full( q[2] ) : '' ) : undefined;
    if( doms[q[0]]!==want ) {
      wrong.push( q[0]+' covers '+doms[q[0]]+' instead of '+want );
    }
  } );
  return nets.LOST ? wrong.concat( 'a file for a scope that is missing' ) : wrong;
}

( function () {
  var bad = [];
  var many = 0;
  var i;
  var p;
  var wrong;
  for( i=0; i<N; i++ ) {
    p = program( i%2===1 );
    wrong = compare( p, i%2===1 );
    many += p.nets.length+p.doms.length;
    if( wrong.length ) {
      bad.push( wrong.join( ', ' )+' in '+JSON.stringify( p.files ) );
    }
  }
  T.same( bad.slice( 0, 2 ), [], 'random programs: every net and domain is where it belongs ('+bad.length+' wrong)' );
  T.ok( many>N, 'random programs: '+many+' nets and domains' );
}() );

// -------------------------------- power intent of a design, some blocks missing
/** few: may the files name hardly anything of the design? */
function chip() {
  var text = ['upf_version 2.1'].concat( pick( [[], ['set_design_top power_top'], ['set_design_top tb/u_dut']] ), 'create_power_domain PD_TOP' );
  var files = [];
  var left = 3+rnd( 6 );
  var count = 0;

  function gone() {
    var n = 'p'+count+'.upf';
    var at = pick( ['u_phy', 'u_ddr'] );
    text.push( rnd( 2 ) ? 'load_upf '+n+' -scope '+at : 'set_scope '+at+'\nload_upf '+n+'\nset_scope ..' );
    files.push( { n: n, by: 1, t: 'create_power_domain PD_P'+count+'\ncreate_power_domain PD_Q'+count+' -elements {u_pcs u_pma}\nset_isolation P'+count+' -domain PD_P'+count+' -isolation_signal '+pick( ['rst_n', 'u_pcs/iso', 'iso'] ) } );
  }
  function block() {
    text.push( 'load_upf b'+count+'.upf -scope '+pick( ['u_a', 'u_b'] ) );
    files.push( { n: 'b'+count+'.upf', by: 1, t: 'set_design_top blk\ncreate_power_domain PD_B'+count+'\ncreate_power_domain PD_L'+count+' -elements u_leaf\nset_scope /\ncreate_supply_net VB'+count } );
  }
  function own() {
    text.push( pick( [
      'create_power_domain PD_A'+count+' -elements {'+pick( ['u_a', 'u_b', 'u_ctl'] )+'}'
     ,'set_isolation I'+count+' -domain PD_TOP -isolation_signal u_ctl/'+pick( ['iso_a_n', 'iso_b', 'pwr_a'] )+' -clamp_value 0'
     ,'set_retention R'+count+' -domain PD_TOP -save_signal {u_ctl/save high} -restore_signal {u_ctl/restore high}'
    ] ) );
  }
  // a file that tells something about this design
  text.push( 'create_power_domain PD_CTL -elements {u_ctl}', 'set_isolation ISO -domain PD_CTL -isolation_signal u_ctl/iso_b -clamp_value 0' );
  while( left-- ) {
    count += 1;
    pick( [gone, gone, block, own] )();
  }
  return [{ n: 'chip.upf', t: text.join( '\n' ) }].concat( files );
}

/** File of a testbench in which the design has a path. */
function wrap( where ) {
  var up = where.slice( 0, -1 ).join( '/' );
  var all = where.join( '/' );
  var last = where[where.length-1];
  var text = pick( [[], ['set_design_top tb_top'], ['set_design_top '+where[0]]] ).concat(
    pick( [[], [], ['create_supply_net VTB', 'create_power_domain PD_TB']] )
   ,pick( [[], [], ['load_upf pmic.upf -scope '+( up ? up+'/' : '' )+'u_pmic']] )
  );
  var ways = ['load_upf chip.upf -scope '+all, 'load_upf chip.upf -scope /'+all, 'set_scope '+all+'\nload_upf chip.upf\nset_scope /'];
  if( up ) {
    ways.push( 'set_scope '+up+'\nload_upf chip.upf -scope '+last+'\nset_scope ..', 'set_scope /'+up+'\nset_scope '+last+'\nload_upf chip.upf' );
  }
  return text.concat( pick( ways ) ).join( '\n' );
}

/** Domains and cells of a reading. */
function gist( U ) {
  return Object.keys( U.doms ).map( function ( k ) { return k+': '+U.doms[k].els.map( RU.join ).join( ' ' ); } ).concat( U.iso.concat( U.ret ).map( function ( s ) { return s.full; } ) ).join( ', ' );
}

( function () {
  var PATHS = [['u_dut'], ['hw_top', 'u_dut'], ['tb', 'i_chip'], ['top', 'env', 'dut'], ['tb_top', 'u_power_top'], ['u_chip']];
  var bad = [];
  var i;
  var files;
  var where;
  var text;
  var U;
  var W;
  var good;
  for( i=0; i<N/2; i++ ) {
    files = chip();
    where = pick( PATHS );
    text = wrap( where );
    U = new RU.Power( M, files );
    W = new RU.Power( M, [{ n: 'bench.upf', t: text }].concat( files.map( function ( f ) { return Object.assign( {}, f, { by: 1 } ); } ) ) );
    good = !U.at&&String( W.at )===String( where );
    if( !good||gist( U )!==gist( W ) ) {
      bad.push( 'design at '+U.at+', testbench at '+W.at+' instead of '+where+': '+text+JSON.stringify( files ) );
    }
  }
  T.same( bad.slice( 0, 2 ), [], 'random testbenches: told from a design that lacks blocks, with the same result ('+bad.length+' wrong)' );
}() );

T.done( 'test_scope' );
