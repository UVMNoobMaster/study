#!/usr/bin/env node
/* Signals and circuits of the test (design for testability) without a browser:
   what names, constraints, libraries, connections, the definition file, the
   settings of a DFT tool and the RTL before the insertion say, what does not
   belong to the test, and what the figure and the tab make of it.
   usage: node tests/test_dft.js */
'use strict';

var fs = require( 'fs' );
var os = require( 'os' );
var path = require( 'path' );
var load = require( './load.js' );
var T = load.counter();
var ok = T.ok;
var same = T.same;
var tmp = fs.mkdtempSync( path.join( os.tmpdir(), 'rtlsch-dft-' ) );
var DFT = path.join( load.ROOT, 'sample', 'dft' );
process.on( 'exit', function () { fs.rmSync( tmp, { recursive: true } ); } );

function put( name, text ) {
  fs.mkdirSync( path.dirname( path.join( tmp, name ) ), { recursive: true } );
  fs.writeFileSync( path.join( tmp, name ), text );
  return path.join( tmp, name );
}

function said( list, fn ) {
  return list.split( ' ' ).map( function ( n ) {
    var r = fn( n );
    return n+'='+( r ? r.k+( r.sure ? '' : '?' ) : '-' );
  } ).join( ' ' );
}

function names( text, name ) {
  same( said( text.replace( /=\S*/g, '' ), RJ.name ), text, name );
}

function blocks( text, name ) {
  same( said( text.replace( /=\S*/g, '' ), RJ.blockName ), text, name );
}

/** 'kind name' of all signals, sorted */
function signals( Q, g ) {
  return Q.signals.filter( function ( s ) { return !s.deep&&( !g||s.g===g ); } ).map( function ( s ) { return s.k+' '+s.name; } ).sort();
}

function circuits( Q, k ) {
  return Q.circuits.filter( function ( b ) { return !k||b.k===k; } ).map( function ( b ) { return b.k+' '+b.name; } ).sort();
}

function why( Q, name ) {
  var hit = Q.signals.concat( Q.circuits ).filter( function ( s ) { return s.name===name; } )[0];
  return hit ? hit.why.map( function ( w ) { return w.w; } ).filter( function ( w, i, a ) { return a.indexOf( w )===i; } ).sort().join( ' ' ) : 'none';
}

function texts( Q, name ) {
  var hit = Q.signals.concat( Q.circuits, Q.maybe ).filter( function ( s ) { return s.name===name; } )[0];
  return hit ? hit.why.map( function ( w ) { return w.t; } ).join( ' | ' ) : 'none';
}

function maybe( Q ) {
  return Q.maybe.map( function ( m ) { return m.k+' '+m.name; } ).sort();
}

