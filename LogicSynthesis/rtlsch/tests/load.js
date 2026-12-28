/* Loads the scripts of the page for tests and tools without a browser, in the
   order of tools/build.py, and extracts designs with rtlsch.py. */
'use strict';

var fs = require( 'fs' );
var os = require( 'os' );
var path = require( 'path' );
var run = require( 'child_process' ).spawnSync;
var ROOT = path.join( __dirname, '..' );
var tmp = '';
var count = 0;

[['RC', 'core'], ['RN', 'level'], ['RL', 'layout'], ['RA', 'hold'], ['RT', 'tcl'], ['RF', 'find'], ['RU', 'upf'], ['RS', 'sdc'], ['RW', 'weave'], ['RK', 'link'], ['RX', 'text'], ['RP', 'panes'], ['RD', 'draw'], ['RB', 'drawio'], ['RZ', 'pack'], ['RG', 'font'], ['RQ', 'pdf'], ['RO', 'office'], ['RE', 'export'], ['RY', 'look'], ['RV', 'keep'], ['RM', 'bench'], ['RH', 'stage'], ['RJ', 'dft'], ['RI', 'signals']].forEach( function ( q ) {
  global[q[0]] = require( path.join( ROOT, 'src', q[1]+'.js' ) );
} );

/** The design that rtlsch.py makes of its arguments. */
exports.extract = function ( args ) {
  var json;
  var res;
  if( !tmp ) {
    tmp = fs.mkdtempSync( path.join( os.tmpdir(), 'rtlsch-' ) );
    process.on( 'exit', function () { fs.rmSync( tmp, { recursive: true } ); } );
  }
  json = path.join( tmp, 'd'+count+'.json' );
  res = run( 'python3', [path.join( ROOT, 'src', 'rtlsch.py' )].concat( args, ['-o', path.join( tmp, 'd.html' ), '--json', json] ) );
  count += 1;
  if( res.status!==0 ) {
    console.log( String( res.stderr ) );
    process.exit( 1 );
  }
  return JSON.parse( fs.readFileSync( json, 'utf8' ) );
};

/** The sample with its power intent and its constraints. */
exports.sample = function () {
  var dir = path.join( ROOT, 'sample' );
  return exports.extract( ['--top', 'soc_top', path.join( dir, 'rtl' ), '--upf', path.join( dir, 'upf', 'soc_top.upf' ), '--sdc', path.join( dir, 'sdc', 'soc_top.sdc' )] );
};

/** The UVM environment of the samples: testbench and design together. */
exports.bench = function () {
  var dir = path.join( ROOT, 'sample', 'project', 'verif', 'project', 'sim' );
  return exports.extract( ['-F', path.join( dir, 'bulid', 'design_rtl.f' ), '-F', path.join( dir, 'bulid', 'testbench.f' ), '--upf', path.join( dir, 'upf', 'testbench.upf' )] );
};

/** The sample with stages and modes. */
exports.flow = function () {
  var dir = path.join( ROOT, 'sample', 'flow' );
  return exports.extract( [path.join( dir, 'rtl' ), '--flow', path.join( dir, 'isp_top_flow.tcl' )] );
};

/** The sample with standard cells and SRAM macros. */
exports.cells = function () {
  var dir = path.join( ROOT, 'sample', 'cells' );
  return exports.extract( [path.join( dir, 'rtl' ), '--flow', path.join( dir, 'cell_examples_flow.tcl' )] );
};

/** The sample after the DFT insertion, with the constraints of all modes. */
exports.dft = function () {
  var dir = path.join( ROOT, 'sample', 'dft' );
  return exports.extract( ['-F', path.join( dir, 'sim', 'dft.f' ), '--top', 'isp_top', '--flow', path.join( dir, 'isp_dft_flow.tcl' )] );
};

/** What belongs to the test in a design, as the page works it out. hand: what
    the user has decided there */
exports.tests = function ( M, D, hand, rules ) {
  var shelf = {};
  function read( n ) {
    shelf[n] = shelf[n]||RU.open( RS.Times, M, RH.filesOf( D.flow, n ) );
    return shelf[n];
  }
  M.T = new RJ.Tests( M, { modes: RJ.modes( D, M.C, read ), rules: rules||( D.dft&&D.dft.rules )||[], base: ( D.dft&&D.dft.base )||null, hand: hand||null } );
  return M.T;
};

/** Model of a design, with UPF and SDC as the page attaches them. change: view
    with the stage and the mode */
exports.model = function ( D, change ) {
  var S = Object.assign( RC.defaults( D ), change );
  var M;
  RH.apply( D, S );
  M = new RC.Model( D );
  M.role = RH.roles( D );
  M.twin = RH.twin( D, S, M );
  M.U = D.upf ? RU.open( RU.Power, M, D.upf ) : null;
  M.C = D.sdc ? RU.open( RS.Times, M, D.sdc ) : null;
  return M;
};

