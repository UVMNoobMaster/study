#!/usr/bin/env node
/* Figures that stay as they are while signals come and go: nothing that is
   drawn moves, what is new finds a way or gets room without another order of
   the blocks, the drawing rules hold, the same view is drawn the same again,
   the places survive a file, and the list of signals.
   usage: node tests/test_hold.js [number of random series per design] */
'use strict';

var fs = require( 'fs' );
var os = require( 'os' );
var path = require( 'path' );
var load = require( './load.js' );
var check = require( './drawing_rules.js' );
var T = load.counter();
var ok = T.ok;
var same = T.same;
var SERIES = Number( process.argv[2]||25 );
var tmp = fs.mkdtempSync( path.join( os.tmpdir(), 'rtlsch-hold-' ) );
process.on( 'exit', function () { fs.rmSync( tmp, { recursive: true } ); } );

function clone( o ) {
  return JSON.parse( JSON.stringify( o ) );
}

/** Places without the order of their entries, to a hundredth */
function plain( o ) {
  if( typeof o==='number' ) {
    return Math.round( o*100 )/100;
  }
  if( !o||typeof o!=='object' ) {
    return o;
  }
  return Array.isArray( o ) ? o.map( plain ) : Object.keys( o ).sort().map( function ( k ) { return [k, plain( o[k] )]; } );
}

function finish( gen ) {
  var r = gen.next();
  while( !r.done ) {
    r = gen.next();
  }
  return r.value;
}

/** What a state shows */
function view( M, D, S ) {
  RM.apply( D, S );
  RH.apply( D, S );
  if( S.dft ) {
    load.tests( M, D, S.dfh );
  }
  return RC.build( M, S );
}

/** A state in given places: { V, G, T, why, ms } */
function hold( M, D, S, places ) {
  var V = view( M, D, S );
  var from = Date.now();
  var r = finish( RA.hold( V, S, places, function () { return RL.draw( V, S, 16/9, null ); } ) );
  return { S: S, V: V, G: r.G, T: r.T, why: r.why, wider: r.wider, ms: Date.now()-from };
}

/** After room was made in a figure: what is not in the order in which it was?
    Everything keeps its place or moves right and down, and what lies further
    on moves at least as far. */
function shuffled( a, b ) {
  var out = [];
  var ways = {};
  function run( axis, size ) {
    var list = a.V.order.filter( function ( id ) { return b.G.n[id]&&a.V.nodes[id].kind==='inst'; } ).map( function ( id ) {
      return { id: id, at: a.G.n[id][axis], by: b.G.n[id][axis]-a.G.n[id][axis], less: a.G.n[id][size]-b.G.n[id][size] };
    } ).sort( function ( p, q ) { return p.at-q.at; } );
    list.forEach( function ( q, i ) {
      var fine = q.by>=0&&q.by%8===0&&( !i||q.by>=list[i-1].by );
      if( !fine ) {
        out.push( axis+' of '+q.id+' '+q.by );
      }
      if( size==='w'&&q.less>0 ) {
        out.push( q.id+' has become narrower' );
      }
    } );
  }
  run( 'x', 'w' );
  run( 'y', 'h' );
  a.V.edges.forEach( function ( e ) { ways[e.a+'>'+e.b] = a.G.e[e.id].pts[0].length; } );
  b.V.edges.forEach( function ( e ) {
    var n = ways[e.a+'>'+e.b];
    if( n&&n!==b.G.e[e.id].pts[0].length ) {
      out.push( 'wire '+e.a+'>'+e.b );
    }
  } );
  b.V.order.forEach( function ( id ) {
    b.V.nodes[id].ports.forEach( function ( k ) {
      if( a.G.p[k]&&a.G.p[k].side!==b.G.p[k].side ) {
        out.push( 'side of '+k );
      }
    } );
  } );
  return out;
}

