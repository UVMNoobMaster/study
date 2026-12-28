// writes the figures and the port table in doc/, the stored view in sample/ and
// the figures of the sample project
// usage: node tools/make_doc.js
'use strict';

var fs = require( 'fs' );
var path = require( 'path' );
var load = require( '../tests/load.js' );
var PROJECT = path.join( __dirname, '..', 'sample', 'project' );
var D = load.sample();
var M = load.model( D );
var doc = path.join( __dirname, '..', 'doc' );
var root = M.at( RC.defaults( D ).root ).mid;
var dma = load.dma( M, D );
var look = sizes( { grp: dma } );

/** Table of the ports of a module, for a manual */
function table( M, mid, title ) {
  var mod = M.mod( mid );
  var out = '\n## '+title+'\n\n| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 |\n|---|---|---|---|---|\n';
  mod.ports.forEach( function ( p ) {
    var isClk = mod.clk.indexOf( p.n )>=0;
    var isRst = mod.rst.indexOf( p.n )>=0;
    var g = M.groups( mid ).map[p.n];
    var spec = isClk ? 'クロック' : ( isRst ? 'リセット' : ( g ? M.groups( mid ).grp[g].proto : ( p.w>1 ? 'データ' : '制御' ) ) );
    var pol = isClk ? '立上り' : ( /(_n|qreqn|qacceptn)$/.test( p.n ) ? 'Low 有効' : ( p.w>1 ? '-' : 'High 有効' ) );
    if( spec==='Serial lanes' ) {
      pol = '差動';
    }
    out += '| '+p.n+' | '+{ i: '入力', o: '出力', io: '双方向', u: '不明' }[p.d]+' | '+spec+' | '+p.w+' | '+pol+' |\n';
  } );
  return out;
}

/** Borders and text sizes for an example, set as the buttons of the page do:
    the bus and the image processing stand out, clocks and power step back. */
function sizes( change ) {
  var S = Object.assign( RC.defaults( D ), change );
  var V = RC.build( M, S );
  function set( name, what, v ) {
    RY.change( M, V, S, [{ t: 'n', id: 'soc_top/'+name }], what, { v: v }, false );
  }
  function signal( name, v ) {
    var p = Object.keys( V.ports ).filter( function ( id ) { return V.ports[id].node==='soc_top/u_noc_ss'&&V.ports[id].name===name; } )[0];
    RY.change( M, V, S, [{ t: 'p', id: p }], 'z', { v: v }, false );
  }
  set( 'u_noc_ss', 'b', 4 );
  set( 'u_noc_ss', 't', 1.75 );
  set( 'u_img_ss', 'b', 2.5 );
  set( 'u_img_ss', 't', 1.5 );
  ['u_clk_rst_gen', 'u_pmu'].forEach( function ( name ) {
    set( name, 'b', 0.5 );
    set( name, 'a', 0.8 );
  } );
  signal( 'm_axi_dma', 1.5 );
  return S.look;
}

/** Arrange a view for a frame w : h (0 : 0 without a frame) and save it. */
function figure( name, change, w, h, page ) {
  return arrange( D, M, path.join( doc, name ), change, w, h, page );
}

/** Everything stays where it is in a figure, and a change is drawn into it. */
function hold( name, from, change ) {
  var S = Object.assign( {}, from.S, change );
  var V = RC.build( M, S );
  var g = RA.hold( V, S, RA.places( from.V, from.G ), null );
  var r = g.next();
  while( !r.done ) {
    r = g.next();
  }
  save( path.join( doc, name ), V, r.value.G );
}

function save( file, V, G, page, framed ) {
  fs.writeFileSync( file+'.svg', RD.svgFile( V, G, page ) );
  fs.writeFileSync( file+'.drawio', RB.file( RD.scene( V, G ), { page: framed } ) );
  console.log( path.basename( file ), G.w+' x '+G.h, 'straight', RC.score( V, G ).straight, 'of', V.edges.length, 'crossings', RC.score( V, G ).cross );
}

