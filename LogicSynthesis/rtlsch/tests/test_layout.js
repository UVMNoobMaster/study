#!/usr/bin/env node
/* Layout: wires are as straight as they can be, the figure gets the ratio
   asked for, nothing disappears, and the drawing rules hold - on the sample
   and on random designs.
   usage: node tests/test_layout.js [number of random designs] */
'use strict';

var fs = require( 'fs' );
var os = require( 'os' );
var path = require( 'path' );
var run = require( 'child_process' ).spawnSync;
var ROOT = path.join( __dirname, '..' );
var RC = global.RC = require( path.join( ROOT, 'src', 'core.js' ) );
var RL = require( path.join( ROOT, 'src', 'layout.js' ) );
var check = require( './drawing_rules.js' );
var passed = 0;
var failed = 0;
var RATIOS = [16/9, 4/3, 1, 297/210, 210/297, 21/9, 9/16, 1/3, 5, 0]; // 0: no frame

function ok( cond, name ) {
  if( cond ) {
    passed += 1;
  } else {
    failed += 1;
    console.log( 'FAIL '+name );
  }
}

function finish( gen ) {
  var r = gen.next();
  while( !r.done ) {
    r = gen.next();
  }
  return r.value;
}

function arrange( V, S, ratio, seed, effort ) {
  var list = finish( RL.search( V, S, ratio, { seed: seed, effort: effort } ) );
  return { list: list, G: RL.draw( V, S, ratio, list[0] ) };
}

function verify( V, G, ratio, name, strict ) {
  var bad = check( V, G, strict );
  ok( bad.length===0, name+' rules: '+bad.slice( 0, 3 ).join( ' | ' ) );
  ok( !ratio||Math.abs( G.w/G.h/ratio-1 )<0.01, name+' ratio '+( G.w/G.h ).toFixed( 3 )+' instead of '+ratio.toFixed( 3 ) );
}

/** Most wires that could be straight at all: at a port one of them at best
    (largest matching between the ports where wires start and end). */
function bound( V ) {
  var to = {};
  var from = {};
  var n = 0;
  V.edges.forEach( function ( e ) { ( from[e.box+e.a] = from[e.box+e.a]||[] ).push( e.box+e.b ); } );
  function find( a, seen ) {
    return from[a].some( function ( b ) {
      if( seen[b] ) {
        return false;
      }
      seen[b] = 1;
      if( !to[b]||find( to[b], seen ) ) {
        to[b] = a;
        return true;
      }
      return false;
    } );
  }
  Object.keys( from ).forEach( function ( a ) { n += find( a, {} ) ? 1 : 0; } );
  return n;
}