/** What is not where it was: blocks, ports and wires that both figures show */
function moved( a, b ) {
  var out = [];
  var ways = {};
  if( b.wider ) {
    return shuffled( a, b );
  }
  a.V.edges.forEach( function ( e ) { ways[e.a+'>'+e.b] = a.G.e[e.id].pts; } );
  b.V.order.forEach( function ( id ) {
    var p = a.G.n[id];
    var q = b.G.n[id];
    // an open block may get longer at its lower edge
    var other = !!p&&( p.x!==q.x||p.y!==q.y||p.w!==q.w||( p.h!==q.h&&!b.V.nodes[id].open&&!a.V.nodes[id].open ) );
    if( other ) {
      out.push( 'block '+id );
    }
    b.V.nodes[id].ports.forEach( function ( k ) {
      if( a.G.p[k]&&JSON.stringify( a.G.p[k] )!==JSON.stringify( b.G.p[k] ) ) {
        out.push( 'port '+k );
      }
    } );
  } );
  b.V.edges.forEach( function ( e ) {
    var way = ways[e.a+'>'+e.b];
    if( way&&JSON.stringify( way )!==JSON.stringify( b.G.e[e.id].pts ) ) {
      out.push( 'wire '+e.a+'>'+e.b );
    }
  } );
  return out;
}

/** The figure as text, the same whatever the numbers of its wires are */
function drawing( f ) {
  return JSON.stringify( [
    f.V.order.slice().sort().map( function ( id ) { return [id, f.G.n[id]]; } )
   ,f.V.edges.map( function ( e ) { return [e.a+'>'+e.b, f.G.e[e.id].pts]; } ).sort( function ( a, b ) { return a[0]<b[0] ? -1 : 1; } )
  ] );
}

/** Rules that a figure breaks. In very narrow places a new wire may run
    across a text. */
function faults( f ) {
  return check( f.V, f.G, f.S.upf&&f.S.sup==='only' ? 'io' : f.S.strict, true );
}

function clean( f, name ) {
  var bad = faults( f );
  ok( bad.length===0, name+': rules: '+bad.slice( 0, 3 ).join( ' | ' ) );
}

// ------------------------------------------------- the same view in its places
function again( M, D, list ) {
  Object.keys( list ).forEach( function ( k ) {
    var f = load.figure( M, D, list[k], 16/9, 0.04 );
    var q = RA.places( f.V, f.G );
    var g = hold( M, D, f.S, q );
    ok( !!g.G&&RD.svgFile( f.V, f.G, null )===RD.svgFile( g.V, g.G, null ), k+': the same view in its places is the same drawing' );
    same( g.T===q, true, k+': there is nothing to remember' );
    g = hold( M, D, f.S, RA.unpack( JSON.parse( JSON.stringify( RA.pack( q ) ) ), function () { return true; } ) );
    ok( !!g.G&&RD.svgFile( f.V, f.G, null )===RD.svgFile( g.V, g.G, null ), k+': also after the places were in a file' );
  } );
}

