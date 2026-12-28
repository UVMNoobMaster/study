#!/usr/bin/env node
/* Stages and modes without a browser: which files a stage reads, what becomes
   of the modules, what differs between two stages, and what is missing.
   usage: node tests/test_stage.js */
'use strict';

var fs = require( 'fs' );
var os = require( 'os' );
var path = require( 'path' );
var load = require( './load.js' );
var T = load.counter();
var ok = T.ok;
var same = T.same;
var D = load.flow();
var tmp = fs.mkdtempSync( path.join( os.tmpdir(), 'rtlsch-stage-' ) );

function state( change ) {
  return Object.assign( RC.defaults( D ), change );
}

function put( name, text ) {
  fs.mkdirSync( path.dirname( path.join( tmp, name ) ), { recursive: true } );
  fs.writeFileSync( path.join( tmp, name ), text );
  return path.join( tmp, name );
}

/** What the reader makes of a set of files */
function reader( E ) {
  var M = new RC.Model( E );
  var shelf = {};
  return function ( k, n ) {
    if( n<0 ) {
      return null;
    }
    shelf[k+n] = shelf[k+n]||RU.open( k==='upf' ? RU.Power : RS.Times, M, RH.filesOf( E.flow, n ) );
    return shelf[k+n];
  };
}

function names( list ) {
  return ( list||[] ).map( function ( q ) { return q.n.split( '/' ).pop()+( q.by ? '*' : '' ); } );
}

// ---------------------------------------------------------------- files of a stage
var base = D.tops[0][1];
var first = RH.apply( D, state() );
same( [RH.stageOf( D, state() ).id, RH.modeOf( D, state() ).id], ['syn', 'func'], 'the first stage and its first mode' );
same( [names( D.upf ), names( D.sdc )], [['isp_top.upf'], ['clocks.sdc', 'io.sdc', 'exceptions.sdc', 'func.sdc', 'syn.sdc']], 'its files' );
same( D.tops[0][1], base, 'the RTL as it is' );
ok( RH.apply( D, state( { stage: 'dft' } ) )===first, 'the next stage reads the same in this mode' );
ok( RH.apply( D, state( { stage: 'dft', mode: 'scan_shift' } ) )!==first, 'but not in another mode' );
same( names( D.sdc ), ['scan.sdc', 'scan_shift.sdc', 'syn.sdc'], 'files of the mode' );
same( RH.modeOf( D, state( { stage: 'syn', mode: 'scan_shift' } ) ).id, 'func', 'a mode that the stage does not have: its first one' );
same( RH.stageOf( D, state( { stage: 'nowhere' } ) ).id, 'syn', 'a stage that is gone: the first one' );
RH.apply( D, state( { stage: 'sta', 'var': true } ) );
same( [names( D.upf ), D.tops[0][1]===D.flow.stages[4].rtl.top], [['isp_top_impl.upf', 'isp_top.upf*'], true], 'power intent with what it reads, and the RTL of the stage' );
RH.apply( D, state( { stage: '-' } ) );
same( [names( D.upf ), names( D.sdc ), D.tops[0][1]], [[], [], base], 'without a stage: the RTL alone' );
RH.drop( D, state( { stage: 'sta' } ), 'sdc', [{ n: 'own.sdc', t: '' }] );
var own = RH.apply( D, state( { stage: 'sta' } ) );
same( [names( D.sdc ), names( D.upf )], [['own.sdc'], ['isp_top_impl.upf', 'isp_top.upf*']], 'a file that was opened in the page takes the place of those of the stage' );
RH.apply( D, state( { stage: 'sta', mode: 'scan_shift' } ) );
same( names( D.sdc ), ['scan.sdc', 'scan_shift.sdc', 'signoff.sdc'], 'other modes keep theirs' );
RH.drop( D, state( { stage: 'sta' } ), 'sdc', [{ n: 'own.sdc', t: '' }] );
ok( RH.apply( D, state( { stage: 'sta' } ) )!==own, 'opened again: read again' );
RH.drop( D, state( { stage: 'sta' } ), 'upf', [{ n: 'own.upf', t: '' }] );
RH.apply( D, state( { stage: 'sta', mode: 'scan_capture' } ) );
same( [names( D.upf ), names( D.sdc )], [['own.upf'], ['scan.sdc', 'scan_capture.sdc', 'signoff.sdc']], 'a UPF holds for all modes of the stage' );
RH.apply( D, state( { stage: 'route' } ) );
same( names( D.upf ), ['isp_top_impl.upf', 'isp_top.upf*'], 'and for no other stage' );
delete D.flow.late;

