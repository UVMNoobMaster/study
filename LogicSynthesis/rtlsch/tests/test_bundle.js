#!/usr/bin/env node
/* Bundles made by hand and colours: what is joined, what stays single, how a
   bundle and a colour go on through the levels, and that nothing gets lost.
   usage: node tests/test_bundle.js */
'use strict';

var fs = require( 'fs' );
var os = require( 'os' );
var path = require( 'path' );
var run = require( 'child_process' ).spawnSync;
var ROOT = path.join( __dirname, '..' );
var RC = global.RC = require( path.join( ROOT, 'src', 'core.js' ) );
var RL = require( path.join( ROOT, 'src', 'layout.js' ) );
var check = require( './drawing_rules.js' );
var tmp = fs.mkdtempSync( path.join( os.tmpdir(), 'rtlsch-' ) );
var passed = 0;
var failed = 0;

function ok( cond, name ) {
  if( cond ) {
    passed += 1;
  } else {
    failed += 1;
    console.log( 'FAIL '+name );
  }
}

function same( a, b, name ) {
  var x = JSON.stringify( a );
  var y = JSON.stringify( b );
  ok( x===y, name+( x===y ? '' : ': '+x+' instead of '+y ) );
}

function design( top, source ) {
  var json = path.join( tmp, top+'.json' );
  var res = run( 'python3', [path.join( ROOT, 'src', 'rtlsch.py' ), '--top', top, source, '-o', path.join( tmp, top+'.html' ), '--json', json] );
  if( res.status!==0 ) {
    console.log( String( res.stderr ) );
    process.exit( 1 );
  }
  return JSON.parse( fs.readFileSync( json, 'utf8' ) );
}

/** Every net that is drawn, level by level, whether bundled or not. */
function inventory( V ) {
  var out = {};
  V.edges.forEach( function ( e ) {
    Object.keys( e.nets ).forEach( function ( n ) { out[e.box+' '+n+' '+e.nets[n].join( '-' )] = 1; } );
  } );
  return Object.keys( out ).sort();
}

/** Bundle the signals between two blocks that match a pattern. */
function bundle( M, S, box, a, b, re, o ) {
  var L = RC.links( M, S, box, a, b );
  var picks = L.list.filter( function ( q ) { return q.nets.some( function ( n ) { return re.test( n ); } ); } );
  var g = RC.guess( L, picks );
  M.use( S );
  return RC.bind( M, S, L, picks, Object.assign( { name: 'bus', proto: g.proto, from: g.from, far: true }, o ) );
}

function between( V, a, b ) {
  return V.edges.filter( function ( e ) {
    var p = V.ports[e.a].node;
    var q = V.ports[e.b].node;
    return ( p===a&&q===b )||( p===b&&q===a );
  } );
}

function text( V, node ) {
  return V.nodes[node].ports.map( function ( p ) { return V.ports[p].d+' '+V.ports[p].name+V.ports[p].range; } );
}