// ---------------------------------------------------------------- the sample
( function () {
  var tmp = fs.mkdtempSync( path.join( os.tmpdir(), 'rtlsch-' ) );
  var json = path.join( tmp, 'd.json' );
  var res = run( 'python3', [path.join( ROOT, 'src', 'rtlsch.py' ), '--top', 'soc_top', path.join( ROOT, 'sample', 'rtl' ), '-o', path.join( tmp, 'd.html' ), '--json', json] );
  var D;
  var M;
  var img = ['soc_top', 'u_img_ss'];
  var views = {
    'depth 1': {}, 'depth 2': { depth: 2 }, 'depth 3': { depth: 3 }
   ,'clock and reset wires': { clk: 'line', rst: 'line' }
   ,'all wires at two levels': { depth: 2, clk: 'line', rst: 'line' }
   ,'bundle made by hand': { depth: 2, grp: 'dma' }
   ,'single signals': { bundle: false }
   ,'registers and logic': { root: img, depth: 3, reg: 'all', comb: true, clk: 'line', rst: 'line' }
   ,'no texts': { depth: 2, name: false, width: false, net: false }
   ,'wide spacing': { depth: 2, lay: { gap: 2 } }
   ,'narrow spacing': { depth: 2, lay: { gap: 0 } }
   ,'inputs left, outputs right': { depth: 2, strict: 'io' }
  };
  // share of the possible straight wires that must be reached
  var goals = { 'depth 1': 0.93, 'depth 2': 0.75, 'depth 3': 0.65, 'bundle made by hand': 0.65, 'clock and reset wires': 0.7 };
  if( res.status!==0 ) {
    console.log( String( res.stderr ) );
    process.exit( 1 );
  }
  D = JSON.parse( fs.readFileSync( json, 'utf8' ) );
  M = new RC.Model( D );
  Object.keys( views ).forEach( function ( name ) {
    var S = Object.assign( RC.defaults( D ), views[name] );
    var L;
    if( S.grp==='dma' ) {
      S.grp = {};
      L = RC.links( M, S, 'soc_top', 'soc_top/u_legacy_dma', 'soc_top/u_noc_ss' );
      S.grp = { g1: RC.bind( M, S, L, L.list, { name: 'dma', proto: 'AXI', from: 'a', far: true } ) };
    }
    RATIOS.forEach( function ( ratio ) {
      var V = RC.build( M, S );
      var a = arrange( V, S, ratio, 1, 0.4 );
      var got = RC.score( V, a.G ).straight;
      verify( V, a.G, ratio, name+' '+ratio.toFixed( 2 ), S.strict );
      // narrow frames force the blocks into few columns
      if( goals[name]&&( !ratio||( ratio>1&&ratio<3 ) ) ) {
        ok( got>=goals[name]*bound( V ), name+' '+ratio.toFixed( 2 )+': '+got+' straight wires of '+bound( V )+' possible ones' );
      }
    } );
  } );
  // every arrangement that is offered obeys the rules, and they repeat
  ( function () {
    var S = RC.defaults( D );
    var V = RC.build( M, S );
    var a = arrange( V, S, 16/9, 1, 1 );
    var b = arrange( V, S, 16/9, 1, 1 );
    ok( a.list.length>=4, 'several arrangements are offered' );
    ok( JSON.stringify( a.list )===JSON.stringify( b.list ), 'same seed, same arrangements' );
    ok( JSON.stringify( a.G )===JSON.stringify( b.G ), 'same arrangement, same figure' );
    a.list.forEach( function ( map, i ) { verify( V, RL.draw( V, S, 16/9, map ), 16/9, 'alternative '+i ); } );
    // an old arrangement survives the opening of a block
    S.ex = { 'soc_top/u_img_ss': 1 };
    b = RC.build( M, S );
    b = finish( RL.search( b, S, 16/9, { seed: 1, effort: 0.4, old: a.list[0], stay: 0.25 } ) )[0].soc_top;
    ok( kept( a.list[0].soc_top, b )>=5, 'most blocks keep their column when one is opened: '+kept( a.list[0].soc_top, b )+' of 7' );
  }() );
  // a saved arrangement is still usable after the design has changed
  ( function () {
    var S = Object.assign( RC.defaults( D ), { depth: 2 } );
    var V = RC.build( M, S );
    var map = JSON.parse( JSON.stringify( arrange( V, S, 16/9, 1, 0.4 ).list[0] ) );
    map.soc_top[0].push( '/u_removed_block', map.soc_top[1][0] );
    map.soc_top[1].shift();
    map.soc_top.pop();
    delete map['soc_top/u_img_ss'];
    verify( V, RL.draw( V, S, 16/9, map ), 16/9, 'arrangement of an older design' );
    ok( finish( RL.search( V, S, 4/3, { seed: 1, effort: 0.4, old: map, stay: 0.25 } ) ).length>0, 'and can be the start of a new one' );
  }() );
  // the rules themselves notice faults
  ( function () {
    var S = RC.defaults( D );
    var V = RC.build( M, S );
    var map = arrange( V, S, 16/9, 1, 0.4 ).list[0];
    var faults = {
      'wire missing': function ( G ) {
        delete G.e.e3;
      }
     ,'block missing': function ( G ) {
        delete G.n['soc_top/u_cpu_ss'];
      }
     ,'text missing': function ( G ) {
        V.edges.forEach( function ( e ) { G.e[e.id].lab = []; } );
      }
     ,'blocks overlap': function ( G ) {
        G.n['soc_top/u_cpu_ss'].x = G.n['soc_top/u_noc_ss'].x;
        G.n['soc_top/u_cpu_ss'].y = G.n['soc_top/u_noc_ss'].y;
      }
     ,'wire does not reach its port': function ( G ) {
        G.e.e0.pts[0][0][1] += 16;
      }
     ,'wire runs through a block': function ( G ) {
        var q = G.n['soc_top/u_img_ss'];
        var line = G.e.e0.pts[0];
        line.splice( 1, 0, [q.x+q.w/2, line[0][1]], [q.x+q.w/2, q.y+q.h/2] );
      }
     ,'two nets on one line': function ( G ) {
        G.e.e1.pts[0].splice( 1, 0, G.e.e2.pts[0][0], G.e.e2.pts[0][1] );
      }
    };
    Object.keys( faults ).forEach( function ( name ) {
      var G = RL.draw( V, S, 16/9, map );
      faults[name]( G );
      ok( check( V, G ).join().indexOf( name )>=0, 'the rules notice: '+name );
    } );
  }() );
  function kept( a, b ) {
    var n = 0;
    a.forEach( function ( c, k ) {
      c.forEach( function ( i ) { n += b[k]&&b[k].indexOf( i )>=0 ? 1 : 0; } );
    } );
    return n;
  }
}() );

