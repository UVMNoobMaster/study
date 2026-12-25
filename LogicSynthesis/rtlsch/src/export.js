/* rtlsch export : the files that the page offers, and the window for them.
   box()   HTML of the window for the options o
   make()  a promise of { name, type, data, note }
   Pictures of pixels are painted by the canvas of the browser, so make() only
   works in a page; box() needs no DOM. */
var RE = ( function () {
  'use strict';

  var esc = RC.esc;
  var FORMATS = [
    { id: 'png', t: 'PNG', type: 'image/png', opts: ['scale', 'clear'] }
   ,{ id: 'jpg', t: 'JPEG', type: 'image/jpeg', opts: ['scale'] }
   ,{ id: 'svg', t: 'SVG', type: 'image/svg+xml', opts: ['clear'] }
   ,{ id: 'pdf', t: 'PDF', type: 'application/pdf', opts: ['paper'] }
   ,{ id: 'pptx', t: 'PowerPoint', type: 'application/vnd.openxmlformats-officedocument.presentationml.presentation', opts: ['kind', 'slide'] }
   ,{ id: 'xlsx', t: 'Excel', type: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet', opts: ['kind'] }
   ,{ id: 'docx', t: 'Word', type: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document', opts: ['kind', 'sheet'] }
   ,{ id: 'drawio', t: 'draw.io', type: 'application/vnd.jgraph.mxfile', opts: ['wrap'] }
  ];
  var CHOICES = {
    scale: { t: '大きさ', list: [[1, '1 倍'], [2, '2 倍'], [3, '3 倍'], [4, '4 倍']] }
   ,clear: { t: '背景', list: [[false, '白'], [true, '透明']] }
   ,paper: { t: '用紙', list: [['fit', '図の大きさ'], ['A4', 'A4'], ['A3', 'A3']] }
   ,kind: { t: '中身', list: [['shapes', '図形 (編集できる)'], ['image', '画像']] }
   ,slide: { t: 'スライド', list: [['16:9', '16:9'], ['4:3', '4:3'], ['A4', 'A4'], ['fit', '図の縦横比']] }
   ,sheet: { t: '用紙', list: [['A4', 'A4'], ['A3', 'A3'], ['fit', '図の大きさ']] }
   ,wrap: { t: 'ファイル', list: [['drawio', '.drawio'], ['svg', '.drawio.svg (画像兼用)']] }
  };
  var PAPER = { A4: [297, 210], A3: [420, 297] };
  // sides of slides and pages that PowerPoint and Word accept, in mm
  var SLIDE = [25.4, 1422];
  var SHEET = [50, 558];

  function formatOf( id ) {
    return FORMATS.filter( function ( f ) { return f.id===id; } )[0];
  }

  /** Options to begin with. They follow the frame of the figure. hosted: the
      page is shown inside Claude, which takes no files that end in .drawio */
  function defaults( fit, hosted ) {
    var f = fit&&fit.id||'';
    var page = f==='a-land'||f==='a-port';
    return { fmt: 'pptx', scale: 2, clear: false, kind: 'shapes', wrap: hosted ? 'svg' : 'drawio', hosted: !!hosted, paper: page ? 'A4' : 'fit', sheet: 'A4', slide: f==='4:3' ? '4:3' : ( page ? 'A4' : '16:9' ) };
  }

  /** The options that are open for the chosen format. */
  function open( o ) {
    return formatOf( o.fmt ).opts.filter( function ( k ) { return k!=='wrap'||!o.hosted; } );
  }

  /** A paper lies or stands like the figure. */
  function turned( size, s ) {
    return s.w>=s.h ? size : [size[1], size[0]];
  }

  /** Size that has the shape of the figure, inside the limits of a program. */
  function own( s, most, limit ) {
    var mm = 25.4/96;
    var k = Math.min( most, limit[1]/( Math.max( s.w, s.h )*mm ) );
    return [s.w*mm*k, s.h*mm*k].map( function ( v ) { return Math.max( limit[0], v ); } );
  }

  /** Paper or slide in mm; null: the page is as large as the figure. */
  function sizeOf( s, o ) {
    if( o.fmt==='pdf' ) {
      return o.paper==='fit' ? null : turned( PAPER[o.paper], s );
    }
    if( o.fmt==='docx' ) {
      return o.sheet==='fit' ? own( { w: s.w+100, h: s.h+124 }, 1, SHEET ) : turned( PAPER[o.sheet], s );
    }
    if( o.slide==='fit' ) {
      return own( s, 338.667/( Math.max( s.w, s.h )*25.4/96 ), SLIDE );
    }
    return { '16:9': [338.667, 190.5], '4:3': [254, 190.5], A4: turned( PAPER.A4, s ) }[o.slide];
  }

  /** Height of the names of ports in the file, in points. */
  function points( s, o ) {
    var size = sizeOf( s, o );
    var k = 0.75;
    if( o.fmt==='pptx' ) {
      k = RO.slideScale( s, size )/12700;
    } else if( o.fmt==='docx' ) {
      k = RO.pageScale( s, size )/12700;
    } else if( o.fmt==='pdf' ) {
      k = RQ.scale( s, size );
    }
    return 10*k;
  }

  /** The frame that a figure should have to fill the paper or the slide, when
      this makes its texts clearly larger; '' if it fits already. */
  function frameFor( s, o ) {
    var size = o.fmt==='pptx'||o.fmt==='docx'||o.fmt==='pdf' ? sizeOf( s, o ) : null;
    var kind = { pptx: o.slide, docx: o.sheet, pdf: o.paper }[o.fmt];
    var ratio;
    if( !size||kind==='fit' ) {
      return '';
    }
    // the same area in the shape of the paper
    ratio = s.w/s.h/( size[0]/size[1] );
    if( Math.max( ratio, 1/ratio )<1.17 ) {
      return '';
    }
    return kind.charAt( 0 )==='A' ? ( size[0]>size[1] ? 'a-land' : 'a-port' ) : kind;
  }

  // ------------------------------------------------------------------------
  // the window
  // ------------------------------------------------------------------------
  /** One line about what will come out. */
  function outcome( s, o ) {
    var size;
    var pt;
    if( o.fmt==='png'||o.fmt==='jpg' ) {
      return ( s.w*o.scale ).toLocaleString( 'ja-JP' )+' × '+( s.h*o.scale ).toLocaleString( 'ja-JP' )+' px ('+96*o.scale+' dpi)';
    }
    if( o.fmt==='svg' ) {
      return '拡大してもぼけない画像。文字と線は、図形編集ソフトで編集できます。';
    }
    if( o.fmt==='drawio' ) {
      return 'ブロックを動かすと、中のポートと、つながる線が付いてきます。'+( o.wrap==='svg' ? '画像として貼れて、draw.io で開くと編集できます。' : '' );
    }
    pt = points( s, o );
    if( o.fmt==='xlsx' ) {
      size = '図の原寸。印刷すると 1 ページに収まります。';
    } else if( o.fmt==='pdf'&&o.paper==='fit' ) {
      size = 'ページは図の大きさ ('+Math.round( s.w*25.4/96 )+' × '+Math.round( s.h*25.4/96 )+' mm)。';
    } else {
      size = sizeOf( s, o ).map( function ( v ) { return Math.round( v ); } ).join( ' × ' )+' mm。';
    }
    return size+'ポート名の文字は約 '+pt.toFixed( 1 )+' pt'+( pt<4.95 ? '。<b>小さいので、表示階層を減らすか、大きい用紙を選んでください</b>' : '' );
  }

  /** s: scene of the figure, o: options, name: of the file without its end */
  function box( s, o, name ) {
    var frame = frameFor( s, o );
    return '<h3>図を出力</h3><p>いま表示している図全体を、ファイルに保存します。</p>'
      +'<div class="chips fmts">'+FORMATS.map( function ( q ) { return '<button data-ox="'+q.id+'" aria-pressed="'+( q.id===o.fmt )+'">'+q.t+'<small>.'+( q.id==='drawio'&&o.hosted ? 'drawio.svg' : q.id )+'</small></button>'; } ).join( '' )+'</div>'
      +open( o ).map( function ( k ) {
        var c = CHOICES[k];
        return '<div class="own"><span>'+c.t+'</span><div class="seg">'+c.list.map( function ( v, i ) { return '<button data-oo="'+k+'" data-i="'+i+'" aria-pressed="'+( v[0]===o[k] )+'">'+v[1]+'</button>'; } ).join( '' )+'</div></div>';
      } ).join( '' )
      +'<p class="now">'+outcome( s, o )+( frame ? '<br><button data-or="'+frame+'" title="図全体を並べ直し、文字が大きく入るようにします">図を '+{ '16:9': '16:9', '4:3': '4:3', 'a-land': 'A判 横', 'a-port': 'A判 縦' }[frame]+' に再配置する</button>' : '' )+'</p>'
      +'<div class="own"><button class="go" data-os="1">保存</button><span class="fn">'+esc( fileName( name, o ) )+'</span></div>';
  }

  /** The option that was chosen, as a new set of options. */
  function pick( o, key, i ) {
    var out = Object.assign( {}, o );
    out[key] = CHOICES[key].list[i][0];
    return out;
  }

  /** A draw.io file that is a picture at the same time. */
  function doubles( o ) {
    return o.fmt==='drawio'&&o.wrap==='svg';
  }

  function fileName( name, o ) {
    return name.replace( /[^\w.$-]+/g, '_' )+'.'+( doubles( o ) ? 'drawio.svg' : o.fmt );
  }

  // ------------------------------------------------------------------------
  // pictures
  // ------------------------------------------------------------------------
  function load( url ) {
    return new Promise( function ( done, fail ) {
      var img = new Image();
      img.onload = function () { done( img ); };
      img.onerror = function () { fail( new Error( '図を画像にできませんでした' ) ); };
      img.src = url;
    } );
  }

  /** A canvas of this size, or null when it is too large for the browser. */
  function canvasOf( w, h ) {
    var c = document.createElement( 'canvas' );
    var g;
    var seen;
    c.width = w;
    c.height = h;
    g = c.getContext( '2d' );
    if( !g ) {
      return null;
    }
    // a canvas that is too large takes every command and stays empty
    g.fillStyle = '#fff';
    g.fillRect( w-1, h-1, 1, 1 );
    try {
      seen = g.getImageData( w-1, h-1, 1, 1 ).data[3];
    } catch( err ) {
      return null;
    }
    g.clearRect( w-1, h-1, 1, 1 );
    return seen===255 ? c : null;
  }

  /** Bytes of a picture. draw( [w, h] ) gives the SVG in that size. The scale
      becomes smaller until the browser can paint it. */
  function raster( s, draw, scale, clear, type ) {
    var k = scale;
    var c = null;
    while( !c&&k>0.05 ) {
      c = canvasOf( Math.max( 1, Math.round( s.w*k ) ), Math.max( 1, Math.round( s.h*k ) ) );
      k = c ? k : k*0.8;
    }
    if( !c ) {
      return Promise.reject( new Error( 'このブラウザで扱える大きさを超えています' ) );
    }
    return ( function () {
      var svg = draw( [c.width, c.height] );
      var url = URL.createObjectURL( new Blob( [svg], { type: 'image/svg+xml' } ) );
      return load( url ).catch( function () {
        // some pages may only show pictures that are part of an address
        return load( 'data:image/svg+xml;charset=utf-8,'+encodeURIComponent( svg ) );
      } ).then( function ( img ) {
        var g = c.getContext( '2d' );
        if( !clear ) {
          g.fillStyle = '#fff';
          g.fillRect( 0, 0, c.width, c.height );
        }
        g.drawImage( img, 0, 0, c.width, c.height );
        URL.revokeObjectURL( url );
        return new Promise( function ( done, fail ) {
          c.toBlob( function ( b ) {
            if( b ) {
              done( b );
            } else {
              fail( new Error( 'このブラウザで扱える大きさを超えています' ) );
            }
          }, type, 0.93 );
        } );
      } ).then( function ( b ) { return b.arrayBuffer(); } ).then( function ( b ) {
        var data = new Uint8Array( b );
        return { data: type==='image/png' ? RZ.pngWith( data, 96*k ) : RZ.jpegWith( data, Math.round( 96*k ) ), w: c.width, h: c.height, less: k<scale };
      } );
    }() );
  }

  /** A character that the fonts of PDF files do not have, as a stencil. */
  function stencil( ch, bold ) {
    var E = 96;             // pixels of the size of the text
    var c = document.createElement( 'canvas' );
    var g = c.getContext( '2d', { willReadFrequently: true } );
    var font = ( bold ? '700 ' : '' )+E+'px '+RD.FONT;
    var w;
    var row;
    var bits;
    var a;
    var i;
    g.font = font;
    w = Math.max( 1, Math.ceil( g.measureText( ch ).width ) );
    c.width = w;
    c.height = 1.3*E;
    g = c.getContext( '2d', { willReadFrequently: true } );
    g.font = font;
    g.fillText( ch, 0, E );
    a = g.getImageData( 0, 0, w, c.height ).data;
    row = Math.ceil( w/8 );
    bits = new Uint8Array( row*c.height );
    for( i=0; i<w*c.height; i++ ) {
      if( a[4*i+3]>127 ) {
        bits[Math.floor( i/w )*row+( ( i%w )>>3 )] |= 128>>( i%w&7 );
      }
    }
    return { w: w/E, h: c.height/E, d: c.height/E-1, px: w, py: c.height, bits: bits };
  }

  // ------------------------------------------------------------------------
  // files
  // ------------------------------------------------------------------------
  /** f: { V, G, s: scene, name, tool, fit: frame of the figure } */
  function make( f, o ) {
    var s = f.s;
    var about = { title: f.name, tool: f.tool, time: new Date(), kind: o.kind, png: null, svg: null, stencil: stencil };
    var end = { name: fileName( f.name, o ), type: formatOf( doubles( o ) ? 'svg' : o.fmt ).type, note: '' };
    var page = f.fit&&( f.fit.id==='a-land'||f.fit.id==='a-port' ) ? [f.fit.w, f.fit.h] : null;

    function svg( px ) {
      return RD.svgFile( f.V, f.G, { px: px, mm: page, clear: o.clear&&( o.fmt==='png'||o.fmt==='svg' ) } );
    }
    function ready( data, note ) {
      return Object.assign( end, { data: data, note: note||'' } );
    }
    function paint( scale, type ) {
      return raster( s, svg, scale, o.clear&&o.fmt==='png', type );
    }
    about.size = o.fmt==='xlsx'||o.fmt==='svg' ? null : sizeOf( s, o );
    if( o.fmt==='png'||o.fmt==='jpg' ) {
      return paint( o.scale, end.type ).then( function ( p ) {
        return ready( p.data, p.w.toLocaleString( 'ja-JP' )+' × '+p.h.toLocaleString( 'ja-JP' )+' px'+( p.less ? '。このブラウザの上限に合わせて小さくしました' : '' ) );
      } );
    }
    if( o.fmt==='svg' ) {
      return Promise.resolve( ready( svg( null ) ) );
    }
    if( o.fmt==='drawio' ) {
      return Promise.resolve( ready( doubles( o ) ? RB.picture( s, svg( null ) ) : RB.file( s, { page: !!f.fit } ) ) );
    }
    if( o.fmt==='pdf' ) {
      return RQ.file( s, about ).then( function ( d ) { return ready( d ); } );
    }
    if( o.kind==='shapes'&&o.fmt!=='docx' ) {
      return RO[o.fmt]( s, about ).then( function ( d ) { return ready( d ); } );
    }
    // Word also gets a picture for programs that do not know its shapes
    return paint( o.kind==='image' ? 3 : 2, 'image/png' ).then( function ( p ) {
      about.png = p.data;
      about.svg = o.kind==='image' ? svg( [s.w, s.h] ) : null;
      return RO[o.fmt]( s, about );
    } ).then( function ( d ) { return ready( d ); } );
  }

  return { FORMATS: FORMATS, defaults: defaults, box: box, pick: pick, make: make, fileName: fileName, sizeOf: sizeOf, points: points, stencil: stencil };
}() );
if( typeof module!=='undefined' ) {
  module.exports = RE;
}