// ---------------------------------------------------------------- what becomes of the modules
function role( names_, change ) {
  var S = state( change );
  var at;
  RH.apply( D, S );
  at = new RC.Model( D ).at( ['isp_top'].concat( names_ ) );
  return RH.role( D, S, ['isp_top'].concat( names_ ), at.mid );
}
function brief( r ) {
  return r ? [r.k, r.to, r.why] : null;
}
same( brief( role( ['u_clk_rst_ctrl', 'u_prim_clk_gate'] ) ), ['cell', 'EX_ICG_X4', ''], 'wrapper of the definition' );
same( role( ['u_clk_rst_ctrl', 'u_prim_clk_gate'] ).at, 'isp_top_flow.tcl:12', 'with its line' );
same( brief( role( ['u_isp_core', 'u_line_buf', 'g_line[1].u_sram_1rw_1024x24'] ) ), ['macro', '', ''], 'macro by a pattern' );
same( brief( role( ['u_clk_rst_ctrl', 'u_pll_ip'] ) ), ['macro', '', ''], 'macro without source' );
same( brief( role( ['u_perf_monitor'] ) ), ['out', '', ''], 'left out' );
same( brief( role( ['u_sva_axis_hold'] ) ), ['out', '', 'gone'], 'gone with SYNTHESIS: nobody has to write it down' );
same( [role( ['u_isp_core'] ), role( [] )], [null, null], 'the others are synthesized' );
same( role( ['u_perf_monitor'], { stage: '-' } ), null, 'without a stage nothing is said' );
same( brief( role( ['u_clk_rst_ctrl', 'u_prim_clk_gate', 'u_ex_icg_x4'], { stage: 'sta', 'var': true } ) ), ['cell', '', 'lib'], 'cell of a library' );

var S = state( { stage: 'place', depth: 9 } );
var M = load.model( D, S );
var V = RC.build( M, S );
function tag( id ) {
  return V.nodes['isp_top/'+id] ? V.nodes['isp_top/'+id].tag||'' : 'none';
}
same( [tag( 'u_clk_rst_ctrl/u_prim_clk_gate' ), tag( 'u_clk_rst_ctrl/u_pll_ip' ), tag( 'u_perf_monitor' ), tag( 'u_isp_core' )], ['CELL', 'MACRO', '対象外', ''], 'marks in the blocks' );
same( V.order.filter( function ( id ) { return V.nodes[id].kind==='inst'&&V.nodes[id].open; } ), ['isp_top', 'isp_top/u_clk_rst_ctrl', 'isp_top/u_isp_csr', 'isp_top/u_isp_core', 'isp_top/u_isp_core/u_line_buf', 'isp_top/u_isp_core/u_vfilter'], 'cells, macros and what is left out stay closed' );
V = RC.build( M, state( { stage: 'place', depth: 9, ex: { 'isp_top/u_clk_rst_ctrl/u_prim_clk_gate': 1 } } ) );
ok( V.nodes['isp_top/u_clk_rst_ctrl/u_prim_clk_gate'].open, 'they open when they are asked for' );
V = RC.build( M, state( { stage: 'place', depth: 9, syn: false } ) );
ok( V.nodes['isp_top/u_clk_rst_ctrl/u_prim_clk_gate'].open&&tag( 'u_clk_rst_ctrl/u_prim_clk_gate' )!=='CELL', 'without the treatment they are blocks like others' );