// ------------------------------------------------------- signals of the sample
function signals( M, D ) {
  var f = load.figure( M, D, {}, 16/9, 0.3 );
  var q = RA.places( f.V, f.G );
  var first = RD.svgFile( f.V, f.G, null );
  var all = RI.list( M, f.S, f.V );
  var lines = all.filter( function ( s ) { return s.on; } );
  var S;
  var a;
  var b;
  ok( all.length>40&&lines.length>30, 'the sample has many signals: '+all.length+', '+lines.length );
  // one after the other goes and comes back
  lines.forEach( function ( s ) {
    S = clone( f.S );
    RI.change( S, [s], false );
    a = hold( M, D, S, q );
    ok( !!a.G&&a.V.edges.length<f.V.edges.length, s.name+' is hidden' );
    same( moved( f, a ), [], s.name+' is hidden: nothing moves' );
    clean( a, s.name+' is hidden' );
    S = clone( S );
    RI.change( S, [s], true );
    b = hold( M, D, S, a.T );
    ok( !!b.G&&RD.svgFile( b.V, b.G, null )===first, s.name+' is back: the drawing is the first one' );
  } );
  // all of them
  S = clone( f.S );
  RI.change( S, all, false );
  a = hold( M, D, S, q );
  same( [a.V.edges.length, moved( f, a )], [0, []], 'all signals are hidden, the blocks stay' );
  RI.change( S, all, true );
  b = hold( M, D, S, a.T );
  same( [b.why, RI.list( M, S, b.V ).filter( function ( s ) { return !s.on; } ).length], ['', 0], 'all signals are shown, clocks and resets as wires, too' );
  same( moved( f, b ), [], 'nothing has moved' );
  clean( b, 'all signals' );
  // clocks and resets
  a = hold( M, D, Object.assign( clone( f.S ), { clk: 'line' } ), q );
  same( [a.why, moved( f, a )], ['', []], 'clock lines find their way' );
  ok( a.V.edges.length>=f.V.edges.length+8, 'and are drawn: '+f.V.edges.length+', '+a.V.edges.length );
  clean( a, 'clock lines' );
  b = hold( M, D, Object.assign( clone( f.S ), { clk: 'line', rst: 'line' } ), a.T );
  same( [b.why, moved( a, b )], ['', []], 'reset lines, too, and the clock lines stay' );
  clean( b, 'clock and reset lines' );
  a = hold( M, D, Object.assign( clone( f.S ), { rst: 'line' } ), b.T );
  same( moved( b, a ), [], 'the clock lines go, the reset lines stay' );
  b = hold( M, D, clone( f.S ), a.T );
  ok( RD.svgFile( b.V, b.G, null )===first, 'without both the drawing is the first one again' );
}

// ------------------------------------------------------- room for new wires
function narrow( M, D ) {
  var f = load.figure( M, D, { grp: load.dma( M, D ) }, 16/9, 2 );
  var q = RA.places( f.V, f.G );
  var text = JSON.stringify( q );
  var a = hold( M, D, Object.assign( clone( f.S ), { clk: 'line' } ), q );
  var b;
  var c;
  same( [a.why, a.wider, moved( f, a )], ['', false, []], 'a narrow figure: the clock lines have room' );
  b = hold( M, D, Object.assign( clone( f.S ), { clk: 'line', rst: 'line' } ), a.T );
  same( [b.why, b.wider, moved( a, b )], ['', true, []], 'clock and reset lines do not all fit between two columns of blocks: these move apart, nothing else changes' );
  ok( b.G.w>a.G.w&&b.G.w<=a.G.w+48&&b.G.h<=a.G.h+16, 'only as much as is needed: '+a.G.w+' x '+a.G.h+', '+b.G.w+' x '+b.G.h );
  clean( b, 'a narrow figure, clock and reset lines' );
  c = hold( M, D, Object.assign( clone( f.S ), { clk: 'line' } ), b.T );
  same( [c.wider, moved( b, c )], [false, []], 'the reset lines go, the room stays' );
  c = hold( M, D, Object.assign( clone( f.S ), { clk: 'line', rst: 'line' } ), c.T );
  same( [c.wider, drawing( c )===drawing( b )], [false, true], 'and nothing moves any more' );
  same( JSON.stringify( q )===text, true, 'the places from before are untouched, so that undo leads back to them' );
  // strips of room anywhere: the same drawing, only wider or higher
  [['x', 8, 16], ['x', 428, 16], ['x', 600, 64], ['x', 1000, 8], ['y', 100, 16], ['y', 346, 32], ['y', 500, 64], ['y', 690, 16]].forEach( function ( s ) {
    var name = 'a strip of '+s[2]+' px at '+s[0]+' '+s[1];
    var W = RA.widen( b.T, { axis: s[0], at: s[1]+0.5, by: s[2] } );
    var g = hold( M, D, clone( b.S ), W );
    g.wider = true;
    same( [g.why, moved( b, g )], ['', []], name+': the order stays' );
    clean( g, name );
    same( [g.G.w-b.G.w, g.G.h-b.G.h], s[0]==='x' ? [s[2], 0] : [0, s[2]], name+': the size' );
  } );
}