// ---------------------------------------------------------------- names
names( 'scan_en=se scan_en_i=se scanEnable=se SCANENABLE=se scan_enable_n=se core0_scan_en=se test_se=se DFTSE=se dft_se=se SE=se? shift_en=se?', 'scan enable' );
names( 'test_mode=mode testmode_i=mode TESTMODE=mode scanmode_i=mode test_en_i=mode dft_en=mode DFTRSTDISABLE=mode DFTRAMHOLD=mode dftcgen=mode RSTBYPASS=mode iddq_mode=mode tm=mode? rst_bypass=mode?', 'mode of the test' );
names( 'test_si1=data test_so2=data DFT_sdi_1=data edt_channels_in=data scan_chain_in=data scan_in=data? scan_out=data? SCANIN0=data? si=- sdo=-', 'data of the scan' );
names( 'clk_test=clk test_clk=clk scan_clk=clk edt_clock=clk dft_clk=clk clk_i=- fastest_clk=-', 'clocks' );
names( 'scan_rst_ni=rst test_rst_n=rst dft_rst_n=rst rst_ni=- wrst_n=-', 'resets' );
names( 'jtag_tck_i=jtag trst_ni=jtag nTRST=jtag tdo_en=jtag shift_dr=jtag ShiftDR=jtag ijtag_sel=jtag tck=jtag? tms=jtag? tdi=jtag? update_ir=jtag?', 'JTAG' );
names( 'mbist_en=bist MBISTREQ=bist nMBISTRESET=bist bist_done=bist membist_fail=bist bisr_reset=bist bistable=-', 'BIST' );
names( 'dft_ctl=mode dft_out=etc x_dft=etc dftfoo=etc test_point_1=etc edt_update=etc', 'dft stands for design for testability' );
names( 'scan_line=etc? scanline=etc? hscan=etc? scan_data=data? test_pattern_en=- test_image_sel=- contest=- latest=-', 'words that mean something else' );
blocks( 'jtag_tap=tap tap_ctrl=tap DW_tap=tap soc_rtl1_tessent_sib_1=tap dmi_jtag=tap fir_tap=tap? tdr=tap? jtag_uart=-', 'blocks of the JTAG' );
blocks( 'mbist_ctrl=bist soc_tessent_mbist_c1_controller=bist mbist_collar=coll sram_bist_wrap=coll soc_tessent_mbist_c1_interface_m1=coll', 'blocks of the BIST' );
blocks( 'soc_tessent_edt_c1=comp SCCOMP_DECOMPRESSOR=comp scan_compactor=comp misr_32=comp occ_ctrl=occ soc_tessent_occ_x=occ snps_clk_mux=occ scan_clk_mux=occ clk_rst_gen=-', 'compression and clocks' );
blocks( 'wbr_cell=wrap DW_bc_1=bscan bscan_cell=bscan lockup_latch=lock lockup_det=- dft_ctrl=etc u_dft_mux=etc isp_top_dft=etc? test_wrapper=etc scan_converter=etc? image_test_pattern=- isp_core_test_1=- self_test=etc?', 'other blocks' );
same( RJ.plain( 'ShiftWR_i' ), 'shift_wr', 'words apart, without the letter of the direction' );

// the tables in the manual say what the rules do
var manual = fs.readFileSync( path.join( load.ROOT, 'doc', 'dft.md' ), 'utf8' );
var KIND = { 'テストモード': 'mode', 'スキャンイネーブル': 'se', 'スキャンデータ': 'data', 'テスト用クロック': 'clk', 'テスト用リセット': 'rst', JTAG: 'jtag', BIST: 'bist', 'そのほか': 'etc' };
var FORM = { JTAG: ['tap'], BIST: ['bist', 'coll'], 'スキャン圧縮': ['comp'], 'クロック制御': ['occ'], 'そのほか': ['etc', 'lock', 'wrap', 'bscan'] };
function table( head ) {
  return manual.slice( manual.indexOf( head ) ).split( '\n\n' )[0].split( '\n' ).slice( 2 ).map( function ( l ) {
    return l.split( '|' ).slice( 1, -1 ).map( function ( c ) { return ( c.match( /`[^`]+`/g )||[c.trim()] ).map( function ( w ) { return w.replace( /`/g, '' ); } ).filter( Boolean ); } );
  } );
}
/** Names of a table that the tool takes for something else. Column 1: sure,
    column 2: only candidates. right( name, kind in the table, sure ) */
function wrong( list, right ) {
  var out = [];
  list.forEach( function ( r ) {
    [1, 2].forEach( function ( i ) {
      out = out.concat( r[i].filter( function ( n ) { return !right( n, r[0][0], i===1 ); } ) );
    } );
  } );
  return out;
}
var rows = table( '| 種類 | 確かなもの' );
same( [rows.length, wrong( rows, function ( n, kind, sure ) {
  return JSON.stringify( RJ.name( n ) )===JSON.stringify( { k: KIND[kind], sure: sure } );
} )], [8, []], 'names of signals in the manual' );
rows = table( '| 種類 | 確かなモジュール名' );
same( [rows.length, wrong( rows, function ( n, kind, sure ) {
  var q = RJ.blockName( n );
  return !!q&&q.sure===sure&&FORM[kind].indexOf( q.k )>=0;
} )], [5, []], 'names of blocks in the manual' );
rows = table( '| 名札 |' );
same( rows.map( function ( r ) { return r[0][0]; } ).sort(), Object.keys( RJ.BLOCK ).map( function ( k ) { return RJ.BLOCK[k].tag; } ).sort(), 'badges in the manual' );

