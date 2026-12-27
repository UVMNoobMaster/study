#!/usr/bin/env node
/* Views in the storage of the browser: what is kept, and what goes when there
   is no room.
   usage: node tests/test_keep.js */
'use strict';

var load = require( './load.js' );
var T = load.counter();

/** A storage with room for a number of characters. */
function Area( room ) {
  this.room = room;
  this.map = new Map();
}
Object.defineProperty( Area.prototype, 'length', { get: function () { return this.map.size; } } );
Area.prototype.key = function ( i ) { return Array.from( this.map.keys() )[i]||null; };
Area.prototype.getItem = function ( k ) { return this.map.has( k ) ? this.map.get( k ) : null; };
Area.prototype.removeItem = function ( k ) { this.map.delete( k ); };
Area.prototype.setItem = function ( k, v ) {
  var used = k.length+String( v ).length;
  this.map.forEach( function ( t, q ) { used += q===k ? 0 : q.length+t.length; } );
  if( used>this.room ) {
    throw new Error( 'QuotaExceededError' );
  }
  this.map.set( k, String( v ) );
};

function rec( n, size ) {
  return { fmt: RV.FMT, top: 'soc', base: 'b', sig: '', state: { root: ['soc'], n: n, pad: 'x'.repeat( size||0 ) }, ui: {} };
}

( function () {
  var a = new Area( 1e6 );
  var k = new RV.Keep( a, '/a/soc.html', 'soc' );
  var other = new RV.Keep( a, '/b/soc.html', 'soc' );
  var twin = new RV.Keep( a, '/a/soc.html', 'cpu' );
  T.same( [k.last(), k.bad, k.list()], [null, '', []], 'nothing at first' );
  T.ok( k.put( rec( 1 ), 100 ), 'the last view is saved' );
  T.same( [k.last().state.n, k.last().at, k.when], [1, 100, 100], 'and found again' );
  T.ok( k.put( rec( 1 ), 200 ), 'the same view again' );
  T.same( k.last().at, 100, 'is not written a second time' );
  k.put( rec( 2 ), 300 );
  T.same( [new RV.Keep( a, '/a/soc.html', 'soc' ).last().state.n, other.last(), twin.last()], [2, null, null], 'every page and every design has its own' );
  k.turn( false );
  T.same( [k.last(), k.isOff(), other.isOff()], [null, true, false], 'switched off for this page: nothing is left' );
  k.put( rec( 3 ), 400 );
  T.same( k.last(), null, 'and nothing is written' );
  k.turn( true );
  k.put( rec( 3 ), 500 );
  T.same( k.last().state.n, 3, 'switched on again' );
  a.setItem( 'rtlsch:last:'+k.page, '{"fmt":' );
  T.same( k.last(), null, 'a damaged entry counts as none' );
  a.setItem( 'rtlsch:last:'+k.page, '{"fmt":"other","state":{}}' );
  T.same( k.last(), null, 'and so does one of another kind' );
}() );

( function () {
  var a = new Area( 1e6 );
  var k = new RV.Keep( a, '/a/soc.html', 'soc' );
  var other = new RV.Keep( a, '/new/name.html', 'soc' );
  var cpu = new RV.Keep( a, '/a/soc.html', 'cpu' );
  k.save( '電源', rec( 1 ), 10 );
  k.save( 'clock', rec( 2 ), 20 );
  k.save( '電源', rec( 3 ), 30 );
  T.same( k.list().map( function ( q ) { return q.name+q.at; } ), ['電源30', 'clock20'], 'views with a name, the same name replaces' );
  T.same( [k.load( k.list()[0].id ).state.n, k.load( k.list()[1].id ).state.n, k.load( 'rtlsch:view:soc:99' )], [3, 2, null], 'they are opened by their entry' );
  T.same( [other.list().length, cpu.list().length], [2, 0], 'a page of the same design under another name has them, too' );
  k.remove( k.list()[1].id );
  other.save( 'new', rec( 4 ), 40 );
  T.same( k.list().map( function ( q ) { return q.name; } ), ['new', '電源'], 'removed, and a new one' );
}() );

( function () {
  var a = new Area( 5000 );
  var k = new RV.Keep( a, '/k.html', 'soc' );
  var i;
  var p;
  k.save( 'mine', rec( 0, 700 ), 1 );
  for( i=0; i<20; i++ ) {
    p = new RV.Keep( a, '/p'+i+'.html', 'soc' );
    T.ok( p.put( rec( i, 700 ), 100+i ), 'no room for all pages: page '+i );
  }
  T.same( [p.last().state.n, new RV.Keep( a, '/p0.html', 'soc' ).last(), k.list().length], [19, null, 1], 'the oldest pages went, views with a name stayed' );
  T.ok( !k.put( rec( 1, 9000 ), 500 ), 'more than there is room for' );
  T.same( [k.bad, k.list().length], ['full', 1], 'is said, and views with a name still stay' );
  T.ok( k.put( rec( 1, 100 ), 501 ), 'a short one fits again' );
  T.same( k.bad, '', 'and the message goes' );
}() );

( function () {
  var a = new Area( 1e7 );
  var k;
  var i;
  for( i=0; i<75; i++ ) {
    new RV.Keep( a, '/p'+i+'.html', 'soc' ).put( rec( i ), i );
  }
  k = new RV.Keep( a, '/last.html', 'soc' );
  k.put( rec( 1 ), 1000 );
  T.same( [k.others().length, new RV.Keep( a, '/p14.html', 'soc' ).last(), new RV.Keep( a, '/p15.html', 'soc' ).last().state.n], [60, null, 15], 'the last views of 60 other pages are kept' );
}() );

( function () {
  var none = new RV.Keep( null, '/a.html', 'soc' );
  T.same( [none.bad, none.last(), none.list(), none.put( rec( 1 ), 1 ), none.save( 'a', rec( 1 ), 1 ), none.load( 'x' )], ['none', null, [], false, false, null], 'a browser without a storage' );
  none.turn( false );
  none.remove( 'x' );
  T.ok( /ファイルに保存/.test( RV.box( none, { now: 1 } ) )&&!/kname/.test( RV.box( none, { now: 1 } ) ), 'its window only offers files' );
}() );

( function () {
  var D = { tops: [['soc', 'm0']], meta: { sig: 'abc' }, upf: [{ n: 'a.upf', t: 'x' }], sdc: [{ n: 'a.sdc', t: 'y' }] };
  var r = RV.record( D, { root: ['soc'] }, { tab: 'info' } );
  var now = new Date( 2026, 11, 25, 18, 5 ).getTime();
  T.same( [r.fmt, r.top, r.sig, r.late, RV.fits( D, r )], ['rtlsch-view-1', 'soc', 'abc', undefined, true], 'record: files of the page itself are not repeated' );
  T.ok( !RV.fits( Object.assign( { view: { depth: 2 } }, D ), r ), 'a page that was made again with another view begins with that' );
  D.late = { upf: true };
  T.same( Object.keys( RV.record( D, {}, {} ).late ), ['upf'], 'record: UPF that was opened in the page' );
  D.upf[0].t = 'x'.repeat( 2e6 );
  T.same( RV.record( D, {}, {} ).late, undefined, 'record: unless it is very long' );
  T.same( [RV.when( now, now ), RV.when( new Date( 2025, 0, 2, 3, 4 ).getTime(), now )], ['12/25 18:05', '2025/01/02 03:04'], 'time of a view' );
  T.same( [RV.hash( '' )===RV.hash( 'a' ), RV.hash( 'abc' )===RV.hash( 'abc' )], [false, true], 'hash' );
}() );

T.done( 'test_keep' );