// ------------------------------------------------------------ random designs
function random( seed ) {
  var R = RL.rng( seed );
  var V = { nodes: {}, ports: {}, edges: [], order: [], root: 't' };
  var deep = 1+any( 3 );
  var dense = [0.5, 1, 2, 4][any( 4 )];

  function any( n ) {
    return Math.floor( R()*n );
  }
  function name( p, n ) {
    return p+'_'+'abcdefghijklmnopqrstuvwxyz'.slice( 0, 1+any( n ) );
  }
  function port( id, i, kind ) {
    var pid = id+'|p'+i;
    var k = R();
    var d = k<0.5 ? 'i' : ( k<0.93 ? 'o' : 'io' );
    if( kind!=='inst' ) {
      d = i>0&&k<0.7 ? 'i' : 'o';
    }
    V.ports[pid] = {
      id: pid, node: id, key: 'p'+i, name: name( 'p', 18 ), range: R()<0.4 ? '[31:0]' : '', d: d
     ,kind: kind==='inst' ? 'port' : 'pin', cls: ['dat', 'sig', 'bus', 'clk'][any( 4 )], nc: false, w: 1
    };
    return pid;
  }
  function node( id, up, kind ) {
    var n = { id: id, kind: kind, name: name( 'u', 14 ), mod: name( 'm', 14 ), ports: [], kids: [], parent: up, w: 1+any( 40 ), regs: [1], combs: [2], comb: { tx: 'x = '+name( 'a', 20 ) } };
    var count = kind==='inst' ? any( up ? 10 : 14 ) : 1+any( 4 );
    var i;
    V.nodes[id] = n;
    V.order.push( id );
    for( i=0; i<count; i++ ) {
      n.ports.push( port( id, i, kind ) );
    }
    return n;
  }
  function wires( n ) {
    var all = n.kids.reduce( function ( a, k ) { return a.concat( V.nodes[k].ports ); }, [] );
    var src = n.ports.filter( function ( p ) { return V.ports[p].d!=='o'; } ).concat( all.filter( function ( p ) { return V.ports[p].d!=='i'; } ) );
    var dst = n.ports.filter( function ( p ) { return V.ports[p].d!=='i'; } ).concat( all.filter( function ( p ) { return V.ports[p].d!=='o'; } ) );
    var seen = {};
    var i;
    var a;
    var b;
    var e;
    var fresh;
    if( !src.length||!dst.length ) {
      return;
    }
    for( i=0; i<dst.length*dense; i++ ) {
      a = src[any( src.length )];
      b = R()<0.06 ? src[any( src.length )] : dst[any( dst.length )];
      fresh = a!==b&&!seen[a+b]&&!seen[b+a];
      if( fresh ) {
        e = { id: 'e'+V.edges.length, a: a, b: b, cls: ['dat', 'sig', 'bus', 'clk', 'rst'][any( 5 )], nets: {}, box: n.id, label: '' };
        if( !seen[a]&&R()<0.5 ) {
          e.label = name( 'net', 16 );
        }
        seen[a] = 1;
        seen[a+b] = 1;
        V.edges.push( e );
      }
    }
  }
  function open( n, level ) {
    var count = level ? any( 7 ) : 1+any( 12 );
    var i;
    var k;
    n.open = true;
    for( i=0; i<count; i++ ) {
      k = node( n.id+'/k'+i, n.id, R()<0.65 ? 'inst' : ['reg', 'comb', 'cloud'][any( 3 )] );
      n.kids.push( k.id );
      if( k.kind==='inst'&&level+1<deep ) {
        if( R()<0.45 ) {
          open( k, level+1 );
        }
      }
    }
    wires( n );
  }
  open( node( 't', null, 'inst' ), 0 );
  return V;
}

( function () {
  var S = { name: true, width: true, hName: {}, hWidth: {}, lay: { gap: 1 } };
  var count = Number( process.argv[2]||300 );
  var i;
  var V;
  for( i=1; i<=count; i++ ) {
    V = random( i );
    S.strict = i%4===0 ? 'io' : '';
    verify( V, arrange( V, S, RATIOS[i%RATIOS.length], i, 0.12 ).G, RATIOS[i%RATIOS.length], 'random design '+i, S.strict );
  }
}() );
console.log( 'test_layout: '+passed+' passed, '+failed+' failed' );
process.exit( failed ? 1 : 0 );