function arrange( D, M, file, change, w, h, page ) {
  var S = Object.assign( RC.defaults( D ), change );
  var ratio = h ? w/h : 0;
  var V;
  RM.apply( D, S );
  RH.apply( D, S );
  if( S.dft ) {
    load.tests( M, D, S.dfh );
  }
  V = RC.build( M, S );
  var g = RL.search( V, S, ratio, { seed: 1, effort: 2 } );
  var r = g.next();
  var G;
  while( !r.done ) {
    r = g.next();
  }
  G = RL.draw( V, S, ratio, r.value[0] );
  save( file, V, G, page, !!h );
  return { S: S, V: V, G: G };
}

/** The figures of the sample project: the design block, and its testbench. */
function project() {
  var B = load.bench();
  var N = load.model( B );
  var ip = load.extract( ['--top', 'img_ss', '-F', path.join( PROJECT, 'verif', 'project', 'sim', 'bulid', 'design_rtl.f' )] );
  arrange( ip, load.model( ip ), path.join( PROJECT, 'design', 'ip', 'img_ss', 'doc', 'img_ss' ), {}, 16, 9 );
  arrange( B, N, path.join( PROJECT, 'verif', 'project', 'doc', 'testbench' ), { test: 'img_ss__crop' }, 16, 9 );
  arrange( B, N, path.join( doc, 'testbench' ), { test: 'img_ss__crop' }, 16, 9 );
}

/** Port tables of all modules of a design */
function tables( N ) {
  var seen = {};
  var out = '';
  N.use( {} );
  ( function walk( mid ) {
    if( !seen[mid] ) {
      seen[mid] = true;
      out += table( N, mid, N.mod( mid ).name );
      N.mod( mid ).insts.forEach( function ( i ) { walk( i.m ); } );
    }
  }( N.D.tops[0][1] ) );
  return out;
}

/** The figures of the standard cells and SRAM macros, and their port tables */
function cells() {
  var C = load.cells();
  var open = { stage: 'syn', depth: 2 };
  var limits = { stage: 'syn', sdc: true };
  arrange( C, load.model( C, open ), path.join( doc, 'cells' ), open, 16, 9 );
  arrange( C, load.model( C, limits ), path.join( doc, 'cells_sdc' ), limits, 16, 9 );
  fs.writeFileSync( path.join( doc, 'cells_ports.md' ), '# cell_examples の端子表\n\nrtlsch の抽出結果から作成しました。信号仕様と極性は、信号名とつながりから判断したものです。`EX_` で始まるセルのうち、RTL に無いものの向きは `sample/cells/lib` から読みました。説明は [`cells.md`](cells.md) にあります。\n'+tables( load.model( C, { stage: '-' } ) ) );
}

/** The figures of the sample with stages, and its port tables */
function flow() {
  var F = load.flow();
  var dir = path.join( __dirname, '..', 'sample', 'flow', 'doc' );
  var place = { stage: 'place', depth: 2 };
  var power = { stage: 'place', upf: true, sup: 'add' };
  var limits = { stage: 'sta', mode: 'scan_shift', sdc: true, ex: { 'isp_top/u_clk_rst_ctrl': 1 } };
  var usual = Object.assign( {}, limits, { mode: 'func' } );
  var out = '# isp_top の端子表\n\nrtlsch の抽出結果から作成しました。信号仕様と極性は、信号名から判断したものです。PLL の RTL は無いため、ビット幅は接続から分かったものです。\n';
  arrange( F, load.model( F, place ), path.join( dir, 'isp_top' ), place, 16, 9 );
  arrange( F, load.model( F, power ), path.join( doc, 'isp_top_place' ), power, 16, 9 );
  arrange( F, load.model( F, usual ), path.join( doc, 'isp_top_func' ), usual, 16, 9 );
  arrange( F, load.model( F, limits ), path.join( doc, 'isp_top_scan' ), limits, 16, 9 );
  fs.writeFileSync( path.join( dir, 'isp_top_ports.md' ), out+tables( load.model( F, { stage: '-' } ) ) );
}