// ---------------------------------------------------------------- the sample
( function () {
  var D = design( 'soc_top', path.join( ROOT, 'sample', 'rtl' ) );
  var M = new RC.Model( D );
  var S = RC.defaults( D );
  var V = RC.build( M, S );
  var dma = 'soc_top/u_legacy_dma';
  var noc = 'soc_top/u_noc_ss';
  var plain = JSON.stringify( V );
  var L = RC.links( M, S, 'soc_top', dma, noc );
  var g = RC.guess( L, L.list );
  var made;
  var rows;
  var half;

  function mid( name ) {
    return Object.keys( D.mods ).filter( function ( k ) { return D.mods[k].name===name; } )[0];
  }
  M.use( S );
  same( Object.keys( M.groups( mid( 'legacy_dma' ) ).grp ), [], 'the example is not recognized by its names' );
  same( between( V, dma, noc ).length, 21, '21 single wires at the start' );
  same( L.list.length, 21, 'all of them are offered' );
  same( L.list.filter( function ( q ) { return q.out; } ).length, 12, '12 run from the DMA to the NoC, 9 back' );
  ok( L.list.every( function ( q ) { return !/clk|rst/.test( q.name ); } ), 'clock and reset are not offered' );
  same( L.list.slice( 0, 4 ).map( function ( q ) { return q.name; } ), ['dma_wa_vld', 'dma_wa_rdy', 'dma_wa_adr', 'dma_wa_len'], 'in the order of the source code' );
  same( [g.proto, L[g.from]], ['AXI', dma], 'guessed as AXI that starts at the DMA' );
  same( RC.pairs( V ).map( function ( q ) { return [q.a, q.b, q.nets.length]; } ), [[dma, noc, 21]], 'the only candidate at one level' );

  made = bundle( M, S, 'soc_top', dma, noc, /./, { name: 'm_axi_dma', col: '#7c3aed' } );
  same( made.at.map( function ( a ) { return a.m+' '+a.d+' '+a.n; } ), ['legacy_dma o m_axi_dma', 'noc_ss i m_axi_dma', 'axi_arb2 i m_axi_dma'], 'bundled in every module it passes' );
  // the three port lists belong together name by name
  rows = made.at.map( function ( a ) { return a.p.map( function ( n ) { return n.replace( /^(dma_|s1_)/, '' ); } ).sort(); } );
  same( rows[1], rows[0], 'NoC side has the same signals' );
  same( rows[2], rows[0], 'arbiter side has the same signals' );
  same( rows[0].length, 21, '21 signals each' );

  [1, 2, 3].forEach( function ( depth ) {
    var before;
    var after;
    S = Object.assign( RC.defaults( D ), { depth: depth } );
    before = inventory( RC.build( M, S ) );
    S.grp = { g1: made };
    V = RC.build( M, S );
    after = inventory( V );
    same( after, before, 'depth '+depth+': every net is still there' );
    same( between( V, dma, noc ).map( function ( e ) { return [e.cls, Object.keys( e.nets ).length, e.col]; } ), [['bus', 21, '#7c3aed']], 'depth '+depth+': one thick wire in its colour' );
    ok( text( V, dma ).indexOf( 'o m_axi_dma <AXI>' )>=0&&text( V, noc ).indexOf( 'i m_axi_dma <AXI>' )>=0, 'depth '+depth+': name and kind at both ends' );
    if( depth>1 ) {
      same( between( V, noc, noc+'/u_axi_arb2' ).filter( function ( e ) { return e.col; } ).length, 1, 'depth '+depth+': one coloured wire goes on to the arbiter' );
      ok( between( V, noc+'/u_axi_demux', noc+'/u_axi_arb2' ).every( function ( e ) { return !e.col; } ), 'depth '+depth+': the AXI of the CPU keeps its colour' );
    }
  } );
  // the figure with the bundle obeys the drawing rules
  [16/9, 210/297].forEach( function ( ratio ) {
    var run = RL.search( V, S, ratio, { seed: 1, effort: 0.4 } );
    var r = run.next();
    while( !r.done ) {
      r = run.next();
    }
    same( check( V, RL.draw( V, S, ratio, r.value[0] ) ), [], 'drawing rules at three levels' );
  } );
  S = RC.defaults( D );
  same( JSON.stringify( RC.build( M, S ) ), plain, 'without the bundle the figure is the old one' );

  // not all signals, and only these two blocks
  half = bundle( M, S, 'soc_top', dma, noc, /_(wa|wd|wr)_/, { name: 'wr', far: false } );
  same( half.at.map( function ( a ) { return a.m+' '+a.p.length; } ), ['legacy_dma 12', 'noc_ss 12'], 'only the write channels, only two modules' );
  S.grp = { g1: half };
  V = RC.build( M, S );
  same( between( V, dma, noc ).length, 1+9, 'one bundle and nine single wires' );
  same( inventory( V ), inventory( JSON.parse( plain ) ), 'and nothing is missing' );
  // the rest joins the existing bundle
  L = RC.links( M, S, 'soc_top', dma, noc );
  same( [L.list.length, L.list[0].bus, L.list[0].nets.length], [10, true, 12], 'the bundle is offered as one entry' );
  M.use( RC.defaults( D ) );
  S.grp = { g1: RC.bind( M, RC.defaults( D ), L, L.list, { name: 'all', proto: 'AXI', from: 'a', far: true } ) };
  V = RC.build( M, S );
  same( between( V, dma, noc ).map( function ( e ) { return Object.keys( e.nets ).length; } ), [21], 'a bundle can be extended' );
  // the newest bundle wins where two of them want the same port
  S.grp = { g1: half, g2: made };
  same( Object.keys( RC.alive( M, S ) ), ['g2'], 'a bundle without ports of its own is found' );
  V = RC.build( M, S );
  same( between( V, dma, noc ).length, 1, 'the newer one is drawn' );
  S.bundle = false;
  V = RC.build( M, S );
  same( [between( V, dma, noc ).length, between( V, 'soc_top/u_cpu_ss', noc ).length], [1, 21], 'the switch for bundles found by name leaves those of the user' );

  // ------------------------------------------------------------- colours
  S = RC.defaults( D );
  S.colK = { AXI: '#111111', APB: '#222222', clk: '#333333' };
  V = RC.build( M, S );
  ok( V.edges.every( function ( e ) { return e.type==='AXI' ? e.col==='#111111' : ( e.type==='APB' ? e.col==='#222222' : e.col==='' ); } ), 'colour by kind' );
  same( V.edges.filter( function ( e ) { return e.type==='AXI'; } ).length, 2, 'two AXI are recognized by name' );
  ok( Object.keys( V.ports ).every( function ( k ) { return V.ports[k].cls!=='clk'||V.ports[k].col==='#333333'; } ), 'clock ports have the colour as well' );
  S.grp = { g1: made };
  V = RC.build( M, S );
  same( between( V, dma, noc )[0].col, '#7c3aed', 'the own colour of a bundle comes before the colour of its kind' );
  S.grp.g1 = Object.assign( {}, made, { col: '' } );
  V = RC.build( M, S );
  same( between( V, dma, noc )[0].col, '#111111', 'without an own colour it has the colour of its kind' );

  // one signal, through all levels
  S = Object.assign( RC.defaults( D ), { depth: 3 } );
  V = RC.build( M, S );
  S.paint = { c1: { col: '#c00000', name: 'x', s: RC.signals( M, V, { t: 'p', id: 'soc_top/u_cpu_ss|{m_axi}' } ) } };
  V = RC.build( M, S );
  same( Object.keys( V.ports ).filter( function ( k ) { return V.ports[k].col; } ).sort(), [
    'soc_top/u_cpu_ss/u_cpu_core|{m_axi}', 'soc_top/u_cpu_ss|{m_axi}', 'soc_top/u_noc_ss/u_axi_demux|{s_axi}', 'soc_top/u_noc_ss|{s_axi_cpu}'
  ], 'the AXI of the CPU from the core to the demultiplexer' );
  S.root = ['soc_top', 'u_noc_ss', 'u_axi_demux'];
  V = RC.build( M, S );
  ok( V.ports['soc_top/u_noc_ss/u_axi_demux|{s_axi}'].col==='#c00000', 'also when another level is the top of the figure' );
  // a port that joins several signals
  S = RC.defaults( D );
  V = RC.build( M, S );
  S.paint = { c1: { col: '#c00000', name: 'x', s: RC.signals( M, V, { t: 'e', id: V.edges.filter( function ( e ) { return e.label==='irq_per'; } )[0].id } ) } };
  V = RC.build( M, S );
  same( V.edges.filter( function ( e ) { return e.col; } ).map( function ( e ) { return Object.keys( e.nets ).join(); } ), ['irq_per', 'irq_per'], 'one of three interrupts, on its way to the CPU and to the PMU' );
  ok( !V.ports['soc_top/u_cpu_ss|irq'].col, 'the port they share keeps its colour' );
  S.paint.c1.s = RC.signals( M, V, { t: 'p', id: 'soc_top/u_cpu_ss|irq' } );
  V = RC.build( M, S );
  same( V.edges.filter( function ( e ) { return e.col; } ).length, 6, 'chosen at the port, all three with both branches' );

  // ---------------------------------------------------- clock and reset wires
  S = RC.defaults( D );
  V = RC.build( M, S );
  same( V.edges.filter( function ( e ) { return e.cls==='clk'||e.cls==='rst'; } ).length, 0, 'clock and reset as names at the start' );
  S.clk = 'line';
  S.rst = 'line';
  V = RC.build( M, S );
  same( ['clk', 'rst'].map( function ( c ) { return V.edges.filter( function ( e ) { return e.cls===c; } ).length; } ), [10, 11], 'clocks and resets of all blocks and of the terminals' );
  S = RC.defaults( D );
  S.wire = { 'soc_top:clk_per': 'line', 'soc_top:irq_per': 'label' };
  V = RC.build( M, S );
  same( V.edges.filter( function ( e ) { return e.cls==='clk'; } ).map( function ( e ) { return Object.keys( e.nets ).join(); } ), ['clk_per'], 'a single clock as a wire' );
  ok( !V.edges.some( function ( e ) { return e.nets.irq_per; } )&&V.ports['soc_top/u_periph_ss|irq'].net==='irq_per', 'another signal only as a name' );

  // ------------------------------------------------------------------ files
  S = RC.defaults( D );
  S.grp = { g1: made };
  S.colK = { APB: '#a16207' };
  V = RC.build( M, S );
  ( function () {
    var run = RL.search( V, S, 16/9, { seed: 1, effort: 0.4 } );
    var r = run.next();
    var G;
    var svg;
    var xml;
    while( !r.done ) {
      r = run.next();
    }
    G = RL.draw( V, S, 16/9, r.value[0] );
    svg = RC.svgFile( V, G );
    xml = RC.drawio( V, G, 'x', {} );
    same( ['#7c3aed', '#a16207'].map( function ( c ) { return svg.split( 'stroke="'+c+'"/>' ).length>1&&xml.split( 'strokeColor='+c+';strokeWidth=3' ).length-1; } ), [1, 2], 'colours in the SVG and draw.io files' );
  }() );
}() );