M = load.model( D, { stage: 'place' } );
V = RC.build( M, state( { stage: 'place', upf: true, sup: 'add' } ) );
same( ['u_isp_csr', 'u_isp_core', 'u_perf_monitor'].map( function ( n ) { return V.nodes['isp_top/'+n].ports.filter( function ( p ) { return V.ports[p].upf==='pwr'; } ).length; } ), [1, 1, 0], 'what is left out needs no supply' );

var all = RH.survey( D, state( { stage: 'syn' } ) );
same( RH.ORDER.map( function ( k ) { return ( all.list[k]||[] ).map( function ( g ) { return g.mod+' '+g.paths.length; } ); } ), [['prim_clk_mux 1', 'prim_clk_gate 1', 'prim_sync2 2'], ['pll_ip 1', 'sram_1rw_1024x24 2'], ['perf_monitor 1', 'sva_axis_hold 1'], [], []], 'list of the modules' );
same( all.ff, { own: 75, macro: 49204, out: 64 }, 'bits of flip-flops: synthesized, in macros and cells, left out' );
same( RH.paths( D, state(), 'macro:1' ).map( function ( p ) { return p.join( '/' ); } ), ['isp_top/u_isp_core/u_line_buf/g_line[0].u_sram_1rw_1024x24', 'isp_top/u_isp_core/u_line_buf/g_line[1].u_sram_1rw_1024x24'], 'blocks of an entry' );

// ---------------------------------------------------------------- differences
var read = reader( D );
function diff( a, b ) {
  return RH.compare( read( a[0], a[1] ), read( b[0], b[1] ) ).map( function ( q ) { return q.t+' '+( q.st||q.was ).n; } );
}
function set( stage, mode, k ) {
  var t = D.flow.stages.filter( function ( q ) { return q.id===stage; } )[0];
  return [k, k==='upf' ? t.upf : t.modes.filter( function ( m ) { return m.id===mode; } )[0].sdc];
}
same( diff( set( 'place', 'func', 'sdc' ), set( 'route', 'func', 'sdc' ) ), ['add set_propagated_clock', 'add set_clock_latency', 'mod set_clock_uncertainty', 'del set_clock_latency'], 'before and after the clock tree' );
same( diff( set( 'route', 'func', 'sdc' ), set( 'sta', 'func', 'sdc' ) ), ['mod set_clock_latency', 'mod set_clock_uncertainty', 'mod set_clock_uncertainty', 'add set_timing_derate', 'add set_timing_derate'], 'P&R and STA' );
same( diff( set( 'syn', 'func', 'upf' ), set( 'dft', 'func', 'upf' ) ), [], 'the same files' );
var up = diff( set( 'syn', 'func', 'upf' ), set( 'place', 'func', 'upf' ) );
ok( up.length===18&&up.every( function ( q ) { return q.indexOf( 'add ' )===0; } )&&up.indexOf( 'add create_power_switch' )>=0, 'the implementation adds to the power intent, and takes nothing away: '+up.length );
same( RH.compare( null, read( 'upf', 0 ) ).length>0&&RH.compare( null, null ), [], 'nothing to compare with' );
same( [RH.other( D, state( { stage: 'syn' } ) ), RH.other( D, state( { stage: 'place', mode: 'scan_shift' } ) ).map( function ( q ) { return q.id; } ), RH.other( D, state( { stage: 'place', vs: 'sta|scan_capture' } ) ).map( function ( q ) { return q.id; } ), RH.other( D, state( { stage: 'place', vs: '-' } ) )], [null, ['dft', 'scan_shift'], ['sta', 'scan_capture'], null], 'the stage to compare with: the one before, a chosen one, none' );

