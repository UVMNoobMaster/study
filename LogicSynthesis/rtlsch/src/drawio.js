/* rtlsch draw.io writer.
   Blocks contain their ports, names and inner blocks, and every wire hangs at
   its two ports: when a block is moved in draw.io, all of this follows. */
var RB = ( function () {
  'use strict';

  var esc = RC.esc;
  var num = RC.num;
  var FACE = 'fontFamily=Courier New;';
  var WIDTH = 0.6;    // width of a character of that font
  var AIR = 3.5;      // what draw.io leaves between a text and its edge

  /** s: a scene of draw.js. opt.page: one page that has the size of the figure */
  function file( s, opt ) {
    var out = [];
    var block = {};
    var port = {};
    var count = 1;

    /** Line breaks in a value must not be lost when the file is read. */
    function say( t ) {
      return esc( t ).replace( /\n/g, '&#10;' );
    }
    function cell( value, style, up, x, y, w, h ) {
      var id = 'c'+count;
      var o = up ? block[up] : null;
      count += 1;
      out.push( '<mxCell id="'+id+'" value="'+say( value )+'" style="'+style+'" vertex="1" parent="'+( o ? o.id : '1' )+'"><mxGeometry x="'+num( x-( o ? o.x : 0 ) )+'" y="'+num( y-( o ? o.y : 0 ) )+'" width="'+num( w )+'" height="'+num( h )+'" as="geometry"/></mxCell>' );
      return id;
    }
    function paint( p ) {
      var dash = p.dash ? 'dashed=1;fixDash=1;dashPattern='+p.dash.join( ' ' )+';' : '';
      return 'fillColor='+( p.hatch ? RD.HATCH.flat : p.fill||'none' )+';strokeColor='+( p.line||'none' )+';'+( p.line ? 'strokeWidth='+num( p.lw )+';' : '' )+dash;
    }
    function type( t, size ) {
      return FACE+'fontSize='+num( size||t.size )+';fontColor='+t.fill+';'+( t.bold ? 'fontStyle=1;' : '' );
    }
    /** Where the base line of a text comes to lie: below the upper edge, above
        the lower edge, or beside the middle. draw.io takes whole numbers. */
    function below( edge, base, size ) {
      return 'verticalAlign=top;spacingTop='+Math.round( base-edge-size-AIR )+';';
    }
    function above( edge, base ) {
      return 'verticalAlign=bottom;spacingBottom='+Math.round( edge-base-AIR )+';';
    }
    function beside( middle, base, size ) {
      var off = Math.round( 2*( middle+size/2-1.5-base ) );
      return 'verticalAlign=middle;'+( off ? 'spacingBottom='+off+';' : '' );
    }

    function addBlock( b ) {
      var o = b.box;
      var texts = b.parts.filter( function ( p ) { return p.k==='text'; } );
      var name = b.name;
      var style = 'whiteSpace=nowrap;html=0;spacing=0;container=1;collapsible=0;recursiveResize=0;'+( o.r ? 'rounded=1;absoluteArcSize=1;arcSize='+2*o.r+';' : 'rounded=0;' )+paint( o );
      var size;
      var right;
      if( b.kind==='inst'||b.kind==='reg' ) {
        // name and module on one line, small enough for the block
        name += b.mod ? ' : '+b.mod : '';
        right = texts.reduce( function ( w, t ) { return t.at===2 ? w+RD.wide( t )+2 : w; }, b.badge ? b.badge.w+4 : 0 );
        size = Math.max( 4, Math.min( texts[0].size, ( o.w-12-right )/( WIDTH*RC.cols( name ) ) ) );
        style += 'align=left;spacingLeft='+Math.round( texts[0].x-o.x )+';'+below( o.y, texts[0].y, size )+type( texts[0], size );
      } else {
        // the lines of a symbol stand in its middle
        name = texts.map( function ( t ) { return t.s; } ).join( '\n' );
        style += 'align=center;verticalAlign=middle;'+type( texts[0], Math.min.apply( null, texts.map( function ( t ) { return t.size; } ) )-1 );
      }
      block[b.id] = { id: cell( name, style, b.up, o.x, o.y, o.w, o.h ), x: o.x, y: o.y, w: o.w, h: o.h };
      if( b.dom ) {
        cell( '', 'html=0;connectable=0;'+paint( b.bar ), b.id, b.bar.x, b.bar.y, b.bar.w, b.bar.h );
        cell( b.dom.s, 'rounded=1;absoluteArcSize=1;arcSize=4;html=0;connectable=0;whiteSpace=nowrap;spacing=0;align=center;verticalAlign=middle;'+type( b.dom )+paint( b.chip ), b.id, o.x+7+b.inset, b.chip.y, b.chip.w, b.chip.h );
      }
      if( b.badge ) {
        cell( b.mark.s, 'rounded=1;absoluteArcSize=1;arcSize=4;html=0;connectable=0;whiteSpace=nowrap;spacing=0;align=center;verticalAlign=middle;'+type( b.mark )+paint( b.badge ), b.id, b.badge.x, b.badge.y, b.badge.w, b.badge.h );
      }
      if( b.kind==='inst' ) {
        texts.filter( function ( t ) { return t.at===2; } ).forEach( function ( t ) {
          var w = Math.max( 20, Math.ceil( RD.wide( t ) )+4 );
          cell( t.s, 'text;html=0;connectable=0;spacing=0;align=right;'+beside( t.y-3, t.y, t.size )+type( t ), b.id, t.x-w, t.y-9, w, 12 );
        } );
      }
      if( b.kind==='reg' ) {
        b.parts.slice( 2 ).forEach( function ( p, i, list ) {
          if( p.k==='path' ) {
            cell( '', 'triangle;html=0;connectable=0;'+paint( p ), b.id, p.pts[0][0], p.pts[0][1], 7, 8 );
          } else if( p.k==='box' ) {
            cell( list[i+1].s, 'rounded=1;absoluteArcSize=1;arcSize=4;html=0;connectable=0;spacing=0;align=center;verticalAlign=middle;'+type( list[i+1] )+paint( p ), b.id, p.x, p.y, p.w, p.h );
          }
        } );
      }
    }

    /** The name of a port is the label of its mark. */
    function addPort( p ) {
      var t = p.label;
      var west = p.side==='W';
      var mark = p.parts[0];
      var style = ( p.d==='io' ? 'rhombus;' : 'triangle;'+( p.left ? 'direction=west;' : '' ) )+'html=0;whiteSpace=nowrap;spacing=0;'+paint( mark );
      var gap;
      if( t ) {
        gap = Math.round( Math.abs( t.x-p.inner ) );
        style += 'labelPosition='+( west ? 'right' : 'left' )+';align='+( west ? 'left' : 'right' )+';spacing'+( west ? 'Left' : 'Right' )+'='+gap+';verticalLabelPosition=middle;'+( p.open ? above( p.q.y+p.q.h, t.y ) : beside( p.y, t.y, t.size ) )+type( t );
      }
      port[p.id] = cell( t ? t.s : '', style, p.node, p.q.x, p.q.y, p.q.w, p.q.h );
    }

    /** Where a wire of an opened block meets a port: the cell and the place on
        it, in the directions of the shape itself. */
    function end( id, box, which ) {
      var p = s.at[id];
      var o = block[p.node];
      var x = p.node===box ? p.inner : p.outer;
      var fx;
      if( !port[id] ) {
        return { cell: o.id, style: which+'X='+( p.side==='W' ? 0 : 1 )+';'+which+'Y='+num4( ( p.y-o.y )/o.h )+';'+which+'Dx=0;'+which+'Dy=0;'+which+'Perimeter=0;' };
      }
      fx = ( x-p.q.x )/p.q.w;
      fx = p.left&&p.d!=='io' ? 1-fx : fx;
      return { cell: port[id], style: which+'X='+num4( fx )+';'+which+'Y=0.5;'+which+'Dx=0;'+which+'Dy=0;'+which+'Perimeter=0;' };
    }
    function num4( v ) {
      return Math.round( v*1e4 )/1e4;
    }

    function addWire( w ) {
      var o = block[w.box];
      var a = end( w.a, w.box, 'exit' );
      var b = end( w.b, w.box, 'entry' );
      var t = w.label;
      var first = w.pts[0];
      var last = w.pts[w.pts.length-1];
      var middle = w.pts.slice( 1, -1 );
      var id = 'c'+count;
      count += 1;
      if( !middle.length ) {
        // a point on a straight wire keeps draw.io from looking for a way
        middle = [[( first[0]+last[0] )/2, first[1]]];
      }
      function point( q, as ) {
        return '<mxPoint x="'+num( q[0]-o.x )+'" y="'+num( q[1]-o.y )+'"'+( as ? ' as="'+as+'"' : '' )+'/>';
      }
      out.push( '<mxCell id="'+id+'" value="" style="edgeStyle=orthogonalEdgeStyle;rounded=0;html=0;startArrow=none;endArrow=none;'+a.style+b.style+'strokeColor='+w.col+';strokeWidth='+num( w.line.lw )+';'+( w.line.dash ? 'dashed=1;fixDash=1;dashPattern='+w.line.dash.join( ' ' )+';' : '' )+'" edge="1" parent="'+o.id+'" source="'+a.cell+'" target="'+b.cell+'"><mxGeometry relative="1" as="geometry">'
       +point( first, 'sourcePoint' )+point( last, 'targetPoint' )+'<Array as="points">'+middle.map( function ( q ) { return point( q, '' ); } ).join( '' )+'</Array></mxGeometry></mxCell>' );
      if( t ) {
        // fixed to the beginning of the wire
        out.push( '<mxCell id="c'+count+'" value="'+say( t.s )+'" style="edgeLabel;html=0;resizable=0;connectable=0;labelBackgroundColor=none;spacing=0;align=left;verticalAlign=bottom;'+type( t )+'" vertex="1" parent="'+id+'"><mxGeometry x="-1" relative="1" as="geometry"><mxPoint x="'+num( t.x-first[0] )+'" y="'+num( t.y+AIR-first[1] )+'" as="offset"/></mxGeometry></mxCell>' );
        count += 1;
      }
    }

    s.blocks.forEach( addBlock );
    s.ports.forEach( function ( p ) {
      if( p.parts.length ) {
        addPort( p );
      }
    } );
    s.arrows.forEach( function ( a ) {
      var q = a.parts[0].pts;
      var x = Math.min( q[0][0], q[1][0] );
      cell( '', 'triangle;'+( a.right ? '' : 'direction=west;' )+'html=0;connectable=0;'+paint( a.parts[0] ), a.node, x, q[1][1], Math.abs( q[0][0]-q[1][0] ), q[2][1]-q[1][1] );
    } );
    s.wires.forEach( addWire );
    s.wires.forEach( function ( w ) {
      w.dots.forEach( function ( d ) { cell( '', 'ellipse;html=0;connectable=0;'+paint( { fill: d.fill, line: '' } ), w.box, d.x-d.r, d.y-d.r, 2*d.r, 2*d.r ); } );
    } );
    return '<mxfile host="rtlsch"><diagram name="'+esc( s.name )+'"><mxGraphModel dx="800" dy="600" grid="0" gridSize="8" guides="1" connect="1" arrows="1" '+( opt&&opt.page ? 'page="1" pageScale="1" pageWidth="'+s.w+'" pageHeight="'+s.h+'"' : 'page="0"' )+' background="#ffffff"><root><mxCell id="0"/><mxCell id="1" parent="0"/>'+out.join( '' )+'</root></mxGraphModel></diagram></mxfile>';
  }

  /** An SVG picture that draw.io can open: it carries the diagram with it. */
  function picture( s, svg ) {
    return svg.replace( '<svg ', '<svg content="'+esc( file( s, { page: false } ) )+'" ' );
  }

  return { file: file, picture: picture };
}() );
if( typeof module!=='undefined' ) {
  module.exports = RB;
}