// ----------------------------------------------------- when there is no place
function limits( M, D ) {
  var f = load.figure( M, D, {}, 16/9, 0.04 );
  var q = RA.places( f.V, f.G );
  var a = hold( M, D, Object.assign( clone( f.S ), { depth: 2 } ), q );
  var b;
  var g;
  same( [a.G, a.why], [null, 'open'], 'opening a level needs a new arrangement' );
  a = hold( M, D, Object.assign( clone( f.S ), { upf: true } ), q );
  same( [a.G, a.why], [null, 'open'], 'isolation cells in a closed block, too' );
  // closing is possible: the block keeps its size
  f = load.figure( M, D, { depth: 2 }, 16/9, 0.04 );
  q = RA.places( f.V, f.G );
  a = hold( M, D, Object.assign( clone( f.S ), { ex: { 'soc_top/u_noc_ss': 0 } } ), q );
  same( [a.why, moved( f, a )], ['', []], 'a level is closed, the block stays as large as it is' );
  clean( a, 'a level is closed' );
  b = hold( M, D, clone( f.S ), a.T );
  ok( drawing( b )===drawing( f ), 'opened again, everything in it is where it was' );
  // registers and logic are put into free places, or the block gets longer
  g = load.figure( M, D, { root: ['soc_top', 'u_periph_ss'], depth: 2 }, 16/9, 0.04 );
  q = RA.places( g.V, g.G );
  a = hold( M, D, Object.assign( clone( g.S ), { clk: 'line', rst: 'line' } ), q );
  same( [a.why, moved( g, a )], ['', []], 'one level down: clock and reset lines' );
  clean( a, 'one level down' );
  b = hold( M, D, clone( g.S ), a.T );
  same( [b.G.w, b.G.h], [g.G.w, g.G.h], 'room that was added at the lower edge is given back' );
}

// ----------------------------------------------------------- places in a file
function files( M, D ) {
  var f = load.figure( M, D, { depth: 2 }, 16/9, 0.04 );
  var q = RA.places( f.V, f.G );
  var text = JSON.stringify( RA.pack( q ) );
  var yes = function () { return true; };
  var back;
  var bad;
  ok( JSON.stringify( plain( RA.unpack( JSON.parse( text ), yes ) ) )===JSON.stringify( plain( q ) ), 'packed and unpacked' );
  ok( text.length<40000, 'the text is short: '+text.length+' characters for '+f.V.edges.length+' wires' );
  back = RA.unpack( JSON.parse( text ), function ( id ) { return id.indexOf( 'u_noc_ss' )<0; } );
  ok( Object.keys( back.n ).length>5&&Object.keys( back.n ).concat( Object.keys( back.p ), Object.keys( back.e ), Object.keys( back.l ) ).every( function ( k ) { return k.indexOf( 'u_noc_ss' )<0; } ), 'a block that is gone leaves its place, with its ports and wires' );
  bad = [null, {}, [], 7, 'x', { w: 1, h: 1, n: [], p: [], e: [], l: [] }];
  [[0, 'n', 1, 'x'], [0, 'n', 3, null], [0, 'p', 2, 'x'], [0, 'e', 5, 'x'], [0, 'e', 0, 99999]].forEach( function ( c ) {
    var o = JSON.parse( text );
    o[c[1]][c[0]][c[2]] = c[3];
    bad.push( o );
  } );
  same( bad.slice( 0, -1 ).map( function ( o ) {
    try {
      return RA.unpack( o, yes );
    } catch( err ) {
      return String( err );
    }
  } ), bad.slice( 0, -1 ).map( function () { return null; } ), 'texts that are no places are refused' );
  ok( Object.keys( RA.unpack( bad[bad.length-1], yes ).e ).length===Object.keys( q.e ).length-1, 'a wire without a port is left out' );
}

