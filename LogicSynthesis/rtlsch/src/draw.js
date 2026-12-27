/* rtlsch drawing.
   scene() lists everything that a figure shows, in the order in which it is
   drawn: blocks, wires, arrows and ports, each with its parts. Every picture,
   on the screen and in all file formats, is written from this list, so that
   they show the same. No DOM access here.

   Parts of a thing
     { k: 'box', x, y, w, h, r, fill, line, lw, dash, hatch }
     { k: 'path', pts: [[x, y], ...], shut, fill, line, lw, dash }
     { k: 'dot', x, y, r, fill }
     { k: 'text', x, y, s, size, bold, fill, at }
   y of a text is its base line. at: 0 the text begins at x, 1 it has its
   middle there, 2 it ends there. fill and line are '#rrggbb' or ''. */
var RD = ( function () {
  'use strict';

  var esc = RC.esc;
  var num = RC.num;
  var FONT = '\'JetBrains Mono\',Menlo,Consolas,\'DejaVu Sans Mono\',monospace';
  var INK = '#1b1d21';
  var SUB = '#5a606b';
  var DARK = '#8b929e';   // supply that is switched off
  var WHITE = '#ffffff';
  var COL = { clk: '#12893b', dat: '#1f5fd0', bus: '#1f5fd0', rst: '#1b1d21', sig: '#1b1d21', ctl: '#a21caf', pwr: '#d0312d', gnd: '#57606a', tlm: '#7c3aed', vif: '#b45309', han: '#6b7280' };
  // ground of a component by its origin, closed and open: written for this
  // project, UVM library, verification IP, and the interfaces between them and
  // the design. Light blue and light red are left to analogue and mixed blocks
  // own, uvm, vip, iface: parts of a testbench; the others: what the synthesis
  // makes of a module
  var GROUND = { cell: ['#dff1f5', '#f3fafb'], macro: ['#fbe4ec', '#fdf5f8'], out: ['#f3f4f6', '#fafbfc'], box: ['#dfe2e8', '#f3f4f6'], keep: ['#f4f3d9', '#fbfaf0'], own: ['#e9f6ea', '#f6fbf6'], uvm: ['#eceef2', '#f7f8fa'], vip: ['#fdf0d3', '#fffaef'], iface: ['#f1ebfd', '#faf8ff'] };
  // blocks without power: diagonal lines on a light ground
  var HATCH = { ground: '#eceef1', line: '#c3c8d0', step: 7, lw: 1.5, flat: '#e3e6ea' };

  function has( o, k ) {
    return Object.prototype.hasOwnProperty.call( o, k );
  }

  /** A colour of the view state, or the standard one when it is no colour. */
  function tone( col, std ) {
    if( /^#[0-9a-f]{6}$/i.test( col ) ) {
      return col.toLowerCase();
    }
    return /^#[0-9a-f]{3}$/i.test( col ) ? '#'+col.slice( 1 ).toLowerCase().replace( /./g, '$&$&' ) : std;
  }

  /** What is left of a colour when the paper shines through. */
  function pale( col, part ) {
    return '#'+[1, 3, 5].map( function ( i ) {
      var v = Math.round( 255-( 255-parseInt( col.slice( i, i+2 ), 16 ) )*part );
      return ( v<16 ? '0' : '' )+v.toString( 16 );
    } ).join( '' );
  }

  function wide( t ) {
    return RC.cols( t.s )*RC.WIDTH*t.size;
  }

  // ------------------------------------------------------------------------
  // the parts of the figure
  // ------------------------------------------------------------------------
  function text( x, y, s, size, fill, at, bold ) {
    return { k: 'text', x: x, y: y, s: s, size: size, bold: !!bold, fill: fill, at: at||0 };
  }

  function box( x, y, w, h, r, fill ) {
    return { k: 'box', x: x, y: y, w: w, h: h, r: r, fill: fill, line: '', lw: 0, dash: null, hatch: false };
  }

  function path( pts, fill, line, lw, shut ) {
    return { k: 'path', pts: pts, shut: !!shut, fill: fill, line: line, lw: lw, dash: null };
  }

  /** Standard colour of a port or a wire */
  function stdOf( x ) {
    return COL[x.vif ? 'vif' : x.cls];
  }

  function depthOf( V, n ) {
    var d = 0;
    while( n.parent ) {
      d += 1;
      n = V.nodes[n.parent];
    }
    return d;
  }

  /** The outline of a block: shape, colours and border. */
  function outline( V, n, g ) {
    var o = box( g.x, g.y, g.w, g.h, 0, WHITE );
    var off = n.pw==='off'||( n.kind==='psw'&&n.on==='off' );
    var part = !!n.u&&n.u.k!=='root'&&!n.bb; // of a testbench
    var d;
    o.line = INK;
    o.lw = n.bw||RC.borderOf( n );
    if( n.role ) {
      o.fill = GROUND[n.role.k][n.open&&!n.semi ? 1 : 0];
    } else if( part ) {
      o.fill = GROUND[n.u.k==='iface' ? 'iface' : n.u.o][n.open&&!n.semi ? 1 : 0];
    } else if( n.open&&!n.semi ) {
      o.fill = depthOf( V, n )%2 ? '#f6f7f9' : WHITE;
    } else if( n.bb ) {
      o.fill = '#dfe2e8';
    }
    if( n.kind==='comb' ) {
      o.r = 9;
    } else if( n.kind==='cloud' ) {
      Object.assign( o, { r: 13, fill: '#fbfbfc', line: '#7a808c', dash: [3, 2] } );
    } else if( n.kind==='iso'||n.kind==='ret' ) {
      Object.assign( o, { r: 4, fill: n.on===1 ? '#f3c6fb' : '#fdf6ff', line: COL.ctl } );
    } else if( n.kind==='psw' ) {
      Object.assign( o, { r: 4, fill: '#fff5f5', line: COL.pwr } );
    }
    if( n.role&&n.role.k==='out' ) {
      o.dash = [1.5, 3];
    } else if( n.unk ) {
      o.dash = [5, 3];
    } else if( n.u&&n.u.maybe ) {
      o.dash = [2, 3];
    }
    if( off ) {
      o.hatch = true;
      o.line = DARK;
    }
    // a thick border grows inwards, so that it meets neither wires nor marks
    d = RC.inset( n )/2;
    o.x += d;
    o.y += d;
    o.w -= 2*d;
    o.h -= 2*d;
    if( n.bw>2.4&&o.dash ) {
      o.dash = o.dash.map( function ( v ) { return v*n.bw/2.4; } );
    }
    return o;
  }

  /** Names and marks inside a block. */
  function insides( V, G, n, g, thing ) {
    var t = RC.title( n );
    var z = n.tz||1;
    var i = RC.inset( n );
    var ink = n.pw==='off'||( n.role&&n.role.k==='out' ) ? SUB : INK;
    var x = g.x+7+i;
    var y = g.y+RC.nameLine( n, 1 );
    var parts = thing.parts;
    var marked = !!n.tag&&( !n.bb||!!n.role );
    var dom;
    var at;
    var ck;
    if( n.kind==='inst' ) {
      dom = n.pd ? RC.domText( n ) : '';
      thing.name = n.name;
      thing.mod = t[1] ? t[1].slice( 0, t[1].length-dom.length ).trim() : '';
      if( n.pd ) {
        // the domain is a coloured edge and a label behind the module name
        at = x+( t[1].length-dom.length )*RC.WIDTH*10*z;
        thing.bar = box( g.x+0.6+i, g.y+0.6+i, g.w-1.2-2*i, 3.6, 0, tone( n.pdc, '#c3c8d0' ) );
        thing.chip = box( at-2.5, y-9*z, dom.length*RC.WIDTH*10*z+5, 12*z, 2, n.pw==='off' ? '#d5d9df' : tone( n.pdc, '#c3c8d0' ) );
        thing.dom = text( at, y, dom, 10*z, INK );
        parts.push( thing.bar, thing.chip );
      }
      parts.push( text( x, g.y+RC.nameLine( n, 0 )+( n.pd ? 1 : 0 ), t[0], 11*z, ink, 0, true ) );
      if( thing.mod ) {
        parts.push( text( x, y, thing.mod, 10*z, SUB ) );
      }
      if( n.pd ) {
        parts.push( thing.dom );
      }
      if( n.bb&&!n.role ) {
        parts.push( text( g.x+g.w-6-i, g.y+13+i, 'BB', 10, SUB, 2 ) );
      } else if( n.id!==V.root&&n.can ) {
        // only on the screen: the button that opens and closes the block
        thing.toggle = { x: g.x+g.w-20-i, y: g.y+5+i, open: !!n.open&&!n.semi };
      }
      if( marked ) {
        parts.push( text( g.x+g.w-6-i-( thing.toggle ? 19 : 0 ), g.y+14.5+i, n.tag, 9, { error: '#b42318', warn: '#b45309' }[n.flag]||SUB, 2, true ) );
      }
      return;
    }
    thing.name = t.join( ' ' );
    if( n.kind==='reg' ) {
      parts.push( text( g.x+10+i, g.y+RC.nameLine( n, 0 ), t[0], 11*z, ink, 0, true ) );
      // the clock mark sits on the clock pin
      ck = G.p[n.id+'|ck'];
      if( ck ) {
        at = ck.y+ck.h/2;
        parts.push( path( [[g.x+i, at-4], [g.x+i+7, at], [g.x+i, at+4]], '', COL.clk, 1 ) );
      }
      if( n.ret ) {
        // retained while the power is off
        parts.push( box( g.x+g.w-13, g.y-5, 17, 11, 2, COL.ctl ), text( g.x+g.w-4.5, g.y+3.5, 'RET', 8, WHITE, 1 ) );
      }
      return;
    }
    t.forEach( function ( s, k ) {
      var small = k>0||n.kind==='comb'||n.kind==='cloud';
      parts.push( text( g.x+g.w/2, g.y+g.h/2+( 4+( k-( t.length-1 )/2 )*11 )*z, s, ( small ? 10 : 11 )*z, small ? SUB : ink, 1, !small ) );
    } );
  }

  function pointsLeft( p, g ) {
    return ( p.d==='i' )!==( g.side==='W' );
  }

  /** A mark points into the block for an input, out of it for an output. */
  function markOf( p, g ) {
    var a = g.x;
    var b = g.x+g.w/2;
    var c = g.x+g.w;
    var t = g.y;
    var m = g.y+g.h/2;
    var u = g.y+g.h;
    if( p.d==='io' ) {
      return [[a, m], [b, t], [c, m], [b, u]];
    }
    return pointsLeft( p, g ) ? [[c, t], [b, t], [a, m], [b, u], [c, u]] : [[a, t], [b, t], [c, m], [b, u], [a, u]];
  }

  function portThing( V, p, q ) {
    var n = V.nodes[p.node];
    var west = q.side==='W';
    var col = p.pw==='off' ? DARK : tone( p.col, stdOf( p ) );
    var ink = p.cls==='clk' ? col : INK;
    var z = p.z||1;
    var y = q.y+q.h/2;
    // wires of the block around it end at the outer side of the mark, those of
    // an opened block at its inner side
    var out = {
      t: 'port', id: p.id, node: p.node, kind: p.kind, d: p.d, side: q.side, left: pointsLeft( p, q ), open: !!n.open, nc: !!p.nc
     ,outer: west ? q.x : q.x+q.w, inner: west ? q.x+q.w : q.x, y: y, q: q, parts: [], label: null
    };
    var dx = 3+RC.inset( n );
    if( p.kind==='pin' ) {
      return out;
    }
    // ports without a connection step back
    out.parts.push( path( markOf( p, q ), p.nc ? WHITE : col, p.nc ? pale( col, 0.45 ) : col, 1, true ) );
    if( p.text ) {
      out.label = text( west ? out.inner+dx : out.inner-dx, y+( n.open ? -RC.lift( z ) : 3.5*z ), p.text, 10*z, p.nc ? pale( ink, 0.45 ) : ink, west ? 0 : 2 );
      out.parts.push( out.label );
    }
    return out;
  }

  /** Names of supplies at their source. They depend on the power state, while
      the place of the text does not. */
  function supplies( V ) {
    var out = {};
    V.edges.forEach( function ( e ) {
      if( e.label&&e.room ) {
        out[e.a] = e.label;
      }
    } );
    return out;
  }

  /** Thick for interfaces and supplies, dashed when the timing is not checked
      or when there is no power. */
  function widthOf( e ) {
    if( e.on===1 ) {
      return 2.4;
    }
    if( e.upf==='pwr' ) {
      return 2.6;
    }
    return e.cls==='bus' ? 3 : ( e.cls==='tlm' ? 1.6 : 1.2 );
  }

  function wireThing( e, g, name ) {
    var col = e.pw==='off' ? DARK : tone( e.col, stdOf( e ) );
    var z = e.z||1;
    var nets = Object.keys( e.nets );
    var out = { t: 'wire', id: e.id, a: e.a, b: e.b, box: e.box, bus: e.cls==='bus', col: col, pts: g.pts[0], parts: [], dots: [], label: null };
    var line = path( out.pts, '', col, widthOf( e ) );
    line.dash = e.pw==='off' ? [3, 4] : ( e.cut ? [7, 4] : ( e.cls==='han' ? [5, 3] : ( e.guess ? [8, 5] : null ) ) );
    out.name = ( nets[0]||'wire' )+( nets.length>1 ? ' +'+( nets.length-1 ) : '' );
    out.line = line;
    out.parts.push( line );
    out.dots = g.dots.map( function ( q ) { return { k: 'dot', x: q[0], y: q[1], r: e.cls==='bus' ? 4 : ( e.upf==='pwr' ? 3.6 : 2.6 ), fill: col }; } );
    out.parts = out.parts.concat( out.dots );
    g.lab.forEach( function ( l ) {
      out.label = text( l.x+3, l.y+l.h-RC.lift( z ), name||l.t, 9*z, col );
      out.parts.push( out.label );
    } );
    return out;
  }

  /** Inputs of logic symbols have no mark and no name, but a small arrow. */
  function arrowThings( V, G ) {
    var seen = {};
    var out = [];
    V.edges.forEach( function ( e ) {
      var p = V.ports[e.b];
      var g = G.p[e.b];
      var k = p.kind==='pin' ? V.nodes[p.node].kind : '';
      var logic = k!==''&&k!=='reg';
      var big = e.cls==='bus'||e.upf==='pwr';
      var arrow = logic&&g&&!seen[e.b];
      var x;
      var y;
      var w;
      var h;
      if( !arrow ) {
        return;
      }
      seen[e.b] = 1;
      x = g.x+( g.side==='W' ? g.w : 0 );
      y = g.y+g.h/2;
      w = ( g.side==='W' ? -1 : 1 )*( big ? 9 : 6 );
      h = big ? 5 : 3;
      out.push( { t: 'arrow', id: 'a:'+e.b, node: p.node, port: e.b, right: w<0, parts: [path( [[x, y], [x+w, y-h], [x+w, y+h]], e.pw==='off' ? DARK : tone( e.col, stdOf( e ) ), '', 0, true )] } );
    } );
    return out;
  }

  /** Everything in the figure. list has all things in their drawing order. */
  function scene( V, G ) {
    var said = supplies( V );
    var out = { w: Math.ceil( G.w ), h: Math.ceil( G.h ), root: V.root, name: V.nodes[V.root].mod, hatch: false, blocks: [], wires: [], arrows: arrowThings( V, G ), ports: [], list: [], at: {} };
    V.order.forEach( function ( id ) {
      var n = V.nodes[id];
      var g = G.n[id];
      var b = { t: 'block', id: id, up: n.parent||'', kind: n.kind, open: !!n.open, bb: !!n.bb, dark: n.pw==='off', name: '', mod: '', g: g, box: outline( V, n, g ), parts: [], z: n.tz||1, inset: RC.inset( n ), ports: [] };
      b.parts.push( b.box );
      insides( V, G, n, g, b );
      out.hatch = out.hatch||b.box.hatch;
      out.blocks.push( b );
      n.ports.forEach( function ( pid ) {
        var p = portThing( V, V.ports[pid], G.p[pid] );
        b.ports.push( p );
        out.ports.push( p );
        out.at[pid] = p;
      } );
    } );
    V.edges.forEach( function ( e ) {
      if( G.e[e.id] ) {
        out.wires.push( wireThing( e, G.e[e.id], said[e.a] ) );
      }
    } );
    // wires of one port have the way to their first branch in common, where the
    // thick one with its colour must not lie under the others
    out.wires.sort( function ( p, q ) { return p.line.lw-q.line.lw; } );
    out.list = out.blocks.concat( out.wires, out.arrows, out.ports.filter( function ( p ) { return p.parts.length>0; } ) );
    return out;
  }

  // ------------------------------------------------------------------------
  // SVG
  // ------------------------------------------------------------------------
  function strokes( p ) {
    if( !p.line ) {
      return '';
    }
    return ' stroke-width="'+num( p.lw )+'"'+( p.dash ? ' stroke-dasharray="'+p.dash.map( num ).join( ' ' )+'"' : '' )+' stroke="'+p.line+'"';
  }

  function points( pts, shut ) {
    return 'M'+pts.map( function ( q ) { return num( q[0] )+','+num( q[1] ); } ).join( 'L' )+( shut ? 'z' : '' );
  }

  function svgPart( p, cl ) {
    var c = cl ? ' class="'+cl+'"' : '';
    if( p.k==='box' ) {
      return '<rect'+c+' x="'+num( p.x )+'" y="'+num( p.y )+'" width="'+num( p.w )+'" height="'+num( p.h )+'"'+( p.r ? ' rx="'+p.r+'"' : '' )+' fill="'+( p.hatch ? 'url(#hatch)' : p.fill )+'"'+strokes( p )+'/>';
    }
    if( p.k==='path' ) {
      return '<path'+c+' d="'+points( p.pts, p.shut )+'" fill="'+( p.fill||'none' )+'"'+strokes( p )+'/>';
    }
    if( p.k==='dot' ) {
      return '<circle cx="'+num( p.x )+'" cy="'+num( p.y )+'" r="'+p.r+'" fill="'+p.fill+'"/>';
    }
    return '<text x="'+num( p.x )+'" y="'+num( p.y )+'" font-size="'+Math.round( p.size*100 )/100+'"'+( p.bold ? ' font-weight="700"' : '' )+( p.at ? ' text-anchor="'+( p.at===1 ? 'middle' : 'end' )+'"' : '' )+' fill="'+p.fill+'">'+esc( p.s )+'</text>';
  }

  function hatchDef() {
    var s = HATCH.step;
    return '<defs><pattern id="hatch" width="'+s+'" height="'+s+'" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="'+s+'" height="'+s+'" fill="'+HATCH.ground+'"/><rect width="'+HATCH.lw+'" height="'+s+'" fill="'+HATCH.line+'"/></pattern></defs>';
  }

  /** SVG of a thing. live: with all that the page needs to work with it */
  function svgThing( o, live ) {
    var b;
    var d;
    var w;
    if( o.t==='block' ) {
      b = o.kind==='cloud' ? 'cloud' : 'box';
      d = o.toggle;
      return '<g class="nd'+( o.dark ? ' dark' : '' )+'"'+( live ? ' data-n="'+esc( o.id )+'"' : '' )+'>'+o.parts.map( function ( p, i ) { return svgPart( p, i ? '' : b+( p.lw>=2.6 ? ' thick' : '' ) ); } ).join( '' )
        +( live&&d ? '<g class="tg" data-tg="'+esc( o.id )+'"><rect x="'+num( d.x )+'" y="'+num( d.y )+'" width="14" height="14" fill="#fff" stroke="'+SUB+'"/><path d="M'+num( d.x+3 )+','+num( d.y+7 )+'h8'+( d.open ? '' : 'm-4,-4v8' )+'" stroke="'+INK+'" fill="none"/></g>' : '' )+'</g>';
    }
    if( o.t==='wire' ) {
      return '<g class="ed"'+( live ? ' data-e="'+o.id+'"' : '' )+'>'+( live ? '<path class="hit" d="'+points( o.pts )+'"/>' : '' )+o.parts.map( function ( p, i ) { return svgPart( p, i ? '' : 'w'+( o.bus ? ' bus' : '' ) ); } ).join( '' )+'</g>';
    }
    if( o.t==='arrow' ) {
      return svgPart( o.parts[0], 'ar' );
    }
    // a little more than the mark and its text can be clicked
    w = o.label ? wide( o.label ) : 0;
    d = Math.max( 16, o.label ? 1.2*o.label.size+4 : 0 );
    return '<g class="pt"'+( live ? ' data-p="'+esc( o.id )+'"' : '' )+'>'+o.parts.map( function ( p ) { return svgPart( p, '' ); } ).join( '' )
      +( live ? '<rect x="'+num( o.side==='W' ? o.q.x-6 : o.q.x-6-w )+'" y="'+num( o.y-d/2 )+'" width="'+num( w+20 )+'" height="'+num( d )+'" fill="transparent"/>' : '' )+'</g>';
  }

  /** The figure on the screen: a: blocks, b: wires, c: ports */
  function svgBody( V, G ) {
    var s = scene( V, G );
    function all( list ) {
      return list.map( function ( o ) { return svgThing( o, true ); } ).join( '' );
    }
    return { a: ( s.hatch ? hatchDef() : '' )+all( s.blocks ), b: all( s.wires )+all( s.arrows ), c: all( s.ports.filter( function ( p ) { return p.parts.length>0; } ) ) };
  }

  /** A file with the figure. opt: { mm: [width, height] of the paper,
      px: [width, height] in pixels, clear: no white ground } */
  function svgFile( V, G, opt ) {
    var s = scene( V, G );
    var size = [s.w, s.h];
    if( opt&&opt.px ) {
      size = opt.px;
    } else if( opt&&opt.mm ) {
      size = opt.mm.map( function ( v ) { return v+'mm'; } );
    }
    return '<svg xmlns="http://www.w3.org/2000/svg" width="'+size[0]+'" height="'+size[1]+'" viewBox="0 0 '+s.w+' '+s.h+'">'+( s.hatch ? hatchDef() : '' )
      +( opt&&opt.clear ? '' : '<rect width="'+s.w+'" height="'+s.h+'" fill="#fff"/>' )+'<g class="rs" font-family="'+FONT+'">'+s.list.map( function ( o ) { return svgThing( o, false ); } ).join( '' )+'</g></svg>';
  }

  return {
    scene: scene, wide: wide, svgBody: svgBody, svgFile: svgFile, has: has
   ,FONT: FONT, COL: COL, GROUND: GROUND, stdOf: stdOf, INK: INK, SUB: SUB, DARK: DARK, HATCH: HATCH
  };
}() );
if( typeof module!=='undefined' ) {
  module.exports = RD;
}
