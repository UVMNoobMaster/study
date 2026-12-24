#!/usr/bin/env node
/* Calculation of the levels: compared with trying out all possible values on
   small random problems, and with the conditions of an optimum on large ones.
   usage: node tests/test_level.js */
'use strict';

var path = require( 'path' );
var LV = require( path.join( __dirname, '..', 'src', 'level.js' ) );
var passed = 0;
var failed = 0;
var seed = 1;

function ok( cond, name ) {
  if( cond ) {
    passed += 1;
  } else {
    failed += 1;
    console.log( 'FAIL '+name );
  }
}

/** Whole random number from 0 to n-1, always the same row. */
function any( n ) {
  seed = ( seed*48271 )%2147483647;
  return seed%n;
}

/** n unknowns; a solution inside 0..most exists, so nothing contradicts. */
function problem( n, most ) {
  var p = { n: n, most: most, apart: [], pulls: [], grow: [] };
  var ref = [0];
  var i;
  var a;
  var b;
  for( i=1; i<n; i++ ) {
    ref.push( any( most+1 ) );
    p.apart.push( [0, i, 0], [i, 0, -most] );
    p.grow.push( [0, i, any( 3 )] );
  }
  for( i=0; i<2*n; i++ ) {
    a = any( n );
    b = any( n );
    if( a!==b ) {
      p.apart.push( [a, b, ref[b]-ref[a]-any( 3 )] );
      p.pulls.push( [any( n ), a, any( 3 )-1, 1+any( 5 )] );
    }
  }
  p.pulls = p.pulls.filter( function ( q ) { return q[0]!==q[1]; } );
  return p;
}

function solve( p ) {
  var i;
  LV.begin();
  for( i=0; i<p.n; i++ ) {
    LV.node();
  }
  p.apart.forEach( function ( q ) { LV.below( q[0], q[1], q[2] ); } );
  p.pulls.forEach( function ( q ) { LV.pull( q[0], q[1], q[2], q[3] ); } );
  p.grow.forEach( function ( q ) { LV.shrink( q[0], q[1], q[2] ); } );
  return Array.from( LV.solve() );
}

function fits( p, y ) {
  return p.apart.every( function ( q ) { return y[q[1]]-y[q[0]]>=q[2]; } );
}

function value( p, y ) {
  var sum = 0;
  p.pulls.forEach( function ( q ) { sum += q[3]*Math.abs( y[q[0]]-y[q[1]]-q[2] ); } );
  p.grow.forEach( function ( q ) { sum += q[2]*( y[q[1]]-y[q[0]] ); } );
  return sum;
}

/** The least value of all solutions, found by trying. */
function best( p ) {
  var y = [0];
  var least = Infinity;
  ( function next( i ) {
    var v;
    if( i===p.n ) {
      least = fits( p, y ) ? Math.min( least, value( p, y ) ) : least;
      return;
    }
    for( v=0; v<=p.most; v++ ) {
      y[i] = v;
      next( i+1 );
    }
  }( 1 ) );
  return least;
}

/** No group of unknowns can move by one step and lower the value: for this
    kind of problem that is the same as an optimum. Tried for random groups
    grown along conditions that leave no room. */
function stuck( p, y ) {
  var was = value( p, y );
  var tries;
  var step;
  var group;
  var size;
  var z;
  for( tries=0; tries<60; tries++ ) {
    step = tries%2 ? 1 : -1;
    group = {};
    group[1+any( p.n-1 )] = 1;
    do {
      size = Object.keys( group ).length;
      p.apart.forEach( pushed );
    } while( Object.keys( group ).length>size );
    if( !group[0] ) {
      z = y.map( function ( v, i ) { return group[i] ? v+step : v; } );
      if( !fits( p, z )||value( p, z )<was ) {
        return false;
      }
    }
  }
  return true;
  function pushed( q ) {
    var tight = y[q[1]]-y[q[0]]===q[2];
    var down;
    var up = tight&&step>0&&group[q[0]];
    if( up ) {
      group[q[1]] = 1;
    }
    down = tight&&step<0&&group[q[1]];
    if( down ) {
      group[q[0]] = 1;
    }
  }
}

( function () {
  var i;
  var p;
  var y;
  for( i=0; i<300; i++ ) {
    p = problem( 3+any( 3 ), 6 );
    y = solve( p );
    ok( fits( p, y )&&value( p, y )===best( p ), 'small problem '+i+': '+value( p, y )+' instead of '+best( p ) );
  }
  for( i=0; i<40; i++ ) {
    p = problem( 200+any( 400 ), 500 );
    y = solve( p );
    ok( fits( p, y ), 'large problem '+i+' keeps all distances' );
    ok( y.every( function ( v ) { return v===Math.round( v ); } ), 'large problem '+i+' has whole levels' );
    ok( stuck( p, y ), 'large problem '+i+' cannot be improved' );
  }
  // numbers that are not whole are rounded, so that the solver always ends
  LV.begin();
  LV.node();
  LV.node();
  LV.below( 0, 1, 2.3 );
  LV.pull( 1, 0, 0.4, 1.7 );
  ok( LV.solve()[1]===3, 'a distance of 2.3 becomes 3' );
  LV.begin();
  LV.node();
  LV.node();
  LV.below( 0, 1, 2 );
  LV.below( 1, 0, -1 );
  try {
    LV.solve();
    ok( false, 'contradicting distances are noticed' );
  } catch( err ) {
    ok( /contradict/.test( err.message ), 'contradicting distances are noticed' );
  }
}() );
console.log( 'test_level: '+passed+' passed, '+failed+' failed' );
process.exit( failed ? 1 : 0 );