/** The figures of the sample after the DFT insertion, and its port tables */
function dft() {
  var E = load.dft();
  var dir = path.join( __dirname, '..', 'sample', 'dft', 'doc' );
  var views = {
    plain: { stage: 'dft' }
   ,marks: { stage: 'dft', dft: true }
   ,only: { stage: 'dft', dft: true, dfs: 'only', depth: 2 }
   ,chain: { stage: 'dft', dft: true, dfs: 'only', root: ['isp_top', 'u_isp_csr'] }
  };
  function draw( file, name, w, h ) {
    arrange( E, load.model( E, views[name] ), file, views[name], w, h );
  }
  draw( path.join( dir, 'isp_top_dft' ), 'plain', 16, 9 );
  draw( path.join( dir, 'isp_top_dft_marks' ), 'marks', 16, 9 );
  draw( path.join( doc, 'dft_only' ), 'only', 16, 9 );
  draw( path.join( doc, 'dft_chain' ), 'chain', 16, 9 );
  // the page of the sample opens with the marks
  fs.writeFileSync( path.join( __dirname, '..', 'sample', 'dft', 'isp_dft_view.json' ), JSON.stringify( { fmt: 'rtlsch-view-1', state: Object.assign( RC.defaults( E ), views.marks ) }, null, 1 ) );
  fs.writeFileSync( path.join( dir, 'isp_top_dft_ports.md' ), '# isp_top (DFT 挿入後) の端子表\n\nrtlsch の抽出結果から作成しました。信号仕様と極性は、信号名から判断したものです。`isp_csr` はスキャン挿入後のネットリストで、`EX_` で始まるセルのうち RTL に無いものの向きは `sample/dft/lib` から読みました。説明は [`isp_top_dft.md`](isp_top_dft.md) にあります。\n'+tables( load.model( E, { stage: '-' } ) ) );
}

figure( 'soc_top_unbundled', {}, 16, 9 );
figure( 'soc_top_fixed_sides', { strict: 'io' }, 16, 9 );
hold( 'soc_top_held', figure( 'soc_top', { grp: dma }, 16, 9 ), { clk: 'line', rst: 'line' } );
figure( 'soc_top_clk_rst', { grp: dma, clk: 'line', rst: 'line', colK: { 'AXI-Stream': '#0891b2', APB: '#a16207' } }, 16, 9 );
figure( 'soc_top_look', { grp: dma, look: look }, 16, 9 );
figure( 'soc_top_A4_portrait', { grp: dma }, 210, 297, { mm: [210, 297] } );
figure( 'soc_top_depth2_16x9', { grp: dma, depth: 2 }, 16, 9 );
figure( 'soc_top_upf', { grp: dma, upf: true }, 16, 9 );
figure( 'soc_top_supply', { grp: dma, upf: true, sup: 'only', pw: { t: 'row', tab: 0, row: 2 } }, 16, 9 );
figure( 'soc_top_sdc', { grp: dma, sdc: true }, 16, 9 );
project();
flow();
cells();
dft();
fs.writeFileSync( path.join( doc, '..', 'sample', 'soc_top_view.json' ), JSON.stringify( { fmt: 'rtlsch-view-1', state: Object.assign( RC.defaults( D ), { grp: dma, colK: { 'AXI-Stream': '#0891b2', APB: '#a16207' }, look: look } ) }, null, 1 ) );
M.use( { grp: dma } );
fs.writeFileSync( path.join( doc, 'soc_top_ports.md' ), M.mod( root ).insts.reduce( function ( t, i ) {
  return t+table( M, i.m, i.n+' ('+M.mod( i.m ).name+')' );
}, '# soc_top 端子表\n\nrtlsch の抽出結果から作成。信号仕様は、信号名から分かったものと、手動でまとめたもの (`dma_*` など) です。\n'+table( M, root, 'soc_top' ) ) );