// --------------------------------------------- the same example with a rule file
( function () {
  var D = design( 'soc_top', path.join( ROOT, 'sample', 'rtl' ) );
  var M;
  D.ifdefs = JSON.parse( fs.readFileSync( path.join( ROOT, 'sample', 'legacy_axi_ifdef.json' ), 'utf8' ) );
  M = new RC.Model( D );
  [[1, 1], [2, 3]].forEach( function ( q ) {
    var V = RC.build( M, Object.assign( RC.defaults( D ), { depth: q[0] } ) );
    var hit = V.edges.filter( function ( e ) { return /legacy_dma|[{](dma|s1)[}]/.test( e.a+e.b )&&e.cls==='bus'; } );
    same( hit.map( function ( e ) { return e.type; } ), new Array( q[1] ).fill( 'AXI' ), 'bundled as AXI by the rules, '+q[0]+' level(s)' );
    same( between( V, 'soc_top/u_legacy_dma', 'soc_top/u_noc_ss' ).map( function ( e ) { return Object.keys( e.nets ).length; } ), [21], 'one wire with 21 signals, '+q[0]+' level(s)' );
  } );
  D.ifdefs.protocols[0].need = ['WA_VLD', 'RA_VLD'];
  D.ifdefs.protocols[0].id = 'MyBus';
  same( RC.build( new RC.Model( D ), RC.defaults( D ) ).edges.filter( function ( e ) { return e.type==='MyBus'; } ).length, 1, 'capital letters in the rules' );
}() );

