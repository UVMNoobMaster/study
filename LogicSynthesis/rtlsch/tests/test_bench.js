#!/usr/bin/env node
/* Testbench part of the page without a browser: what is open at first, the
   choice of a test, the switches, names and places in the source. */
'use strict';

var load = require( './load.js' );
var T = load.counter();
var ok = T.ok;
var same = T.same;
var D = load.bench();
var M = load.model( D );

function view( change ) {
  var S = Object.assign( RC.defaults( D ), change );
  RM.apply( D, S );
  return { S: S, V: RC.build( M, S ) };
}

function ids( V, want ) {
  return V.order.filter( function ( id ) { return want( V.nodes[id] ); } );
}

function kinds( V ) {
  var out = {};
  V.edges.forEach( function ( e ) { out[e.vif ? 'vif' : e.cls] = ( out[e.vif ? 'vif' : e.cls]||0 )+1; } );
  return out;
}

/** What a word in a line of a source file gives. re: finds the line */
function word( f, file, re, w, near ) {
  var i = D.files.findIndex( function ( n ) { return n.split( '/' ).pop()===file; } );
  var l = D.src[i].split( '\n' ).findIndex( function ( t ) { return re.test( t ); } )+1;
  return RM.word( f.V, M, f.S, i, l, w, near );
}

// ---------------------------------------------------------------- the first view
var f = view( {} );
var open = ids( f.V, function ( n ) { return n.open; } );
same( open, ['$root', '$root/uvm_test_top', '$root/uvm_test_top/tb_env', '$root/hw_top'], 'open at first: down to the environment, the design is closed' );
same( [f.S.depth, f.S.ex], [3, { '$root/hw_top/u_img_ss': 0 }], 'as levels of the view' );
same( ids( f.V, function ( n ) { return n.u&&n.u.k==='iface'; } ).length, 7, 'a block for each interface' );
same( kinds( f.V ), { han: 7, tlm: 2, vif: 28, bus: 6 }, 'kinds of wires' );
ok( f.V.edges.every( function ( e ) { return !!f.V.ports[e.a]&&!!f.V.ports[e.b]; } ), 'every wire has two ends' );
same( f.V.nodes['$root/uvm_test_top/tb_env/rx_env'].tag, 'ENV', 'the kind of a component is in its block' );
ok( ids( f.V, function ( n ) { return !!n.u&&!n.tag&&n.u.k!=='root'&&n.u.k!=='comp'; } ).length===0, 'no component without its kind' );
[['tlm', 'tlm'], ['vif', 'vif'], ['han', 'han']].forEach( function ( q ) {
  var change = {};
  change[q[0]] = false;
  ok( !kinds( view( change ).V )[q[1]], 'switch for '+q[0] );
} );
ok( view( { tlm: false, vif: false, han: false } ).V.nodes['$root/uvm_test_top/tb_env/rx_env'].ports.length===0, 'their ports go too' );

// ---------------------------------------------------------------- another test
f = view( { test: 'img_ss__scale', depth: 9, ex: {} } );
same( D.tops[0][1], D.uvm.tests.filter( function ( t ) { return t.n==='img_ss__scale'; } )[0].top, 'the root of the chosen test' );
same( [f.V.nodes['$root/uvm_test_top/tb_env/tx_agent_1/target_driver'].tag, f.V.nodes['$root/uvm_test_top/tb_env/tx_agent_0/target_driver'].tag], ['OVR DRV', 'DRV'], 'an override is marked' );
same( RM.testOf( D, { test: 'gone' } ).n, D.uvm.tests[0].n, 'a test that is gone: the first one' );
ok( !!f.V.nodes['$root/hw_top/u_img_ss/u_sva_wrap'], 'bound assertions are shown' );
same( f.V.nodes['$root/hw_top/u_img_ss/u_sva_wrap'].tag, 'BIND', 'and marked' );
f = view( { depth: 9, ex: {}, bound: false } );
ok( !f.V.nodes['$root/hw_top/u_img_ss/u_sva_wrap']&&!!f.V.nodes['$root/hw_top/u_img_ss/u_img_csr'], 'they can be hidden' );
ok( RM.hasBound( D ), 'the page knows that there are some' );

// ---------------------------------------------------------------- names
same( RM.find( D, 'uvm_test_top.tb_env.rx_env.agent_0.driver' ), { p: ['$root', 'uvm_test_top', 'tb_env', 'rx_env', 'agent_0', 'driver'], o: '' }, 'block of a component' );
same( RM.find( D, 'uvm_test_top.tb_env.rx_env.agent_0.driver.seq_item_port' ).o, 'seq_item_port', 'and its port' );
same( RM.find( D, 'nowhere.x' ), null, 'an unknown name' );
same( RM.brief( 'uvm_test_top.tb_env.rx_env.agent_0.driver' ), '…rx_env.agent_0.driver', 'short form of a name' );
same( RM.users( D, RM.testOf( D, f.S ), 'hw_top.u_axis_if_0' ).map( function ( u ) { return u[0].split( '.' ).slice( -2 ).join( '.' ); } ), ['agent_0.monitor', 'agent_0.driver'], 'components at an interface' );