// ---------------------------------------------------------------- small circuits
var C = load.extract( ['--top', 'dft_cases', path.join( __dirname, 'dft_cases.sv' )] );
var CM = load.model( C );
var Q = load.tests( CM, C );
ok( Q.steps<500, 'the search ends soon' );
same( signals( Q ), [
  'bist bist_a', 'bist bist_d', 'bist bist_on', 'bist mbist_start', 'bist watched'
 ,'clk clk_scan', 'etc go', 'etc lonely', 'etc seen', 'etc shadow'
 ,'jtag pin_tck', 'jtag pin_tdi', 'jtag pin_tdo', 'jtag pin_tms'
 ,'mode other_side', 'mode spare', 'mode spare_n', 'mode test_mode', 'mode test_mode_n'
 ,'se both', 'se scan_en'
], 'all signals of the test, and no other one' );
same( circuits( Q ), [
  'bist u_mbist_engine', 'coll u_ram_bist_wrap', 'etc u_dft_core_ctrl', 'etc u_helper', 'mux u_pick', 'mux u_pick_n', 'tap u_four_pins'
], 'all circuits of the test, and no other one' );
same( maybe( Q ), ['etc u_raster_scan', 'etc u_raster_scan/scan_line'], 'names that could mean something else' );
same( ['scan_en', 'both', 'lonely', 'shadow', 'seen', 'u_pick', 'u_helper'].map( why.bind( null, Q ) ), ['name', 'made', 'ends', 'made', 'out', 'made', 'made'], 'the reasons' );
function has( net, lo, w ) {
  return !!Q.ofBits( 0, net, lo, w );
}
same( [has( 'mixed', 0, 2 ), has( 'mixed', 0, 3 ), has( 'mixed', 2, 6 ), has( 'mixed', 0, 8 )], [true, false, false, false], 'only two bits of a bus belong to the test' );
same( [has( 'd', 0, 8 ), has( 'q', 0, 8 ), has( 'held', 0, 8 ), has( 'through', 0, 8 ), has( 'never', 0, 1 )], [false, false, false, false, false], 'signals of the normal operation stay what they are' );
ok( !Q.box['dft_cases/u_worker'], 'a function that the test only stops is no circuit of the test' );
ok( !!Q.inside( 'dft_cases/u_dft_core_ctrl/u_helper' )&&!Q.box['dft_cases/u_dft_core_ctrl/u_helper'], 'what lies in a circuit of the test belongs to it' );
ok( !Q.of( Q.at['dft_cases/u_one_pin'], 'tdi' ), 'one pin named like the JTAG is not enough' );