// ------------------------------------------------------- the list of signals
function lists( M, D, F, N ) {
  var S = RC.defaults( D );
  var all = RI.list( M, S, view( M, D, S ) );
  function of( name ) {
    return all.filter( function ( s ) { return s.name===name; } );
  }
  function on( s ) {
    return RI.list( M, s, view( M, D, s ) ).filter( function ( r ) { return r.on; } ).map( function ( r ) { return r.name; } );
  }
  var axis = of( 'eth_rx_axis <AXI-Stream>' );
  var valid = of( 'eth_rx_axis_tvalid[1:0]' );
  var before = on( S );
  var html;
  same( [axis.length, valid.length], [1, 1], 'a bundle, and one of its signals with a wire of its own' );
  same( of( 'm_axi_sram <AXI>' ).map( function ( s ) { return [s.ends, s.nets.length, s.on]; } ), [['u_noc_ss - u_axi_sram', 21, true]], 'a bundle with the blocks that it joins' );
  same( of( 'clk_sys' ).map( function ( s ) { return [s.cls, s.on, s.said]; } ), [['clk', false, true]], 'a clock whose name is at its ports' );
  same( all.map( function ( s ) { return s.name; } ), all.map( function ( s ) { return s.name; } ).slice().sort( function ( a, b ) { return a.localeCompare( b, 'en', { numeric: true } ); } ), 'by name' );
  RI.change( S, axis, false );
  same( before.filter( function ( n ) { return on( S ).indexOf( n )<0; } ), ['eth_rx_axis <AXI-Stream>', 'eth_rx_axis_tvalid[1:0]'], 'a hidden bundle takes all its signals along' );
  RI.change( S, valid, true );
  same( before.filter( function ( n ) { return on( S ).indexOf( n )<0; } ), ['eth_rx_axis <AXI-Stream>'], 'one of them comes back alone' );
  RI.change( S, axis, true );
  same( [on( S ), S.hEdge], [before, {}], 'and then the bundle' );
  RI.change( S, valid, false );
  same( before.filter( function ( n ) { return on( S ).indexOf( n )<0; } ), ['eth_rx_axis_tvalid[1:0]'], 'one signal is hidden, the bundle stays' );
  // clocks: a wire, a name, nothing
  S = RC.defaults( D );
  RI.change( S, of( 'clk_sys' ), true );
  same( [S.wire, on( S ).indexOf( 'clk_sys' )>=0], [{ 'soc_top:clk_sys': 'line' }, true], 'one clock as wires' );
  RI.change( S, of( 'clk_sys' ), false );
  same( [S.wire, S.hEdge], [{}, {}], 'and as names, as before' );
  S.clk = 'line';
  RI.change( S, of( 'clk_sys' ), false );
  same( [S.wire, on( S ).indexOf( 'clk_sys' )], [{ 'soc_top:clk_sys': 'label' }, -1], 'all clocks are wires, but one' );
  S = Object.assign( RC.defaults( D ), { fan: 2 } );
  html = RI.list( M, S, view( M, D, S ) ).filter( function ( s ) { return s.said&&s.cls!=='clk'&&s.cls!=='rst'; } );
  RI.change( S, html, true );
  ok( html.length&&RI.list( M, S, view( M, D, S ) ).filter( function ( s ) { return s.said&&s.cls!=='clk'&&s.cls!=='rst'; } ).length===0, 'signals with many ends that are only names can be wires, too: '+html.length );
  // to look for some of them
  S = RC.defaults( D );
  function fits( text, q ) {
    return !q||text.indexOf( q )>=0;
  }
  same( RI.find( all, 'dma_wa', fits ).map( function ( s ) { return s.name; } ), ['dma_wa_adr[31:0]', 'dma_wa_len[7:0]', 'dma_wa_rdy', 'dma_wa_vld'], 'looked for by name' );
  same( RI.find( all, 'awaddr', fits ).map( function ( s ) { return s.name; } ), ['m_axi <AXI>', 'm_axi_sram <AXI>'], 'or by a signal of a bundle' );
  html = RI.pane( RI.find( all, 'dma_wa', fits ), all.length, 'dma_wa' );
  same( [( html.match( /data-sw=/g )||[] ).length, ( html.match( / checked/g )||[] ).length, html.indexOf( '一致した信号を隠す' )>0, html.indexOf( all.length+' 本のうち 4 本が一致し、4 本を線で表示中' )>0], [4, 4, true, true], 'the rows of the tab' );
  html = RI.pane( [], all.length, 'zzz' );
  same( ( html.match( / disabled/g )||[] ).length, 2, 'without a hit there is nothing to switch' );
  // what is hidden by the display of the test is still in the list
  S = Object.assign( RC.defaults( F ), { dft: true, dfs: 'only', depth: 2 } );
  N.rows = RI.list( N, S, view( N, F, S ) );
  ok( N.rows.some( function ( s ) { return !s.on&&!s.said; } )&&N.rows.some( function ( s ) { return s.on; } ), 'with the signals of the test only, the others are in the list' );
}