// ---------------------------------------------------------------- from the source to the figure
f = view( { depth: 9, ex: {} } );
var w = word( f, 'img_ss_env.sv', /monitor\.ap\.connect/, 'connect' );
ok( w.say==='TLM の接続'&&Object.keys( w.e ).length>0, 'connect statement: its wires' );
w = word( f, 'axis_agent.sv', /driver\s*=/, 'driver' );
same( Object.keys( w.n ).map( function ( id ) { return id.split( '/' ).slice( -2 ).join( '/' ); } ), ['agent_0/driver', 'agent_1/driver'], 'line that creates a component' );
w = word( f, 'axis_driver.sv', /task run_phase/, 'run_phase' );
same( Object.keys( w.n ).length, 2, 'line of a class: its components' );
w = word( f, 'axis_driver.sv', /task run_phase/, 'run_phase', ['$root', 'uvm_test_top', 'tb_env', 'rx_env', 'agent_1'] );
same( Object.keys( w.n ), ['$root/uvm_test_top/tb_env/rx_env/agent_1/driver'], 'the one that was selected before' );
w = word( f, 'axis_driver.sv', /vif\.tvalid/, 'vif' );
same( [Object.keys( w.p ).length, w.say], [2, 'vif'], 'a name in a class that is a port of the block' );
w = word( f, 'tb_top.sv', /u_axis_if_0/, 'set' );
ok( /^uvm_config_db の設定 .*か所で使用$/.test( w.say )&&!!w.n['$root/hw_top/u_axis_if_0'], 'setting of uvm_config_db: the interface and its users' );
w = word( f, 'axis_if.sv', /tvalid/, 'tvalid' );
same( w.say, 'interface の信号 tvalid', 'signal of an interface' );
w = word( view( {} ), 'axis_agent.sv', /seq_item_port\.connect/, 'connect' );
ok( w.say==='TLM の接続'&&w.far.length===2, 'a connection inside of closed blocks: where it is' );
same( word( f, 'img_scale.sv', /always_ff/, 'always_ff' ), null, 'a line of the design is left to the other search' );

// ---------------------------------------------------------------- from the figure to the source
f = view( { depth: 9, ex: {} } );
var e = f.V.edges.filter( function ( q ) { return q.cls==='tlm'&&q.box==='$root/uvm_test_top/tb_env/rx_env/agent_0'&&/seq_item/.test( JSON.stringify( q.nets ) ); } )[0];
var lines = RK.code( f.V, M, { t: 'e', id: e.id, k: e.a+'>'+e.b } );
ok( lines.length===1&&/seq_item_port\.connect/.test( D.src[lines[0].f].split( '\n' )[lines[0].a-1] ), 'TLM wire: the connect statement' );
e = f.V.edges.filter( function ( q ) { return q.vif&&q.box==='$root'; } )[0];
lines = RM.code( D, f.S, f.V, { t: 'e', id: e.id } );
ok( lines.length===1&&/uvm_config_db/.test( D.src[lines[0].f].split( '\n' )[lines[0].a-1] ), 'virtual interface: the setting of uvm_config_db' );

// ---------------------------------------------------------------- texts of the panel
var html = RM.pane( D, f.S, '', function ( at ) { return '['+at[0]+':'+at[1]+']'; } );
ok( /シーケンス \(6\)/.test( html )&&/uvm_config_db \(/.test( html )&&/確認事項 \(0\)/.test( html ), 'lists of the panel' );
ok( RM.pane( D, f.S, 'zzz', function () { return ''; } ).indexOf( '一致する' )>0, 'a filter without a hit says so' );
ok( RM.bar( D, f.S ).split( '<option' ).length===6, 'the bar offers five tests' );

// ---------------------------------------------------------------- UPF names begin at the design under test
ok( M.U.F.root.join( '/' )==='$root'&&M.U.warns.length===0, 'UPF of the testbench: names from the top '+JSON.stringify( M.U.warns ).slice( 0, 200 ) );
var N = new RC.Model( D );
N.U = RU.open( RU.Power, N, [{ n: 'design_rtl.upf', t: D.upf.filter( function ( q ) { return /design_rtl/.test( q.n ); } )[0].t }] );
same( N.U.F.root.join( '/' ), '$root/hw_top/u_img_ss', 'UPF of the design alone: names from the design under test' );
var C = new RS.Times( N, [{ n: 'a.sdc', t: 'create_clock -name clk -period 5 [get_ports clk]\nset_input_delay 1 -clock clk [get_ports rx_axis_tvalid]\n' }] );
same( [C.top.join( '/' ), C.warns.length], ['$root/hw_top/u_img_ss', 0], 'SDC: names from the design under test' );
T.done( 'test_bench' );