// ---------------------------------------------------------------- decisions
function decided( hand, rules ) {
  return load.tests( CM, C, hand, rules );
}
Q = decided( { add: [], no: [{ p: 'dft_cases', n: 'scan_en' }] } );
same( [signals( Q ).indexOf( 'se scan_en' ), signals( Q ).indexOf( 'se both' ), circuits( Q, 'etc' )], [-1, -1, ['etc u_dft_core_ctrl', 'etc u_helper']], 'without one signal: what followed from it alone is gone, too' );
ok( /clk/.test( texts( Q, 'u_helper' ) )||/count/.test( texts( Q, 'u_helper' ) ), 'the other reason of a block stays: '+texts( Q, 'u_helper' ) );
Q = decided( { add: [{ p: 'dft_cases', n: 'plain', k: 'mode' }], no: [] } );
same( [why( Q, 'plain' ), !!Q.of( 0, 'never' )], ['hand', true], 'one more signal, and what it makes' );
Q = decided( { add: [{ m: 'worker', n: '' }], no: [{ m: 'pick', n: '' }, { p: 'dft_cases/u_mbist_engine', n: '' }] } );
same( [circuits( Q, 'etc' ), circuits( Q, 'mux' ), circuits( Q, 'bist' )], [['etc u_dft_core_ctrl', 'etc u_helper', 'etc u_worker'], ['mux u_pick_n'], []], 'blocks by module and by place' );
Q = decided( null, [{ w: 'no', n: ['raster_scan', 'scan_line'], at: 'a.tcl:1' }, { w: 'sig', n: ['/plain'], k: 'jtag', at: 'a.tcl:2', note: 'why' }, { w: 'box', n: ['u_worker/', '/u_one_pin'], k: 'bscan', at: 'a.tcl:3' }] );
same( [maybe( Q ), texts( Q, 'plain' ), circuits( Q, 'bscan' )], [[], '定義ファイル a.tcl:2: why', ['bscan u_one_pin']], 'the words of a definition file' );
same( Q.lost, [{ n: 'u_worker/', m: [], at: 'a.tcl:3' }], 'a name that the design does not have' );
Q = decided( null, [{ w: 'sig', n: ['d'], m: ['worker'], k: 'data', at: 'a.tcl:1' }] );
same( [!!Q.of( Q.at['dft_cases/u_worker'], 'd' ), !!Q.of( 0, 'd' )], [true, false], 'a signal inside of a module' );
Q = decided( null, [{ w: 'sig', n: ['spare[3:2]', 'field[7]', 'held[*]'], k: 'data', at: 'a.tcl:1' }] );
same( [has( 'field', 7, 1 ), has( 'field', 6, 2 ), has( 'held', 0, 8 )], [true, false, true], 'bits of a bus' );
Q = decided( null, [{ w: 'sig', n: ['/plain', '/plane', 'd'], m: ['work*', 'wrong'], at: 'a.tcl:1' }, { w: 'no', n: ['scan_*', 'x_*'], at: 'a.tcl:2' }, { w: 'sig', n: ['held[3:0]', 'helt[3:0]'], at: 'b.tcl:7', by: 'define_test_signal', q: 1 }] );
same( Q.lost.map( function ( q ) { return q.n+' '+q.m.join( ',' )+' '+q.at; } ), ['/plain work*,wrong a.tcl:1', '/plane work*,wrong a.tcl:1', 'x_*  a.tcl:2', 'helt[3:0]  b.tcl:7'], 'several of them, also from the script of a tool' );
ok( /定義ファイルに、設計に無い名前が 4 個あります/.test( RJ.summary( Q ) ), 'the note after pressing the button: '+RJ.summary( Q ) );
ok( RJ.pane( Q, RC.defaults( C ), {} ).indexOf( '設計に無い名前: /plain (work* wrong の中) (a.tcl:1)、' )>0, 'the tab' );
ok( /## 定義ファイルにあり、設計に無い名前\n\n- \/plain [^\n]*\n- \/plane [^\n]*\n- x_\* \(a\.tcl:2\)\n- helt\[3:0\] \(b\.tcl:7\)\n$/.test( RJ.report( Q, 'x' ) ), 'and the file' );
Q = decided( null, [{ w: 'sig', n: ['/d[0]', '/ctl'], k: 'data', at: 'dft.tcl:4', by: 'set_dft_signal -type ScanDataIn', q: 1 }] );
same( [maybe( Q ).filter( function ( t ) { return !/raster/.test( t ); } ), texts( Q, 'd' )], [['data ctl', 'data d'], 'DFT の設定 dft.tcl:4: set_dft_signal -type ScanDataIn'], 'a pin that the scan data share with the normal operation is a candidate' );
Q = decided( { add: [{ p: 'dft_cases/u_worker', n: 'q', k: 'data' }, { m: 'worker', n: '', k: 'etc' }], no: [{ p: 'dft_cases', n: 'scan_en' }, { p: 'dft_cases/u_pick', n: '' }] } );
var lines = RJ.lines( Q, { dfh: Q.info.hand } );
same( lines, ['dft_signal {u_worker/q} -kind scan_data', 'dft_block worker -kind other', 'dft_ignore {/scan_en}', 'dft_ignore {/u_pick}'], 'decisions as lines of a definition file' );
var again = load.extract( ['--top', 'dft_cases', path.join( __dirname, 'dft_cases.sv' ), '--flow', put( 'own.tcl', lines.join( '\n' )+'\n' )] );
var Q2 = load.tests( load.model( again ), again );
same( [signals( Q2 ), circuits( Q2 )], [signals( Q ), circuits( Q )], 'and the file gives the same result as the page' );

// ---------------------------------------------------------------- the sample
var D = load.dft();
var M = load.model( D );
Q = load.tests( M, D );
same( RJ.modes( D, M.C, function ( n ) { return RU.open( RS.Times, M, RH.filesOf( D.flow, n ) ); } ).map( function ( m ) { return ( m.test ? '+' : '-' )+m.n; } ).slice( 0, 5 ), ['-通常動作', '+スキャンシフト', '+低速キャプチャ', '+実速度キャプチャ', '+SRAM の BIST'], 'modes of the normal operation and of the test' );
same( signals( Q ).filter( function ( t ) { return t.indexOf( '/' )<0; } ), [
  'bist bist_addr', 'bist bist_ce', 'bist bist_en', 'bist bist_rdata', 'bist bist_wdata', 'bist bist_we', 'bist mbist_done', 'bist mbist_fail', 'bist mbist_run'
 ,'clk clk_test', 'data chain_in', 'data chain_out', 'data edt_channels_in', 'data edt_channels_out'
 ,'jtag capture_dr', 'jtag chain_mask', 'jtag sel_testdata', 'jtag shift_dr', 'jtag tck', 'jtag tdi', 'jtag tdo', 'jtag tdo_en', 'jtag testdata_so', 'jtag tms', 'jtag trst_n', 'jtag update_dr'
 ,'mode fast_capture', 'mode pad_mode', 'mode test_mode', 'se scan_en'
], 'signals on the top level' );
same( circuits( Q ).filter( function ( t ) { return !/^sff/.test( t ); } ), [
  'bist u_mbist_ctrl', 'coll u_isp_core/u_line_buf/g_line[0].u_mbist_collar', 'coll u_isp_core/u_line_buf/g_line[1].u_mbist_collar'
 ,'comp u_scan_compactor', 'comp u_scan_decompressor'
 ,'etc u_clk_rst_ctrl/u_occ_ctrl/u_prim_clk_gate_0', 'etc u_clk_rst_ctrl/u_occ_ctrl/u_prim_clk_gate_1', 'etc u_clk_rst_ctrl/u_occ_ctrl/u_prim_sync2'
 ,'mux u_clk_rst_ctrl/u_prim_clk_mux', 'occ u_clk_rst_ctrl/u_occ_ctrl', 'tap u_jtag_tap', 'tap u_test_data_reg'
], 'circuits, without the clock block that also works in the normal operation' );
same( circuits( Q, 'sff' ).length, 13, 'scan flip-flops' );
same( maybe( Q ), ['etc u_isp_core/u_line_buf/scan_col_q'], 'the column of the raster scan is a candidate' );
same( ['pad_mode', 'scan_en', 'clk_test', 'tdo', 'fast_capture', 'chain_mask', 'u_occ_ctrl'].map( why.bind( null, Q ) ), ['def new sdc', 'def lib name new sdc', 'name sdc', 'name new out sdc', 'def new sdc', 'new out', 'none'], 'several reasons for one thing' );
ok( /通常動作では 0 に固定、スキャンシフト、低速キャプチャ、実速度キャプチャでは 1 に固定/.test( texts( Q, 'pad_mode' ) ), 'what the modes say' );
ok( /低速キャプチャでは 0、実速度キャプチャでは 1 に固定 \(通常動作では固定しない\)/.test( texts( Q, 'fast_capture' ) ), 'modes with different values: '+texts( Q, 'fast_capture' ) );
ok( /u_prim_sync2 の中で、テスト用の信号だけから作られる \(d\)/.test( texts( Q, 'u_clk_rst_ctrl/u_occ_ctrl/start_s' ) ), 'a reason that uses names of a block below' );
ok( /クロック clk_test はスキャンシフト、低速キャプチャにだけある/.test( texts( Q, 'clk_test' ) ), 'a clock of the test' );
ok( /スキャン FF EX_SDFFRQ_X1 のスキャンイネーブルピン SE/.test( texts( Q, 'scan_en' ) ), 'a pin of the library' );
ok( !Q.of( 0, 's_axis_tlast' )&&!Q.of( 0, 'm_axis_tlast' )&&!Q.of( 0, 'last_out' ), 'pins that the scan shares with the picture, and what goes to them' );
ok( Q.signals.filter( function ( s ) { return s.name==='pad_mode'; } )[0].why.some( function ( w ) { return !!w.at&&RH.filesOf( D.flow, w.at.set )[w.at.f].n==='dft/sdc/func_dft.sdc'; } ), 'the place in the SDC' );

// the same with the RTL that the synthesis reads
var DV = load.dft();
RH.apply( DV, Object.assign( RC.defaults( DV ), { stage: 'dft', 'var': true } ) );
var MV = load.model( DV, { 'var': true } );
var QV = load.tests( MV, DV );
same( [signals( QV ).filter( function ( t ) { return t.indexOf( '/' )<0; } ), why( QV, 'pad_mode' ), why( QV, 'u_clk_rst_ctrl/u_occ_ctrl' )], [signals( Q ).filter( function ( t ) { return t.indexOf( '/' )<0; } ), 'def new sdc', 'name new'], 'with the RTL of the stage' );
ok( /クロックゲート EX_ICG_X4 のスキャンイネーブルピン SE/.test( QV.signals.map( function ( s ) { return texts( QV, s.name ); } ).join( ' ' ) ), 'there the clock gate shows its test pin' );
ok( circuits( QV, 'mux' ).indexOf( 'mux u_clk_rst_ctrl/u_prim_clk_mux/u_ex_ckmux2_x4' )>=0&&!QV.of( 0, 'clk_sys' ), 'and a clock of the normal operation passes the clock switch' );

/** The sample with another definition file */
function other( text ) {
  var E = load.extract( ['-F', path.join( DFT, 'sim', 'dft.f' ), '--top', 'isp_top', '--flow', put( 'dft'+Math.random()+'.tcl', text )] );
  return load.tests( load.model( E ), E );
}
Q = other( 'dft_base '+path.join( load.ROOT, 'sample', 'flow', 'rtl' )+' -top isp_top\n' );
same( [why( Q, 'pad_mode' ), why( Q, 'u_test_data_reg' )], ['new', 'name new'], 'without SDC: what the RTL before the insertion did not have' );
Q = other( 'stage dft { sdc -mode func '+DFT+'/sdc/func_dft.sdc\n sdc -mode scan '+DFT+'/sdc/scan_clock.sdc }\n' );
same( [why( Q, 'pad_mode' ), why( Q, 'last_out' )], ['sdc', 'none'], 'the constraints alone' );
Q = other( 'stage dft { sdc -mode func '+DFT+'/sdc/func_dft.sdc }\n' );
same( [why( Q, 'pad_mode' ), maybe( Q ).indexOf( 'mode pad_mode' )>=0, texts( Q, 'pad_mode' )], ['none', true, 'SDC: 0 に固定 (set_case_analysis)'], 'a constant in one mode is no more than a hint' );
Q = other( '' );
same( [why( Q, 'pad_mode' ), why( Q, 'test_mode' ), why( Q, 'u_isp_csr/sync_q_reg[1]' )], ['none', 'name', 'lib'], 'names and pins of cells alone' );
ok( /^sff/.test( circuits( Q )[3]||'' )||circuits( Q, 'sff' ).length===13, 'a cell with SI, SE and a clock is a scan flip-flop without its library, too' );

// ---------------------------------------------------------------- the figure
function view( change ) {
  return load.figure( M, D, Object.assign( { dft: true }, change ), 1.6, 1 );
}
function marked( V, g ) {
  return V.edges.filter( function ( e ) { return e.test&&e.test.g===g; } ).length;
}
var F = view( {} );
ok( marked( F.V, 'scan' )>5&&marked( F.V, 'jtag' )>5&&marked( F.V, 'bist' )>5, 'wires of all three groups' );
same( [F.V.nodes['isp_top/u_jtag_tap'].test.tag, F.V.nodes['isp_top/u_isp_csr'].test, F.V.nodes['isp_top/u_scan_compactor'].test.col], ['JTAG', null, RJ.GROUP.scan.col], 'blocks' );
ok( F.V.edges.some( function ( e ) { return e.cls==='clk'&&e.nets.clk_test&&e.test; } )&&!F.V.edges.some( function ( e ) { return e.nets.clk_ref; } ), 'the clock of the test is a wire, the other ones are names' );
same( view( { dfl: false } ).V.edges.filter( function ( e ) { return e.nets.clk_test; } ).length, 0, 'unless it is switched off' );
same( marked( view( { dfk: { scan: true, jtag: false, bist: true } } ).V, 'jtag' ), 0, 'one group less' );
same( view( { colK: { 'test-bist': '#123456' } } ).V.nodes['isp_top/u_mbist_ctrl'].test.col, '#123456', 'another colour' );
var col = { root: ['isp_top', 'u_isp_core', 'u_line_buf'], depth: 1, reg: 'all' };
same( [view( col ), view( Object.assign( { dfc: true }, col ) )].map( function ( f ) { return f.V.order.filter( function ( k ) { return f.V.nodes[k].kind==='reg'&&f.V.nodes[k].test; } ).length+f.V.edges.filter( function ( e ) { return e.test&&e.test.weak; } ).length>0; } ), [false, true], 'candidates only when they are asked for' );
var S = view( { dfs: 'dim' } );
var full = view( {} );
function shade( f, id ) {
  return f.s.blocks.filter( function ( b ) { return b.id===id; } )[0].box.line;
}
ok( shade( S, 'isp_top/u_perf_monitor' )!==shade( full, 'isp_top/u_perf_monitor' )&&shade( S, 'isp_top/u_jtag_tap' )===shade( full, 'isp_top/u_jtag_tap' ), 'everything else becomes pale' );
F = view( { dfs: 'only', depth: 2 } );
ok( F.V.edges.length>20&&F.V.edges.every( function ( e ) { return !!e.test; } ), 'only the wires of the test' );
same( [!!F.V.nodes['isp_top/u_perf_monitor'], !!F.V.nodes['isp_top/u_isp_core/u_line_buf'], !!F.V.nodes['isp_top/u_isp_core/u_vfilter'], F.V.left], [false, true, false, 28], 'and only blocks that have to do with it' );
F = view( { root: ['isp_top', 'u_isp_csr'], dfs: 'only' } );
same( F.V.order.filter( function ( k ) { return F.V.nodes[k].kind==='inst'; } ).length, 14, 'the chain alone: 13 flip-flops and the block around them' );

// ---------------------------------------------------------------- the tab
Q = load.tests( M, D );
var state = Object.assign( RC.defaults( D ), { dft: true } );
var html = RJ.pane( Q, state, {} );
ok( /テスト用の信号 \(\d+\)/.test( html )&&/つながりから分かった信号/.test( html )&&/候補 \(1\)/.test( html ), 'the parts of the tab' );
ok( /data-fx="sdc:\d+:\d+"/.test( html ), 'a reason leads to the text of the SDC' );
ok( !/<script|undefined|NaN/.test( html ), 'clean text' );
var L = RJ.lists( Q );
same( L.box.filter( function ( q ) { return q[0].k==='coll'; } ).map( function ( q ) { return q.length; } ), [2], 'two instances of a module are one entry' );
var both = L.box.filter( function ( q ) { return q[0].k==='coll'; } )[0];
var key = 'b:'+both.map( function ( b ) { return b.n; } ).join( ',' );
same( [RJ.things( Q, key ).map( function ( q ) { return q.t+' '+q.p.join( '/' ); } ), RJ.verdict( Q, key )], [['inst isp_top/u_isp_core/u_line_buf/g_line[0].u_mbist_collar', 'inst isp_top/u_isp_core/u_line_buf/g_line[1].u_mbist_collar'], { m: 'mbist_collar', n: '', k: 'coll' }], 'what an entry stands for' );
var md = RJ.report( Q, 'isp_top' );
ok( /\| テストモード \| `pad_mode` \| 1 \| isp_top \|/.test( md )&&/## テスト回路/.test( md )&&/`u_isp_core\/u_line_buf\/scan_col_q`/.test( md ), 'the lists as a file' );
ok( md.split( '\n' ).filter( function ( l ) { return l[0]==='|'; } ).every( function ( l ) { return /\|$/.test( l ); } ), 'complete rows' );
ok( /手がかり: SDC の違い/.test( html )&&/DFT 挿入前の RTL との違い/.test( html )&&/DFT ツールの設定/.test( html ), 'what the search has used' );
ok( /SDC を渡すと/.test( RJ.pane( load.tests( CM, C ), state, {} ) ), 'what would help it' );

// ---------------------------------------------------------------- names of a netlist
D.flow.stages.forEach( function ( s ) {
  s.modes.forEach( function ( m ) {
    var C_;
    RH.apply( D, Object.assign( RC.defaults( D ), { stage: s.id, mode: m.id } ) );
    C_ = load.model( D, { stage: s.id, mode: m.id } ).C;
    same( [C_.stmts.length>10, C_.warns.map( function ( w ) { return w.m; } )], [true, []], 'every name in the SDC is found: '+s.id+' '+m.id );
  } );
} );
var flat = load.extract( ['--top', 'flat', put( 'flat.v', 'module flat ( input ck, input d, output q );\n  wire \\n[1] ;\n  FF \\u_a/u_b/q_reg[0]  ( .CK(ck), .D(d), .Q(\\n[1] ) );\n  FF \\u_a/r_reg  ( .CK(ck), .D(\\n[1] ), .Q(q) );\nendmodule\n' ),
  '--sdc', put( 'flat.sdc', 'create_clock -name ck -period 10 -waveform {0 4} [get_ports ck]\nset_multicycle_path 2 -setup -from [get_cells u_a/u_b/q_reg*]\nset_multicycle_path 1 -hold -from [get_cells {u_a/u_b/q_reg[0]}]\nset_false_path -to [get_pins u_a/r_reg/D]\nset_input_delay -clock ck -clock_fall 1 [get_ports d]\nset_output_delay -clock ck -clock_fall 1 [get_ports q]\n' )] );
var FM = load.model( flat );
same( FM.C.warns.map( function ( w ) { return w.m; } ), [], 'cells of a flat netlist, whose names are paths' );
ok( /u_a\/u_b\/q_reg\[0\] から/.test( FM.C.stmts[1].say )&&!/\\/.test( FM.C.stmts.map( function ( s ) { return s.say; } ).join( ' ' ) ), 'they are written as in the SDC: '+FM.C.stmts[1].say );
same( FM.C.stmts.slice( 4 ).map( function ( s ) { return s.more; } ), ['信号は ck の立下りから最大 1 ns 遅れて届きます。次の立上りで受けるとき、チップ内で使えるのは残り 5 ns です。', 'チップの外で最大 1 ns 使い、ck の立下りで受けます。'], 'delays from the falling edge' );
var FF = load.figure( FM, flat, {}, 1.6, 1 );
same( [FF.V.order.filter( function ( k ) { return FF.V.nodes[k].kind==='inst'&&k!==FF.V.root; } ).map( function ( k ) { return FF.V.nodes[k].name; } ).sort(), FF.V.edges.map( function ( e ) { return e.label; } ).filter( Boolean )], [['u_a/r_reg', 'u_a/u_b/q_reg[0]'], ['q', 'n[1]']], 'and in the figure' );
same( [RC.clean( 'u_a/\\q_reg[3] /D' ), RC.clean( '\\a+b ' ), RC.clean( 'plain[3]' )], ['u_a/q_reg[3]/D', 'a+b', 'plain[3]'], 'names without the marks' );

// ---------------------------------------------------------------- with a testbench
var B = load.bench();
RM.apply( B, RC.defaults( B ) );
var BM = load.model( B );
Q = load.tests( BM, B );
ok( Q.top.length>1&&Q.list[0].path.join( '/' )===Q.top.join( '/' ), 'the search begins at the design under test' );
var BF = load.figure( BM, B, { dft: true, dfs: 'only', depth: 3 }, 1.6, 1 );
ok( !!BF.V&&BF.V.order.length>=1, 'a figure of the testbench with the test alone' );

T.done( 'test_dft.js' );