// --------------------------------------------------------- random changes
var OPS = {
  hide: function ( S, V, pick ) {
    var e = pick( V.edges );
    if( e&&!e.upf ) {
      Object.keys( e.nets ).forEach( function ( n ) { S.hEdge[e.mod+':'+n] = 1; } );
    }
  }
 ,show: function ( S, V, pick ) {
    delete S.hEdge[pick( Object.keys( S.hEdge ) )];
  }
 ,showall: function ( S ) {
    S.hEdge = {};
  }
 ,clk: function ( S, V, pick ) {
    S.clk = pick( ['line', 'label', 'hide'] );
  }
 ,rst: function ( S, V, pick ) {
    S.rst = pick( ['line', 'label', 'hide'] );
  }
 ,wire: function ( S, V, pick ) {
    var p = pick( Object.keys( V.ports ).map( function ( k ) { return V.ports[k]; } ).filter( function ( q ) { return q.word; } ) );
    if( p ) {
      S.wire[p.word.k] = pick( ['line', 'label'] );
    }
  }
 ,reg: function ( S, V, pick, M ) {
    var n = pick( V.order.map( function ( i ) { return V.nodes[i]; } ).filter( function ( q ) { return q.kind==='inst'&&q.open&&M.mod( q.mid ).regs.length; } ) );
    var k = n ? n.mod+':'+pick( M.mod( n.mid ).regs ).n : '';
    if( n ) {
      S.regSel[k] = S.regSel[k] ? 0 : 1;
    }
  }
 ,cloud: function ( S ) {
    S.cloud = !S.cloud;
  }
 ,nc: function ( S ) {
    S.nc = !S.nc;
  }
 ,bundle: function ( S ) {
    S.bundle = !S.bundle;
  }
 ,fan: function ( S, V, pick ) {
    S.fan = pick( [0, 4, 8] );
  }
 ,dft: function ( S, V, pick ) {
    S.dft = !S.dft;
    S.dfs = pick( ['', 'dim', 'only'] );
  }
 ,close: function ( S, V, pick ) {
    var n = pick( V.order.map( function ( i ) { return V.nodes[i]; } ).filter( function ( q ) { return q.kind==='inst'&&q.open&&q.id!==V.root; } ) );
    if( n ) {
      S.ex[n.id] = 0;
    }
  }
};
var OFTEN = ['hide', 'hide', 'hide', 'hide', 'show', 'show', 'showall', 'clk', 'clk', 'rst', 'rst', 'wire', 'wire', 'reg', 'cloud', 'nc', 'bundle', 'fan', 'dft', 'close'];

