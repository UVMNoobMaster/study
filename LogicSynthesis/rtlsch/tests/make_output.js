#!/usr/bin/env node
/* Writes the files of all formats that need no browser, for the views of
   load.js, with a description of what they show. For test_apps.py.
   usage: node tests/make_output.js folder */
'use strict';

var fs = require( 'fs' );
var path = require( 'path' );
var load = require( './load.js' );
var dir = process.argv[2];
var D = load.sample();
var M = load.model( D );
var B = load.bench();
var N = load.model( B );
var F = load.flow();
var stage = load.stages()['stage open'];
var E = load.dft();
var dft = load.dfts()['dft marks'];
var views = load.views( M, D );

function figure( name ) {
  if( name==='bench' ) {
    return load.figure( N, B, load.benches()['bench open'], 16/9, 0.2 );
  }
  if( name==='stage' ) {
    return load.figure( load.model( F, stage ), F, stage, 16/9, 0.2 );
  }
  if( name==='dft' ) {
    return load.figure( load.model( E, dft ), E, dft, 16/9, 0.2 );
  }
  return load.figure( M, D, views[name], name==='limits' ? 0 : 16/9, 0.2 );
}

Object.keys( views ).concat( 'bench', 'stage', 'dft' ).reduce( function ( job, name ) {
  return job.then( function () {
    var f = figure( name );
    var s = f.s;
    var o = { title: s.name, tool: 'rtlsch', time: new Date( Date.UTC( 2026, 11, 25 ) ), kind: 'shapes', size: [338.667, 190.5] };
    var page = s.w>=s.h ? [297, 210] : [210, 297];
    function write( end, data ) {
      fs.writeFileSync( path.join( dir, name+'.'+end ), data );
    }
    write( 'json', JSON.stringify( {
      w: s.w, h: s.h, root: s.blocks[0].box, slide: RO.slideScale( s, o.size ), page: RO.pageScale( s, page ), paper: page
     ,wires: s.wires.map( function ( w ) { return { name: w.name, pts: w.pts, col: w.col, dash: !!w.line.dash, lw: w.line.lw }; } )
     ,texts: s.list.reduce( function ( l, t ) { return l.concat( t.parts.filter( function ( p ) { return p.k==='text'; } ).map( function ( p ) { return { s: p.s, x: p.x, y: p.y, size: p.size, at: p.at, name: t.t==='block' ? t.kind : t.t, mod: t.t==='block'&&p.s===t.mod, dom: p===t.dom }; } ) ); }, [] )
    } ) );
    write( 'svg', RD.svgFile( f.V, f.G, null ) );
    write( 'drawio', RB.file( s, { page: true } ) );
    write( 'drawio.svg', RB.picture( s, RD.svgFile( f.V, f.G, null ) ) );
    return RO.pptx( s, o ).then( function ( d ) {
      write( 'pptx', d );
      return RO.xlsx( s, o );
    } ).then( function ( d ) {
      write( 'xlsx', d );
      return RO.docx( s, Object.assign( {}, o, { size: page } ) );
    } ).then( function ( d ) {
      write( 'docx', d );
      return RQ.file( s, { title: s.name, tool: 'rtlsch', time: o.time, size: null } );
    } ).then( function ( d ) {
      write( 'pdf', d );
      console.log( name );
    } );
  } );
}, Promise.resolve() ).catch( function ( err ) {
  console.log( err );
  process.exit( 1 );
} );
