/* Rules that every drawn figure must obey. Used by the tests only.
   check( view, geometry, strict, held ) returns a list of violations (empty =
   fine). strict: all inputs are left and all outputs right, as the user may ask
   for. held: things were fitted into a figure that must not move, where the
   text of a wire may be missing when there is no room for it. */
'use strict';

var TEXT = 6.05;

module.exports = function check( V, G, strict, held ) {
  var out = [];
  var kids = {};
  var lines = {};
  var texts = {};

  function bad( rule, detail ) {
    out.push( rule+': '+detail );
  }
  function meet( a, b, gap ) {
    var x = a.x<b.x+b.w+gap&&b.x<a.x+a.w+gap;
    var y = a.y<b.y+b.h+gap&&b.y<a.y+a.h+gap;
    return x&&y;
  }

  // 1. nothing is left out
  V.order.forEach( function ( id ) {
    if( !G.n[id] ) {
      bad( 'block missing', id );
    }
    V.nodes[id].ports.forEach( function ( p ) {
      if( !G.p[p] ) {
        bad( 'port missing', p );
      }
    } );
  } );
  V.edges.forEach( function ( e ) {
    var g = G.e[e.id];
    var line = !!g&&g.pts.length>0&&g.pts[0].length>1;
    var text = line&&( !e.label||( g.lab.length ? g.lab[0].t===e.label : !!held ) );
    if( !line ) {
      bad( 'wire missing', e.a+' > '+e.b );
    } else if( !text ) {
      bad( 'text missing', e.label );
    }
  } );
  if( out.length ) {
    return out;
  }

  // 2. blocks lie inside their parent and beside each other
  V.order.forEach( function ( id ) {
    var up = V.nodes[id].parent;
    var g = G.n[id];
    var p = G.n[up];
    var inX;
    var inY;
    if( !up ) {
      return;
    }
    inX = g.x>=p.x+4&&g.x+g.w<=p.x+p.w-4;
    inY = g.y>=p.y+20&&g.y+g.h<=p.y+p.h-4;
    if( !inX||!inY ) {
      bad( 'block leaves its parent', id );
    }
    kids[up] = kids[up]||[];
    kids[up].forEach( function ( q ) {
      if( meet( G.n[q], g, 4 ) ) {
        bad( 'blocks overlap', id+' / '+q );
      }
    } );
    kids[up].push( id );
  } );

  // 3. ports sit on the edge of their block; at the outermost block and at
  // flip-flops inputs are always left and outputs right
  V.order.forEach( function ( id ) {
    var g = G.n[id];
    var seen = { W: [], E: [] };
    var fixed = strict||id===V.root||V.nodes[id].kind==='reg';
    V.nodes[id].ports.forEach( function ( p ) {
      var q = G.p[p];
      var mid = q.y+q.h/2;
      var x = q.side==='W' ? q.x+q.w-g.x : q.x-g.x-g.w;
      var edge = Math.abs( x )<=0.6&&mid>=g.y+4&&mid<=g.y+g.h-4;
      if( !edge ) {
        bad( 'port not on the edge', p );
      }
      if( fixed&&( V.ports[p].d==='i' )!==( q.side==='W' ) ) {
        bad( 'port on the wrong side', p );
      }
      if( seen[q.side].some( function ( y ) { return Math.abs( y-mid )<7.9; } ) ) {
        bad( 'ports too close', p );
      }
      seen[q.side].push( mid );
    } );
  } );

  // 4. wires are orthogonal, start and end at their ports, keep off blocks
  function atPort( pid, box, pt ) {
    var q = G.p[pid];
    var own = V.ports[pid].node===box;
    var x = ( q.side==='W' )===own ? q.x+q.w : q.x;
    return Math.abs( pt[0]-x )<0.6&&Math.abs( pt[1]-q.y-q.h/2 )<0.6;
  }
  V.edges.forEach( function ( e ) {
    var pts = G.e[e.id].pts[0];
    var box = G.n[e.box];
    var i;
    var s;
    var d;
    var inX;
    var inY;
    if( !atPort( e.a, e.box, pts[0] )||!atPort( e.b, e.box, pts[pts.length-1] ) ) {
      bad( 'wire does not reach its port', e.a+' > '+e.b );
    }
    for( i=1; i<pts.length; i++ ) {
      s = {
        e: e, flat: pts[i-1][1]===pts[i][1]
       ,x: Math.min( pts[i-1][0], pts[i][0] ), y: Math.min( pts[i-1][1], pts[i][1] )
       ,w: Math.abs( pts[i-1][0]-pts[i][0] ), h: Math.abs( pts[i-1][1]-pts[i][1] )
      };
      if( ( s.w===0 )===( s.h===0 ) ) {
        bad( 'wire is not orthogonal', e.id );
      }
      inX = s.x>=box.x-0.6&&s.x+s.w<=box.x+box.w+0.6;
      inY = s.y>=box.y&&s.y+s.h<=box.y+box.h;
      if( !inX||!inY ) {
        bad( 'wire leaves its block', e.id );
      }
      // a border that is drawn thicker takes its room inside the block
      d = Math.max( 0, ( V.nodes[e.box].bw||0 )-0.6 )+2;
      inX = s.flat||( s.x>=box.x+d&&s.x<=box.x+box.w-d );
      inY = !s.flat||( s.y>=box.y+d&&s.y<=box.y+box.h-d );
      if( !inX||!inY ) {
        bad( 'wire on the border', e.id+' / '+e.box );
      }
      through( s );
      ( lines[e.box] = lines[e.box]||[] ).push( s );
    }
  } );
  function through( s ) {
    ( kids[s.e.box]||[] ).forEach( function ( k ) {
      if( meet( s, G.n[k], -0.5 ) ) {
        bad( 'wire runs through a block', s.e.a+' > '+s.e.b+' / '+k );
      }
    } );
  }

  // 5. different nets never run on one line, except into a common port
  Object.keys( lines ).forEach( function ( k ) {
    var list = lines[k];
    list.forEach( function ( a, i ) {
      list.slice( i+1 ).forEach( function ( b ) {
        var near;
        var run;
        if( a.flat!==b.flat||a.e.a===b.e.a ) {
          return;
        }
        near = a.flat ? Math.abs( a.y-b.y )<3.9 : Math.abs( a.x-b.x )<3.9;
        run = a.flat ? Math.min( a.x+a.w, b.x+b.w )-Math.max( a.x, b.x ) : Math.min( a.y+a.h, b.y+b.h )-Math.max( a.y, b.y );
        if( near&&run>0.5 ) {
          if( !a.flat||!common( a.e, b.e ) ) {
            bad( 'two nets on one line', a.e.a+' > '+a.e.b+' / '+b.e.a+' > '+b.e.b );
          }
        }
      } );
    } );
  } );
  function common( a, b ) {
    return a.b===b.b||a.a===b.b||a.b===b.a;
  }

  // 6. a dot stands where wires from or to one port part or meet, and nowhere
  // else
  junctions();

  // 7. texts of wires and outer ports are readable. A signal or a block can
  // have a text size of its own: the texts stand on their wire and grow upwards
  V.edges.forEach( function ( e ) {
    var pts = G.e[e.id].pts[0];
    G.e[e.id].lab.forEach( function ( q ) {
      var z = e.z||1;
      var level = q.y+q.h;
      // it stands on the piece at the port, or on another one if it was fitted in
      var on = pts.slice( 1, held ? undefined : 2 ).some( function ( b, i ) {
        var a = pts[i];
        return a[1]===b[1]&&Math.abs( a[1]-level )<0.6&&q.x+2<Math.max( a[0], b[0] )&&q.x+q.w-2>Math.min( a[0], b[0] );
      } );
      if( !on||q.w<RC.cols( q.t )*5.44*z+6 ) {
        bad( 'text does not fit its wire', q.t );
      }
      ( texts[e.box] = texts[e.box]||[] ).push( { t: q.t, x: q.x+3, y: level-2-8*z, w: q.w-6, h: 8*z } );
    } );
  } );
  V.order.forEach( function ( id ) {
    if( !V.nodes[id].open ) {
      return;
    }
    V.nodes[id].ports.forEach( function ( p ) {
      var q = G.p[p];
      var t = V.ports[p].text;
      var z = V.ports[p].z||1;
      var w = RC.cols( t )*TEXT*z;
      var d = 3+Math.max( 0, ( V.nodes[id].bw||0 )-1.2 );
      if( t ) {
        ( texts[id] = texts[id]||[] ).push( { t: t, x: q.side==='W' ? q.x+q.w+d : q.x-d-w, y: q.y+q.h/2-3-8*z, w: w, h: 8*z } );
      }
    } );
  } );
  Object.keys( texts ).forEach( function ( k ) {
    texts[k].forEach( function ( a, i ) {
      ( kids[k]||[] ).forEach( function ( q ) {
        if( meet( a, G.n[q], 0 ) ) {
          bad( 'text lies on a block', a.t+' / '+q );
        }
      } );
      texts[k].slice( i+1 ).forEach( function ( b ) {
        if( meet( a, b, 0 ) ) {
          bad( 'texts overlap', a.t+' / '+b.t );
        }
      } );
      ( lines[k]||[] ).forEach( function ( s ) {
        if( meet( a, s, 0 ) ) {
          bad( 'wire cuts a text', a.t );
        }
      } );
    } );
  } );
  inks();
  return out;

  function junctions() {
    var at = {};
    var want = {};
    var got = {};
    /** Where two ways part that begin at the same point, '' at the very end */
    function part( p, q ) {
      var here = p[0];
      var i = 1;
      var k = 1;
      var a;
      var b;
      var da;
      var db;
      while( i<p.length&&k<q.length ) {
        a = [p[i][0]-here[0], p[i][1]-here[1]];
        b = [q[k][0]-here[0], q[k][1]-here[1]];
        da = Math.abs( a[0] )+Math.abs( a[1] );
        db = Math.abs( b[0] )+Math.abs( b[1] );
        if( a[0]*db!==b[0]*da||a[1]*db!==b[1]*da ) {
          return here.join( ',' );
        }
        here = da<=db ? p[i] : q[k];
        i += da<=db ? 1 : 0;
        k += db<=da ? 1 : 0;
      }
      return here.join( ',' );
    }
    V.edges.forEach( function ( e ) {
      var pts = G.e[e.id].pts[0];
      [e.a, e.b].forEach( function ( p, n ) {
        var k = e.box+'|'+p;
        var way = n ? pts.slice().reverse() : pts;
        ( at[k] = at[k]||[] ).forEach( function ( q ) {
          var s = part( q, way );
          if( s!==way[0].join( ',' ) ) {
            want[e.box+' '+s] = 1;
          }
        } );
        at[k].push( way );
      } );
      G.e[e.id].dots.forEach( function ( q ) {
        var k = e.box+' '+q.join( ',' );
        if( got[k] ) {
          bad( 'two dots at one point', k );
        }
        got[k] = 1;
      } );
    } );
    Object.keys( want ).forEach( function ( k ) {
      if( !got[k] ) {
        bad( 'a branch without a dot', k );
      }
    } );
    Object.keys( got ).forEach( function ( k ) {
      if( !want[k] ) {
        bad( 'a dot without a branch', k );
      }
    } );
  }

  /** 8. what is really drawn: no two texts touch each other, and no text
      leaves its block, lies on a border or on a block inside */
  function inks() {
    var all = [];
    var s = RD.scene( V, G );
    function add( t, b ) {
      var w = RC.cols( t.s )*0.602*t.size;
      var q = { t: t.s, x: t.x-t.at*w/2, y: t.y-0.73*t.size, w: w, h: 0.93*t.size, b: b };
      all.push( q );
      return q;
    }
    s.blocks.forEach( function ( b ) {
      b.parts.forEach( function ( p ) {
        // the mark of a kept flip-flop sits on the edge
        if( p.k==='text'&&p.s!=='RET' ) {
          within( add( p, b ), b );
        }
      } );
      b.ports.forEach( function ( p ) {
        if( p.label ) {
          within( add( p.label, b ), b );
        }
      } );
    } );
    s.wires.forEach( function ( w ) {
      if( w.label ) {
        add( w.label, null );
      }
    } );
    all.sort( function ( a, b ) { return a.y-b.y; } );
    all.forEach( function ( a, i ) {
      var k = i+1;
      while( k<all.length&&all[k].y<a.y+a.h ) {
        if( meet( a, all[k], -0.3 ) ) {
          bad( 'texts touch', a.t+' / '+all[k].t );
        }
        k += 1;
      }
    } );
    function within( q, b ) {
      var d = b.box.lw/2;
      var o = b.box;
      var inX = q.x>=o.x+d-0.1&&q.x+q.w<=o.x+o.w-d+0.1;
      var inY = q.y>=o.y+d-0.1&&q.y+q.h<=o.y+o.h-d+0.1;
      if( !inX||!inY ) {
        bad( 'text leaves its block', q.t+' / '+b.id );
      }
      ( kids[b.id]||[] ).forEach( function ( k ) {
        if( meet( q, G.n[k], 0 ) ) {
          bad( 'text lies on a block', q.t+' / '+k );
        }
      } );
    }
  }
};