function random( D, M, start, name ) {
  var insts = [];
  var count = { '': 0, wider: 0, open: 0, room: 0, way: 0 };
  var switched = 0;
  var lost = 0;
  var slow = 0;
  var through = 0;
  var apart = 0;
  var seed;
  var step;
  var rng;
  var S;
  var op;
  var f;
  var g;
  var seen;
  var bad;
  var cuts;
  function pick( list ) {
    return list[Math.floor( rng()*list.length )];
  }
  function walk( p, mid, depth ) {
    if( M.mod( mid ).insts.length||M.mod( mid ).regs.length ) {
      insts.push( p );
    }
    if( depth<3 ) {
      M.mod( mid ).insts.forEach( function ( i ) { walk( p.concat( [i.n] ), i.m, depth+1 ); } );
    }
  }
  walk( [D.tops[0][0]], D.tops[0][1], 0 );
  for( seed=1; seed<=SERIES; seed++ ) {
    rng = RL.rng( seed );
    f = load.figure( M, D, Object.assign( {}, start, { root: rng()<0.5 ? [D.tops[0][0]] : pick( insts ), depth: 1+Math.floor( rng()*2 ), clk: rng()<0.4 ? 'line' : 'label', reg: rng()<0.3 ? 'all' : 'none' } ), 16/9, 0.04 );
    f.T = RA.places( f.V, f.G );
    f.S = clone( f.S );
    f.cuts = 0;
    seen = {};
    for( step=0; step<8; step++ ) {
      op = pick( OFTEN );
      S = clone( f.S );
      OPS[op]( S, f.V, pick, M );
      g = hold( M, D, S, f.T );
      count[g.wider ? 'wider' : g.why] += 1;
      apart += g.wider&&['hide', 'show', 'showall', 'clk', 'rst', 'wire'].indexOf( op )>=0 ? 1 : 0;
      slow = Math.max( slow, g.ms );
      if( ['hide', 'show', 'showall', 'clk', 'rst', 'wire'].indexOf( op )>=0 ) {
        switched += 1;
        lost += g.G ? 0 : 1;
      }
      if( !g.G ) {
        // arranged again, as the page does it
        f = load.figure( M, D, S, 16/9, 0.04 );
        f.T = RA.places( f.V, f.G );
        f.S = S;
        f.cuts = 0;
        seen = {};
        continue;
      }
      bad = faults( g );
      cuts = bad.filter( function ( b ) { return /^wire cuts/.test( b ); } ).length;
      through += cuts>f.cuts ? 1 : 0;
      g.cuts = cuts;
      bad = bad.filter( function ( b ) { return !/^wire cuts/.test( b ); } ).concat( moved( f, g ) );
      ok( bad.length===0, name+' '+seed+'.'+step+' '+op+': '+bad.slice( 0, 3 ).join( ' | ' ) );
      op = JSON.stringify( [g.V.order.slice().sort(), g.V.edges.map( function ( e ) { return e.a+'>'+e.b; } ).sort()] );
      seen = g.wider ? {} : seen;
      if( seen[op] ) {
        ok( seen[op]===drawing( g ), name+' '+seed+'.'+step+': seen before, and drawn the same' );
      }
      seen[op] = drawing( g );
      f = g;
    }
  }
  console.log( name+': '+JSON.stringify( count )+', signals switched '+switched+' times: '+apart+' times blocks moved apart, '+lost+' new arrangements, a wire across a text '+through+', slowest '+slow+' ms' );
  ok( lost===0, name+': signals always find a way: '+lost+' of '+switched+' did not' );
  ok( apart<=switched*0.05, name+': mostly without moving anything: '+apart+' of '+switched );
  ok( through<=SERIES*8*0.03, name+': seldom across a text: '+through );
}