// ---------------------------------------------------------------- texts
function text( html ) {
  return html.replace( /<\/(td|th)>/g, '\t' ).replace( /<[^>]*>/g, '' );
}
var pane = RH.pane( D, state( { stage: 'place' } ), read );
var rows = pane.split( '<tr>' ).map( text ).filter( function ( t ) { return /\.(sdc|upf)\t/.test( t ); } ).map( function ( t ) { return t.replace( /\t$/, '' ).split( '\t' ).slice( 0, 6 ); } );
same( rows.filter( function ( r ) { return /^(clocks|scan|syn|signoff)\.sdc|upf$/.test( r[0] ); } ), [
  ['clocks.sdc', '●', '1/3', '1/3', '1/3', '1/3'], ['syn.sdc', '●', '●', '', '', ''], ['scan.sdc', '', '2/3', '2/3', '2/3', '2/3'], ['signoff.sdc', '', '', '', '', '●']
 ,['isp_top.upf', '●', '●', '○', '○', '○'], ['isp_top_impl.upf', '', '', '●', '●', '●']
], 'which stage reads which file' );
ok( /func_ss<\/td><td>ss_125c_cmax<\/td><td>setup/.test( pane ), 'analysis views' );
ok( /追加 18 \/ 変更 0 \/ 無くなる 0/.test( pane )&&/SDC <small>追加 0 \/ 変更 2 \/ 無くなる 2/.test( pane ), 'numbers of the differences' );
ok( !/undefined|NaN|\[object/.test( pane ), 'no holes in the text' );
ok( /RTL だけを見る/.test( RH.bar( D, state() ) )&&!/id="omode"/.test( RH.bar( D, state() ) ), 'the bar: one mode needs no choice' );
same( ( RH.bar( D, state( { stage: 'sta', mode: 'scan_capture' } ) ).match( /<option value="(\w+)"( selected)?>/g )||[] ), ['<option value="func">', '<option value="scan_shift">', '<option value="scan_capture" selected>'], 'the modes of a stage' );
same( RH.readerOf( D, state( { stage: 'syn' } ), 'sdc', D.flow.texts.findIndex( function ( q ) { return /post_cts/.test( q.n ); } ) ), ['route', 'func', 4], 'the stage that reads a file' );
same( RH.readerOf( D, state( { stage: 'sta', mode: 'scan_shift' } ), 'sdc', D.flow.texts.findIndex( function ( q ) { return /scan\.sdc/.test( q.n ); } ) ), ['sta', 'scan_shift', 0], 'the present one, if it does' );
same( RH.readerOf( D, state( { stage: 'dft', mode: 'scan_shift' } ), 'sdc', D.flow.texts.findIndex( function ( q ) { return /signoff/.test( q.n ); } ) ), ['sta', 'scan_shift', 2], 'else the one with the same mode' );
RH.apply( D, state() );
var mid = new RC.Model( D ).at( ['isp_top', 'u_clk_rst_ctrl', 'u_prim_clk_mux'] ).mid;
ok( /CELL<\/span> 標準セル → <code>EX_CKMUX2_X4<\/code>/.test( RH.brief( D, state(), { path: ['isp_top', 'u_clk_rst_ctrl', 'u_prim_clk_mux'], mid: mid } ) ), 'details of a block' );

// ---------------------------------------------------------------- things to look at
var rtl = put( 'top.sv', [
  'module ip( input logic d );', 'endmodule'
 ,'module buffer( input logic clk, input logic [7:0] a, d, output logic [7:0] q );', '  logic [31:0] mem [0:255];', '  always_ff @( posedge clk ) begin', '    mem[a] <= {4{d}};', '    q <= mem[a][7:0];', '  end', 'endmodule'
 ,'module holder( input logic clk, input logic [7:0] a, d, output logic [7:0] q );', '  buffer u_buffer( .* );', '  ip u_ip( .d(d[0]) );', 'endmodule'
 ,'module top( input logic clk, input logic [7:0] a, d, output logic [7:0] q, r );', '  buffer u_buffer( .* );', '  holder u_holder( .clk, .a, .d, .q(r) );', '  vendor_phy u_phy( .clk(clk) );', 'endmodule'
].join( '\n' ) );
put( 'a.sdc', 'create_clock -name clk -period 2 [get_ports clk]\nset_case_analysis 0 [get_ports a]\n' );
put( 'b.sdc', 'set_input_delay 1 -clock clk [get_ports a]\n' );
put( 'c.sdc', 'create_clock -name clk -period 2 [get_ports clk]\nset_propagated_clock [all_clocks]\n' );
put( 'p.upf', 'create_power_domain PD_TOP -include_scope\n' );
function design( text_ ) {
  return load.extract( [rtl, '--top', 'top', '--flow', put( 'flow.tcl', text_ )] );
}
function found( E, change ) {
  return RH.checks( E, Object.assign( RC.defaults( E ), change ), reader( E ) ).map( function ( q ) { return q[0].replace( /:.*/, '' )+( q[2].length ? ' '+q[2].map( function ( p ) { return p.slice( 1 ).join( '/' ); } ).join( ' ' ) : '' ); } );
}
var E = design( 'macro {sram_* u_holder/u_buffer u_none/x}\nstage syn { sdc a.sdc }\nstage place { sdc c.sdc; upf p.upf }\nstage route { sdc -mode func c.sdc; sdc -mode test a.sdc b.sdc; upf p.upf }\nstage sta { sdc b.sdc; upf p.upf }\nstage sim { }\nstage dft { upf p.upf; sdc missing.sdc }\n' );
same( found( E, { stage: 'syn' } ), ['設計に無い名前', '設計に無い名前', '大きな配列が FF になります u_buffer', 'ソースの無いモジュール u_phy', 'UPF がありません'], 'synthesis: names, large arrays, modules without source, UPF' );
same( found( E, { stage: 'place' } ).slice( 4 ), ['クロックツリーができる前に set_propagated_clock があります', 'UPF に電源の端子とネットがありません'], 'before the clock tree' );
same( found( E, { stage: 'route', mode: 'func' } ).slice( 4 ), ['モードを決める固定値がありません (set_case_analysis)', 'UPF に電源の端子とネットがありません'], 'a mode without fixed values' );
same( found( E, { stage: 'route', mode: 'test' } ).slice( 4 ), ['UPF に電源の端子とネットがありません'], 'one with them' );
same( found( E, { stage: 'sta' } ).slice( 4 ), ['クロックの定義がありません (create_clock)', 'set_propagated_clock がありません', 'UPF に電源の端子とネットがありません'], 'sign-off' );
same( found( E, { stage: 'sim' } ), ['設計に無い名前', '設計に無い名前'], 'a simulation needs none of it' );
same( found( E, { stage: 'dft' } ), ['ファイルが見つかりません', '設計に無い名前', '設計に無い名前', '大きな配列が FF になります u_buffer', 'ソースの無いモジュール u_phy', 'SDC がありません'], 'files that are missing' );
D.flow.stages.forEach( function ( t ) {
  t.modes.forEach( function ( m ) {
    same( RH.checks( D, state( { stage: t.id, mode: m.id } ), read ).map( function ( q ) { return q[0]; } ), [], 'nothing in the sample: '+t.id+' '+m.id );
  } );
} );

// ---------------------------------------------------------------- order of the rules
E = design( 'keep *\nblackbox holder\nmacro buffer\nexclude u_buffer/ -stage none\nstage syn { exclude u_buffer }\nstage place { stdcell top/u_buffer; exclude u_holder/u_ip }\n' );
function roleIn( E_, stage, names_ ) {
  var Q = Object.assign( RC.defaults( E_ ), { stage: stage } );
  var r = RH.role( E_, Q, ['top'].concat( names_ ), new RC.Model( E_ ).at( ['top'].concat( names_ ) ).mid );
  return r ? r.k+( r.why ? ' '+r.why : '' ) : '';
}
same( [roleIn( E, 'syn', ['u_buffer'] ), roleIn( E, 'syn', ['u_phy'] ), roleIn( E, 'syn', ['u_holder'] )], ['macro', 'keep', 'box'], 'a kind counts more than the wish to keep' );
same( [roleIn( E, 'place', ['u_holder', 'u_ip'] ), roleIn( E, 'syn', ['u_holder', 'u_ip'] )], ['out', 'keep'], 'path of an instance, for one stage only' );
E = design( 'exclude holder\nstage syn { }\n' );
same( [roleIn( E, 'syn', ['u_holder'] ), roleIn( E, 'syn', ['u_holder', 'u_ip'] ), roleIn( E, 'syn', ['u_buffer'] )], ['out', 'out up', ''], 'what lies in a block that is left out is left out' );
E = design( 'macro buffer\nblackbox ip\n' );
same( [E.flow.stages.length, roleIn( E, '', ['u_buffer'] ), roleIn( E, '', ['u_holder', 'u_ip'] )], [0, 'macro', 'box'], 'a definition without stages: the treatment alone' );
ok( !/data-sg/.test( RH.bar( E, RC.defaults( E ) ) )&&/data-op="syn"/.test( RH.bar( E, RC.defaults( E ) ) ), 'the bar has only the switch' );
ok( /モジュールの扱い/.test( RH.pane( E, RC.defaults( E ), reader( E ) ) ), 'and the tab has only the modules' );
E = design( 'stage syn { sdc a.sdc }\n' );
ok( !/ほかの段階との違い/.test( RH.pane( E, RC.defaults( E ), reader( E ) ) ), 'a single stage has nothing to be compared with' );
put( 'attr.sv', '(* black_box *) module ip( input logic a );\nendmodule\nmodule sub( input logic a );\nendmodule\nmodule top( input logic a );\n  ip u_ip( .a );\n  (* dont_touch = "yes" *) sub u_a( .a );\n  sub u_b( .a );\nendmodule\n' );
E = load.extract( [path.join( tmp, 'attr.sv' ), '--top', 'top', '--flow', put( 'flow.tcl', 'stage syn { }\n' )] );
same( [roleIn( E, 'syn', ['u_ip'] ), roleIn( E, 'syn', ['u_a'] ), roleIn( E, 'syn', ['u_b'] )], ['box attr', 'keep attr', ''], 'attributes of the RTL' );

// ---------------------------------------------------------------- cells and macros in all their forms
var C = load.cells();
function cell( stage, names_ ) {
  var Q = Object.assign( RC.defaults( C ), { stage: stage } );
  var r;
  RH.apply( C, Q );
  r = RH.role( C, Q, ['cell_examples'].concat( names_ ), new RC.Model( C ).at( ['cell_examples'].concat( names_ ) ).mid );
  return r ? [r.k, r.to, r.why] : null;
}
same( cell( 'syn', ['u_clk_gate'] ), ['cell', 'EX_ICG_X4', ''], 'wrapper with a macro: by its name' );
same( cell( 'syn', ['u_clk_mux'] ), ['cell', 'EX_CKMUX2_X4', 'lib'], 'wrapper with a parameter: from the RTL of the synthesis' );
same( cell( 'syn', ['u_clk_buf'] ), ['cell', 'EX_CKBUF_X8', 'lib'], 'wrapper that always has the cell' );
same( cell( 'syn', ['u_sync_bits'] ), ['cell', 'EX_SYNC2_X1 ×4', 'lib'], 'wrapper with a cell for each bit' );
same( cell( 'syn', ['u_ex_nand2_x1_1'] ), ['keep', '', ''], 'cell without a wrapper that is kept' );
same( cell( 'syn', ['u_mem_2048x64', 'g_bank[1].g_half[0].u_sram_1rw_1024x32'] ), ['macro', 'EX_SRAM_1RW_1024X32', ''], 'one of four macros' );
same( [cell( 'syn', ['u_mem_2048x64'] ), cell( 'syn', ['u_reg_file_16x32'] ), cell( 'syn', ['u_trace_buf_512x32'] )], [null, null, null], 'the logic around them, and arrays without a macro' );
all = RH.survey( C, Object.assign( RC.defaults( C ), { stage: 'syn' } ) );
same( [all.ff.own, all.ff.macro], [16928+1, 4*( 32768+32 )+8], 'arrays of macros do not count as flip-flops that are synthesized' );
same( RH.checks( C, Object.assign( RC.defaults( C ), { stage: 'syn' } ), reader( C ) ).map( function ( q ) { return q[0]; } ), ['大きな配列が FF になります: trace_buf_512x32 の mem_q (16,384 bit)'], 'the array that was forgotten, and nothing else' );
// constraints name pins of cells that only the RTL of the synthesis has
function objects( M, n ) {
  return M.C.exc[n].to.map( function ( o ) { return [RS.nameOf( o, M.C.top ), o.p.slice( 1 ).join( '/' )+'.'+o.n, o.b ? [o.b.lo, o.b.w] : null]; } );
}
var pins = load.model( C, { stage: 'syn' } );
same( pins.C.warns, [], 'the constraints of the cells: read without a message' );
same( objects( pins, 0 ).slice( 1, 3 ), [['u_sync_bits/g_bit[1].u_ex_sync2_x1/D', 'u_sync_bits.d', [1, 1]], ['u_sync_bits/g_bit[2].u_ex_sync2_x1/D', 'u_sync_bits.d', [2, 1]]], 'a pin of a cell is shown at the port of its wrapper' );
same( Object.keys( pins.C.path( pins.C.exc[0] ) ).map( function ( k ) { return pins.conn( pins.D.tops[0][1] ).E[Number( k.split( '#' )[1] )].net; } ), ['mode_async'], 'the line to this port is the path' );
ok( /包むブロックの端子/.test( pins.C.stmts[pins.C.exc[0].st].more )&&!/包むブロックの端子/.test( pins.C.stmts[pins.C.exc[1].st].more||'' ), 'and the statement says so' );
pins = load.model( C, { stage: 'syn', 'var': true } );
same( [pins.twin, pins.C.warns, objects( pins, 0 )[1].slice( 0, 2 )], [null, [], ['u_sync_bits/g_bit[1].u_ex_sync2_x1/D', 'u_sync_bits/g_bit[1].u_ex_sync2_x1.D']], 'with the RTL of the synthesis in the figure, at the cell itself' );
same( [load.model( C, { stage: '-' } ).twin, load.model( D, { stage: '-' } ).twin], [null, null], 'no other RTL without a stage' );
var SRAM = 'u_mem_2048x64/g_bank[0].g_half[1].u_sram_1rw_1024x32';
put( 'pins.sdc', 'set_false_path -to [get_pins {'+SRAM+'/u_ex_sram_1rw_1024x32/A[9]}]\nset_false_path -to [get_pins {'+SRAM+'/u_ex_sram_1rw_1024x32/CEN}]\nset_false_path -to [get_cells -hier *u_ex_icg*]\nset_false_path -to u_clk_mux/g_cell.u_ex_ckmux2_x4/S\nset_false_path -to [get_pins u_clk_mux/g_cell.u_ex_ckmux2_x4/NONE]\ncreate_clock -name out -period 2 [get_pins u_clk_mux/g_cell/u_ex_ckmux2_x4/Z]\n' );
pins = load.extract( [path.join( __dirname, '..', 'sample', 'cells', 'rtl' ), '--flow', put( 'pins.tcl', 'library '+path.join( __dirname, '..', 'sample', 'cells', 'lib', '*.lib' )+'\ndefine SYNTHESIS USE_CELL_DEFAULT=1\nstage syn { sdc pins.sdc }\n' )] );
pins = load.model( pins, {} );
same( [0, 1, 2, 3].map( function ( n ) { return objects( pins, n )[0].slice( 1 ); } ), [[SRAM+'.addr', [9, 1]], [SRAM+'.ce', null], ['u_clk_gate.', null], ['u_clk_mux.sel', null]], 'one bit of a bus, a pin with an inverter, a cell, a name without get_pins' );
same( pins.C.warns.map( function ( w ) { return w.m; } ), ['設計に見つかりません: u_clk_mux/g_cell.u_ex_ckmux2_x4/NONE'], 'a pin that no RTL has' );
same( [pins.C.clocks.out.src[0].n, pins.C.at( ['cell_examples', 'u_clk_buf'], 'clk' )], ['clk_o', ['out']], 'a clock that begins at a cell goes on behind the wrapper' );
// without a library: the definition names the cells
var cellRtl = path.join( __dirname, '..', 'sample', 'cells', 'rtl' );
C = load.extract( [cellRtl, '--flow', put( 'names.tcl', 'stdcell EX_*\nmacro EX_SRAM_*\ndefine SYNTHESIS USE_CELL_DEFAULT=1\nstage syn { }\nstage other { exclude /u_clk_buf }\n' )] );
ok( !/段階ごとに読むファイル/.test( RH.pane( C, Object.assign( RC.defaults( C ), { stage: 'syn' } ), reader( C ) ) ), 'no table of files where there are none' );
same( [cell( 'syn', ['u_clk_gate'] ), cell( 'syn', ['u_sync_bits'] ), cell( 'syn', ['u_mem_2048x64', 'g_bank[1].g_half[0].u_sram_1rw_1024x32'] ), cell( 'syn', ['u_ex_nand2_x1_1'] )], [['cell', 'EX_ICG_X4', 'lib'], ['cell', 'EX_SYNC2_X1 ×4', 'lib'], ['macro', 'EX_SRAM_1RW_1024X32', 'lib'], ['cell', '', '']], 'names of the cells instead of a library' );
same( [cell( 'other', ['u_clk_buf'] ), cell( 'syn', ['u_clk_buf'] ).slice( 0, 2 )], [['out', '', ''], ['cell', 'EX_CKBUF_X8']], 'a block right below the top, by its place' );
// a netlist is no wrapper
put( 'net.v', 'module part( input a, input b, output y );\n  wire [4:0] n;\n  EX_NAND2_X1 g0( .A(a), .B(b), .Y(n[0]) );\n  EX_CKBUF_X8 g1( .A(n[0]), .Y(n[1]) );\n  EX_NAND2_X1 g2( .A(n[1]), .B(b), .Y(n[2]) );\n  EX_CKBUF_X8 g3( .A(n[2]), .Y(n[3]) );\n  EX_NAND2_X1 g4( .A(n[3]), .B(n[0]), .Y(y) );\nendmodule\nmodule net( input a, input b, output y );\n  part u_part( .a(a), .b(b), .y(y) );\nendmodule\n' );
C = load.extract( [path.join( tmp, 'net.v' ), '--top', 'net', '--flow', put( 'net.tcl', 'library '+path.join( cellRtl, '..', 'lib', 'ex_stdcell.lib' )+'\nstage syn { }\n' )] );
var Z = Object.assign( RC.defaults( C ), { stage: 'syn' } );
RH.apply( C, Z );
same( [RH.role( C, Z, ['net', 'u_part'], new RC.Model( C ).at( ['net', 'u_part'] ).mid ), RH.role( C, Z, ['net', 'u_part', 'g1'], new RC.Model( C ).at( ['net', 'u_part', 'g1'] ).mid ).k], [null, 'cell'], 'five cells of two kinds are a netlist' );

fs.rmSync( tmp, { recursive: true } );
T.done( 'test_stage' );
