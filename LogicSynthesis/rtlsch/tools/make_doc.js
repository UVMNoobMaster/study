// writes the figures and the port table in doc/ and the stored view in sample/
// usage: node tools/make_doc.js
'use strict';

var fs = require( 'fs' );
var path = require( 'path' );
var load = require( '../tests/load.js' );
var D = load.sample();
var M = load.model( D );
var doc = path.join( __dirname, '..', 'doc' );
var root = M.at( RC.defaults( D ).root ).mid;
var out = '# soc_top 端子表\n\nrtlsch の抽出結果から作成。信号仕様は、信号名から分かったものと、手動でまとめたもの (`dma_*` など) です。\n';
var dma = bundle();

/** The AXI that is not recognized by its names, bundled as a user would do it. */
function bundle() {
  var S = RC.defaults( D );
  var L = RC.links( M, S, 'soc_top', 'soc_top/u_legacy_dma', 'soc_top/u_noc_ss' );
  var g = RC.guess( L, L.list );
  return { g1: RC.bind( M, S, L, L.list, { name: 'm_axi_dma', proto: g.proto, col: '#7c3aed', from: g.from, far: true } ) };
}

function table( mid, title ) {
  var mod = M.mod( mid );
  out += '\n## '+title+'\n\n| 信号名 | 入出力 | 信号仕様 | ビット幅 | 極性 |\n|---|---|---|---|---|\n';
  mod.ports.forEach( function ( p ) {
    var isClk = mod.clk.indexOf( p.n )>=0;
    var isRst = mod.rst.indexOf( p.n )>=0;
    var g = M.groups( mid ).map[p.n];
    var spec = isClk ? 'クロック' : ( isRst ? 'リセット' : ( g ? M.groups( mid ).grp[g].proto : ( p.w>1 ? 'データ' : '制御' ) ) );
    var pol = isClk ? '立上り' : ( /(_n|qreqn|qacceptn)$/.test( p.n ) ? 'Low 有効' : ( p.w>1 ? '-' : 'High 有効' ) );
    if( spec==='Serial lanes' ) {
      pol = '差動';
    }
    out += '| '+p.n+' | '+{ i: '入力', o: '出力', io: '双方向' }[p.d]+' | '+spec+' | '+p.w+' | '+pol+' |\n';
  } );
}

/** Arrange a view for a frame w : h (0 : 0 without a frame) and save it. */
function figure( name, change, w, h, page ) {
  var S = Object.assign( RC.defaults( D ), change );
  var V = RC.build( M, S );
  var ratio = h ? w/h : 0;
  var g = RL.search( V, S, ratio, { seed: 1, effort: 2 } );
  var r = g.next();
  var G;
  while( !r.done ) {
    r = g.next();
  }
  G = RL.draw( V, S, ratio, r.value[0] );
  fs.writeFileSync( path.join( doc, name+'.svg' ), RC.svgFile( V, G, page ) );
  fs.writeFileSync( path.join( doc, name+'.drawio' ), RC.drawio( V, G, name, page||{} ) );
  console.log( name, G.w+' x '+G.h, 'straight', RC.score( V, G ).straight, 'of', V.edges.length, 'crossings', RC.score( V, G ).cross );
}

figure( 'soc_top_unbundled', {}, 16, 9 );
figure( 'soc_top_fixed_sides', { strict: 'io' }, 16, 9 );
figure( 'soc_top', { grp: dma }, 16, 9 );
figure( 'soc_top_clk_rst', { grp: dma, clk: 'line', rst: 'line', colK: { 'AXI-Stream': '#0891b2', APB: '#a16207' } }, 16, 9 );
figure( 'soc_top_A4_portrait', { grp: dma }, 210, 297, { mm: [210, 297] } );
figure( 'soc_top_depth2_16x9', { grp: dma, depth: 2 }, 16, 9 );
figure( 'soc_top_upf', { grp: dma, upf: true }, 16, 9 );
figure( 'soc_top_supply', { grp: dma, upf: true, sup: 'only', pw: { t: 'row', tab: 0, row: 2 } }, 16, 9 );
figure( 'soc_top_sdc', { grp: dma, sdc: true }, 16, 9 );
fs.writeFileSync( path.join( doc, '..', 'sample', 'soc_top_view.json' ), JSON.stringify( { fmt: 'rtlsch-view-1', state: Object.assign( RC.defaults( D ), { grp: dma, colK: { 'AXI-Stream': '#0891b2', APB: '#a16207' } } ) }, null, 1 ) );
M.use( { grp: dma } );
table( root, 'soc_top' );
M.mod( root ).insts.forEach( function ( i ) { table( i.m, i.n+' ('+M.mod( i.m ).name+')' ); } );
fs.writeFileSync( path.join( doc, 'soc_top_ports.md' ), out );