/** The AXI of the sample that no name gives away, bundled as a user does it. */
exports.dma = function ( M, D, name ) {
  var S = RC.defaults( D );
  var L = RC.links( M, S, 'soc_top', 'soc_top/u_legacy_dma', 'soc_top/u_noc_ss' );
  var g = RC.guess( L, L.list );
  return { g1: RC.bind( M, S, L, L.list, { name: name||'m_axi_dma', proto: g.proto, col: '#7c3aed', from: g.from, far: true } ) };
};

/** A view with its arrangement: { S, V, G, s: scene } */
exports.figure = function ( M, D, change, ratio, effort ) {
  var S = Object.assign( RC.defaults( D ), change );
  var V;
  RM.apply( D, S );
  RH.apply( D, S );
  if( S.dft ) {
    exports.tests( M, D, S.dfh );
  }
  V = RC.build( M, S );
  var run = RL.search( V, S, ratio, { seed: 1, effort: effort } );
  var r = run.next();
  var G;
  while( !r.done ) {
    r = run.next();
  }
  G = RL.draw( V, S, ratio, r.value[0] );
  return { S: S, V: V, G: G, s: RD.scene( V, G ) };
};

/** Views of the sample that together show everything that can be drawn. */
exports.views = function ( M, D ) {
  var dma = exports.dma( M, D );
  var img = ['soc_top', 'u_img_ss'];
  var wires = { clk: 'line', rst: 'line' };
  return {
    plain: { grp: dma }
   ,sizes: { grp: dma, look: { n: { 'soc_top/u_noc_ss': { b: 5, t: 1.75 }, 'soc_top/u_pcie_phy_ip': { b: 3 }, 'soc_top/u_pmu': { b: 0.4, t: 0.7, p: 0.8 } }, m: { img_ss: { b: 8, p: 1.5 } }, s: { l1: { z: 2, name: 'irq_per', s: [[['soc_top'], ['irq_per']]] } } } }
   ,power: Object.assign( { grp: dma, depth: 2, upf: true, sup: 'add', gnd: true, pw: { t: 'row', tab: 0, row: 3 } }, wires )
   ,logic: Object.assign( { root: img, depth: 3, reg: 'all', comb: true, upf: true }, wires )
   ,supply: { upf: true, sup: 'only', pw: { t: 'row', tab: 0, row: 2 } }
   ,limits: { grp: dma, sdc: true, bundle: false, strict: 'io' }
  };
};

/** Views of the testbench: as it opens, everything open, another test. */
exports.benches = function () {
  return {
    'bench start': {}
   ,'bench open': { depth: 9, ex: {}, clk: 'line', upf: true }
   ,'bench scale': { test: 'img_ss__scale', depth: 4, ex: { '$root/hw_top': 0 }, bound: false }
   ,'bench without wires': { tlm: false, vif: false, han: false, depth: 4, ex: { '$root/hw_top/u_img_ss': 0 } }
  };
};

/** Views of the stages: change for exports.model and exports.figure. */
exports.stages = function () {
  return {
    'stage first': {}
   ,'stage open': { stage: 'dft', mode: 'scan_shift', depth: 9, sdc: true, clk: 'line' }
   ,'stage power': { stage: 'place', depth: 2, upf: true, sup: 'add' }
   ,'stage cells': { stage: 'sta', 'var': true, depth: 3, ex: { 'isp_top/u_clk_rst_ctrl/u_prim_clk_gate': 1, 'isp_top/u_isp_core/u_line_buf/g_line[0].u_sram_1rw_1024x24': 1 } }
   ,'stage none': { stage: '-', depth: 2 }
  };
};

/** Views of what belongs to the test: change for exports.figure. */
exports.dfts = function () {
  return {
    'dft marks': { dft: true }
   ,'dft open': { dft: true, depth: 9, clk: 'line', rst: 'line', reg: 'all', dfc: true, ex: { 'isp_top/u_isp_csr': 0 } }
   ,'dft dim': { dft: true, dfs: 'dim', depth: 2 }
   ,'dft only': { dft: true, dfs: 'only', depth: 3 }
   ,'dft power': { dft: true, stage: 'sta', upf: true, sdc: true, depth: 2, ex: { 'isp_top/u_isp_csr': 0 } }
  };
};

/** Counts results: ok( condition, text ), same( a, b, text ), done( name ) */
exports.counter = function () {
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
  function done( name ) {
    console.log( name+': '+passed+' passed, '+failed+' failed' );
    process.exit( failed ? 1 : 0 );
  }
  return { ok: ok, same: same, done: done };
};

exports.ROOT = ROOT;
