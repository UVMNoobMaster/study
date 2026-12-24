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

[['RC', 'core'], ['RN', 'level'], ['RL', 'layout'], ['RT', 'tcl'], ['RF', 'find'], ['RU', 'upf'], ['RS', 'sdc'], ['RW', 'weave'], ['RK', 'link'], ['RX', 'text'], ['RP', 'panes']].forEach( function ( q ) {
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

/** Model of a design, with UPF and SDC as the page attaches them. */
exports.model = function ( D ) {
  var M = new RC.Model( D );
  M.U = D.upf ? new RU.Power( M, D.upf ) : null;
  M.C = D.sdc ? new RS.Times( M, D.sdc ) : null;
  return M;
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
