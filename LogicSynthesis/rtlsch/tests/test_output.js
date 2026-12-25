#!/usr/bin/env node
/* Borders and text sizes of single blocks and signals, and the files that show
   the figure: every format has the same blocks, wires and texts at the same
   places, and what is connected in the figure is connected there, too.
   usage: node tests/test_output.js */
'use strict';

var zlib = require( 'zlib' );
var load = require( './load.js' );
var check = require( './drawing_rules.js' );
var T = load.counter();
var ok = T.ok;
var same = T.same;
var D = load.sample();
var M = load.model( D );
var A = 'a:';

// ----------------------------------------------------------- reading the files
function plain( t ) {
  return t.replace( /&#(\d+);/g, function ( q, n ) { return String.fromCharCode( Number( n ) ); } ).replace( /&lt;/g, '<' ).replace( /&gt;/g, '>' ).replace( /&quot;/g, '"' ).replace( /&amp;/g, '&' );
}

/** XML as a tree of { n: name, a: attributes, k: children, t: text } */
function parse( xml ) {
  var top = { n: '', a: {}, k: [], t: '' };
  var stack = [top];
  var re = /<\?[^>]*\?>|<(\/?)([\w:.-]+)((?:\s+[\w:.-]+="[^"<]*")*)\s*(\/?)>|([^<]+)|(<)/g;
  var m = re.exec( xml );
  var el;
  while( m ) {
    if( m[6] ) {
      throw new Error( 'no XML at '+m.index+': '+xml.slice( m.index, m.index+80 ) );
    } else if( m[5] ) {
      stack[0].t += plain( m[5] );
    } else if( m[1] ) {
      el = stack.shift();
      if( el.n!==m[2] ) {
        throw new Error( m[2]+' ends '+el.n );
      }
    } else if( m[2] ) {
      el = { n: m[2], a: {}, k: [], t: '' };
      m[3].replace( /([\w:.-]+)="([^"]*)"/g, attribute( el ) );
      stack[0].k.push( el );
      if( !m[4] ) {
        stack.unshift( el );
      }
    }
    m = re.exec( xml );
  }
  if( stack.length!==1||top.k.length!==1 ) {
    throw new Error( 'the document does not end well' );
  }
  return top.k[0];
}

function attribute( el ) {
  return function ( q, name, value ) {
    if( RC.has( el.a, name ) ) {
      throw new Error( name+' twice' );
    }
    el.a[name] = plain( value );
  };
}

function all( el, name ) {
  var out = [];
  ( function walk( q ) {
    q.k.forEach( function ( x ) {
      if( x.n===name ) {
        out.push( x );
      }
      walk( x );
    } );
  }( el ) );
  return out;
}

function one( el, name ) {
  return all( el, name )[0];
}

/** Files of a ZIP package by the list at its end. */
function unzip( data ) {
  var b = Buffer.from( data );
  var end = b.length-22;
  var n = b.readUInt16LE( end+10 );
  var at = b.readUInt32LE( end+16 );
  var out = {};
  var i;
  var name;
  var from;
  var raw;
  for( i=0; i<n; i++ ) {
    name = b.toString( 'utf8', at+46, at+46+b.readUInt16LE( at+28 ) );
    from = b.readUInt32LE( at+42 );
    from += 30+b.readUInt16LE( from+26 )+b.readUInt16LE( from+28 );
    raw = b.subarray( from, from+b.readUInt32LE( at+20 ) );
    raw = b.readUInt16LE( at+10 )===8 ? zlib.inflateRawSync( raw ) : raw;
    if( raw.length!==b.readUInt32LE( at+24 )||zlib.crc32( raw )!==b.readUInt32LE( at+16 ) ) {
      throw new Error( 'damaged: '+name );
    }
    out[name] = raw;
    at += 46+b.readUInt16LE( at+28 );
  }
  return out;
}

// ----------------------------------------------------------- what is expected
function near( a, b, most ) {
  return a.length===b.length&&a.every( function ( v, i ) { return Math.abs( v-b[i] )<=most; } );
}

function flat( pts ) {
  return pts.reduce( function ( l, q ) { return l.concat( q ); }, [] );
}

/** Points without those that lie on a straight line. */
function slim( pts ) {
  return pts.filter( function ( q, i ) {
    var a = pts[i-1];
    var b = pts[i+1];
    var line = a&&b&&( ( Math.abs( a[0]-q[0] )<0.3&&Math.abs( b[0]-q[0] )<0.3 )||( Math.abs( a[1]-q[1] )<0.3&&Math.abs( b[1]-q[1] )<0.3 ) );
    return !line;
  } );
}

function texts( s ) {
  return s.list.reduce( function ( l, o ) { return l.concat( o.parts.filter( function ( p ) { return p.k==='text'; } ).map( function ( p ) { return p.s; } ) ); }, [] ).sort();
}

/** Is every wire of the figure among the lines of a file, and no other one? */
function sameWires( name, got, s, most ) {
  var rest = got.map( function ( p ) { return flat( slim( p ) ); } );
  var bad = s.wires.filter( function ( w ) {
    var want = flat( slim( w.pts ) );
    var i = rest.findIndex( function ( p ) { return near( p, want, most ); } );
    if( i>=0 ) {
      rest.splice( i, 1 );
    }
    return i<0;
  } );
  ok( !rest.length&&!bad.length, name+': '+bad.length+' of '+s.wires.length+' wires are missing, '+rest.length+' others are there'+( bad.length ? ', missing '+bad[0].name+' '+JSON.stringify( bad[0].pts ) : '' ) );
}

// -------------------------------------------------------------------- formats
function svg( name, f ) {
  var s = f.s;
  var root = parse( RD.svgFile( f.V, f.G, null ) );
  var groups = all( root, 'g' );
  function of( cl ) {
    return groups.filter( function ( g ) { return ( g.a['class']||'' ).split( ' ' )[0]===cl; } );
  }
  function points( d ) {
    return d.replace( /[Mz]/g, '' ).split( 'L' ).map( function ( q ) { return q.split( ',' ).map( Number ); } );
  }
  same( [of( 'nd' ).length, of( 'ed' ).length, of( 'pt' ).length], [s.blocks.length, s.wires.length, s.ports.filter( function ( p ) { return p.parts.length; } ).length], name+' svg: blocks, wires and ports' );
  sameWires( name+' svg', of( 'ed' ).map( function ( g ) { return points( g.k[0].a.d ); } ), s, 0.06 );
  same( all( root, 'text' ).map( function ( t ) { return t.t; } ).sort(), texts( s ), name+' svg: texts' );
  same( of( 'nd' ).map( function ( g ) { return [Number( g.k[0].a['stroke-width'] ), g.k[0].a.stroke]; } ), s.blocks.map( function ( b ) { return [RC.num( b.box.lw ), b.box.line]; } ), name+' svg: borders' );
  ok( !all( root, 'style' ).length&&!/data-|class="tg|class="hit/.test( RD.svgFile( f.V, f.G, null ) ), name+' svg: no style sheet and nothing that only the page needs' );
}

function drawio( name, f ) {
  var s = f.s;
  var file = RB.file( s, { page: true } );
  var root = parse( file );
  var by = {};
  var lines;
  var loose = [];
  var frames;
  function style( c ) {
    var o = {};
    ( c.a.style||'' ).split( ';' ).forEach( function ( q ) {
      var i = q.indexOf( '=' );
      o[i<0 ? q : q.slice( 0, i )] = i<0 ? '1' : q.slice( i+1 );
    } );
    return o;
  }
  /** Upper left corner of a cell in the figure. */
  function place( c ) {
    var g = one( c, 'mxGeometry' );
    var up = by[c.a.parent];
    var base = up&&up.a.vertex ? place( up ) : [0, 0];
    return g ? [base[0]+Number( g.a.x||0 ), base[1]+Number( g.a.y||0 )] : base;
  }
  all( root, 'mxCell' ).forEach( function ( c ) { by[c.a.id] = c; } );
  same( Object.keys( by ).length, all( root, 'mxCell' ).length, name+' draw.io: every cell has a name of its own' );
  ok( all( root, 'mxCell' ).every( function ( c ) { return c.a.id==='0'||RC.has( by, c.a.parent ); } ), name+' draw.io: every cell lies in another one' );
  lines = all( root, 'mxCell' ).filter( function ( c ) { return c.a.edge; } );
  sameWires( name+' draw.io', lines.map( function ( c ) {
    var base = place( by[c.a.parent] );
    var P = all( c, 'mxPoint' );
    var ends = P.filter( function ( p ) { return p.a.as==='sourcePoint'||p.a.as==='targetPoint'; } );
    var pts = [ends[0]].concat( one( c, 'Array' ).k, [ends[1]] );
    return pts.map( function ( p ) { return [base[0]+Number( p.a.x ), base[1]+Number( p.a.y )]; } );
  } ), s, 0.16 );
  // the places where the wires hang are the ends of the wires
  lines.forEach( function ( c, i ) {
    var st = style( c );
    var w = s.wires[i].pts;
    [['source', 'exit', w[0]], ['target', 'entry', w[w.length-1]]].forEach( function ( q ) {
      var cell = by[c.a[q[0]]];
      var g = one( cell, 'mxGeometry' );
      var at = place( cell );
      var x = Number( st[q[1]+'X'] );
      x = style( cell ).direction==='west' ? 1-x : x;
      if( !near( [at[0]+x*g.a.width, at[1]+st[q[1]+'Y']*g.a.height], q[2], 0.25 ) ) {
        loose.push( s.wires[i].name );
      }
    } );
  } );
  same( loose, [], name+' draw.io: every wire is fixed at both ends' );
  frames = s.blocks.map( function ( b ) { return [b.box.x, b.box.y, b.box.w, b.box.h]; } );
  ok( frames.every( function ( q ) {
    return all( root, 'mxCell' ).some( function ( c ) {
      var g = c.a.vertex&&/container=1/.test( c.a.style ) ? one( c, 'mxGeometry' ) : null;
      return g&&near( place( c ).concat( [Number( g.a.width ), Number( g.a.height )] ), q, 0.25 );
    } );
  } ), name+' draw.io: all blocks in their places' );
  ok( s.blocks.every( function ( b ) { return b.kind!=='inst'||file.indexOf( 'value="'+RC.esc( b.name+( b.mod ? ' : '+b.mod : '' ) )+'"' )>=0; } ), name+' draw.io: names on one line' );
  ok( s.ports.every( function ( p ) { return !p.label||file.indexOf( 'value="'+RC.esc( p.label.s )+'"' )>=0; } ), name+' draw.io: names of the ports' );
  same( RC.has( parse( RB.picture( s, RD.svgFile( f.V, f.G, null ) ) ).a, 'content' ) ? parse( parse( RB.picture( s, RD.svgFile( f.V, f.G, null ) ) ).a.content ).n : '', 'mxfile', name+' draw.io: a picture that carries the diagram' );
}

/** Shapes of an Office file. ns: prefix of its shapes */
function shapes( name, tree, ns, f, at ) {
  var s = f.s;
  var word = ns==='wps';
  var ids = {};
  var twice = 0;
  var lines = {};
  var loose = [];
  var said;
  var frames = [];
  var fixed = 0;
  function px( v, axis ) {
    return ( v-( axis ? at.y : at.x ) )/at.k;
  }
  function geometry( q ) {
    var x = one( q, 'a:xfrm' );
    var o = one( x, 'a:off' ).a;
    var e = one( x, 'a:ext' ).a;
    return { x: px( Number( o.x ), 0 ), y: px( Number( o.y ), 1 ), w: e.cx/at.k, h: e.cy/at.k, flipH: x.a.flipH==='1', flipV: x.a.flipV==='1' };
  }
  function nameOf( q ) {
    return one( q, ns+':cNvPr' ).a;
  }
  /** The way of a connector as Office draws it. */
  function way( q ) {
    var g = geometry( q );
    var form = one( q, 'a:prstGeom' );
    var adj = form ? all( form, 'a:gd' ).map( function ( v ) { return Number( v.a.fmla.slice( 4 ) )/1e5; } ) : [];
    var pts;
    if( !form ) {
      return all( q, 'a:pt' ).map( function ( p ) { return [g.x+p.a.x/at.k, g.y+p.a.y/at.k]; } );
    }
    if( form.a.prst==='bentConnector3' ) {
      pts = [[0, 0], [adj[0], 0], [adj[0], 1], [1, 1]];
    } else if( form.a.prst==='bentConnector5' ) {
      pts = [[0, 0], [adj[0], 0], [adj[0], adj[1]], [adj[2], adj[1]], [adj[2], 1], [1, 1]];
    } else {
      pts = [[0, 0], [1, 1]];
    }
    return pts.map( function ( p ) { return [g.x+( g.flipH ? 1-p[0] : p[0] )*g.w, g.y+( g.flipV ? 1-p[1] : p[1] )*g.h]; } );
  }
  /** A connection place of a shape in the figure. */
  function site( id, idx ) {
    var q = ids[id];
    var g;
    var form;
    var x;
    var gd = {};
    if( !q ) {
      return null;
    }
    g = geometry( q );
    form = one( q, 'a:prstGeom' );
    if( form ) {
      // 1 is the middle of the left side, 3 that of the right side
      x = ( idx===3 )!==g.flipH ? 1 : 0;
      return /homePlate|diamond/.test( form.a.prst )&&( idx===1||idx===3 ) ? [g.x+x*g.w, g.y+g.h/2] : null;
    }
    all( q, 'a:gd' ).forEach( function ( v ) { gd[v.a.name] = v.a.fmla.split( ' ' ); } );
    form = all( q, 'a:cxn' )[idx];
    return form ? [g.x+gd['connsiteX'+idx][1]/at.k, g.y+gd['connsiteY'+idx][1]/at.k] : null;
  }
  all( tree, ns+':'+( word ? 'wsp' : 'sp' ) ).concat( word ? [] : all( tree, ns+':cxnSp' ) ).forEach( function ( q ) {
    var id = nameOf( q ).id;
    twice += RC.has( ids, id ) ? 1 : 0;
    ids[id] = q;
  } );
  ok( !twice&&Object.keys( ids ).length>s.blocks.length, name+': every shape has a number of its own' );
  // wires: connectors, and lines where a program would lay them differently
  Object.keys( ids ).forEach( function ( id ) {
    var q = ids[id];
    var free = one( q, 'a:custGeom' );
    var path = free ? one( free, 'a:path' ) : null;
    var ends = all( q, 'a:stCxn' ).concat( all( q, 'a:endCxn' ) );
    var line = q.n===ns+':cxnSp'||ends.length>0||( path&&path.a.fill==='none'&&!one( path, 'a:close' )&&nameOf( q ).name!=='clock' );
    var pts;
    if( !line ) {
      return;
    }
    pts = way( q );
    lines[id] = pts;
    fixed += ends.length;
    ends.forEach( function ( e, i ) {
      var p = site( e.a.id, Number( e.a.idx ) );
      if( !p||!near( p, i ? pts[pts.length-1] : pts[0], 0.3 ) ) {
        loose.push( nameOf( q ).name+' '+JSON.stringify( [p, i ? pts[pts.length-1] : pts[0]] ) );
      }
    } );
  } );
  sameWires( name, Object.keys( lines ).map( function ( id ) { return lines[id]; } ), s, 0.3 );
  same( loose, [], name+': wires hang where the ports are' );
  // texts and borders
  said = all( tree, word ? 'w:t' : 'a:t' ).map( function ( t ) { return t.t; } ).sort();
  same( said, texts( s ), name+': texts' );
  Object.keys( ids ).forEach( function ( id ) {
    var q = ids[id];
    var g = geometry( q );
    var l = one( q, 'a:ln' );
    if( l&&l.a.w ) {
      frames.push( [g.x, g.y, g.w, g.h, l.a.w/at.k, parseInt( one( l, 'a:srgbClr' ).a.val, 16 )] );
    }
  } );
  ok( s.blocks.every( function ( b ) {
    var o = b.box;
    var want = [o.x, o.y, o.w, o.h, o.lw, parseInt( o.line.slice( 1 ), 16 )];
    return frames.some( function ( v ) { return near( v, want, 0.2 ); } );
  } ), name+': blocks with their borders' );
  return fixed;
}

/** A tree with the first or the second version of what has two of them. */
function version( el, k ) {
  var out = { n: el.n, a: el.a, t: el.t, k: [] };
  el.k.forEach( function ( q ) {
    var v = q.n==='mc:AlternateContent' ? version( q.k[k], k ).k : [version( q, k )];
    out.k = out.k.concat( v );
  } );
  return out;
}

/** Every part has a type and is reached through a relationship. */
function whole( name, z ) {
  var types = parse( z['[Content_Types].xml'].toString() );
  var ends = all( types, 'Default' ).map( function ( q ) { return q.a.Extension; } );
  var parts = all( types, 'Override' ).map( function ( q ) { return q.a.PartName.slice( 1 ); } );
  var goals = {};
  ok( Object.keys( z )[0]==='[Content_Types].xml'&&parts.every( function ( p ) { return RC.has( z, p ); } ), name+': all parts that are announced' );
  ok( Object.keys( z ).every( function ( n ) { return parts.indexOf( n )>=0||ends.indexOf( n.split( '.' ).pop() )>=0; } ), name+': a type for every part' );
  Object.keys( z ).filter( function ( n ) { return /\.rels$/.test( n ); } ).forEach( function ( n ) {
    var base = n.replace( /_rels\/[^/]*$/, '' );
    all( parse( z[n].toString() ), 'Relationship' ).forEach( function ( r ) {
      var p = ( base+r.a.Target ).split( '/' );
      while( p.indexOf( '..' )>0 ) {
        p.splice( p.indexOf( '..' )-1, 2 );
      }
      goals[p.join( '/' )] = 1;
    } );
  } );
  ok( Object.keys( goals ).every( function ( g ) { return RC.has( z, g ); } )&&Object.keys( z ).every( function ( n ) { return RC.has( goals, n )||/rels$|Types/.test( n ); } ), name+': relationships and parts fit' );
}

function office( name, f ) {
  var s = f.s;
  var o = { title: s.name, tool: 'rtlsch', time: new Date( Date.UTC( 2026, 11, 25 ) ), kind: 'shapes', size: [338.667, 190.5] };
  return RO.pptx( s, o ).then( function ( data ) {
    var z = unzip( data );
    var tree = parse( z['ppt/slides/slide1.xml'].toString() );
    var k = RO.slideScale( s, o.size );
    var at = { k: k, x: Math.round( ( 338.667*36000-s.w*k )/2 ), y: Math.round( ( 190.5*36000-s.h*k )/2 ) };
    whole( name+' pptx', z );
    same( shapes( name+' pptx', version( tree, 0 ), 'p', f, at ), 2*s.wires.filter( function ( w ) { return w.pts.length<=6; } ).length, name+' pptx: both ends of the wires are fixed' );
    shapes( name+' pptx for other programs', version( tree, 1 ), 'p', f, at );
    return RO.xlsx( s, o );
  } ).then( function ( data ) {
    var z = unzip( data );
    var tree = parse( z['xl/drawings/drawing1.xml'].toString() );
    var a = one( tree, 'xdr:oneCellAnchor' );
    var g;
    whole( name+' xlsx', z );
    shapes( name+' xlsx', version( tree, 0 ), 'xdr', f, { k: 9525, x: 0, y: 0 } );
    shapes( name+' xlsx for other programs', version( tree, 1 ), 'xdr', f, { k: 9525, x: 0, y: 0 } );
    g = one( one( version( tree, 0 ), 'xdr:grpSpPr' ), 'a:xfrm' );
    same( [one( a, 'xdr:colOff' ).t, one( a, 'xdr:rowOff' ).t, one( a, 'xdr:ext' ).a], [one( g, 'a:off' ).a.x, one( g, 'a:off' ).a.y, one( g, 'a:ext' ).a], name+' xlsx: the sheet gives the group its own size' );
    ok( /fitToWidth="1" fitToHeight="1"/.test( z['xl/worksheets/sheet1.xml'].toString() ), name+' xlsx: printed on one page' );
    return RO.docx( s, Object.assign( {}, o, { size: s.w>=s.h ? [297, 210] : [210, 297] } ) );
  } ).then( function ( data ) {
    var z = unzip( data );
    var tree = parse( z['word/document.xml'].toString() );
    var page = s.w>=s.h ? [297, 210] : [210, 297];
    var k = RO.pageScale( s, page );
    var e = one( tree, 'wp:extent' ).a;
    whole( name+' docx', z );
    shapes( name+' docx', version( tree, 0 ), 'wps', f, { k: k, x: 0, y: 0 } );
    ok( e.cx/36000<=page[0]-25.4+0.01&&e.cy/36000<=page[1]-31.4+0.01, name+' docx: fits on the page' );
  } );
}

/** The unpacked streams of a PDF file. */
function streams( t, b ) {
  var out = [];
  var re = /\/Length (\d+)\/Filter\/FlateDecode>>\nstream\n/g;
  var m = re.exec( t );
  while( m ) {
    out.push( zlib.inflateSync( b.subarray( re.lastIndex, re.lastIndex+Number( m[1] ) ) ).toString( 'latin1' ) );
    m = re.exec( t );
  }
  return out;
}

/** Lines and texts of the contents of a PDF page. */
function pdf( name, f ) {
  var s = f.s;
  return RQ.file( s, { title: s.name, tool: 'rtlsch', time: new Date( Date.UTC( 2026, 11, 25 ) ), size: null, stencil: null } ).then( function ( data ) {
    var b = Buffer.from( data );
    var t = b.toString( 'latin1' );
    var from = Number( t.match( /startxref\n(\d+)\n%%EOF\n$/ )[1] );
    var table = t.slice( from ).split( '\n' );
    var n = Number( table[1].split( ' ' )[1] );
    var at = table.slice( 3, 2+n ).map( function ( l ) { return Number( l.slice( 0, 10 ) ); } );
    var body = streams( t, b )[0];
    var lines = [];
    var cur = [];
    ok( /\/DW \d+\//.test( t )&&!/\/DW \d*\./.test( t ), name+' pdf: the width of the letters is a whole number' );
    ok( table[0]==='xref'&&at.every( function ( p, i ) { return t.slice( p, p+12 ).indexOf( ( i+1 )+' 0 obj\n' )===0; } ), name+' pdf: the table leads to every object' );
    body.split( '\n' ).forEach( function ( l ) {
      var q = l.split( ' ' );
      if( q[q.length-1]==='m' ) {
        cur = [[Number( q[0] ), Number( q[1] )]];
      } else if( q[q.length-1]==='l' ) {
        cur.push( [Number( q[0] ), Number( q[1] )] );
      } else if( l==='S' ) {
        lines.push( cur );
        cur = [];
      } else if( l==='B'||l==='f' ) {
        cur = [];
      }
    } );
    // clock marks are open lines, too
    lines = lines.filter( function ( p ) { return s.wires.some( function ( w ) { return near( flat( w.pts ), flat( p ), 0.01 ); } ); } );
    sameWires( name+' pdf', lines, s, 0.01 );
    same( ( body.match( /<[0-9A-F]+> Tj/g )||[] ).map( function ( q ) {
      return q.slice( 1, -4 ).replace( /..../g, function ( h ) { return RG.plain.letters.charAt( RG.plain.ids.indexOf( parseInt( h, 16 ) ) ); } );
    } ).sort(), texts( s ).map( function ( v ) { return v.replace( /\u301c/g, '~' ).replace( /[\u3000-\uffff]/g, '?' ); } ).sort(), name+' pdf: texts' );
    ok( t.indexOf( '/MediaBox[0 0 '+s.w*0.75+' '+s.h*0.75+']' )>0, name+' pdf: page in the size of the figure' );
  } );
}

// --------------------------------------------------- borders and text sizes
( function () {
  var noc = { t: 'n', id: 'soc_top/u_noc_ss' };
  var sync = [0, 1, 2, 3].map( function ( i ) { return { t: 'n', id: 'soc_top/u_clk_rst_gen/u_rst_sync_'+i }; } );
  var S = RC.defaults( D );
  var V;
  var irq;
  var e;
  function wire( net ) {
    return V.edges.filter( function ( q ) { return RC.has( q.nets, net ); } )[0];
  }
  function sizes( id ) {
    return [V.nodes[id].bw, V.nodes[id].tz, V.ports[V.nodes[id].ports[0]].z];
  }
  function build( change ) {
    S = Object.assign( S, change );
    V = RC.build( M, S );
  }
  build( { depth: 2 } );
  same( sizes( noc.id ), [0, 1, 1], 'no setting: standard sizes' );
  same( RY.get( M, S, V, noc, 'b', false ), 1.2, 'the standard border is shown' );
  RY.change( M, V, S, [noc], 'b', { d: 1 }, false );
  RY.change( M, V, S, [noc], 'b', { d: 1 }, false );
  same( S.look.n, { 'soc_top/u_noc_ss': { b: 2 } }, 'two steps thicker' );
  RY.change( M, V, S, [noc], 'b', { d: -1 }, false );
  RY.change( M, V, S, [noc], 'b', { d: -1 }, false );
  same( S.look.n, {}, 'back at the standard, nothing is left in the state' );
  RY.change( M, V, S, [noc], 'b', { d: -1 }, false );
  same( S.look.n[noc.id], { b: 0.8 }, 'thinner than the standard' );
  RY.change( M, V, S, [noc], 'b', { v: 99 }, false );
  RY.change( M, V, S, [noc], 't', { v: 0.01 }, false );
  same( S.look.n[noc.id], { b: 12, t: 0.4 }, 'sizes stay within the limits' );
  RY.change( M, V, S, [noc], 'a', { v: 1.5 }, false );
  build();
  same( sizes( noc.id ), [12, 1.5, 1.5], 'names and port names together' );
  same( sizes( 'soc_top/u_cpu_ss' ), [0, 1, 1], 'other blocks are as before' );
  RY.change( M, V, S, [noc], 'b', {}, false );
  RY.change( M, V, S, [noc], 'a', {}, false );
  same( S.look.n, {}, 'taken back' );
  // one block and all blocks of a module
  RY.change( M, V, S, [sync[1]], 'b', { v: 5 }, false );
  RY.change( M, V, S, [sync[1]], 't', { v: 2 }, false );
  RY.change( M, V, S, [sync[0]], 'b', { v: 3 }, true );
  build();
  same( sync.map( function ( q ) { return V.nodes[q.id].bw; } ), [3, 3, 3, 3], 'a setting for the module reaches all of its blocks, also those with an older one' );
  same( sync.map( function ( q ) { return V.nodes[q.id].tz; } ), [1, 2, 1, 1], 'what it does not speak about stays' );
  RY.change( M, V, S, [sync[2]], 'b', { v: 1.2 }, false );
  build();
  same( sync.map( function ( q ) { return V.nodes[q.id].bw; } ), [3, 3, 1.2, 3], 'a later setting for one block goes before that of the module' );
  same( RY.isSet( M, S, V, sync[2], 'b', false ), true, 'and can be taken back' );
  // signals: on all levels, once per signal
  S.look = { n: {}, m: {}, s: {} };
  build();
  irq = { t: 'e', id: wire( 'irq_per' ).id };
  RY.change( M, V, S, [irq], 'z', { d: 1 }, false );
  RY.change( M, V, S, [irq], 'z', { d: 1 }, false );
  same( Object.keys( S.look.s ).map( function ( k ) { return S.look.s[k].z; } ), [1.25], 'one entry for one signal' );
  build();
  e = V.edges.filter( function ( q ) { return q.box==='soc_top/u_periph_ss'&&RC.has( q.nets, 'irq' ); } )[0];
  same( [wire( 'irq_per' ).z, V.ports['soc_top/u_periph_ss|irq'].z, e.z, V.ports['soc_top/u_periph_ss|clk'].z], [1.25, 1.25, 1.25, 1], 'its texts on both levels, and no others' );
  RY.change( M, V, S, [{ t: 'p', id: 'soc_top/u_periph_ss|irq' }], 'z', { v: 3 }, false );
  same( Object.keys( S.look.s ).length, 1, 'the same signal at its port is no second one' );
  RY.change( M, V, S, [{ t: 'n', id: 'soc_top/u_periph_ss' }], 'p', { v: 2 }, false );
  RY.change( M, V, S, [irq], 'z', { v: 1 }, false );
  build();
  same( [V.ports['soc_top/u_periph_ss|irq'].z, V.ports['soc_top/u_periph_ss|clk'].z], [1, 2], 'a signal goes before its block, also with the standard size' );
  RY.change( M, V, S, [irq], 'z', {}, false );
  build();
  same( V.ports['soc_top/u_periph_ss|irq'].z, 2, 'without its own size it follows the block' );
  // bundles and what the UPF adds
  S.look = { n: {}, m: {}, s: {} };
  build( { depth: 1, upf: true, sup: 'add' } );
  RY.change( M, V, S, [{ t: 'p', id: 'soc_top/u_noc_ss|{m_axi_sram}' }], 'z', { v: 2 }, false );
  e = V.edges.filter( function ( q ) { return q.upf==='pwr'; } )[0];
  RY.change( M, V, S, [{ t: 'e', id: e.id }], 'z', { v: 1.5 }, false );
  build();
  same( [V.ports['soc_top/u_axi_sram|{s_axi}'].z, V.ports['soc_top/u_noc_ss|{m_axi_sram}'].z, V.ports['soc_top/u_noc_ss|{s_axi_cpu}'].z], [2, 2, 1], 'a bundle with both of its ends' );
  ok( V.edges.every( function ( q ) { return q.upf!=='pwr'||( q.z===1.5 )===( q.rail===e.rail ); } ), 'one supply of the UPF' );
  same( RY.count( S ), 2, 'two settings' );
  ok( ( RY.list( S, V ).match( /data-lx=/g )||[] ).length===2, 'both can be taken back in the list' );
  // a state that somebody has written by hand
  S.look = { n: { 'soc_top/u_noc_ss': { b: 'x', t: -3 }, 'soc_top/u_gone': { b: 4 } }, m: { cpu_ss: { p: 1000 } }, s: { l1: { z: 9, name: 'x' }, l2: { z: 2, name: 'y', s: [[['soc_top', 'u_gone'], ['z']]] } } };
  build( { upf: false, sup: '' } );
  same( [sizes( noc.id ), sizes( 'soc_top/u_cpu_ss' )], [[0, 0.4, 1], [0, 1, 4]], 'unusable values do no harm' );
}() );

// -------------------------------------------------- the room for large texts
( function () {
  var views = load.views( M, D );
  var a = load.figure( M, D, { grp: views.sizes.grp }, 16/9, 0.3 );
  var b;
  var map;
  function kept( G ) {
    return a.V.order.map( function ( id ) { return Math.round( G.n[id].x/40 ); } );
  }
  // with the same arrangement, larger texts move the blocks, but not their order
  map = RL.search( a.V, a.S, 16/9, { seed: 1, effort: 0.3 } );
  b = map.next();
  while( !b.done ) {
    b = map.next();
  }
  map = b.value[0];
  a.S.look = views.sizes.look;
  a.V = RC.build( M, a.S );
  b = RL.draw( a.V, a.S, 16/9, map );
  same( check( a.V, b, '' ), [], 'the same arrangement with large texts and thick borders' );
  ok( b.w>a.G.w, 'the figure grows with its texts' );
  a.S.look = { n: { 'soc_top/u_noc_ss': { b: 3 } }, m: {}, s: {} };
  a.V = RC.build( M, a.S );
  b = RL.draw( a.V, a.S, 16/9, map );
  same( kept( b ), kept( a.G ), 'a border of 3 px moves nothing by more than a little' );
}() );

// ------------------------------------------------------ the window for output
( function () {
  var s = { w: 1600, h: 900 };
  var o = RE.defaults( null );
  same( [o.fmt, o.kind, RE.sizeOf( s, o )], ['pptx', 'shapes', [338.667, 190.5]], 'slides of 16:9 with shapes to begin with' );
  same( [RE.defaults( { id: '4:3' } ).slide, RE.defaults( { id: 'a-port' } ).paper], ['4:3', 'A4'], 'the frame of the figure decides about slide and paper' );
  same( RE.sizeOf( { w: 900, h: 1600 }, RE.pick( Object.assign( o, { fmt: 'docx' } ), 'sheet', 1 ) ), [297, 420], 'a high figure stands on its paper' );
  same( RE.sizeOf( { w: 40000, h: 9000 }, Object.assign( {}, o, { fmt: 'pptx', slide: 'fit' } ) ).map( Math.round ), [339, 76], 'a slide with the shape of the figure' );
  ok( Math.max.apply( null, RE.sizeOf( { w: 40000, h: 9000 }, Object.assign( {}, o, { fmt: 'docx', sheet: 'fit' } ) ) )<=558, 'no page that Word would refuse' );
  ok( /data-or="16:9"/.test( RE.box( { w: 1600, h: 600 }, Object.assign( {}, o, { fmt: 'pptx', slide: '16:9' } ), 'x' ) ), 'a flat figure can be rearranged for the slide' );
  ok( !/data-or/.test( RE.box( s, Object.assign( {}, o, { fmt: 'pptx', slide: '16:9' } ), 'x' ) ), 'one that fits need not' );
  ok( /小さい/.test( RE.box( { w: 6000, h: 3400 }, Object.assign( {}, o, { fmt: 'pdf', paper: 'A4' } ), 'x' ) ), 'texts that would be too small are announced' );
  same( [RE.fileName( 'soc top/x', { fmt: 'drawio', wrap: 'svg' } ), RE.fileName( 'a_b$1', { fmt: 'jpg' } )], ['soc_top_x.drawio.svg', 'a_b$1.jpg'], 'names of files' );
}() );

// ---------------------------------------------------------------- all formats
( function () {
  var views = load.views( M, D );
  return Object.keys( views ).reduce( function ( job, name ) {
    return job.then( function () {
      var f = load.figure( M, D, views[name], name==='limits' ? 0 : 16/9, 0.2 );
      same( check( f.V, f.G, f.S.sup==='only' ? 'io' : f.S.strict ), [], name+': drawing rules' );
      svg( name, f );
      drawio( name, f );
      return office( name, f ).then( function () { return pdf( name, f ); } );
    } );
  }, Promise.resolve() );
}() ).then( function () {
  // letters that the fonts of the PDF do not have
  var f = load.figure( M, D, { grp: load.dma( M, D, 'DMA 転送' ) }, 16/9, 0.1 );
  var asked = [];
  return RQ.file( f.s, { title: '構成図', tool: 'rtlsch', time: null, size: [297, 210], stencil: function ( c, bold ) {
    asked.push( c+bold );
    return { w: 1, h: 1.3, d: 0.3, px: 8, py: 10, bits: new Uint8Array( 10 ) };
  } } ).then( function ( data ) {
    var b = Buffer.from( data );
    var t = b.toString( 'latin1' );
    var all = streams( t, b );
    same( asked, ['転false', '送false'], 'every other letter is asked for once' );
    same( ( t.match( /\/ImageMask true/g )||[] ).length, 2, 'and becomes a stencil' );
    ok( all.some( function ( q ) { return q.indexOf( '2 beginbfchar\n<0001> <8EE2>\n<0002> <9001>\n' )>=0; } ), 'the invisible font knows the letters' );
    ok( /\/G1 Do Q\nBT \/F3 [\d.]+ Tf 3 Tr [^\n]*<0001> Tj 0 Tr ET\n/.test( all[0] ), 'an invisible letter lies on each stencil' );
    ok( /\/W\[1\[1000 1000\]\]/.test( t ), 'as wide as the stencil' );
    ok( t.indexOf( '/Title <FEFF69CB621056F3>' )>0, 'the title of the file' );
  } );
} ).then( function () { T.done( 'test_output' ); } ).catch( function ( err ) {
  console.log( err );
  process.exit( 1 );
} );
