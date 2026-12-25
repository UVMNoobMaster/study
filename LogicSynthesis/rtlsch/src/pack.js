/* rtlsch pack : bytes for files - ZIP packages, checksums, compressed streams,
   and the resolution of pictures. No library and no DOM access; compression
   uses CompressionStream of the browser (node has it, too), and without it the
   data are only stored. */
var RZ = ( function () {
  'use strict';

  var TABLE = [];
  var PNG = [137, 80, 78, 71, 13, 10, 26, 10];

  ( function () {
    var n;
    var k;
    var c;
    for( n=0; n<256; n++ ) {
      c = n;
      for( k=0; k<8; k++ ) {
        c = c&1 ? 0xEDB88320^( c>>>1 ) : c>>>1;
      }
      TABLE.push( c>>>0 );
    }
  }() );

  function crc( data ) {
    var c = 0xFFFFFFFF;
    var i;
    for( i=0; i<data.length; i++ ) {
      c = TABLE[( c^data[i] )&255]^( c>>>8 );
    }
    return ( c^0xFFFFFFFF )>>>0;
  }

  function bytes( v ) {
    return typeof v==='string' ? new TextEncoder().encode( v ) : v;
  }

  function join( parts ) {
    var out = new Uint8Array( parts.reduce( function ( n, p ) { return n+p.length; }, 0 ) );
    var at = 0;
    parts.forEach( function ( p ) {
      out.set( p, at );
      at += p.length;
    } );
    return out;
  }

  /** zlib stream of the data, or null where the browser cannot compress. */
  function deflate( data ) {
    var stream;
    if( typeof CompressionStream==='undefined' ) {
      return Promise.resolve( null );
    }
    stream = new Blob( [data] ).stream().pipeThrough( new CompressionStream( 'deflate' ) );
    return new Response( stream ).arrayBuffer().then( function ( b ) { return new Uint8Array( b ); } );
  }

  /** Little numbers of 2 or 4 bytes: [[value, bytes], ...] */
  function fields( list ) {
    var out = [];
    list.forEach( function ( q ) {
      var i;
      for( i=0; i<q[1]; i++ ) {
        out.push( Math.floor( q[0]/Math.pow( 256, i ) )%256 );
      }
    } );
    return new Uint8Array( out );
  }

  /** ZIP package. files: [{ n: name, d: text or bytes, plain: do not compress }]
      time: Date of the entries */
  function zip( files, time ) {
    var t = time||new Date( 1980, 0, 1 );
    var clock = ( t.getHours()<<11 )|( t.getMinutes()<<5 )|( t.getSeconds()>>1 );
    var day = ( Math.max( 0, t.getFullYear()-1980 )<<9 )|( ( t.getMonth()+1 )<<5 )|t.getDate();
    return Promise.all( files.map( function ( f ) {
      var raw = bytes( f.d );
      return ( f.plain ? Promise.resolve( null ) : deflate( raw ) ).then( function ( z ) {
        // the archive wants the bare stream: without header and checksum
        var small = z ? z.subarray( 2, z.length-4 ) : null;
        var use = small&&small.length<raw.length;
        return { name: bytes( f.n ), size: raw.length, sum: crc( raw ), way: use ? 8 : 0, data: use ? small : raw };
      } );
    } ) ).then( function ( list ) {
      var out = [];
      var index = [];
      var at = 0;
      var long;
      list.forEach( function ( e ) {
        // bit 11: names are UTF-8
        var head = [[20, 2], [0x800, 2], [e.way, 2], [clock, 2], [day, 2], [e.sum, 4], [e.data.length, 4], [e.size, 4], [e.name.length, 2], [0, 2]];
        out.push( fields( [[0x04034b50, 4]].concat( head ) ), e.name, e.data );
        index.push( fields( [[0x02014b50, 4], [20, 2]].concat( head, [[0, 2], [0, 2], [0, 2], [0, 4], [at, 4]] ) ), e.name );
        at += 30+e.name.length+e.data.length;
      } );
      long = index.reduce( function ( n, p ) { return n+p.length; }, 0 );
      return join( out.concat( index, [fields( [[0x06054b50, 4], [0, 2], [0, 2], [list.length, 2], [list.length, 2], [long, 4], [at, 4], [0, 2]] )] ) );
    } );
  }

  // ------------------------------------------------------------------------
  // resolution of pictures, so that programs insert them in their real size
  // ------------------------------------------------------------------------
  function big( v ) {
    return [( v>>>24 )&255, ( v>>>16 )&255, ( v>>>8 )&255, v&255];
  }

  /** PNG with a pHYs chunk behind the header chunk. */
  function pngWith( data, dpi ) {
    var per = Math.round( dpi/0.0254 );
    var body = new Uint8Array( [112, 72, 89, 115].concat( big( per ), big( per ), [1] ) );
    var fits = data.length>33&&PNG.every( function ( b, i ) { return data[i]===b; } );
    if( !fits ) {
      return data;
    }
    return join( [data.subarray( 0, 33 ), new Uint8Array( big( 9 ) ), body, new Uint8Array( big( crc( body ) ) ), data.subarray( 33 )] );
  }

  /** JPEG with this resolution in its JFIF header. */
  function jpegWith( data, dpi ) {
    var jfif = data[0]===255&&data[1]===216&&data[2]===255&&data[3]===224&&data[6]===74&&data[7]===70;
    var out;
    if( !jfif ) {
      return data;
    }
    out = data.slice();
    out[13] = 1;
    out[14] = dpi>>8;
    out[15] = dpi&255;
    out[16] = dpi>>8;
    out[17] = dpi&255;
    return out;
  }

  function fromBase64( text ) {
    var s = atob( text );
    var out = new Uint8Array( s.length );
    var i;
    for( i=0; i<s.length; i++ ) {
      out[i] = s.charCodeAt( i );
    }
    return out;
  }

  return { crc: crc, bytes: bytes, join: join, deflate: deflate, zip: zip, pngWith: pngWith, jpegWith: jpegWith, fromBase64: fromBase64 };
}() );
if( typeof module!=='undefined' ) {
  module.exports = RZ;
}
