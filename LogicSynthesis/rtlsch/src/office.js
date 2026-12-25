/* rtlsch office : the figure as a PowerPoint, Excel or Word file.
   Blocks, port marks, names and wires become shapes of DrawingML that can be
   changed there. A block is a group with everything in it, and a wire is a
   connector that hangs at its two ports. The three programs use the same
   shapes in different wrappers; a wrapper is called a dialect below.
   Lengths of the scene are pixels, those of the files EMU (1/360000 cm). */
var RO = ( function () {
  'use strict';

  var PX = 9525;         // EMU of a pixel at 96 dpi
  var PT = 12700;        // EMU of a point
  var MM = 36000;
  var EDGE = 12.7;       // mm around the figure on a page of Word
  var FACE = 'Consolas'; // comes with Office on Windows and on the Mac
  var ASCENT = 0.92;     // of this font, from the top of a line to its base
  var ALIGN = ['l', 'ctr', 'r'];
  var HEAD = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n';
  var REL = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships';
  var A = 'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"';
  var R = 'xmlns:r="'+REL+'"';
  // dashes that all programs know: length and gap in widths of the line
  var DASHES = { sysDot: [1, 1], sysDash: [3, 1], dash: [4, 3], lgDash: [8, 3], dot: [1, 3] };

  var esc = RC.esc;

  function rgb( col ) {
    return '<a:srgbClr val="'+col.slice( 1 ).toUpperCase()+'"/>';
  }

  function fillOf( p ) {
    if( p.hatch ) {
      return '<a:pattFill prst="wdUpDiag"><a:fgClr>'+rgb( RD.HATCH.line )+'</a:fgClr><a:bgClr>'+rgb( RD.HATCH.ground )+'</a:bgClr></a:pattFill>';
    }
    return p.fill ? '<a:solidFill>'+rgb( p.fill )+'</a:solidFill>' : '<a:noFill/>';
  }

  /** The dash of Office that comes closest. */
  function dashOf( p ) {
    var best = '';
    var least = Infinity;
    Object.keys( DASHES ).forEach( function ( name ) {
      var d = DASHES[name];
      var far = Math.abs( Math.log( p.dash[0]/p.lw/d[0] ) )+Math.abs( Math.log( p.dash[1]/p.lw/d[1] ) );
      if( far<least ) {
        least = far;
        best = name;
      }
    } );
    return best;
  }

  function lineOf( p, k ) {
    if( !p.line ) {
      return '<a:ln><a:noFill/></a:ln>';
    }
    return '<a:ln w="'+Math.max( 1, Math.round( p.lw*k ) )+'"><a:solidFill>'+rgb( p.line )+'</a:solidFill><a:prstDash val="'+( p.dash ? dashOf( p ) : 'solid' )+'"/><a:miter lim="800000"/></a:ln>';
  }

  // ------------------------------------------------------------------------
  // dialects: the wrappers of PowerPoint, Excel and Word
  // ------------------------------------------------------------------------
  /** Text of PowerPoint and Excel. t: { lines, at, anchor, ins } */
  function drawingText( t, k ) {
    var ins = t.ins.map( function ( v ) { return Math.round( v*k ); } );
    return '<a:bodyPr wrap="none" lIns="'+ins[0]+'" tIns="'+ins[1]+'" rIns="'+ins[2]+'" bIns="'+ins[3]+'" rtlCol="0" anchor="'+t.anchor+'"><a:noAutofit/></a:bodyPr><a:lstStyle/>'
      +t.lines.map( function ( q ) {
        return '<a:p><a:pPr algn="'+ALIGN[t.at]+'"/><a:r><a:rPr lang="en-US" sz="'+Math.max( 100, Math.floor( q.size*k/PT*100 ) )+'"'+( q.bold ? ' b="1"' : '' )+' noProof="1"><a:solidFill>'+rgb( q.fill )+'</a:solidFill><a:latin typeface="'+FACE+'"/><a:cs typeface="'+FACE+'"/></a:rPr><a:t>'+esc( q.s )+'</a:t></a:r></a:p>';
      } ).join( '' );
  }

  function link( from, to ) {
    return ( from ? '<a:stCxn id="'+from.id+'" idx="'+from.idx+'"/>' : '' )+( to ? '<a:endCxn id="'+to.id+'" idx="'+to.idx+'"/>' : '' );
  }

  function named( id, name ) {
    return 'cNvPr id="'+id+'" name="'+esc( name )+'"/>';
  }

  /** Two versions of something: programs that know the namespace take the
      first one, all others the second one. */
  function either( prefix, space, a, b ) {
    return '<mc:AlternateContent xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"><mc:Choice xmlns:'+prefix+'="http://schemas.microsoft.com/office/'+space+'" Requires="'+prefix+'">'+a+'</mc:Choice><mc:Fallback>'+b+'</mc:Fallback></mc:AlternateContent>';
  }

  /** PowerPoint and Excel differ in the prefix and in a few attributes.
      Some programs lay certain wires in their own way. Those are drawn as
      lines that are not fixed to the ports: wires with more bends than bends,
      or than atCells where they end at a symbol, or than back where their two
      ends lie at the same height or one below the other. */
  function plain( ns, note, bends, atCells, back ) {
    var sheet = ns==='xdr';
    return {
      first: 2
     ,bends: bends
     ,atCells: atCells
     ,back: back
     ,shape: function ( id, name, look, text, k ) {
        return '<'+ns+':sp'+( sheet ? ' macro="" textlink=""' : '' )+'><'+ns+':nvSpPr><'+ns+':'+named( id, name )+'<'+ns+':cNvSpPr'+( text&&text.free ? ' txBox="1"' : '' )+'/>'+note+'</'+ns+':nvSpPr><'+ns+':spPr>'+look+'</'+ns+':spPr>'+( text ? '<'+ns+':txBody>'+drawingText( text, k )+'</'+ns+':txBody>' : '' )+'</'+ns+':sp>';
      }
     ,wire: function ( id, name, look, from, to ) {
        return '<'+ns+':cxnSp'+( sheet ? ' macro=""' : '' )+'><'+ns+':nvCxnSpPr><'+ns+':'+named( id, name )+'<'+ns+':cNvCxnSpPr>'+link( from, to )+'</'+ns+':cNvCxnSpPr>'+note+'</'+ns+':nvCxnSpPr><'+ns+':spPr>'+look+'</'+ns+':spPr></'+ns+':cxnSp>';
      }
     ,group: function ( id, name, frame, inner ) {
        return '<'+ns+':grpSp><'+ns+':nvGrpSpPr><'+ns+':'+named( id, name )+'<'+ns+':cNvGrpSpPr/>'+note+'</'+ns+':nvGrpSpPr><'+ns+':grpSpPr>'+frame+'</'+ns+':grpSpPr>'+inner+'</'+ns+':grpSp>';
      }
    };
  }

  function wordText( t, k ) {
    return '<wps:txbx><w:txbxContent>'+t.lines.map( function ( q ) {
      // Word counts half points
      var size = Math.max( 2, Math.floor( 2*q.size*k/PT+0.2 ) );
      return '<w:p><w:pPr><w:spacing w:before="0" w:after="0" w:line="240" w:lineRule="auto"/><w:jc w:val="'+['left', 'center', 'right'][t.at]+'"/></w:pPr><w:r><w:rPr><w:rFonts w:ascii="'+FACE+'" w:hAnsi="'+FACE+'" w:cs="'+FACE+'"/>'+( q.bold ? '<w:b/>' : '' )+'<w:noProof/><w:color w:val="'+q.fill.slice( 1 ).toUpperCase()+'"/><w:sz w:val="'+size+'"/><w:szCs w:val="'+size+'"/></w:rPr><w:t xml:space="preserve">'+esc( q.s )+'</w:t></w:r></w:p>';
    } ).join( '' )+'</w:txbxContent></wps:txbx>';
  }

  function wordBody( t, k ) {
    var ins = t ? t.ins.map( function ( v ) { return Math.round( v*k ); } ) : [0, 0, 0, 0];
    return '<wps:bodyPr rot="0" vert="horz" wrap="none" lIns="'+ins[0]+'" tIns="'+ins[1]+'" rIns="'+ins[2]+'" bIns="'+ins[3]+'" anchor="'+( t ? t.anchor : 'ctr' )+'" anchorCtr="0"><a:noAutofit/></wps:bodyPr>';
  }

  var WORD = {
    first: 2
   ,bends: 4
   ,atCells: 4
   ,back: 0
   ,shape: function ( id, name, look, text, k ) {
      return '<wps:wsp><wps:'+named( id, name )+'<wps:cNvSpPr'+( text&&text.free ? ' txBox="1"' : '' )+'/><wps:spPr>'+look+'</wps:spPr>'+( text ? wordText( text, k ) : '' )+wordBody( text, k )+'</wps:wsp>';
    }
   ,wire: function ( id, name, look, from, to ) {
      return '<wps:wsp><wps:'+named( id, name )+'<wps:cNvCnPr>'+link( from, to )+'</wps:cNvCnPr><wps:spPr>'+look+'</wps:spPr>'+wordBody( null, 1 )+'</wps:wsp>';
    }
   ,group: function ( id, name, frame, inner, outer ) {
      var tag = outer ? 'wpg:wgp' : 'wpg:grpSp';
      return '<'+tag+'><wpg:'+named( id, name )+'<wpg:cNvGrpSpPr/><wpg:grpSpPr>'+frame+'</wpg:grpSpPr>'+inner+'</'+tag+'>';
    }
  };

  // ------------------------------------------------------------------------
  // shapes
  // ------------------------------------------------------------------------
  /** All shapes of a scene. at: { k: EMU per pixel, x, y: place in EMU }
      one: everything in one group. Returns the XML, and the place and the size
      of the first group. */
  function shapes( s, at, D, one ) {
    var k = at.k;
    var count = D.first;
    var site = {};
    var kids = {};
    var wires = {};
    var arrows = {};

    function X( v ) {
      return Math.round( at.x+v*k );
    }
    function Y( v ) {
      return Math.round( at.y+v*k );
    }
    function next() {
      count += 1;
      return count-1;
    }
    function sort( list, key, into ) {
      list.forEach( function ( o ) { ( into[o[key]] = into[o[key]]||[] ).push( o ); } );
    }
    function frame( x, y, w, h, flip ) {
      return '<a:xfrm'+( flip||'' )+'><a:off x="'+X( x )+'" y="'+Y( y )+'"/><a:ext cx="'+( X( x+w )-X( x ) )+'" cy="'+( Y( y+h )-Y( y ) )+'"/></a:xfrm>';
    }
    /** One shape with the area that it covers. */
    function shape( name, x, y, w, h, geom, p, text, flip, known ) {
      var id = known||next();
      return { id: id, x: x, y: y, x1: x+w, y1: y+h, xml: D.shape( id, name, frame( x, y, w, h, flip )+geom+fillOf( p )+lineOf( p, k ), text, k ) };
    }
    function preset( name, adj ) {
      return '<a:prstGeom prst="'+name+'"><a:avLst>'+( adj||[] ).map( function ( v, i ) { return '<a:gd name="adj'+( adj.length>1||name.indexOf( 'bent' )===0 ? i+1 : '' )+'" fmla="val '+Math.round( v )+'"/>'; } ).join( '' )+'</a:avLst></a:prstGeom>';
    }
    /** A free form: points relative to the corner of the shape, and places
        where wires can be fixed: [[x, y, angle in degrees], ...] */
    function free( x, y, w, h, path, open, places ) {
      var W = X( x+w )-X( x );
      var H = Y( y+h )-Y( y );
      var list = places||[];
      return '<a:custGeom><a:avLst/><a:gdLst>'+list.map( function ( q, i ) {
        return '<a:gd name="connsiteX'+i+'" fmla="*/ '+Math.round( q[0]*k )+' w '+Math.max( 1, W )+'"/><a:gd name="connsiteY'+i+'" fmla="*/ '+Math.round( q[1]*k )+' h '+Math.max( 1, H )+'"/>';
      } ).join( '' )+'</a:gdLst><a:ahLst/><a:cxnLst>'+list.map( function ( q, i ) {
        return '<a:cxn ang="'+q[2]*60000+'"><a:pos x="connsiteX'+i+'" y="connsiteY'+i+'"/></a:cxn>';
      } ).join( '' )+'</a:cxnLst><a:rect l="0" t="0" r="r" b="b"/><a:pathLst><a:path w="'+W+'" h="'+H+'"'+( open ? ' fill="none"' : '' )+'>'+path+'</a:path></a:pathLst></a:custGeom>';
    }
    function step( tag, x, y ) {
      return '<a:'+tag+'><a:pt x="'+Math.round( x*k )+'" y="'+Math.round( y*k )+'"/></a:'+tag+'>';
    }
    /** A path of the scene as a shape. */
    function drawn( name, p, id ) {
      var xs = p.pts.map( function ( q ) { return q[0]; } );
      var ys = p.pts.map( function ( q ) { return q[1]; } );
      var x = Math.min.apply( null, xs );
      var y = Math.min.apply( null, ys );
      var w = Math.max.apply( null, xs )-x;
      var h = Math.max.apply( null, ys )-y;
      var path = p.pts.map( function ( q, i ) { return step( i ? 'lnTo' : 'moveTo', q[0]-x, q[1]-y ); } ).join( '' )+( p.shut ? '<a:close/>' : '' );
      return shape( name, x, y, w, h, free( x, y, w, h, path, !p.fill, null ), p, null, '', id );
    }
    /** A line of text that stands alone. Its box is centred on the letters,
        so that the font decides as little as possible about its place. */
    function words( name, t ) {
      var w = RD.wide( t )+4;
      var h = 1.5*t.size;
      return shape( name, t.x-( t.at===0 ? 0 : ( t.at===1 ? w/2 : w ) ), t.y-0.335*t.size-h/2, w, h, preset( 'rect' ), { fill: '', line: '' }, { free: true, lines: [t], at: t.at, anchor: 'ctr', ins: [0, 0, 0, 0] } );
    }
    function rounded( name, o, text ) {
      return shape( name, o.x, o.y, o.w, o.h, o.r ? preset( 'roundRect', [1e5*Math.min( 0.5, o.r/Math.min( o.w, o.h ) )] ) : preset( 'rect' ), o, text );
    }

    // ---- blocks ----
    /** The outline of a symbol has places for wires where its pins are. */
    function symbol( b, text ) {
      var o = b.box;
      var r = o.r;
      var pins = b.ports.map( function ( p, i ) {
        site[p.id] = { b: b, idx: i };
        return [p.side==='W' ? 0 : o.w, p.y-o.y, p.side==='W' ? 180 : 0];
      } );
      var path;
      function arc( from ) {
        return '<a:arcTo wR="'+Math.round( r*k )+'" hR="'+Math.round( r*k )+'" stAng="'+from*60000+'" swAng="5400000"/>';
      }
      if( r ) {
        path = step( 'moveTo', 0, r )+arc( 180 )+step( 'lnTo', o.w-r, 0 )+arc( 270 )+step( 'lnTo', o.w, o.h-r )+arc( 0 )+step( 'lnTo', r, o.h )+arc( 90 )+'<a:close/>';
      } else {
        path = step( 'moveTo', 0, 0 )+step( 'lnTo', o.w, 0 )+step( 'lnTo', o.w, o.h )+step( 'lnTo', 0, o.h )+'<a:close/>';
      }
      return shape( b.name||'logic', o.x, o.y, o.w, o.h, free( o.x, o.y, o.w, o.h, path, false, pins ), o, text );
    }
    function outline( b ) {
      var o = b.box;
      var lines = b.parts.filter( function ( p ) { return p.k==='text'; } );
      var name = b.name+( b.mod ? ' ('+b.mod+')' : '' );
      var got;
      if( b.kind==='inst' ) {
        // the names are the text of the block itself
        lines = lines.filter( function ( t ) { return t!==b.dom&&t.at===0; } );
        return [rounded( name, o, { lines: lines, at: 0, anchor: 't', ins: [lines[0].x-o.x, lines[0].y-o.y-ASCENT*lines[0].size, 0, 0] } )];
      }
      if( b.kind==='reg' ) {
        got = symbol( b, { lines: [lines[0]], at: 0, anchor: 't', ins: [lines[0].x-o.x, lines[0].y-o.y-ASCENT*lines[0].size, 0, 0] } );
      } else {
        got = symbol( b, { lines: lines, at: 1, anchor: 'ctr', ins: [0, 0, 0, 0] } );
      }
      b.ports.forEach( function ( p ) { site[p.id].id = got.id; } );
      return [got];
    }
    /** Marks and labels that lie on the block. */
    function extras( b ) {
      var out = [];
      b.parts.slice( 1 ).forEach( function ( p, i, list ) {
        if( p===b.bar ) {
          out.push( rounded( b.dom.s, p, null ) );
        } else if( p===b.chip ) {
          out.push( rounded( b.dom.s, p, { lines: [b.dom], at: 1, anchor: 'ctr', ins: [0, 0, 0, 0] } ) );
        } else if( p.k==='box' ) {
          out.push( rounded( list[i+1].s, p, { lines: [list[i+1]], at: 1, anchor: 'ctr', ins: [0, 0, 0, 0] } ) );
        } else if( p.k==='path' ) {
          out.push( drawn( 'clock', p ) );
        } else if( p.k==='text'&&p.at===2 ) {
          out.push( words( p.s, p ) );
        }
      } );
      return out;
    }
    /** The mark of a port and its name. */
    function ports( b ) {
      var out = [];
      b.ports.forEach( function ( p ) {
        var q = p.q;
        var mark;
        if( !p.parts.length ) {
          return;
        }
        mark = shape( p.label ? p.label.s : 'port', q.x, q.y, q.w, q.h, p.d==='io' ? preset( 'diamond' ) : preset( 'homePlate', [50000] ), p.parts[0], null, p.d!=='io'&&p.left ? ' flipH="1"' : '' );
        site[p.id] = { id: mark.id, left: p.left&&p.d!=='io' };
        out.push( mark );
        if( p.label ) {
          out.push( words( p.label.s, p.label ) );
        }
      } );
      return out;
    }

    // ---- wires ----
    /** Where a wire that runs in box is fixed: the shape and the number of
        its connection place (1 and 3 are left and right of a mark). */
    function hold( id, box ) {
      var p = s.at[id];
      var q = site[id];
      var right;
      if( q.b ) {
        return { id: q.id, idx: q.idx };
      }
      right = ( p.node===box )===( p.side==='W' );
      return { id: q.id, idx: right===q.left ? 1 : 3 };
    }
    /** A wire with up to four bends is a connector of Office. The places of
        its bends are shares of its width and its height; without one it gets
        a size that nobody can see. */
    function route( pts, tight ) {
      var a = pts[0];
      var b = pts[pts.length-1];
      var w = b[0]-a[0];
      var h = b[1]-a[1];
      var geom = '';
      if( pts.length===2 ) {
        h = 0;
        geom = preset( 'straightConnector1' );
      } else if( tight ) {
        // the end goes a little into the port, not away from it
        w = w||( b[0]<pts[pts.length-2][0] ? -0.25 : 0.25 );
        h = h||0.25;
      }
      if( pts.length===4 ) {
        geom = preset( 'bentConnector3', [1e5*( pts[1][0]-a[0] )/w] );
      } else if( pts.length===6 ) {
        geom = preset( 'bentConnector5', [1e5*( pts[1][0]-a[0] )/w, 1e5*( pts[2][1]-a[1] )/h, 1e5*( pts[3][0]-a[0] )/w] );
      }
      return geom ? frame( Math.min( a[0], a[0]+w ), Math.min( a[1], a[1]+h ), Math.abs( w ), Math.abs( h ), ( w<0 ? ' flipH="1"' : '' )+( h<0 ? ' flipV="1"' : '' ) )+geom : '';
    }
    function wire( w ) {
      var last = w.pts[w.pts.length-1];
      var tight = w.pts.length>2&&( w.pts[0][0]===last[0]||w.pts[0][1]===last[1] );
      var way = route( w.pts, tight );
      var name = w.label ? w.label.s : w.name;
      var line = drawn( name, w.line, next() );
      var cell = site[w.a].b||site[w.b].b;
      var most = Math.min( D.bends, cell ? D.atCells : 9, tight ? D.back : 9 );
      var fixed = way ? D.wire( line.id, name, way+lineOf( w.line, k ), hold( w.a, w.box ), hold( w.b, w.box ) ) : '';
      if( fixed&&w.pts.length-2<=most ) {
        line.xml = fixed;
      } else if( fixed&&D.two ) {
        line.xml = D.two( fixed, line.xml );
      }
      return line;
    }

    // ---- everything together ----
    function group( name, list, outer ) {
      var x = Math.min.apply( null, list.map( function ( o ) { return o.x; } ) );
      var y = Math.min.apply( null, list.map( function ( o ) { return o.y; } ) );
      var x1 = Math.max.apply( null, list.map( function ( o ) { return o.x1; } ) );
      var y1 = Math.max.apply( null, list.map( function ( o ) { return o.y1; } ) );
      var id = next();
      var off = 'x="'+X( x )+'" y="'+Y( y )+'"/>';
      var ext = 'cx="'+( X( x1 )-X( x ) )+'" cy="'+( Y( y1 )-Y( y ) )+'"/>';
      return { id: id, x: x, y: y, x1: x1, y1: y1, xml: D.group( id, name, '<a:xfrm><a:off '+off+'<a:ext '+ext+'<a:chOff '+off+'<a:chExt '+ext+'</a:xfrm>', list.map( function ( o ) { return o.xml; } ).join( '' ), outer ) };
    }
    /** What lies in an opened block: blocks, wires, dots and names of wires. */
    function contents( id ) {
      var out = ( kids[id]||[] ).map( function ( b ) { return block( b, false ); } );
      var list = wires[id]||[];
      list.forEach( function ( w ) { out.push( wire( w ) ); } );
      list.forEach( function ( w ) {
        w.dots.forEach( function ( d ) { out.push( shape( 'dot', d.x-d.r, d.y-d.r, 2*d.r, 2*d.r, preset( 'ellipse' ), { fill: d.fill, line: '' }, null ) ); } );
        if( w.label ) {
          out.push( words( w.label.s, w.label ) );
        }
      } );
      return out;
    }
    function own( b ) {
      return outline( b ).concat( extras( b ), ports( b ), ( arrows[b.id]||[] ).map( function ( a ) { return drawn( 'arrow', a.parts[0] ); } ) );
    }
    function block( b, outer ) {
      var list = own( b ).concat( contents( b.id ) );
      return list.length>1 ? group( b.name||'logic', list, outer ) : list[0];
    }

    sort( s.blocks.slice( 1 ), 'up', kids );
    sort( s.wires, 'box', wires );
    sort( s.arrows, 'node', arrows );
    return ( function () {
      var root = s.blocks[0];
      var list;
      if( one ) {
        list = [block( root, true )];
      } else {
        // the outermost block only as a frame, so that all others can be
        // chosen with one click
        list = [group( root.name, own( root ), true )].concat( contents( root.id ) );
      }
      return { xml: list.map( function ( o ) { return o.xml; } ).join( '' ), x: X( list[0].x ), y: Y( list[0].y ), w: X( list[0].x1 )-X( list[0].x ), h: Y( list[0].y1 )-Y( list[0].y ) };
    }() );
  }

  // ------------------------------------------------------------------------
  // pictures
  // ------------------------------------------------------------------------
  /** A picture: PNG for every program, and the SVG for those that know it. */
  function picture( ns, id, name, x, y, w, h, svg ) {
    return '<'+ns+':pic><'+ns+':nvPicPr><'+ns+':cNvPr id="'+id+'" name="'+esc( name )+'" descr="'+esc( name )+'"/><'+ns+':cNvPicPr><a:picLocks noChangeAspect="1"/></'+ns+':cNvPicPr>'+( ns==='p' ? '<p:nvPr/>' : '' )+'</'+ns+':nvPicPr>'
      +'<'+ns+':blipFill><a:blip '+R+' r:embed="rIdPng">'+( svg ? '<a:extLst><a:ext uri="{96DAC541-7B7A-43D3-8B79-37D633B846F1}"><asvg:svgBlip xmlns:asvg="http://schemas.microsoft.com/office/drawing/2016/SVG/main" r:embed="rIdSvg"/></a:ext></a:extLst>' : '' )+'</a:blip><a:stretch><a:fillRect/></a:stretch></'+ns+':blipFill>'
      +'<'+ns+':spPr><a:xfrm><a:off x="'+x+'" y="'+y+'"/><a:ext cx="'+w+'" cy="'+h+'"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></'+ns+':spPr></'+ns+':pic>';
  }

  // ------------------------------------------------------------------------
  // packages
  // ------------------------------------------------------------------------
  function rels( list ) {
    return HEAD+'<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'+list.map( function ( q ) {
      return '<Relationship Id="'+q[0]+'" Type="'+( q[1].indexOf( 'http' )===0 ? q[1] : REL+'/'+q[1] )+'" Target="'+q[2]+'"/>';
    } ).join( '' )+'</Relationships>';
  }

  function types( list ) {
    return HEAD+'<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Default Extension="png" ContentType="image/png"/><Default Extension="svg" ContentType="image/svg+xml"/>'
      +list.map( function ( q ) { return '<Override PartName="/'+q[0]+'" ContentType="application/vnd.openxmlformats-'+q[1]+'+xml"/>'; } ).join( '' )+'</Types>';
  }

  /** The parts that all three packages have. main: [name, type], app: program */
  function common( main, list, o, app ) {
    var time = ( o.time||new Date( 0 ) ).toISOString().replace( /\.\d+/, '' );
    var docs = [['docProps/core.xml', 'package.core-properties'], ['docProps/app.xml', 'officedocument.extended-properties']];
    return [
      { n: '[Content_Types].xml', d: types( [main].concat( list, docs ) ) }
     ,{ n: '_rels/.rels', d: rels( [['rId1', 'officeDocument', main[0]], ['rId2', 'http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties', 'docProps/core.xml'], ['rId3', 'extended-properties', 'docProps/app.xml']] ) }
     ,{ n: 'docProps/core.xml', d: HEAD+'<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"><dc:title>'+esc( o.title )+'</dc:title><dc:creator>'+esc( o.tool )+'</dc:creator><dcterms:created xsi:type="dcterms:W3CDTF">'+time+'</dcterms:created><dcterms:modified xsi:type="dcterms:W3CDTF">'+time+'</dcterms:modified></cp:coreProperties>' }
     ,{ n: 'docProps/app.xml', d: HEAD+'<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"><Application>'+app+'</Application></Properties>' }
    ];
  }

  function images( dir, o ) {
    return [{ n: dir+'/media/figure.png', d: o.png, plain: true }].concat( o.svg ? [{ n: dir+'/media/figure.svg', d: o.svg }] : [] );
  }

  function imageRels( o, up ) {
    return [['rIdPng', 'image', up+'media/figure.png']].concat( o.svg ? [['rIdSvg', 'image', up+'media/figure.svg']] : [] );
  }

  var THEME = HEAD+'<a:theme '+A+' name="rtlsch"><a:themeElements><a:clrScheme name="rtlsch"><a:dk1><a:srgbClr val="1B1D21"/></a:dk1><a:lt1><a:srgbClr val="FFFFFF"/></a:lt1><a:dk2><a:srgbClr val="5A606B"/></a:dk2><a:lt2><a:srgbClr val="EEF0F3"/></a:lt2>'
    +['1F5FD0', '12893B', 'D0312D', 'A21CAF', 'A16207', '0891B2'].map( function ( c, i ) { return '<a:accent'+( i+1 )+'><a:srgbClr val="'+c+'"/></a:accent'+( i+1 )+'>'; } ).join( '' )
    +'<a:hlink><a:srgbClr val="1F5FD0"/></a:hlink><a:folHlink><a:srgbClr val="7C3AED"/></a:folHlink></a:clrScheme><a:fontScheme name="rtlsch"><a:majorFont><a:latin typeface="Calibri"/><a:ea typeface=""/><a:cs typeface=""/></a:majorFont><a:minorFont><a:latin typeface="Calibri"/><a:ea typeface=""/><a:cs typeface=""/></a:minorFont></a:fontScheme><a:fmtScheme name="rtlsch"><a:fillStyleLst>'
    +'<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'.repeat( 3 )+'</a:fillStyleLst><a:lnStyleLst>'+[6350, 12700, 19050].map( function ( w ) { return '<a:ln w="'+w+'"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln>'; } ).join( '' )
    +'</a:lnStyleLst><a:effectStyleLst>'+'<a:effectStyle><a:effectLst/></a:effectStyle>'.repeat( 3 )+'</a:effectStyleLst><a:bgFillStyleLst>'+'<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'.repeat( 3 )+'</a:bgFillStyleLst></a:fmtScheme></a:themeElements></a:theme>';

  /** EMU per pixel, so that the scene fits on a slide of this size in mm; it
      becomes at most twice as large as it is. */
  function slideScale( s, size ) {
    var edge = 2*0.03*Math.min( size[0], size[1] );
    return Math.min( ( size[0]-edge )*MM/s.w, ( size[1]-edge )*MM/s.h, 2*PX );
  }

  /** The same for a page of Word. The height is a little less than the page
      has, or the line with the figure would not fit on it. */
  function pageScale( s, size ) {
    return Math.min( ( size[0]-2*EDGE )*MM/s.w, ( size[1]-2*EDGE-6 )*MM/s.h, PX );
  }

  // ---- PowerPoint ----
  /** o: { title, tool, time, size: [mm, mm] of the slide, kind: 'shapes' or
      'image', png, svg } */
  function pptx( s, o ) {
    var W = Math.round( o.size[0]*MM );
    var H = Math.round( o.size[1]*MM );
    var k = slideScale( s, o.size );
    var at = { k: k, x: Math.round( ( W-s.w*k )/2 ), y: Math.round( ( H-s.h*k )/2 ) };
    var image = o.kind==='image';
    // for LibreOffice, which gets lines instead
    var slide = Object.assign( plain( 'p', '<p:nvPr/>', 2, 0, 0 ), { two: function ( a, b ) { return either( 'a16', 'drawing/2014/main', a, b ); } } );
    var P = 'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"';
    var tree = '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>';
    var body = image ? picture( 'p', 2, o.title, at.x, at.y, Math.round( s.w*k ), Math.round( s.h*k ), o.svg ) : shapes( s, at, slide, false ).xml;
    var map = 'bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"';
    var type = 'officedocument.presentationml.';
    var files = common( ['ppt/presentation.xml', type+'presentation.main'], [['ppt/slides/slide1.xml', type+'slide'], ['ppt/slideLayouts/slideLayout1.xml', type+'slideLayout'], ['ppt/slideMasters/slideMaster1.xml', type+'slideMaster'], ['ppt/theme/theme1.xml', 'officedocument.theme']], o, 'Microsoft Office PowerPoint' );
    files.push(
      { n: 'ppt/presentation.xml', d: HEAD+'<p:presentation '+A+' '+R+' '+P+'><p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst><p:sldIdLst><p:sldId id="256" r:id="rId2"/></p:sldIdLst><p:sldSz cx="'+W+'" cy="'+H+'"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>' }
     ,{ n: 'ppt/_rels/presentation.xml.rels', d: rels( [['rId1', 'slideMaster', 'slideMasters/slideMaster1.xml'], ['rId2', 'slide', 'slides/slide1.xml'], ['rId3', 'theme', 'theme/theme1.xml']] ) }
     ,{ n: 'ppt/slides/slide1.xml', d: HEAD+'<p:sld '+A+' '+R+' '+P+'><p:cSld><p:spTree>'+tree+body+'</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>' }
     ,{ n: 'ppt/slides/_rels/slide1.xml.rels', d: rels( [['rId1', 'slideLayout', '../slideLayouts/slideLayout1.xml']].concat( image ? imageRels( o, '../' ) : [] ) ) }
     ,{ n: 'ppt/slideLayouts/slideLayout1.xml', d: HEAD+'<p:sldLayout '+A+' '+R+' '+P+' type="blank" preserve="1"><p:cSld name="Blank"><p:spTree>'+tree+'</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>' }
     ,{ n: 'ppt/slideLayouts/_rels/slideLayout1.xml.rels', d: rels( [['rId1', 'slideMaster', '../slideMasters/slideMaster1.xml']] ) }
     ,{ n: 'ppt/slideMasters/slideMaster1.xml', d: HEAD+'<p:sldMaster '+A+' '+R+' '+P+'><p:cSld><p:bg><p:bgPr><a:solidFill><a:schemeClr val="bg1"/></a:solidFill><a:effectLst/></p:bgPr></p:bg><p:spTree>'+tree+'</p:spTree></p:cSld><p:clrMap '+map+'/><p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst><p:txStyles><p:titleStyle/><p:bodyStyle/><p:otherStyle/></p:txStyles></p:sldMaster>' }
     ,{ n: 'ppt/slideMasters/_rels/slideMaster1.xml.rels', d: rels( [['rId1', 'slideLayout', '../slideLayouts/slideLayout1.xml'], ['rId2', 'theme', '../theme/theme1.xml']] ) }
     ,{ n: 'ppt/theme/theme1.xml', d: THEME }
    );
    return RZ.zip( files.concat( image ? images( 'ppt', o ) : [] ), o.time );
  }

  // ---- Excel ----
  /** The figure on a sheet, in its own size; it is printed on one page.
      Excel gets wires that are fixed to the ports, other programs lines. */
  function xlsx( s, o ) {
    var k = PX;
    var image = o.kind==='image';
    var W = Math.round( s.w*k );
    var H = Math.round( s.h*k );
    var X = 'xmlns:xdr="http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing"';
    var list = image ? [{ x: 0, y: 0, w: W, h: H }] : [4, 0].map( function ( bends ) { return shapes( s, { k: k, x: 0, y: 0 }, plain( 'xdr', '', bends, bends, bends ), true ); } );
    var body = image ? picture( 'xdr', 2, o.title, 0, 0, W, H, o.svg ) : either( 'xdr14', 'excel/2010/spreadsheetDrawing', list[0].xml, list[1].xml );
    var type = 'officedocument.spreadsheetml.';
    var S = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"';
    var name = o.title.replace( /[\[\]:*?\/\\']/g, '_' ).slice( 0, 31 );
    var files = common( ['xl/workbook.xml', type+'sheet.main'], [['xl/worksheets/sheet1.xml', type+'worksheet'], ['xl/styles.xml', type+'styles'], ['xl/theme/theme1.xml', 'officedocument.theme'], ['xl/drawings/drawing1.xml', 'officedocument.drawing']], o, 'Microsoft Excel' );
    files.push(
      { n: 'xl/workbook.xml', d: HEAD+'<workbook '+S+' '+R+'><sheets><sheet name="'+esc( name )+'" sheetId="1" r:id="rId1"/></sheets></workbook>' }
     ,{ n: 'xl/_rels/workbook.xml.rels', d: rels( [['rId1', 'worksheet', 'worksheets/sheet1.xml'], ['rId2', 'styles', 'styles.xml'], ['rId3', 'theme', 'theme/theme1.xml']] ) }
     ,{ n: 'xl/worksheets/sheet1.xml', d: HEAD+'<worksheet '+S+' '+R+'><sheetPr><pageSetUpPr fitToPage="1"/></sheetPr><sheetViews><sheetView showGridLines="0" workbookViewId="0"/></sheetViews><sheetFormatPr defaultRowHeight="15"/><sheetData/><pageMargins left="0.4" right="0.4" top="0.4" bottom="0.4" header="0.2" footer="0.2"/><pageSetup paperSize="'+( o.paper==='A3' ? 8 : 9 )+'" orientation="'+( s.w>=s.h ? 'landscape' : 'portrait' )+'" fitToWidth="1" fitToHeight="1"/><drawing r:id="rId1"/></worksheet>' }
     ,{ n: 'xl/worksheets/_rels/sheet1.xml.rels', d: rels( [['rId1', 'drawing', '../drawings/drawing1.xml']] ) }
     ,{ n: 'xl/styles.xml', d: HEAD+'<styleSheet '+S+'><fonts count="1"><font><sz val="11"/><name val="Calibri"/><family val="2"/></font></fonts><fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills><borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/></cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>' }
     ,{ n: 'xl/theme/theme1.xml', d: THEME }
     ,{ n: 'xl/drawings/drawing1.xml', d: HEAD+'<xdr:wsDr '+X+' '+A+'><xdr:oneCellAnchor><xdr:from><xdr:col>0</xdr:col><xdr:colOff>'+list[0].x+'</xdr:colOff><xdr:row>0</xdr:row><xdr:rowOff>'+list[0].y+'</xdr:rowOff></xdr:from><xdr:ext cx="'+list[0].w+'" cy="'+list[0].h+'"/>'+body+'<xdr:clientData/></xdr:oneCellAnchor></xdr:wsDr>' }
    );
    if( image ) {
      files.push( { n: 'xl/drawings/_rels/drawing1.xml.rels', d: rels( imageRels( o, '../' ) ) } );
    }
    return RZ.zip( files.concat( image ? images( 'xl', o ) : [] ), o.time );
  }

  // ---- Word ----
  /** o.size: paper in mm. The shapes lie in a drawing canvas, because Word
      keeps connectors at their shapes only there; other programs get the
      picture. */
  function docx( s, o ) {
    var tw = 1440/25.4;                 // twentieths of a point per mm
    var W = o.size[0];
    var H = o.size[1];
    var k = pageScale( s, o.size );
    var cx = Math.round( s.w*k );
    var cy = Math.round( s.h*k );
    var image = o.kind==='image';
    var word = 'http://schemas.microsoft.com/office/word/2010/wordprocessing';
    var draw = '<w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent cx="'+cx+'" cy="'+cy+'"/><wp:effectExtent l="0" t="0" r="0" b="0"/><wp:docPr id="1" name="'+esc( o.title )+'" descr="'+esc( o.title )+'"/><wp:cNvGraphicFramePr/><a:graphic '+A+'><a:graphicData uri="';
    var end = '</a:graphicData></a:graphic></wp:inline></w:drawing>';
    var body;
    var type = 'officedocument.wordprocessingml.';
    var files = common( ['word/document.xml', type+'document.main'], [['word/styles.xml', type+'styles'], ['word/settings.xml', type+'settings'], ['word/theme/theme1.xml', 'officedocument.theme']], o, 'Microsoft Office Word' );
    if( image ) {
      body = draw+'http://schemas.openxmlformats.org/drawingml/2006/picture">'+picture( 'pic', 2, o.title, 0, 0, cx, cy, o.svg )+end;
    } else {
      body = '<mc:AlternateContent><mc:Choice Requires="wpc">'+draw+word+'Canvas"><wpc:wpc><wpc:bg/><wpc:whole/>'+shapes( s, { k: k, x: 0, y: 0 }, WORD, true ).xml+'</wpc:wpc>'+end+'</mc:Choice><mc:Fallback>'
        +( o.png ? '<w:pict><v:shape id="figure" style="width:'+( cx/PT ).toFixed( 1 )+'pt;height:'+( cy/PT ).toFixed( 1 )+'pt"><v:imagedata r:id="rIdPng" o:title="'+esc( o.title )+'"/></v:shape></w:pict>' : '<w:t>この図の表示には Word 2010 以降が必要です</w:t>' )+'</mc:Fallback></mc:AlternateContent>';
    }
    files.push(
      { n: 'word/document.xml', d: HEAD+'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '+R+' xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture" xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006" xmlns:wpc="'+word+'Canvas" xmlns:wpg="'+word+'Group" xmlns:wps="'+word+'Shape" xmlns:v="urn:schemas-microsoft-com:vml" xmlns:o="urn:schemas-microsoft-com:office:office"><w:body><w:p><w:pPr><w:spacing w:before="0" w:after="0"/><w:jc w:val="center"/></w:pPr><w:r>'+body+'</w:r></w:p>'
        +'<w:sectPr><w:pgSz w:w="'+Math.round( W*tw )+'" w:h="'+Math.round( H*tw )+'"'+( W>H ? ' w:orient="landscape"' : '' )+'/><w:pgMar w:top="'+Math.round( EDGE*tw )+'" w:right="'+Math.round( EDGE*tw )+'" w:bottom="'+Math.round( EDGE*tw )+'" w:left="'+Math.round( EDGE*tw )+'" w:header="360" w:footer="360" w:gutter="0"/></w:sectPr></w:body></w:document>' }
     ,{ n: 'word/_rels/document.xml.rels', d: rels( [['rId1', 'styles', 'styles.xml'], ['rId2', 'settings', 'settings.xml'], ['rId3', 'theme', 'theme/theme1.xml']].concat( o.png ? imageRels( image ? o : { png: o.png }, '' ) : [] ) ) }
     ,{ n: 'word/styles.xml', d: HEAD+'<w:styles xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:asciiTheme="minorHAnsi" w:eastAsiaTheme="minorEastAsia" w:hAnsiTheme="minorHAnsi" w:cstheme="minorBidi"/><w:sz w:val="21"/><w:szCs w:val="21"/><w:lang w:val="en-US" w:eastAsia="ja-JP" w:bidi="ar-SA"/></w:rPr></w:rPrDefault><w:pPrDefault/></w:docDefaults><w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/><w:qFormat/></w:style></w:styles>' }
     ,{ n: 'word/settings.xml', d: HEAD+'<w:settings xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:compat><w:compatSetting w:name="compatibilityMode" w:uri="http://schemas.microsoft.com/office/word" w:val="15"/></w:compat></w:settings>' }
     ,{ n: 'word/theme/theme1.xml', d: THEME }
    );
    return RZ.zip( files.concat( o.png ? images( 'word', image ? o : { png: o.png } ) : [] ), o.time );
  }

  return { pptx: pptx, xlsx: xlsx, docx: docx, slideScale: slideScale, pageScale: pageScale };
}() );
if( typeof module!=='undefined' ) {
  module.exports = RO;
}
