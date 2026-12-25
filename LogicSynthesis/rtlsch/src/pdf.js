/* rtlsch pdf : the figure as a PDF file with vectors and real text.
   The letters of ASCII and a few signs come with the file (font.js). For all
   others the page hands over small pictures of the characters, which get an
   invisible text for search and copy. No DOM access. */
var RQ = ( function () {
  'use strict';

  var PT = 0.75;         // points per pixel
  var MM = 72/25.4;
  var MOST = 14400;      // largest page side that readers have to support
  var KAPPA = 0.5523;    // a quarter of a circle as a curve

  function n( v ) {
    var s = v.toFixed( 3 );
    return s.replace( /\.?0+$/, '' ).replace( /^-0$/, '0' );
  }

  function colour( c, op ) {
    return [1, 3, 5].map( function ( i ) { return n( parseInt( c.slice( i, i+2 ), 16 )/255 ); } ).join( ' ' )+' '+op+'\n';
  }

  /** Number of a letter in a font, 0 if the font does not have it. */
  function code( F, ch ) {
    var i = F.letters.indexOf( ch );
    return i<0 ? 0 : F.ids[i];
  }

  function hex( v ) {
    return ( '000'+v.toString( 16 ).toUpperCase() ).slice( -4 );
  }

  /** The codes of a text in UTF-16. */
  function utf16( s ) {
    return s.split( '' ).map( function ( c ) { return hex( c.charCodeAt( 0 ) ); } ).join( '' );
  }

  /** A text for the reader of the file, not for the page. */
  function unicode( s ) {
    return '<FEFF'+utf16( s )+'>';
  }

  function rounded( p ) {
    var r = Math.min( p.r, p.w/2, p.h/2 );
    var c = r*( 1-KAPPA );
    var x = p.x;
    var y = p.y;
    var u = p.x+p.w;
    var v = p.y+p.h;
    function to( list, op ) {
      return list.map( n ).join( ' ' )+' '+op+'\n';
    }
    if( !r ) {
      return to( [x, y, p.w, p.h], 're' );
    }
    return to( [x+r, y], 'm' )+to( [u-r, y], 'l' )+to( [u-c, y, u, y+c, u, y+r], 'c' )+to( [u, v-r], 'l' )+to( [u, v-c, u-c, v, u-r, v], 'c' )
      +to( [x+r, v], 'l' )+to( [x+c, v, x, v-c, x, v-r], 'c' )+to( [x, y+r], 'l' )+to( [x, y+c, x+c, y, x+r, y], 'c' )+'h\n';
  }

  /** The parts of the scene as page contents. glyph( character, bold ) gives
      the number of a picture and its size, or null. */
  function draw( s, glyph ) {
    var out = [];

    /** Fill and border of a shape: the operators before and after its path. */
    function stroke( p ) {
      return p.line ? colour( p.line, 'RG' )+n( p.lw )+' w\n['+( p.dash||[] ).map( n ).join( ' ' )+'] 0 d\n' : '';
    }
    function shape( path, p ) {
      var op = p.fill ? ( p.line ? 'B' : 'f' ) : 'S';
      out.push( stroke( p )+( p.fill ? colour( p.fill, 'rg' ) : '' )+path+op+'\n' );
    }
    /** Diagonal lines on a light ground, cut off at the border. */
    function hatched( p ) {
      var H = RD.HATCH;
      var gap = H.step*Math.SQRT2;
      var lines = '';
      // the lines lie at the same places as those of the SVG pattern
      var at = Math.floor( ( p.x+p.y )/gap )*gap+H.lw/2*Math.SQRT2;
      while( at<p.x+p.y+p.w+p.h+gap ) {
        lines += n( at-p.y )+' '+n( p.y )+' m '+n( at-p.y-p.h )+' '+n( p.y+p.h )+' l\n';
        at += gap;
      }
      out.push( 'q\n'+rounded( p )+'W n\n'+colour( H.ground, 'rg' )+rounded( p )+'f\n'+colour( H.line, 'RG' )+n( H.lw )+' w\n[] 0 d\n'+lines+'S\nQ\n' );
      if( p.line ) {
        out.push( stroke( p )+rounded( p )+'S\n' );
      }
    }
    function text( t ) {
      var F = t.bold ? RG.bold : RG.plain;
      var list = Array.from( t.s );
      var widths = list.map( function ( c ) {
        var g = code( F, c ) ? null : glyph( c, t.bold );
        return g ? g.w : F.wide/1000;
      } );
      var x = t.x-t.at/2*t.size*widths.reduce( function ( a, b ) { return a+b; }, 0 );
      var run = '';
      var from = x;
      out.push( colour( t.fill, 'rg' ) );
      function flush() {
        if( run ) {
          out.push( 'BT /'+( t.bold ? 'F2' : 'F1' )+' '+n( t.size )+' Tf 1 0 0 -1 '+n( from )+' '+n( t.y )+' Tm <'+run+'> Tj ET\n' );
        }
        run = '';
      }
      list.forEach( function ( c, i ) {
        var g = code( F, c ) ? null : glyph( c, t.bold );
        if( g ) {
          flush();
          // a stencil of the character, and the character in an invisible font
          out.push( 'q '+n( g.w*t.size )+' 0 0 '+n( -g.h*t.size )+' '+n( x )+' '+n( t.y+g.d*t.size )+' cm /G'+g.code+' Do Q\nBT /F3 '+n( t.size )+' Tf 3 Tr 1 0 0 -1 '+n( x )+' '+n( t.y )+' Tm <'+hex( g.code )+'> Tj 0 Tr ET\n' );
        } else {
          from = run ? from : x;
          run += hex( code( F, c )||code( F, c==='\u301c' ? '~' : '?' ) );
        }
        x += widths[i]*t.size;
      } );
      flush();
    }
    function part( p ) {
      if( p.k==='box' ) {
        if( p.hatch ) {
          hatched( p );
        } else {
          shape( rounded( p ), p );
        }
      } else if( p.k==='path' ) {
        shape( p.pts.map( function ( q, i ) { return n( q[0] )+' '+n( q[1] )+( i ? ' l' : ' m' )+'\n'; } ).join( '' )+( p.shut ? 'h\n' : '' ), p );
      } else if( p.k==='dot' ) {
        shape( rounded( { x: p.x-p.r, y: p.y-p.r, w: 2*p.r, h: 2*p.r, r: p.r } ), { fill: p.fill, line: '' } );
      } else {
        text( p );
      }
    }
    s.list.forEach( function ( o ) { o.parts.forEach( part ); } );
    return out.join( '' );
  }

  /** Points per pixel. On paper the figure has a margin of 10 mm and becomes
      at most twice as large as it is. size: [mm, mm] or null */
  function scale( s, size ) {
    if( !size ) {
      return PT*Math.min( 1, MOST/Math.max( s.w*PT, s.h*PT ) );
    }
    return Math.min( ( size[0]-20 )*MM/s.w, ( size[1]-20 )*MM/s.h, 2*PT );
  }

  /** opt: { title, tool, time, size: [mm, mm] of the paper, else the page has
      the size of the figure; stencil( character, bold ): { w, h, d in parts of
      the size of the text, px, py, bits } } Returns a promise of the bytes. */
  function file( s, opt ) {
    var k = scale( s, opt.size );
    var page = opt.size ? opt.size.map( function ( v ) { return v*MM; } ) : [s.w*k, s.h*k];
    var objects = [];
    var pictures = [];
    var known = {};
    var body;

    function glyph( c, bold ) {
      var key = ( bold ? 'b' : 'p' )+c;
      var g;
      if( !RC.has( known, key ) ) {
        g = opt.stencil ? opt.stencil( c, !!bold ) : null;
        if( g ) {
          pictures.push( g );
          g.code = pictures.length;
          g.c = c;
        }
        known[key] = g;
      }
      return known[key];
    }
    /** Add an object; its number is its place in the list. */
    function add( head, data ) {
      objects.push( { head: head, data: data||null } );
      return objects.length;
    }
    function about( F, name ) {
      var at = add( '/Length1 ', RZ.fromBase64( F.data ) );
      return add( '<</Type/FontDescriptor/FontName/'+name+'/Flags 5/FontBBox['+F.box.join( ' ' )+']/ItalicAngle 0/Ascent '+F.up+'/Descent '+F.down+'/CapHeight '+F.cap+'/StemV '+( name.indexOf( 'Bold' )>0 ? 140 : 80 )+'/FontFile2 '+at+' 0 R>>' );
    }
    /** wide: widths of the letters; list: { id, c }, the character that every
        number stands for, for search and copy */
    function font( facts, name, wide, list ) {
      var inner = add( '<</Type/Font/Subtype/CIDFontType2/BaseFont/'+name+'/CIDSystemInfo<</Registry(Adobe)/Ordering(Identity)/Supplement 0>>/CIDToGIDMap/Identity'+wide+'/FontDescriptor '+facts+' 0 R>>' );
      var pairs = list.map( function ( q ) { return '<'+hex( q.id )+'> <'+utf16( q.c )+'>\n'; } );
      var map = '/CIDInit /ProcSet findresource begin\n12 dict begin\nbegincmap\n/CIDSystemInfo <</Registry (Adobe) /Ordering (UCS) /Supplement 0>> def\n/CMapName /Adobe-Identity-UCS def\n/CMapType 2 def\n1 begincodespacerange\n<0000> <FFFF>\nendcodespacerange\n';
      var i;
      var part;
      for( i=0; i<pairs.length; i+=100 ) {
        part = pairs.slice( i, i+100 );
        map += part.length+' beginbfchar\n'+part.join( '' )+'endbfchar\n';
      }
      map += 'endcmap\nCMapName currentdict /CMap defineresource pop\nend\nend\n';
      return add( '<</Type/Font/Subtype/Type0/BaseFont/'+name+'/Encoding/Identity-H/DescendantFonts['+inner+' 0 R]/ToUnicode '+add( '', RZ.bytes( map ) )+' 0 R>>' );
    }

    function letters( F ) {
      return F.letters.split( '' ).map( function ( c, i ) { return { id: F.ids[i], c: c }; } );
    }

    body = 'q\n'+[k, 0, 0, -k, ( page[0]-s.w*k )/2, ( page[1]+s.h*k )/2].map( function ( v ) { return v.toFixed( 5 ); } ).join( ' ' )+' cm\n'+draw( s, glyph )+'Q\n';
    return ( function () {
      var contents = add( '', RZ.bytes( body ) );
      var name = 'RTLSCH+DejaVuSansMono';
      var facts = about( RG.plain, name );
      var plain = font( facts, name, '/DW '+RG.plain.wide, letters( RG.plain ) );
      var bold = font( about( RG.bold, name+'-Bold' ), name+'-Bold', '/DW '+RG.bold.wide, letters( RG.bold ) );
      // the font of the invisible letters only has to know their widths
      var shy = pictures.length ? font( facts, name, '/W[1['+pictures.map( function ( g ) { return Math.round( 1000*g.w ); } ).join( ' ' )+']]', pictures.map( function ( g ) { return { id: g.code, c: g.c }; } ) ) : 0;
      var images = pictures.map( function ( g ) {
        return '/G'+g.code+' '+add( '/Type/XObject/Subtype/Image/ImageMask true/BitsPerComponent 1/Decode[1 0]/Width '+g.px+'/Height '+g.py, g.bits )+' 0 R';
      } ).join( '' );
      var pages = objects.length+2;
      var leaf = add( '<</Type/Page/Parent '+pages+' 0 R/MediaBox[0 0 '+n( page[0] )+' '+n( page[1] )+']/Contents '+contents+' 0 R/Resources<</Font<</F1 '+plain+' 0 R/F2 '+bold+' 0 R'+( shy ? '/F3 '+shy+' 0 R' : '' )+'>>/XObject<<'+images+'>>>>>>' );
      var root;
      var info;
      var time = ( opt.time||new Date( 0 ) ).toISOString().replace( /[-T:]/g, '' ).slice( 0, 14 );
      add( '<</Type/Pages/Count 1/Kids['+leaf+' 0 R]>>' );
      root = add( '<</Type/Catalog/Pages '+pages+' 0 R/ViewerPreferences<</DisplayDocTitle true>>>>' );
      info = add( '<</Title '+unicode( opt.title )+'/Creator '+unicode( opt.tool )+'/Producer '+unicode( opt.tool )+'/CreationDate(D:'+time+'Z)>>' );
      return Promise.all( objects.map( function ( o ) { return o.data ? RZ.deflate( o.data ) : null; } ) ).then( function ( packed ) {
        var parts = [RZ.bytes( '%PDF-1.7\n' ), new Uint8Array( [37, 226, 227, 207, 211, 10] )];
        var at = 15;
        var list = [];
        function write( b ) {
          parts.push( b );
          at += b.length;
        }
        objects.forEach( function ( o, i ) {
          var data = packed[i]||o.data;
          list.push( at );
          write( RZ.bytes( ( i+1 )+' 0 obj\n' ) );
          if( o.data ) {
            write( RZ.bytes( '<<'+( o.head==='/Length1 ' ? '/Length1 '+o.data.length : o.head )+'/Length '+data.length+( packed[i] ? '/Filter/FlateDecode' : '' )+'>>\nstream\n' ) );
            write( data );
            write( RZ.bytes( '\nendstream\nendobj\n' ) );
          } else {
            write( RZ.bytes( o.head+'\nendobj\n' ) );
          }
        } );
        parts.push( RZ.bytes( 'xref\n0 '+( list.length+1 )+'\n0000000000 65535 f \n'+list.map( function ( v ) { return ( '0000000000'+v ).slice( -10 )+' 00000 n \n'; } ).join( '' )
          +'trailer\n<</Size '+( list.length+1 )+'/Root '+root+' 0 R/Info '+info+' 0 R>>\nstartxref\n'+at+'\n%%EOF\n' ) );
        return RZ.join( parts );
      } );
    }() );
  }

  return { file: file, scale: scale };
}() );
if( typeof module!=='undefined' ) {
  module.exports = RQ;
}