// ------------------------------------------------------------- a large level
function large() {
  var rng = RL.rng( 5 );
  var mods = [];
  var body = [];
  var nets = [];
  var outs = [];
  var file = path.join( tmp, 'large.sv' );
  var D;
  var M;
  var f;
  var g;
  var i;
  function n( a, b ) {
    return a+Math.floor( rng()*( b-a+1 ) );
  }
  for( i=0; i<60; i++ ) {
    outs.push( n( 3, 10 ) );
  }
  outs.forEach( function ( many, b ) {
    var ports = ['input logic clk', 'input logic rst_n'];
    var con = ['.clk( clk_'+b%3+' )', '.rst_n( rst_n_'+b%2+' )'];
    var k;
    var from;
    for( k=n( 3, 12 ); k>0; k-- ) {
      from = Math.min( 59, Math.max( 0, b+n( -6, 6 ) ) );
      ports.push( 'input logic [31:0] i'+k );
      con.push( '.i'+k+'( w_'+from+'_'+n( 1, outs[from] )+' )' );
    }
    for( k=1; k<=many; k++ ) {
      ports.push( 'output logic [31:0] o'+k );
      con.push( '.o'+k+'( w_'+b+'_'+k+' )' );
      nets.push( '  logic [31:0] w_'+b+'_'+k+';' );
    }
    mods.push( 'module blk'+b+' ( '+ports.join( ', ' )+' );\nendmodule' );
    body.push( '  blk'+b+' u_blk'+b+' ( '+con.join( ', ' )+' );' );
  } );
  fs.writeFileSync( file, mods.join( '\n' )+'\nmodule wide_top ( input logic clk_0, input logic clk_1, input logic clk_2, input logic rst_n_0, input logic rst_n_1 );\n'+nets.join( '\n' )+'\n'+body.join( '\n' )+'\nendmodule\n' );
  D = load.extract( ['--top', 'wide_top', file] );
  M = load.model( D );
  f = load.figure( M, D, {}, 16/9, 0.04 );
  g = hold( M, D, Object.assign( clone( f.S ), { clk: 'line', rst: 'line' } ), RA.places( f.V, f.G ) );
  same( [g.why, moved( f, g ), g.V.edges.length-f.V.edges.length], ['', [], 120], '60 blocks: 120 clock and reset lines are led through a figure with '+f.V.edges.length+' wires' );
  g.bad = faults( g ).filter( function ( b ) { return !/^wire cuts/.test( b ); } );
  same( g.bad, [], '60 blocks: rules' );
  ok( g.ms<15000, '60 blocks: in '+g.ms+' ms' );
  console.log( '60 blocks, '+f.V.edges.length+' wires: '+g.ms+' ms for 120 more' );
}

var SOC = load.sample();
var MSOC = load.model( SOC );
var DFT = load.dft();
var MDFT = load.model( DFT, { stage: 'dft' } );
var BENCH = load.bench();
var MBENCH = load.model( BENCH );
var FLOW = load.flow();
var MFLOW = load.model( FLOW, { stage: 'dft' } );

again( MSOC, SOC, load.views( MSOC, SOC ) );
again( MBENCH, BENCH, load.benches() );
Object.keys( load.stages() ).forEach( function ( k ) {
  var one = {};
  one[k] = load.stages()[k];
  again( load.model( FLOW, one[k] ), FLOW, one );
} );
again( load.model( DFT ), DFT, load.dfts() );
signals( MSOC, SOC );
narrow( MSOC, SOC );
limits( MSOC, SOC );
files( MSOC, SOC );
lists( MSOC, SOC, DFT, load.model( DFT ) );
random( SOC, MSOC, {}, 'soc_top' );
random( DFT, MDFT, { stage: 'dft' }, 'dft' );
random( BENCH, MBENCH, {}, 'testbench' );
random( FLOW, MFLOW, { stage: 'dft' }, 'flow' );
large();
T.done( 'test_hold' );