// ------------------------------------------------------------ difficult cases
( function () {
  var D = design( 'bundle_cases', path.join( __dirname, 'bundle_cases.sv' ) );
  var M = new RC.Model( D );
  var S = RC.defaults( D );
  var t = 'bundle_cases';
  var V = RC.build( M, S );
  var all = inventory( V );
  var one;

  // one side has standard names: it keeps them, the other side joins it
  one = bundle( M, S, t, t+'/u_leg_ch_0', t+'/u_std_slv', /^g_/, { name: 'leg' } );
  same( one.proto, 'AXI-Lite', 'the kind is taken from the known side' );
  ok( !one.at.some( function ( a ) { return a.m==='std_slv'; } ), 'the known side is left alone' );
  same( one.at.map( function ( a ) { return a.m+' '+a.d+' '+a.n+' '+a.p.length; } ), ['leg_ch o leg 10', 'hub i leg 10', 'hub i ch1 10', 'hub_in i leg 10'], 'the other blocks of the same module follow, each channel on its own' );
  S.grp = { g1: one };
  V = RC.build( M, S );
  same( between( V, t+'/u_leg_ch_0', t+'/u_std_slv' ).map( function ( e ) { return [e.cls, Object.keys( e.nets ).length]; } ), [['bus', 10], ['sig', 1]], 'bundle and the signal that does not belong to it' );
  ok( text( V, t+'/u_std_slv' ).indexOf( 'i s_axi <AXI-Lite>' )>=0, 'the known name is still written there' );
  same( between( V, t+'/u_leg_ch_1', t+'/u_hub' ).length+between( V, t+'/u_leg_ch_2', t+'/u_hub' ).length, 4, 'both channels: one bundle and one interrupt each' );
  same( inventory( V ), all, 'nothing is missing' );
  S.depth = 3;
  same( between( RC.build( M, S ), t+'/u_hub', t+'/u_hub/u_hub_in_1' ).filter( function ( e ) { return e.cls==='bus'; } ).length, 1, 'and it goes on inside the hub' );

  // the same module at both ends, and the edge of the outer block
  S = RC.defaults( D );
  one = bundle( M, S, t, t+'/u_node_0', t+'/u_node_1', /./, { name: 'link', proto: 'Link' } );
  same( one.at.map( function ( a ) { return a.m+' '+a.d+' '+a.n+' '+a.p.slice().sort().join(); } ), ['node o link dn_go,dn_ok,dn_word', 'node i up up_go,up_ok,up_word', t+' i link in_go,in_ok,in_word'], 'two bundles with different names in one module' );
  S.grp = { g1: one };
  V = RC.build( M, S );
  same( V.edges.filter( function ( e ) { return /node/.test( e.a+e.b ); } ).map( function ( e ) { return V.ports[e.a].name+'>'+V.ports[e.b].name+' '+Object.keys( e.nets ).length; } ), ['link>up 3', 'link>up 3'], 'outer port and chain are one wire each' );
  one = bundle( M, RC.defaults( D ), t, t, t+'/u_node_0', /^in_/, { name: 'in' } );
  same( one.at.slice( 0, 2 ).map( function ( a ) { return a.m+' '+a.d; } ), [t+' i', 'node i'], 'direction at the edge of the outer block' );

  // AXI in two structures: the kind is in the names of the types
  S = RC.defaults( D );
  V = RC.build( M, S );
  ok( RC.pairs( V ).some( function ( q ) { return q.a===t+'/u_str_mst'&&q.b===t+'/u_str_slv'&&q.nets.length===2; } ), 'request and response are offered as a pair' );
  one = bundle( M, S, t, t+'/u_str_mst', t+'/u_str_slv', /./, { name: 'str' } );
  same( [one.proto, one.at.map( function ( a ) { return a.m+' '+a.d+' '+a.p.join(); } )], ['AXI', ['str_mst o bus_req,bus_resp', 'str_slv i req,resp']], 'two structures become one AXI' );

  // two signals that end at one port are one wire already
  S = RC.defaults( D );
  one = bundle( M, S, t, t+'/u_leg_ch_1', t+'/u_hub', /irqs/, {} );
  same( one.at, [], 'a single signal is no bundle' );
}() );
same( [RC.prefix( ['dma_wa_vld', 'dma_rd_dat'] ), RC.prefix( ['wa_vld', 'wd_vld'] ), RC.prefix( ['ch0_a', 'ch0_b'] ), RC.prefix( ['x'] ), RC.prefix( [] )], ['dma', '', 'ch0', 'x', ''], 'common beginning of names' );
console.log( 'test_bundle: '+passed+' passed, '+failed+' failed' );
process.exit( failed ? 1 : 0 );
