/* rtlsch hold : keeps the arrangement of a figure while other things are shown
   in it. Whatever has been drawn once has its place for good: what is hidden
   leaves a gap and comes back to it. What has not been drawn yet is fitted in,
   and nothing else moves:
     - a wire is led around the blocks and between the other wires,
     - a port takes a free level at the edge of its block,
     - a flip-flop or a symbol stands where there is room, near its partners.
   Where there is no room, a strip of it is put across the whole figure: what
   lies beyond moves on, and everything keeps its order. Only a block that is
   opened for the first time, or very many new things, need another
   arrangement, and the result says so. No DOM access here, so the same file
   runs in the browser and in node tests.

   Words used below
     places  geometry of all that has been drawn so far, shown or not:
               n: { block: { x, y, w, h, h0: height at first, open, up, mark:
                    do its ports have marks, sym: is it a symbol, m: its
                    members, t: when it was drawn last, wide, top: size of
                    its names } }
               p: { port: { x, y, w, h, side, node, tw: width of its text, z } }
               e: { 'a>b': { box, a, b, pts } }
               l: { port: text of the wires that start there }, w, h, t
     box     an opened block together with its own wires
     net     all wires that start at the same port
     strip   { axis, at, by }: free room of a width by, put in at x or y
     line    where a wire can run: the columns xs and the rows ys of a field
     bar     a part of the field that no wire, or only a costly one, crosses */
var RA = ( function () {
  'use strict';

  var U = 8;        // lattice of the levels, as in the layout
  var MARK = 8;     // size of a port mark
  var PITCH = 16;   // least distance between two ports of a block
  var AIR = 8;      // distance that a wire keeps if it can
  var LEAST = 3.9;  // and the one that it always keeps from other wires
  var CL = 5.5;     // width of a character on a wire
  var CH = 6.05;    // and of one beside a port
  var HEAD = 40;    // first level below the title of a block
  // what the way of a wire costs, in px of its length
  var BEND = 36;
  var CROSS = 16;
  var BRANCH = 12;
  var CLOSE = 0.8;  // for every px beside a wire or a block
  var THROUGH = 6;  // for every px on a text
  var BREACH = 30;  // for every px on another wire, to see where room is needed
  // limits of the work, so that a large figure is rather arranged again
  var CELLS = 160000;     // of a field, before its lines become fewer
  var STEPS = 4e6;        // of all searches together,
  var SPACE = 0.3;        // and for every square px of the figure
  var MANY = 40;          // blocks that are fitted in at a time
  var ORDERS = 3;         // orders in which the nets of a box are led
  var ROUNDS = 12;        // rounds in which they agree on their ways
  var WORK = 8;           // how much more steps this may take than one net after the other,
  var TALK = 2.5e6;       // but always as many as this
  var ROWS = 4;           // times that a box gets longer for them
  var STRIPS = 16;        // strips of free room that are put into the figure
  var WIDE = 64;          // widest of them
  var PRICE = 3;          // for every px on a wire of another net in the first round
  var RISE = 1.5;         // what this price is multiplied with from round to round
  var PAST = 4;           // for every px where wires of two nets have met before
  var GROWTH = 0.6;       // how much higher the figure may become

  function has( o, k ) {
    return Object.prototype.hasOwnProperty.call( o, k );
  }

  function uniq( v, i, list ) {
    return list.indexOf( v )===i;
  }

  function copy( g ) {
    return Object.assign( {}, g );
  }

  function flip( pts ) {
    return pts.slice().reverse();
  }

  /** Numbers in their order, each of them once. */
  function sorted( list ) {
    return list.sort( function ( a, b ) { return a-b; } ).filter( function ( v, i ) { return !i||v-list[i-1]>0.01; } );
  }

  /** Index of the first number that is not less than v. */
  function first( list, v ) {
    var lo = 0;
    var hi = list.length;
    var mid;
    while( lo<hi ) {
      mid = ( lo+hi )>>1;
      if( list[mid]<v ) {
        lo = mid+1;
      } else {
        hi = mid;
      }
    }
    return lo;
  }

  // ------------------------------------------------------------------------
  // places
  // ------------------------------------------------------------------------
  /** Registers and logic behind a symbol: they tell which one it is, even if
      its name has changed. */
  function members( n ) {
    if( n.kind!=='cloud' ) {
      return null;
    }
    return n.regs.map( function ( i ) { return 'R'+i; } ).concat( n.combs.map( function ( i ) { return 'C'+i; } ) );
  }

  function textWidth( p ) {
    return p.text ? RC.room( p )*CH*( p.z||1 )+3 : 0;
  }

  /** Width of the names in the corner of a block. */
  function nameWidth( n ) {
    return Math.max.apply( null, RC.title( n ).map( function ( s ) { return RC.cols( s )*6.7*( n.tz||1 ); } ).concat( [0] ) );
  }

  /** Add everything in a figure to the places. */
  function learn( T, V, G ) {
    V.order.forEach( function ( id ) {
      var n = V.nodes[id];
      var g = G.n[id];
      var old = has( T.n, id ) ? T.n[id] : { h: 0, h0: g.h, open: false, mark: false };
      T.n[id] = Object.assign( copy( g ), {
        // room that was added below stays known, too
        h: Math.max( g.h, old.h ), h0: old.h0,
        // and so do the places inside of a block that is closed now
        open: !!n.open||old.open, up: n.parent||'', m: members( n )
       ,mark: old.mark||n.ports.some( function ( pid ) { return V.ports[pid].kind!=='pin'; } )
       ,sym: n.kind!=='inst', t: T.t
        // room of its names
       ,top: Math.max( old.top||0, RC.nameEnd( n ) ), wide: Math.max( old.wide||0, nameWidth( n ) )
      } );
      n.ports.forEach( function ( pid ) {
        var p = V.ports[pid];
        // only a text that was there when the figure was arranged has its room
        T.p[pid] = Object.assign( copy( G.p[pid] ), { node: id, tw: has( T.p, pid ) ? T.p[pid].tw : textWidth( p ), z: p.z||1 } );
      } );
    } );
    V.edges.forEach( function ( e ) {
      var g = G.e[e.id];
      T.e[e.a+'>'+e.b] = { box: e.box, a: e.a, b: e.b, pts: g.pts[0] };
      if( g.lab.length ) {
        T.l[e.a] = Object.assign( copy( g.lab[0] ), { box: e.box } );
      }
    } );
    T.w = G.w;
    T.h = Math.max( T.h, G.h );
    return T;
  }

  /** The places of a figure as it was arranged. */
  function places( V, G ) {
    return learn( { n: {}, p: {}, e: {}, l: {}, w: 0, h: 0, t: 1 }, V, G );
  }

  /** The same places with those of another figure added. */
  function more( T, V, G ) {
    return learn( { n: copy( T.n ), p: copy( T.p ), e: copy( T.e ), l: copy( T.l ), w: T.w, h: T.h, t: T.t+1 }, V, G );
  }

  // ------------------------------------------------------------------------
  // more room without another arrangement
  // ------------------------------------------------------------------------
  /** The same places with a strip of free room across the whole figure. s:
      { axis: 'x' or 'y', at: where it is put in, by: its width, id: symbol that
      is to get larger }. What lies beyond moves on, and blocks that the strip crosses get larger, so that
      everything keeps its order and wires stay as straight as they are. */
  function widen( T, s ) {
    var wide = s.axis==='x';
    var W = { n: {}, p: {}, e: {}, l: {}, w: T.w+( wide ? s.by : 0 ), h: T.h+( wide ? 0 : s.by ), t: T.t };
    var levels = {};
    function on( v ) {
      return v>s.at ? v+s.by : v;
    }
    /** Where a wire ends at a port, inside of a box */
    function end( pid, box ) {
      var q = W.p[pid];
      return ( q.side==='W' )===( q.node===box ) ? q.x+q.w : q.x;
    }
    Object.keys( T.p ).forEach( function ( pid ) {
      var q = T.p[pid];
      ( levels[q.node] = levels[q.node]||[] ).push( q.y+q.h/2 );
    } );
    Object.keys( T.n ).forEach( function ( id ) {
      var q = T.n[id];
      var r = W.n[id] = copy( q );
      var all = levels[id]||[];
      var after = all.length ? all.every( function ( y ) { return y>s.at; } ) : q.y+q.h/2>s.at;
      var before = all.every( function ( y ) { return y<=s.at; } );
      var whole;
      if( wide ) {
        r.x = on( q.x );
        r.w = on( q.x+q.w )-r.x;
        if( q.sym&&r.w!==q.w ) {
          // a symbol keeps its shape
          r.x = q.x+( q.x+q.w/2>s.at ? s.by : 0 );
          r.w = q.w;
        }
        return;
      }
      r.y = on( q.y );
      r.h = on( q.y+q.h )-r.y;
      r.h0 = on( q.y+q.h0 )-r.y;
      whole = q.sym&&r.h!==q.h&&( after||before )&&id!==s.id;
      if( whole ) {
        r.y = q.y+( after ? s.by : 0 );
        r.h = q.h;
        r.h0 = q.h0;
      }
    } );
    Object.keys( T.p ).forEach( function ( pid ) {
      var q = T.p[pid];
      var a = T.n[q.node];
      var b = W.n[q.node];
      W.p[pid] = Object.assign( copy( q ), {
        x: q.x+( q.side==='W' ? b.x-a.x : b.x+b.w-a.x-a.w ), y: wide ? q.y : on( q.y+q.h/2 )-q.h/2
      } );
    } );
    Object.keys( T.e ).forEach( function ( k ) {
      var q = T.e[k];
      var pts = q.pts.map( function ( v ) { return wide ? [on( v[0] ), v[1]] : [v[0], on( v[1] )]; } );
      if( wide ) {
        pts[0][0] = end( q.a, q.box );
        pts[pts.length-1][0] = end( q.b, q.box );
      }
      W.e[k] = Object.assign( copy( q ), { pts: pts } );
    } );
    Object.keys( T.l ).forEach( function ( k ) {
      var q = T.l[k];
      // a text stands on its wire
      W.l[k] = Object.assign( copy( q ), { x: wide ? on( q.x ) : q.x, y: wide ? q.y : on( q.y+q.h )-q.h } );
    } );
    return W;
  }

  // ------------------------------------------------------------------------
  // places in a file
  // ------------------------------------------------------------------------
  function short( v ) {
    return Math.round( v*100 )/100;
  }

  /** Places as short lists, for a saved view. Blocks and ports are given by
      their numbers in these lists. */
  function pack( T ) {
    var nodes = Object.keys( T.n );
    var ports = Object.keys( T.p );
    var at = {};
    nodes.forEach( function ( id, i ) { at[id] = i; } );
    ports.forEach( function ( id, i ) { at[id] = i; } );
    return {
      w: T.w, h: T.h, t: T.t
     ,n: nodes.map( function ( id ) {
        var q = T.n[id];
        return [id, q.x, q.y, q.w, q.h, q.h0].map( function ( v ) { return typeof v==='number' ? short( v ) : v; } ).concat( [( q.open ? 1 : 0 )+( q.mark ? 2 : 0 )+( q.sym ? 4 : 0 ), has( at, q.up ) ? at[q.up] : -1, short( q.top ), short( q.wide ), q.t], q.m ? [q.m.join( ' ' )] : [] );
      } )
     ,p: ports.map( function ( id ) {
        var q = T.p[id];
        return [at[q.node], id.slice( q.node.length ), short( q.x ), short( q.y ), q.w, q.side, short( q.tw ), q.z];
      } )
     ,e: Object.keys( T.e ).map( function ( k ) {
        var q = T.e[k];
        return [at[q.a], at[q.b], at[q.box]].concat( Array.prototype.concat.apply( [], q.pts ).map( short ) );
      } )
     ,l: Object.keys( T.l ).map( function ( id ) {
        var q = T.l[id];
        return [at[id], q.t, short( q.x ), short( q.y ), q.w, q.h, at[q.box]];
      } )
    };
  }

  /** The places from such lists, null when they are of no use. there: is a
      block still part of the design? */
  function unpack( q, there ) {
    var T = { n: {}, p: {}, e: {}, l: {}, w: ( q||{} ).w, h: ( q||{} ).h, t: Number( ( q||{} ).t )||1 };
    var ids;
    var pids;
    /** Are there numbers in a list, from one position to another? */
    function sound( list, from_, to ) {
      return list.length>=( to||0 )&&list.slice( from_, to ).every( function ( v ) { return typeof v==='number'&&isFinite( v ); } );
    }
    try {
      ids = q.n.map( function ( v ) { return String( v[0] ); } );
      pids = q.p.map( function ( v ) { return ids[v[0]]+v[1]; } );
      q.n.forEach( function ( v, i ) {
        if( !sound( v, 1, 11 ) ) {
          throw new Error( 'block '+ids[i] );
        }
        if( there( ids[i] ) ) {
          T.n[ids[i]] = { x: v[1], y: v[2], w: v[3], h: v[4], h0: v[5], open: !!( v[6]&1 ), mark: !!( v[6]&2 ), sym: !!( v[6]&4 ), up: ids[v[7]]||'', top: v[8], wide: v[9], t: v[10], m: v[11] ? v[11].split( ' ' ) : null };
        }
      } );
      q.p.forEach( function ( v, i ) {
        if( !sound( v, 2, 5 ) ) {
          throw new Error( 'port '+pids[i] );
        }
        if( has( T.n, ids[v[0]] ) ) {
          T.p[pids[i]] = { x: v[2], y: v[3], w: v[4], h: v[4], side: v[5]==='E' ? 'E' : 'W', node: ids[v[0]], tw: v[6]||0, z: v[7]||1 };
        }
      } );
      q.e.forEach( function ( v ) {
        var a = pids[v[0]];
        var b = pids[v[1]];
        var pts = v.slice( 3 );
        var odd = pts.length<4||pts.length%2===1||!sound( v, 3 );
        if( odd ) {
          throw new Error( 'wire '+a );
        }
        if( has( T.p, a )&&has( T.p, b ) ) {
          T.e[a+'>'+b] = { box: ids[v[2]], a: a, b: b, pts: pts.filter( function ( x, i ) { return i%2===0; } ).map( function ( x, i ) { return [x, pts[2*i+1]]; } ) };
        }
      } );
      q.l.forEach( function ( v ) {
        if( has( T.p, pids[v[0]] )&&sound( v, 2, 6 ) ) {
          T.l[pids[v[0]]] = { t: String( v[1] ), x: v[2], y: v[3], w: v[4], h: v[5], box: ids[v[6]] };
        }
      } );
    } catch( err ) {
      return null;
    }
    return sound( [T.w, T.h], 0 )&&Object.keys( T.n ).length ? T : null;
  }

  // ------------------------------------------------------------------------
  // field: where wires can run inside of a box
  // ------------------------------------------------------------------------
  // memory for the searches, shared by all of them
  var best = new Float32Array( 0 );
  var from = new Int32Array( 0 );
  var stamp = new Int32Array( 0 );
  var goal = new Uint8Array( 0 );
  var turn = 0;
  var keys = new Float64Array( 4096 );
  var vals = new Int32Array( 4096 );
  var size = 0;
  var steps = 0;
  var limit = STEPS;

  function push( k, v ) {
    var i = size;
    var up;
    var more_;
    if( size===keys.length ) {
      more_ = new Float64Array( 2*size );
      more_.set( keys );
      keys = more_;
      more_ = new Int32Array( 2*size );
      more_.set( vals );
      vals = more_;
    }
    size += 1;
    while( i>0 ) {
      up = ( i-1 )>>1;
      if( keys[up]<=k ) {
        break;
      }
      keys[i] = keys[up];
      vals[i] = vals[up];
      i = up;
    }
    keys[i] = k;
    vals[i] = v;
  }

  function pop() {
    var out = vals[0];
    var k;
    var v;
    var i = 0;
    var kid = 1;
    size -= 1;
    k = keys[size];
    v = vals[size];
    while( kid<size ) {
      if( kid+1<size&&keys[kid+1]<keys[kid] ) {
        kid += 1;
      }
      if( keys[kid]>=k ) {
        break;
      }
      keys[i] = keys[kid];
      vals[i] = vals[kid];
      i = kid;
      kid = 2*i+1;
    }
    keys[i] = k;
    vals[i] = v;
    return out;
  }

  /** H: the figure that is being made. level: 0 usual, 1 with more lines, for
      narrow places, 2 with a way across texts, when nothing else is left */
  function Field( H, box, level ) {
    var F = H.G.n[box];
    var xs = [F.x, F.x+F.w];
    var ys = [];
    var high = level ? 4 : U;
    var step = ( F.w/4 )*( F.h/high )>CELLS ? U : 4;
    var v;
    this.F = F;
    this.level = level;
    this.rects = H.rects( box );
    this.texts = H.texts( box );
    this.led = H.wires.led;
    this.price = Infinity;                     // for lying on a wire that is still being led,
    this.any = false;                          // or on any wire
    this.bars = null;                          // port whose wires the bars leave out
    this.sore = {};                            // line -> length on which wires lie on each other
    for( v=F.x+U; v<=F.x+F.w-U; v+=step ) {
      xs.push( v );
    }
    for( v=F.y+4*U; v<=F.y+F.h-U; v+=high ) {
      ys.push( v );
    }
    // beside wires and blocks, at the usual distance and at half of it
    function beside( x ) {
      xs.push( x-U, x-U/2, x+U/2, x+U );
    }
    H.wires.pieces().forEach( function ( s ) {
      if( s.flat ) {
        ys.push( s.at );
        return;
      }
      beside( s.at );
      if( H.wires.led[s.net] ) {
        // a new wire of the same net can begin on this one
        xs.push( s.at );
      }
    } );
    this.rects.forEach( function ( r ) {
      beside( r.x-( r.mark ? MARK : 0 ) );
      beside( r.x+r.w+( r.mark ? MARK : 0 ) );
    } );
    H.fresh.e.filter( function ( e ) { return e.box===box; } ).forEach( function ( e ) {
      [e.a, e.b].forEach( function ( pid ) {
        v = H.end( pid, box );
        xs.push( v[0] );
        ys.push( v[1] );
      } );
    } );
    this.xs = sorted( xs.filter( function ( x ) { return x>=F.x&&x<=F.x+F.w; } ) );
    this.ys = sorted( ys.filter( function ( y ) { return y>F.y&&y<F.y+F.h; } ) );
    this.nx = this.xs.length;
    this.ny = this.ys.length;
    this.right = new Float32Array( this.nx*this.ny );   // cost of the step to the next column
    this.down = new Float32Array( this.nx*this.ny );    // and to the next row
    this.ground();
    this.base = { right: this.right.slice(), down: this.down.slice() };
  }

  var P = Field.prototype;

  /** A bar for the steps along the rows: they get rate per px more, or are
      closed (rate Infinity) between x1 and x2 on all rows between y1 and y2. */
  P.rowBar = function ( x1, y1, x2, y2, rate ) {
    var xs = this.xs;
    var ys = this.ys;
    var i0 = Math.max( 0, first( xs, x1+0.01 )-1 );
    var i1 = first( xs, x2 );
    var j;
    var i;
    for( j=first( ys, y1 ); j<ys.length&&ys[j]<=y2; j++ ) {
      for( i=i0; i<i1&&i+1<xs.length; i++ ) {
        this.right[j*this.nx+i] += rate===Infinity ? Infinity : rate*( xs[i+1]-xs[i] );
      }
    }
  };

  /** The same for the steps along the columns. */
  P.colBar = function ( x1, y1, x2, y2, rate ) {
    var xs = this.xs;
    var ys = this.ys;
    var j0 = Math.max( 0, first( ys, y1+0.01 )-1 );
    var j1 = first( ys, y2 );
    var j;
    var i;
    for( i=first( xs, x1 ); i<xs.length&&xs[i]<=x2; i++ ) {
      for( j=j0; j<j1&&j+1<ys.length; j++ ) {
        this.down[j*this.nx+i] += rate===Infinity ? Infinity : rate*( ys[j+1]-ys[j] );
      }
    }
  };

  /** What does not change while the wires of the box are led. */
  P.ground = function () {
    var self = this;
    var F = this.F;
    var i;
    var j;
    for( j=0; j<this.ny; j++ ) {
      for( i=0; i<this.nx; i++ ) {
        this.right[j*this.nx+i] = i+1<this.nx ? this.xs[i+1]-this.xs[i] : Infinity;
        this.down[j*this.nx+i] = j+1<this.ny ? this.ys[j+1]-this.ys[j] : Infinity;
      }
    }
    // along the border of the box
    this.colBar( F.x, F.y, F.x+4, F.y+F.h, Infinity );
    this.colBar( F.x+F.w-4, F.y, F.x+F.w, F.y+F.h, Infinity );
    this.rects.forEach( function ( r ) {
      // a wire ends at the outer side of a mark
      var m = r.mark ? MARK : 0;
      self.rowBar( r.x-m, r.y-3, r.x+r.w+m, r.y+r.h+3, Infinity );
      self.colBar( r.x-m-3, r.y-3, r.x+r.w+m+3, r.y+r.h+3, Infinity );
      self.rowBar( r.x-m, r.y-AIR+0.1, r.x+r.w+m, r.y+r.h+AIR-0.1, CLOSE );
      self.colBar( r.x-m-AIR+0.1, r.y-3, r.x+r.w+m+AIR-0.1, r.y+r.h+3, CLOSE );
    } );
    this.texts.forEach( function ( t ) { self.textBar( t ); } );
  };

  P.textBar = function ( t ) {
    // a line along a text would strike it out
    this.rowBar( t.x, t.y, t.x+t.w, t.y+t.h, Infinity );
    this.colBar( t.x, t.y, t.x+t.w, t.y+t.h, this.level>1 ? THROUGH : Infinity );
  };

  /** Bars of the wires of all other nets. pieces: all wires, shared: straight
      pieces { net, at, lo, hi, x: of the corner } in front of a port at which
      wires of several nets end. There the new wire may meet them. */
  P.wires = function ( net, pieces, shared ) {
    var self = this;
    if( this.bars===net&&!shared.length ) {
      return;
    }
    this.bars = shared.length ? null : net;
    this.right.set( this.base.right );
    this.down.set( this.base.down );
    pieces.forEach( function ( s ) {
      var stop = self.any||self.led[s.net] ? self.price : Infinity;
      var own;
      var part;
      if( s.net===net ) {
        return;
      }
      own = shared.filter( function ( q ) { return q.net===s.net; } );
      part = own.filter( function ( q ) { return s.flat&&q.at===s.at; } )[0];
      if( !part ) {
        self.wireBar( s, [s.lo, s.hi].filter( function ( v ) { return !own.some( function ( q ) { return !s.flat&&q.x===s.at&&q.at===v; } ); } ), stop );
        return;
      }
      if( part.lo-s.lo>0.01 ) {
        self.wireBar( { flat: true, at: s.at, lo: s.lo, hi: part.lo }, [s.lo], stop );
      }
      if( s.hi-part.hi>0.01 ) {
        self.wireBar( { flat: true, at: s.at, lo: part.hi, hi: s.hi }, [s.hi], stop );
      }
    } );
  };

  /** ends: the ends of this piece that nothing may touch, or two wires would
      look like one. stop: price of a px on the wire */
  P.wireBar = function ( s, ends, stop ) {
    var xs = this.xs;
    var ys = this.ys;
    var nx = this.nx;
    var i;
    var j;
    // v: where this wire is crossed, a: the step that leads to it, b: the one
    // that leads on from there, if a line lies on the wire
    function cross( v, a, b, isA, isB, list ) {
      var shut = ends.some( function ( e ) { return Math.abs( v-e )<LEAST; } );
      var hit = shut||( v>s.lo+0.01&&v<s.hi-0.01 );
      if( isA&&hit ) {
        list[a] += shut ? stop*U : CROSS;
      }
      if( isB&&shut ) {
        list[b] += stop*U;
      }
    }
    if( s.flat ) {
      this.rowBar( s.lo, s.at-LEAST, s.hi, s.at+LEAST, stop );
      this.rowBar( s.lo, s.at-AIR+0.1, s.hi, s.at+AIR-0.1, CLOSE );
      j = first( ys, s.at-0.01 );
      for( i=first( xs, s.lo-LEAST ); i<nx&&xs[i]<=s.hi+LEAST; i++ ) {
        cross( xs[i], ( j-1 )*nx+i, j*nx+i, j>0, j<this.ny&&Math.abs( ys[j]-s.at )<0.02, this.down );
      }
      return;
    }
    this.colBar( s.at-LEAST, s.lo, s.at+LEAST, s.hi, stop );
    this.colBar( s.at-AIR+0.1, s.lo, s.at+AIR-0.1, s.hi, CLOSE );
    i = first( xs, s.at-0.01 );
    for( j=first( ys, s.lo-LEAST ); j<this.ny&&ys[j]<=s.hi+LEAST; j++ ) {
      cross( ys[j], j*nx+i-1, j*nx+i, i>0, i<nx&&Math.abs( xs[i]-s.at )<0.02, this.right );
    }
  };

  /** Does a wire use closed steps? They get dearer for the searches to come. */
  P.worn = function ( pts ) {
    var self = this;
    var hit = false;
    function step( list, base, k, len, line ) {
      if( list[k]===Infinity ) {
        base[k] += PAST*len;
        self.sore[line] = ( self.sore[line]||0 )+len;
        hit = true;
      }
    }
    pts.slice( 1 ).forEach( function ( b, i ) {
      var a = pts[i];
      var flat = Math.abs( a[1]-b[1] )<0.01;
      self.along( a, b ).slice( 0, -1 ).forEach( function ( c ) {
        if( flat ) {
          step( self.right, self.base.right, c, self.xs[c%self.nx+1]-self.xs[c%self.nx], 'y'+a[1] );
        } else {
          step( self.down, self.base.down, c, self.ys[( ( c/self.nx )|0 )+1]-self.ys[( c/self.nx )|0], 'x'+a[0] );
        }
      } );
    } );
    return hit;
  };

  /** Strips of room that would help: beside the lines on which wires of
      different nets lie on each other, one for lines that are close together. */
  P.strips = function () {
    var self = this;
    var out = [];
    Object.keys( this.sore ).sort( function ( a, b ) { return self.sore[b]-self.sore[a]||( a<b ? -1 : 1 ); } ).forEach( function ( k ) {
      var s = { axis: k.charAt( 0 ), at: Number( k.slice( 1 ) )+0.5, by: 2*U };
      if( out.every( function ( q ) { return q.axis!==s.axis||Math.abs( q.at-s.at )>2*U; } ) ) {
        out.push( s );
      }
    } );
    return out;
  };

  /** Number of the point at x, y, or -1 if no lines meet there. */
  P.cell = function ( x, y ) {
    var i = first( this.xs, x-0.01 );
    var j = first( this.ys, y-0.01 );
    var ok = i<this.nx&&j<this.ny&&Math.abs( this.xs[i]-x )<0.02&&Math.abs( this.ys[j]-y )<0.02;
    return ok ? j*this.nx+i : -1;
  };

  /** All points of the lines on a straight piece of a wire. */
  P.along = function ( a, b ) {
    var out = [];
    var k;
    if( Math.abs( a[1]-b[1] )<0.01 ) {
      for( k=first( this.xs, Math.min( a[0], b[0] )-0.01 ); k<this.nx&&this.xs[k]<=Math.max( a[0], b[0] )+0.01; k++ ) {
        out.push( this.cell( this.xs[k], a[1] ) );
      }
    } else {
      for( k=first( this.ys, Math.min( a[1], b[1] )-0.01 ); k<this.ny&&this.ys[k]<=Math.max( a[1], b[1] )+0.01; k++ ) {
        out.push( this.cell( a[0], this.ys[k] ) );
      }
    }
    return out.filter( function ( c ) { return c>=0; } );
  };

  /** The cheapest way. starts: [[point, direction in which it is reached
      (0 along a row, 1 along a column), cost], ...], goals: [[point, bits of the
      directions in which it may be reached], ...]. Returns its corners. */
  P.find = function ( starts, goals ) {
    var nx = this.nx;
    var n = 2*nx*this.ny;
    var xs = this.xs;
    var ys = this.ys;
    var right = this.right;
    var down = this.down;
    var x1 = Infinity;
    var x2 = -Infinity;
    var y1 = Infinity;
    var y2 = -Infinity;
    var end = -1;
    var s;
    var c;
    var d;
    var g;
    var x;
    var y;
    if( best.length<n ) {
      best = new Float64Array( n );
      from = new Int32Array( n );
      stamp = new Int32Array( n );
      goal = new Uint8Array( n>>1 );
      turn = 0;
    }
    turn += 1;
    size = 0;
    goals.forEach( function ( q ) {
      goal[q[0]] = q[1];
      x1 = Math.min( x1, xs[q[0]%nx] );
      x2 = Math.max( x2, xs[q[0]%nx] );
      y1 = Math.min( y1, ys[( q[0]/nx )|0] );
      y2 = Math.max( y2, ys[( q[0]/nx )|0] );
    } );
    function reach( c_, d_, cost, back ) {
      var k = 2*c_+d_;
      var no = cost===Infinity||( stamp[k]===turn&&best[k]<=cost+1e-6 );
      var px;
      var py;
      if( no ) {
        return;
      }
      stamp[k] = turn;
      best[k] = cost;
      from[k] = back;
      px = xs[c_%nx];
      py = ys[( c_/nx )|0];
      push( cost+Math.max( 0, x1-px, px-x2 )+Math.max( 0, y1-py, py-y2 ), k );
    }
    starts.forEach( function ( q ) { reach( q[0], q[1], q[2], -1 ); } );
    while( size&&end<0 ) {
      g = keys[0];
      s = pop();
      steps += 1;
      c = s>>1;
      d = s&1;
      x = xs[c%nx];
      y = ys[( c/nx )|0];
      if( g>best[s]+Math.max( 0, x1-x, x-x2 )+Math.max( 0, y1-y, y-y2 )+0.01 ) {
        // a cheaper way to this point has been looked at before
        continue;
      }
      if( goal[c]&( d ? 2 : 1 ) ) {
        end = s;
        break;
      }
      g = best[s];
      reach( c+1, 0, g+right[c]+( d ? BEND : 0 ), s );
      if( c%nx>0 ) {
        reach( c-1, 0, g+right[c-1]+( d ? BEND : 0 ), s );
      }
      reach( c+nx, 1, g+down[c]+( d ? 0 : BEND ), s );
      if( c>=nx ) {
        reach( c-nx, 1, g+down[c-nx]+( d ? 0 : BEND ), s );
      }
    }
    goals.forEach( function ( q ) { goal[q[0]] = 0; } );
    return end<0 ? null : this.corners( end );
  };

  P.corners = function ( end ) {
    var out = [];
    var c;
    while( end>=0 ) {
      c = end>>1;
      out.unshift( [this.xs[c%this.nx], this.ys[( c/this.nx )|0]] );
      end = from[end];
    }
    return straight( out );
  };

  /** Drop the points that lie on a straight line. */
  function straight( line ) {
    var out = [];
    line.forEach( function ( q ) {
      var a = out[out.length-2];
      var b = out[out.length-1];
      var same = !!b&&Math.abs( b[0]-q[0] )<0.01&&Math.abs( b[1]-q[1] )<0.01;
      var flat;
      if( same ) {
        return;
      }
      flat = !!a&&( ( Math.abs( a[0]-b[0] )<0.01&&Math.abs( b[0]-q[0] )<0.01 )||( Math.abs( a[1]-b[1] )<0.01&&Math.abs( b[1]-q[1] )<0.01 ) );
      if( flat ) {
        out.pop();
      }
      out.push( q );
    } );
    return out;
  }

  // ------------------------------------------------------------------------
  // the figure that is being made
  // ------------------------------------------------------------------------
  /** V: view to be drawn, T: places */
  function Figure( V, S, T ) {
    this.V = V;
    this.S = S;
    this.T = T;
    this.G = { n: {}, p: {}, e: {}, w: T.w, h: T.h, cross: 0, bends: 0 };
    this.as = {};                             // symbol -> name under which its place is known
    this.way = {};                            // 'a>b' -> { box, a, b, pts }, shown or not
    this.fresh = { n: [], p: [], e: [] };     // what has no place yet
    this.lab = {};                            // port -> text of its wires
    this.wires = null;                        // those of the box that is being filled
    this.fields = [];                         // and its fields
    this.full = {};                           // box -> what a text on a wire must not lie on
    this.want = [];                           // strips of room that would help
    this.twins = false;                       // is there a symbol with more than one name?
    // inputs left, outputs right: a choice of the user, and always so when the
    // supplies are shown alone
    this.strict = !!S.strict||( S.upf&&S.sup==='only' );
  }

  var Q = Figure.prototype;

  /** Name under which the place of a port is known. */
  Q.was = function ( pid ) {
    var node = this.V.ports[pid].node;
    return has( this.as, node ) ? this.as[node]+pid.slice( node.length ) : pid;
  };

  /** Symbols of hidden logic are named after one of their members. When others
      are hidden, the same symbol can have another name. */
  Q.rename = function () {
    var V = this.V;
    var T = this.T;
    var as = this.as;
    var used = {};
    V.order.filter( function ( id ) { return V.nodes[id].kind==='cloud'&&!has( T.n, id ); } ).forEach( function ( id ) {
      var mine = members( V.nodes[id] );
      var most = 0;
      var hit = '';
      Object.keys( T.n ).forEach( function ( k ) {
        var q = T.n[k];
        var same = 0;
        var may = !!q.m&&q.up===V.nodes[id].parent&&!has( V.nodes, k )&&!used[k];
        if( may ) {
          same = q.m.filter( function ( m ) { return mine.indexOf( m )>=0; } ).length;
        }
        if( same>most ) {
          most = same;
          hit = k;
        }
      } );
      if( hit ) {
        as[id] = hit;
        used[hit] = 1;
      }
    } );
  };

  /** Everything that has a place goes there. False when a block is open now
      that was closed: there is no room for what it holds. */
  Q.known = function () {
    var self = this;
    var V = this.V;
    var T = this.T;
    var G = this.G;
    var at = {};
    var fits;
    function placeOf( id ) {
      return T.n[has( self.as, id ) ? self.as[id] : id];
    }
    // Symbols that had different names at the same place can be shown together
    // now. The one that was drawn last keeps it.
    V.order.filter( function ( id ) { return V.nodes[id].kind==='cloud'&&!!placeOf( id ); } ).forEach( function ( id ) {
      var t = placeOf( id );
      var k = t.x+','+t.y;
      if( !has( at, k )||placeOf( at[k] ).t<t.t ) {
        at[k] = id;
      }
    } );
    this.twins = Object.keys( T.n ).some( function ( id ) {
      var k = T.n[id].x+','+T.n[id].y;
      return T.n[id].sym&&has( at, k )&&T.n[id]!==placeOf( at[k] );
    } );
    fits = V.order.every( function ( id ) {
      var n = V.nodes[id];
      var t = placeOf( id );
      var none = !t||( n.kind==='cloud'&&at[t.x+','+t.y]!==id );
      if( none ) {
        self.fresh.n.push( id );
        return !n.open;
      }
      G.n[id] = { x: t.x, y: t.y, w: t.w, h: t.h };
      n.ports.forEach( function ( pid ) {
        var q = T.p[self.was( pid )];
        if( q ) {
          G.p[pid] = { x: q.x, y: q.y, w: q.w, h: q.h, side: q.side };
        } else {
          self.fresh.p.push( pid );
        }
      } );
      return !n.open||t.open;
    } );
    Object.keys( T.e ).forEach( function ( k ) { self.way[k] = T.e[k]; } );
    Object.keys( T.l ).forEach( function ( k ) { self.lab[k] = T.l[k]; } );
    V.edges.forEach( function ( e ) {
      var a = self.was( e.a );
      var b = self.was( e.b );
      var q = self.way[a+'>'+b];
      // a bundle can be drawn from either end
      var back = q ? null : self.way[b+'>'+a];
      var gone = !has( G.n, V.ports[e.a].node )||!has( G.n, V.ports[e.b].node );
      if( gone ) {
        // the symbol at its end gets another place
        delete self.way[a+'>'+b];
        delete self.way[b+'>'+a];
        self.fresh.e.push( e );
      } else if( q||back ) {
        self.way[e.a+'>'+e.b] = { box: e.box, a: e.a, b: e.b, pts: q ? q.pts : flip( back.pts ) };
      } else {
        self.fresh.e.push( e );
      }
    } );
    return fits;
  };

  /** Where the wires inside of a box end at a port. */
  Q.end = function ( pid, box ) {
    var q = this.G.p[pid];
    var own = this.V.ports[pid].node===box;
    return [( q.side==='W' )===own ? q.x+q.w : q.x, q.y+q.h/2];
  };

  /** The blocks in a box, with those that are hidden now. */
  Q.rects = function ( box ) {
    var V = this.V;
    var G = this.G;
    var T = this.T;
    var out = [];
    V.nodes[box].kids.forEach( function ( id ) {
      var n = V.nodes[id];
      if( G.n[id] ) {
        out.push( Object.assign( { mark: n.ports.some( function ( p ) { return V.ports[p].kind!=='pin'; } ) }, G.n[id] ) );
      }
    } );
    Object.keys( T.n ).forEach( function ( id ) {
      if( T.n[id].up===box&&!has( V.nodes, id ) ) {
        out.push( T.n[id] );
      }
    } );
    return out;
  };

  /** Texts in a box that no wire may cut: names of its own ports, those on the
      wires, and its title. */
  Q.texts = function ( box ) {
    var self = this;
    var T = this.T;
    var n = this.V.nodes[box];
    var out = [this.head( box )];
    function name( q, w, z ) {
      var x = q.side==='W' ? q.x+q.w+2 : q.x-2-w;
      if( w ) {
        out.push( { x: x, y: q.y+q.h/2-3-8*z, w: w, h: 8*z+2 } );
      }
    }
    n.ports.forEach( function ( pid ) {
      var p = self.V.ports[pid];
      // a text that is short now may get longer again
      if( self.G.p[pid] ) {
        name( self.G.p[pid], Math.max( textWidth( p ), has( T.p, pid ) ? T.p[pid].tw : 0 ), p.z||1 );
      }
    } );
    Object.keys( T.p ).forEach( function ( pid ) {
      if( T.p[pid].node===box&&!has( self.V.ports, pid ) ) {
        name( T.p[pid], T.p[pid].tw, T.p[pid].z );
      }
    } );
    Object.keys( this.lab ).forEach( function ( k ) {
      var l = self.lab[k];
      if( l.box===box ) {
        out.push( { x: l.x+1, y: l.y+1, w: l.w-2, h: l.h-2 } );
      }
    } );
    return out;
  };

  /** Where the names of a box begin and end. */
  Q.head = function ( box ) {
    var F = this.G.n[box];
    var n = this.V.nodes[box];
    return { x: F.x, y: F.y, w: nameWidth( n )+12, h: RC.nameEnd( n )+2 };
  };

  /** Do the names of an opened block, which can have become longer, meet
      something else in it? Then all of this has to stand lower. */
  Q.named = function () {
    var self = this;
    var T = this.T;
    return this.V.order.filter( function ( id ) { return self.V.nodes[id].kind==='inst'&&self.V.nodes[id].open&&has( T.n, id ); } ).every( function ( id ) {
      var n = self.V.nodes[id];
      var r = self.head( id );
      var low = r.y+r.h;
      var top = low;
      if( RC.nameEnd( n )<T.n[id].top+0.5&&nameWidth( n )<T.n[id].wide+0.5 ) {
        return true;
      }
      self.rects( id ).concat( self.texts( id ).slice( 1 ), self.segs( id ).map( bar ) ).forEach( function ( b ) {
        var beside = b.x>=r.x+r.w||b.x+b.w<=r.x||b.y+b.h<=r.y;
        top = beside ? top : Math.min( top, b.y );
      } );
      if( top<low ) {
        self.want = [{ axis: 'y', at: Math.max( top, r.y+1 )-0.5, by: U*Math.ceil( ( low-top )/U ) }];
      }
      return top>=low;
    } );
  };

  /** All wires inside of a box, shown or not. */
  Q.ways = function ( box ) {
    var self = this;
    return Object.keys( this.way ).map( function ( k ) { return self.way[k]; } ).filter( function ( q ) { return q.box===box; } );
  };

  /** The straight pieces of all wires in a box, each net once. */
  Q.segs = function ( box ) {
    return new Wires( this.ways( box ) ).pieces();
  };

  /** Line on which a straight piece of a wire runs. */
  function lineOf( a, b ) {
    return Math.abs( a[1]-b[1] )<0.01 ? 'h'+a[1] : 'v'+a[0];
  }

  /** The wires of a box, found by their ports and by the lines on which they
      run. led: ports whose wires are being led */
  function Wires( list, led ) {
    var self = this;
    this.port = {};     // port -> wires that start or end there
    this.on = {};       // line -> [{ a, b, lo, hi }]
    this.net = {};      // port -> straight pieces of all wires that start there
    this.led = led||{};
    list.forEach( function ( q ) { self.add( q ); } );
  }

  /** The straight pieces of a wire: function( line, piece ) */
  Wires.prototype.each = function ( q, fn ) {
    q.pts.slice( 1 ).forEach( function ( b, i ) {
      var a = q.pts[i];
      var c = Math.abs( a[1]-b[1] )<0.01 ? 0 : 1;
      fn( lineOf( a, b ), { a: q.a, b: q.b, lo: Math.min( a[c], b[c] ), hi: Math.max( a[c], b[c] ) } );
    } );
  };

  Wires.prototype.add = function ( q ) {
    var self = this;
    [q.a, q.b].forEach( function ( pid ) { ( self.port[pid] = self.port[pid]||[] ).push( q ); } );
    this.each( q, function ( k, s ) { ( self.on[k] = self.on[k]||[] ).push( s ); } );
    delete this.net[q.a];
  };

  Wires.prototype.drop = function ( q ) {
    var self = this;
    [q.a, q.b].forEach( function ( pid ) { self.port[pid] = self.port[pid].filter( function ( w ) { return w!==q; } ); } );
    this.each( q, function ( k ) {
      self.on[k] = self.on[k].filter( function ( s ) { return s.a!==q.a||s.b!==q.b; } );
    } );
    delete this.net[q.a];
  };

  /** The straight pieces { net, flat, at, lo, hi } of all wires that start at a
      port, without a port those of all wires. */
  Wires.prototype.pieces = function ( pid ) {
    var self = this;
    var at = {};
    var out = [];
    if( !pid ) {
      Object.keys( this.port ).forEach( function ( k ) { out.push( self.pieces( k ) ); } );
      return Array.prototype.concat.apply( [], out );
    }
    if( !this.net[pid] ) {
      ( this.port[pid]||[] ).filter( function ( q ) { return q.a===pid; } ).forEach( function ( q ) {
        self.each( q, function ( k, s ) { ( at[k] = at[k]||[] ).push( s ); } );
      } );
      Object.keys( at ).forEach( function ( k ) {
        union( at[k] ).forEach( function ( v ) {
          out.push( { net: pid, flat: k[0]==='h', at: Number( k.slice( 1 ) ), lo: v[0], hi: v[1] } );
        } );
      } );
      this.net[pid] = out;
    }
    return this.net[pid];
  };

  /** Ranges that lie side by side or on each other, put together. */
  function union( list ) {
    var out = [];
    list.slice().sort( function ( p, q ) { return p.lo-q.lo; } ).forEach( function ( p ) {
      var last = out[out.length-1];
      if( last&&p.lo<=last[1]+0.01 ) {
        last[1] = Math.max( last[1], p.hi );
      } else {
        out.push( [p.lo, p.hi] );
      }
    } );
    return out;
  }

  /** Parts of the wires that start at a port on which nothing but wires of this
      port runs: [[point, point], ...]. Anywhere else, a wire that got onto them
      would lie on a foreign one. */
  Wires.prototype.own = function ( pid ) {
    var self = this;
    var out = [];
    this.pieces( pid ).forEach( function ( s ) {
      var at = s.lo;
      function give( to ) {
        if( to-at>0.01 ) {
          out.push( s.flat ? [[at, s.at], [to, s.at]] : [[s.at, at], [s.at, to]] );
        }
      }
      union( self.on[( s.flat ? 'h' : 'v' )+s.at].filter( function ( q ) { return q.a!==pid&&q.b!==pid&&q.hi-s.lo>0.01&&s.hi-q.lo>0.01; } ) ).forEach( function ( q ) {
        give( q[0] );
        at = Math.max( at, q[1] );
      } );
      give( s.hi );
    } );
    return out;
  };

  /** The first straight piece of a wire at a port, from the port on as far as
      nothing but wires of this port runs on it. */
  Wires.prototype.stem = function ( a, b, pid ) {
    var c = Math.abs( a[1]-b[1] )<0.01 ? 0 : 1;
    var up = b[c]>a[c];
    var lo = Math.min( a[c], b[c] );
    var hi = Math.max( a[c], b[c] );
    var stop = b[c];
    this.on[lineOf( a, b )].forEach( function ( q ) {
      var foreign = q.a!==pid&&q.b!==pid&&Math.min( q.hi, hi )-Math.max( q.lo, lo )>0.01;
      if( foreign ) {
        stop = up ? Math.min( stop, Math.max( q.lo, a[c] ) ) : Math.max( stop, Math.min( q.hi, a[c] ) );
      }
    } );
    return c ? [a[0], stop] : [stop, a[1]];
  };

  // ------------------------------------------------------------------------
  // blocks and ports that are new
  // ------------------------------------------------------------------------
  /** The free room of a box in squares of the lattice, counted so that any
      rectangle can be asked for at once. */
  function Room( H, box ) {
    var F = H.G.n[box];
    var self = this;
    this.F = F;
    this.nx = Math.ceil( F.w/U );
    this.ny = Math.ceil( F.h/U );
    this.full = new Uint8Array( this.nx*this.ny );
    this.sum = null;
    // beside a block there are ports and wires, above and below only a wire
    H.rects( box ).forEach( function ( r ) { self.take( r, 3*U, 2*U ); } );
    H.texts( box ).forEach( function ( r ) { self.take( r, U, 0 ); } );
    H.segs( box ).forEach( function ( s ) {
      self.take( s.flat ? { x: s.lo, y: s.at, w: s.hi-s.lo, h: 0 } : { x: s.at, y: s.lo, w: 0, h: s.hi-s.lo }, U+2, U+2 );
    } );
  }

  /** Mark a rectangle with a margin as taken. */
  Room.prototype.take = function ( r, dx, dy ) {
    var x1 = Math.max( 0, Math.floor( ( r.x-dx-this.F.x )/U ) );
    var x2 = Math.min( this.nx, Math.ceil( ( r.x+r.w+dx-this.F.x )/U ) );
    var y1 = Math.max( 0, Math.floor( ( r.y-dy-this.F.y )/U ) );
    var y2 = Math.min( this.ny, Math.ceil( ( r.y+r.h+dy-this.F.y )/U ) );
    var j;
    for( j=y1; j<y2; j++ ) {
      this.full.fill( 1, j*this.nx+x1, j*this.nx+Math.max( x1, x2 ) );
    }
    this.sum = null;
  };

  /** Number of taken squares in w x h squares from column i and row j on. */
  Room.prototype.count = function ( i, j, w, h ) {
    var n = this.nx+1;
    var s = this.sum;
    var x;
    var y;
    if( !s ) {
      s = this.sum = new Int32Array( n*( this.ny+1 ) );
      for( y=0; y<this.ny; y++ ) {
        for( x=0; x<this.nx; x++ ) {
          s[( y+1 )*n+x+1] = this.full[y*this.nx+x]+s[y*n+x+1]+s[( y+1 )*n+x]-s[y*n+x];
        }
      }
    }
    return s[( j+h )*n+i+w]-s[j*n+i+w]-s[( j+h )*n+i]+s[j*n+i];
  };

  /** Fit in all blocks that have no place yet, those with the most neighbours
      first. D: the view as it would be arranged without the places */
  Q.seat = function* ( D ) {
    var self = this;
    var V = this.V;
    var todo = this.fresh.n.slice();
    var rooms = {};
    var id;
    function placed( pid ) {
      return has( self.G.p, pid );
    }
    function tied( n ) {
      return V.edges.filter( function ( e ) {
        return ( V.ports[e.a].node===n&&placed( e.b ) )||( V.ports[e.b].node===n&&placed( e.a ) );
      } );
    }
    while( todo.length ) {
      todo.sort( function ( a, b ) { return tied( b ).length-tied( a ).length; } );
      id = todo.shift();
      if( !this.put( id, D, rooms, tied( id ) ) ) {
        return false;
      }
      yield todo.length;
    }
    return true;
  };

  /** Find a place for one block. */
  Q.put = function ( id, D, rooms, wires ) {
    var self = this;
    var V = this.V;
    var n = V.nodes[id];
    var box = n.parent;
    var d = D.n[id];
    var free = n.kind!=='reg'&&!this.strict;
    var need = Math.ceil( d.h/U )+4;
    var best_ = null;
    var k;
    // [x from the left edge, y from the upper one, side] of the ports
    var ports = n.ports.map( function ( pid ) {
      var q = D.p[pid];
      return { id: pid, dx: q.x-d.x, dy: q.y-d.y, q: q };
    } );
    /** What the wires would cost at x, y. back: left and right exchanged */
    function price( x, y, back ) {
      return wires.reduce( function ( sum, e ) {
        var mine = V.ports[e.a].node===id ? e.a : e.b;
        var to = self.end( mine===e.a ? e.b : e.a, box );
        var p = ports.filter( function ( q ) { return q.id===mine; } )[0];
        var east = ( p.q.side==='E' )!==back;
        var dx = to[0]-( x+( east ? d.w : 0 ) );
        var away_ = east ? dx<2*U : dx>-2*U;
        return sum+Math.abs( dx )+Math.abs( to[1]-y-p.dy-p.q.h/2 )+( away_ ? 80 : 0 );
      }, 0 );
    }
    function search() {
      var R = rooms[box] = rooms[box]||new Room( self, box );
      var w = Math.ceil( d.w/U );
      var h = Math.ceil( d.h/U );
      var i;
      var j;
      steps += 3*R.nx*R.ny;
      function look( x, y, back ) {
        var c = price( x, y, back );
        if( !best_||c<best_.c ) {
          best_ = { c: c, x: x, y: y, back: back };
        }
      }
      for( j=5; j+h<=R.ny-2; j++ ) {
        for( i=3; i+w<=R.nx-3; i++ ) {
          if( !R.count( i, j, w, h ) ) {
            look( R.F.x+i*U, R.F.y+j*U, false );
            if( free ) {
              look( R.F.x+i*U, R.F.y+j*U, true );
            }
          }
        }
      }
    }
    search();
    for( k=0; k<2&&!best_; k++ ) {
      if( !this.grow( box, need*U ) ) {
        return false;
      }
      delete rooms[box];
      search();
    }
    if( !best_ ) {
      return false;
    }
    this.G.n[id] = { x: best_.x, y: best_.y, w: d.w, h: d.h };
    ports.forEach( function ( p ) {
      var side = best_.back ? { W: 'E', E: 'W' }[p.q.side] : p.q.side;
      self.G.p[p.id] = { x: best_.x+( best_.back ? d.w-p.dx-p.q.w : p.dx ), y: best_.y+p.dy, w: p.q.w, h: p.q.h, side: side };
    } );
    rooms[box].take( this.G.n[id], 3*U, 2*U );
    return true;
  };

  /** More height for a box, when there is nothing below it. Else a strip of
      room is wanted at its lower edge. */
  Q.grow = function ( box, more_ ) {
    var g = this.G.n[box];
    var up = this.V.nodes[box].parent;
    var below = { x: g.x-U, y: g.y+g.h, w: g.w+2*U, h: more_+U };
    var lack;
    var no;
    if( !up ) {
      if( this.G.h+more_>this.T.h*( 1+GROWTH )+4*PITCH ) {
        this.want = [];
        return false;
      }
      g.h += more_;
      this.G.h += more_;
      return true;
    }
    no = this.rects( up ).concat( this.texts( up ), this.segs( up ).map( bar ) ).some( function ( r ) {
      var same = r.x===g.x&&r.y===g.y;
      return !same&&r.x<below.x+below.w&&r.x+r.w>below.x&&r.y<below.y+below.h&&r.y+r.h>below.y;
    } );
    lack = below.y+below.h+U-( this.G.n[up].y+this.G.n[up].h );
    if( no ) {
      this.want = [{ axis: 'y', at: g.y+g.h-1, by: more_ }];
      return false;
    }
    if( lack>0&&!this.grow( up, Math.ceil( lack/U )*U ) ) {
      return false;
    }
    g.h += more_;
    return true;
  };

  /** Blocks that were made higher for something that is hidden again get their
      first height back, or as much of it as they need. */
  Q.trim = function () {
    var self = this;
    var V = this.V;
    var G = this.G;
    var T = this.T;
    var root = V.root;
    var full = G.n[root].h;
    V.order.slice().reverse().forEach( function ( id ) {
      var g = G.n[id];
      var h0 = has( T.n, id ) ? T.n[id].h0 : g.h;
      var low = h0;
      if( low>=g.h ) {
        return;
      }
      // what lies within the first height needs nothing more
      function down( y, air ) {
        if( y>g.y+h0-4 ) {
          low = Math.max( low, y+air-g.y );
        }
      }
      V.nodes[id].kids.forEach( function ( k ) { down( G.n[k].y+G.n[k].h, 2*U ); } );
      V.nodes[id].ports.forEach( function ( p ) { down( G.p[p].y+G.p[p].h/2, 2*U ); } );
      V.edges.filter( function ( e ) { return e.box===id; } ).forEach( function ( e ) {
        self.way[e.a+'>'+e.b].pts.forEach( function ( q ) { down( q[1], U ); } );
      } );
      g.h = Math.min( g.h, h0+U*Math.ceil( ( low-h0 )/U ) );
    } );
    G.h -= full-G.n[root].h;
  };

  /** The rectangle that a straight piece of a wire takes. */
  function bar( s ) {
    return s.flat ? { x: s.lo, y: s.at-0.5, w: s.hi-s.lo, h: 1 } : { x: s.at-0.5, y: s.lo, w: 1, h: s.hi-s.lo };
  }

  /** A free level for a new port at a block that has its place. */
  Q.slot = function ( pid ) {
    var self = this;
    var V = this.V;
    var T = this.T;
    var p = V.ports[pid];
    var n = V.nodes[p.node];
    var g = this.G.n[n.id];
    var inst = n.kind==='inst';
    var fixed = n.kind==='reg'||this.strict||n.id===V.root;
    var gap = inst ? PITCH : U;
    var mark = p.kind==='pin' ? 0 : MARK;
    var old = has( this.as, n.id ) ? this.as[n.id] : n.id;
    var far = [];
    var taken = [];
    var best_ = null;
    var bars = n.open ? this.rects( n.id ).concat( this.segs( n.id ).map( bar ) ) : [];
    var tw = textWidth( p );
    var z = p.z||1;
    var left_;
    V.edges.forEach( function ( e ) {
      var other = e.a===pid ? e.b : ( e.b===pid ? e.a : '' );
      if( other&&self.G.p[other] ) {
        far.push( self.end( other, e.box ) );
      }
    } );
    // hidden ports keep their levels, also those of a symbol that had another
    // name at this place
    n.ports.forEach( function ( k ) { taken.push( self.G.p[k] ); } );
    Object.keys( T.p ).forEach( function ( k ) {
      var o = T.p[k].node;
      var mine = o===old||( n.kind==='cloud'&&T.n[o].x===g.x&&T.n[o].y===g.y );
      if( mine ) {
        taken.push( T.p[k] );
      }
    } );
    ['W', 'E'].forEach( function ( side ) {
      var x = g.x+( side==='E' ? g.w : 0 );
      var y;
      function clear( q ) {
        return !q||q.side!==side||Math.abs( q.y+q.h/2-y )>=gap-0.1;
      }
      if( fixed&&( p.d==='i' )!==( side==='W' ) ) {
        return;
      }
      for( y=g.y+( inst ? Math.max( HEAD, U*Math.ceil( ( RC.nameEnd( n )+12 )/U ) ) : U ); y<=g.y+g.h-( inst ? PITCH : U ); y+=U ) {
        if( taken.every( clear ) ) {
          offer( side, x, y );
        }
      }
    } );
    function offer( side, x, y ) {
      var c = far.reduce( function ( sum, q ) {
        var dx = q[0]-x;
        var wrong = side==='E' ? dx<U : dx>-U;
        return sum+Math.abs( q[1]-y )+( wrong ? 90 : 0 );
      }, side==='W'===( p.d==='i' ) ? 0 : 4 );
      var left = side==='W' ? x : x-tw-2;
      // the name of a port of an opened block stands above its wire
      c += bars.some( function ( b ) { return b.x<left+tw+2&&b.x+b.w>left&&b.y<y-2&&b.y+b.h>y-3-8*z; } ) ? 300 : 0;
      if( !best_||c<best_.c ) {
        best_ = { c: c, side: side, x: x, y: y };
      }
    }
    if( !best_ ) {
      // a block gets longer when all its levels are taken
      left_ = this.fresh.p.filter( function ( k ) { return V.ports[k].node===n.id&&!self.G.p[k]; } ).length;
      this.want = [{ axis: 'y', at: g.y+g.h-1, by: gap*( fixed ? left_ : Math.ceil( left_/2 ) ), id: old }];
      return false;
    }
    this.G.p[pid] = { x: best_.x-( best_.side==='W' ? mark : 0 ), y: best_.y-mark/2, w: mark, h: mark, side: best_.side };
    return true;
  };

  // ------------------------------------------------------------------------
  // wires
  // ------------------------------------------------------------------------
  /** Lead all wires that have no way yet. */
  Q.lead = function* () {
    var boxes = this.fresh.e.map( function ( e ) { return e.box; } ).filter( uniq );
    var i;
    var ok;
    for( i=0; i<boxes.length; i++ ) {
      ok = yield* this.fill( boxes[i] );
      if( !ok ) {
        return false;
      }
    }
    return true;
  };

  /** The wires of one box: one net after the other, or if that does not do,
      all of them together. If even this fails, more room is wanted. */
  Q.fill = function* ( box ) {
    var self = this;
    var nets = this.nets( box );
    var led = {};
    var ok = false;
    var start;
    var k;
    var was;
    nets.forEach( function ( net ) { led[net.a] = true; } );
    this.wires = new Wires( this.ways( box ), led );
    for( k=0; k<ROWS&&!ok&&( !k||this.lower( box ) ); k++ ) {
      start = steps;
      this.fields = [];
      ok = yield* this.queue( box, nets );
      if( !ok&&nets.length>1 ) {
        this.fields = [];
        ok = yield* this.agree( box, nets, 1, Math.max( TALK, WORK*( steps-start ) ) );
      }
    }
    // the first ones did not know of the others yet
    for( k=0; ok&&k<nets.length&&nets.length>1&&nets.length<MANY; k++ ) {
      was = nets[k].list.map( function ( e ) { return self.way[e.a+'>'+e.b]; } );
      this.drop( nets[k] );
      ok = yield* this.net( box, nets[k] );
      if( !ok ) {
        this.drop( nets[k] );
        was.forEach( function ( q ) { self.take( q ); } );
        ok = true;
      }
    }
    return ok;
  };

  /** When all that is wanted is room below the blocks of a box, it gets longer
      at its lower edge, if there is nothing below it. */
  Q.lower = function ( box ) {
    var end = Math.max.apply( null, this.rects( box ).map( function ( r ) { return r.y+r.h; } ).concat( [0] ) );
    var want = this.want;
    var ok = want.length>0&&want.every( function ( s ) { return s.axis==='y'&&s.at>end; } )&&this.grow( box, 2*U );
    this.want = want;
    return ok;
  };

  /** One net after the other. A net that finds no way goes first the next time. */
  Q.queue = function* ( box, nets ) {
    var self = this;
    var lost = null;
    var t;
    var k;
    var ok;
    for( t=0; t<ORDERS&&( !t||lost ); t++ ) {
      lost = null;
      for( k=0; k<nets.length&&!lost; k++ ) {
        ok = yield* this.net( box, nets[k] );
        lost = ok ? null : nets[k];
      }
      if( lost ) {
        nets.forEach( function ( net ) { self.drop( net ); } );
        if( steps>limit||nets[0]===lost ) {
          return false;
        }
        nets.splice( nets.indexOf( lost ), 1 );
        nets.unshift( lost );
      }
    }
    return !lost;
  };

  /** All nets together: at first their wires may lie on each other. This costs
      more from round to round, most of all where it has happened before, until
      every wire is clear of the others. work: most steps for this */
  Q.agree = function* ( box, nets, level, work ) {
    var self = this;
    var field = this.fieldOf( box, level );
    var left = nets;
    var end = steps+work;
    var round;
    var k;
    var ok = true;
    var go = true;
    for( round=0; round<ROUNDS&&left.length&&go; round++ ) {
      field.price = PRICE*Math.pow( RISE, round );
      field.sore = {};
      for( k=0; k<left.length&&ok; k++ ) {
        this.drop( left[k] );
        ok = yield* this.net( box, left[k], level );
      }
      left = ok ? nets.filter( function ( net ) { return self.clash( field, net ); } ) : left;
      go = ok&&steps<end;
    }
    field.price = Infinity;
    if( ok&&!left.length ) {
      return true;
    }
    if( ok ) {
      this.want = field.strips();
    }
    nets.forEach( function ( net ) { self.drop( net ); } );
    return false;
  };

  /** Do wires of a net lie on those of others? */
  Q.clash = function ( field, net ) {
    var self = this;
    var price = field.price;
    var hit = false;
    field.price = Infinity;
    field.bars = null;
    net.list.forEach( function ( e ) {
      field.wires( e.a, self.wires.pieces(), self.common( e.a, e.a ).concat( self.common( e.b, e.a ) ) );
      hit = field.worn( self.way[e.a+'>'+e.b].pts )||hit;
    } );
    field.price = price;
    return hit;
  };

  /** Take the new wires of a net back. */
  Q.drop = function ( net ) {
    var self = this;
    net.list.map( function ( e ) { return e.a+'>'+e.b; } ).filter( function ( w ) { return has( self.way, w ); } ).forEach( function ( w ) {
      self.wires.drop( self.way[w] );
      delete self.way[w];
    } );
  };

  /** A wire has got its way. */
  Q.take = function ( q ) {
    this.way[q.a+'>'+q.b] = q;
    this.wires.add( q );
  };

  /** The field of a box, made when it is asked for */
  Q.fieldOf = function ( box, level ) {
    if( !this.fields[level] ) {
      this.fields[level] = new Field( this, box, level );
    }
    return this.fields[level];
  };

  /** The nets of a box with wires to be led, the short ones first. */
  Q.nets = function ( box ) {
    var self = this;
    var at = {};
    this.fresh.e.forEach( function ( e ) {
      var a;
      var b;
      if( e.box===box ) {
        a = self.end( e.a, box );
        b = self.end( e.b, box );
        at[e.a] = at[e.a]||{ a: e.a, list: [], len: 0 };
        at[e.a].list.push( e );
        at[e.a].len += Math.abs( a[0]-b[0] )+Math.abs( a[1]-b[1] );
      }
    } );
    return Object.keys( at ).map( function ( k ) { return at[k]; } ).sort( function ( p, q ) { return p.len-q.len||( p.a<q.a ? -1 : 1 ); } );
  };

  /** Pieces in front of a port that wires of other nets take already: the last
      straight part of each, where a new wire to this port may join them. */
  Q.common = function ( pid, net ) {
    var self = this;
    var out = [];
    ( this.wires.port[pid]||[] ).forEach( function ( q ) {
      var pts = q.b===pid ? flip( q.pts ) : q.pts;
      var to;
      if( q.a===net||pts[0][1]!==pts[1][1] ) {
        return;
      }
      to = self.wires.stem( pts[0], pts[1], pid );
      if( Math.abs( to[0]-pts[0][0] )>LEAST ) {
        // x: its corner, unless it ends before that
        out.push( {
          net: q.a, at: pts[0][1], lo: Math.min( to[0], pts[0][0] ), hi: Math.max( to[0], pts[0][0] )
         ,x: to[0]===pts[1][0] ? pts[1][0] : NaN, pts: [to, pts[0]]
        } );
      }
    } );
    return out;
  };

  /** Lead the wires of a net, the nearest port first. only: the field to use,
      without it the finer ones are for wires that find no way in the first */
  Q.net = function* ( box, net, only ) {
    var self = this;
    var at = this.end( net.a, box );
    var todo;
    var pts;
    var level;
    var q;
    // the wires of the other nets have changed since the last time
    this.fields.forEach( function ( f ) { f.bars = null; } );
    todo = net.list.map( function ( e ) {
      var b = self.end( e.b, box );
      var ways = ( self.wires.port[net.a]||[] ).filter( function ( w ) { return w.a===net.a; } );
      return { e: e, b: b, far: Math.min.apply( null, ways.map( function ( w ) { return away( w.pts, b ); } ).concat( [Math.abs( at[0]-b[0] )+Math.abs( at[1]-b[1] )] ) ) };
    } );
    while( todo.length ) {
      q = todo.reduce( function ( a, b ) { return b.far<a.far ? b : a; } );
      todo.splice( todo.indexOf( q ), 1 );
      pts = null;
      for( level=only||0; level<=( only||2 )&&!pts; level++ ) {
        pts = this.lay( this.fieldOf( box, level ), box, q.e, level===( only||2 ) );
        yield steps;
      }
      if( !pts||steps>limit ) {
        return false;
      }
      this.take( { box: box, a: q.e.a, b: q.e.b, pts: pts } );
      todo.forEach( function ( o ) { o.far = Math.min( o.far, away( pts, o.b ) ); } );
    }
    return true;
  };

  /** Distance of a point from a wire. */
  function away( pts, q ) {
    var out = Infinity;
    pts.slice( 1 ).forEach( function ( b, i ) {
      var a = pts[i];
      var dx = Math.max( 0, Math.min( a[0], b[0] )-q[0], q[0]-Math.max( a[0], b[0] ) );
      var dy = Math.max( 0, Math.min( a[1], b[1] )-q[1], q[1]-Math.max( a[1], b[1] ) );
      out = Math.min( out, dx+dy );
    } );
    return out;
  }

  /** One wire: it begins at its port or anywhere on the wires of its net, and
      ends at its port, or where other wires already lead to this port. last:
      is there no other field to try? */
  Q.lay = function ( field, box, e, last ) {
    var a = this.end( e.a, box );
    var b = this.end( e.b, box );
    var A = this.common( e.a, e.a );
    var B = this.common( e.b, e.a );
    var starts = [[field.cell( a[0], a[1] ), 0, 0]];
    var goals = [[field.cell( b[0], b[1] ), 1]];
    var line;
    var head;
    function known( q ) {
      return q[0]>=0;
    }
    field.wires( e.a, this.wires.pieces(), A.concat( B ) );
    A.forEach( function ( q ) {
      field.along( q.pts[0], q.pts[1] ).forEach( function ( c ) { starts.push( [c, 1, BRANCH] ); } );
    } );
    this.wires.own( e.a ).forEach( function ( q ) {
      field.along( q[0], q[1] ).forEach( function ( c ) { starts.push( [c, 0, BRANCH], [c, 1, BRANCH] ); } );
    } );
    B.forEach( function ( q ) {
      field.along( q.pts[0], q.pts[1] ).forEach( function ( c ) { goals.push( [c, 3] ); } );
    } );
    line = field.find( starts.filter( known ), goals.filter( known ) );
    if( !line ) {
      this.want = last ? this.breach( field, box, e, starts.filter( known ), goals.filter( known ), A.concat( B ) ) : [];
      return null;
    }
    // from the port to the point where it leaves the other wires of the net
    head = [a];
    ( this.wires.port[e.a]||[] ).some( function ( q ) {
      var cut = q.a===e.a ? upTo( q.pts, line[0] ) : null;
      head = cut||head;
      return !!cut;
    } );
    return straight( head.concat( line, [b] ) );
  };

  /** Strips of room for a wire that finds no way: where it would lie on other
      wires if it could, or beside its ports when blocks shut it in. */
  Q.breach = function ( field, box, e, starts, goals, shared ) {
    var self = this;
    var pieces = this.wires.pieces();
    var price = field.price;
    var ends = [e.a, e.b].map( function ( pid ) {
      var o = self.end( pid, box );
      var side = ( self.G.p[pid].side==='W' )===( self.V.ports[pid].node===box ) ? 0.5 : -0.5;
      return { y: o[1], strip: { axis: 'x', at: o[0]+side, by: 2*U } };
    } );
    var line;
    field.price = BREACH;
    field.any = true;
    field.bars = null;
    field.wires( e.a, pieces, shared );
    line = field.find( starts, goals );
    field.any = false;
    field.price = Infinity;
    field.bars = null;
    field.sore = {};
    if( line ) {
      field.wires( e.a, pieces, shared );
      field.worn( line );
    }
    field.price = price;
    field.bars = null;
    if( !Object.keys( field.sore ).length ) {
      return ends.map( function ( q ) { return q.strip; } );
    }
    return field.strips().map( function ( s ) {
      // a wire on the level of the port itself: only room beside the port helps
      var at = s.axis==='y' ? ends.filter( function ( q ) { return Math.abs( s.at-0.5-q.y )<LEAST; } )[0] : null;
      return at ? at.strip : s;
    } );
  };

  /** A wire from its beginning to one of its points, null if q is none. */
  function upTo( pts, q ) {
    var i;
    for( i=1; i<pts.length; i++ ) {
      if( away( [pts[i-1], pts[i]], q )<0.01 ) {
        return pts.slice( 0, i ).concat( [q] );
      }
    }
    return null;
  }

  // ------------------------------------------------------------------------
  // texts
  // ------------------------------------------------------------------------
  /** The text on a wire: where it was, else where there is room for it. */
  Q.label = function ( e ) {
    var self = this;
    var z = e.z||1;
    var w = Math.ceil( Math.max( RC.cols( e.label ), e.room||0 )*CL*z+6 );
    var h = RC.over( z );
    var old = this.lab[this.was( e.a )];
    var pts = this.way[e.a+'>'+e.b].pts;
    var port = this.V.ports[e.a];
    var skip = port.node===e.box ? textWidth( port )+2+RC.inset( this.V.nodes[e.box] ) : 1;
    var at = null;
    var bars;
    var same;
    /** The room of the former text, which can be taken */
    function gone( b ) {
      return !!old&&b.x===old.x+1&&b.y===old.y+1;
    }
    function free( x, y ) {
      return !bars.some( function ( b ) { return x+w-1>b.x&&x+1<b.x+b.w&&y+h-1>b.y&&y+1<b.y+b.h; } );
    }
    /** Is there still a piece of the wire below the former text? */
    function stands() {
      return pts.slice( 1 ).some( function ( b, i ) {
        var a = pts[i];
        return a[1]===b[1]&&Math.abs( a[1]-old.y-old.h )<0.1&&Math.min( a[0], b[0] )<=old.x+2&&Math.max( a[0], b[0] )>=old.x+old.w-2;
      } );
    }
    same = !!old&&old.t===e.label&&stands();
    if( same ) {
      return { t: e.label, x: old.x<pts[0][0]-1&&old.x+old.w<=pts[0][0]+0.5 ? old.x+old.w-w : old.x, y: old.y+old.h-h, w: w, h: h };
    }
    this.full[e.box] = this.full[e.box]||this.rects( e.box ).concat( this.texts( e.box ), this.segs( e.box ).map( bar ) );
    bars = this.full[e.box].filter( function ( b ) { return !gone( b ); } );
    pts.slice( 1 ).some( function ( b, i ) {
      var a = pts[i];
      var right = b[0]>a[0];
      var x;
      var k;
      if( a[1]!==b[1] ) {
        return false;
      }
      for( k=i ? 4 : skip; k+w<=Math.abs( b[0]-a[0] )-2&&!at; k+=4 ) {
        x = right ? a[0]+k : a[0]-k-w;
        if( free( x, a[1]-h ) ) {
          at = { t: e.label, x: x, y: a[1]-h, w: w, h: h };
        }
      }
      return !!at;
    } );
    if( at ) {
      self.lab[e.a] = Object.assign( { box: e.box }, at );
      self.full[e.box].push( { x: at.x+1, y: at.y+1, w: at.w-2, h: at.h-2 } );
    }
    return at;
  };

  /** As much of a text as fits into a number of columns. */
  function head( text, most ) {
    var n = text.length;
    while( n>1&&RC.cols( text.slice( 0, n ) )>most-1 ) {
      n -= 1;
    }
    return text.slice( 0, n )+'\u2026';
  }

  /** Shorten the text at a port to a number of columns, its name last. */
  function cut( p, most ) {
    var name = p.text.indexOf( p.name )===0 ? p.name : p.text.split( ' ' )[0];
    if( RC.cols( p.text )<=most ) {
      return p.text;
    }
    if( name.length<p.text.length&&most>=RC.cols( name )+6 ) {
      return head( p.text, most );
    }
    return RC.cols( name )<=most ? name : head( name, most );
  }

  /** Texts at the ports that have become longer than the room for them, such as
      the name of a clock when its line is hidden, are cut. T: places */
  function fit( V, G, T ) {
    var inside = {};
    V.edges.forEach( function ( e ) { ( inside[e.box] = inside[e.box]||[] ).push( G.e[e.id] ); } );
    function grown( pid ) {
      return textWidth( V.ports[pid] )>( has( T.p, pid ) ? T.p[pid].tw : 0 )+0.5;
    }
    V.order.forEach( function ( id ) {
      var n = V.nodes[id];
      n.ports.filter( grown ).forEach( function ( pid ) {
        var p = V.ports[pid];
        p.text = cut( p, ( roomAt( n, pid )-3 )/( CH*( p.z||1 ) ) );
      } );
    } );
    /** Free width for the text at a port, inside of its block */
    function roomAt( n, pid ) {
      var g = G.n[n.id];
      var q = G.p[pid];
      var z = V.ports[pid].z||1;
      var pad = RC.inset( n );
      var west = q.side==='W';
      var x = west ? g.x+pad : g.x+g.w-pad;
      var y = q.y+q.h/2;
      // the text stands above the wire of an opened block, else beside the mark
      var y1 = n.open ? y-3-9*z : y-6*z;
      var y2 = n.open ? y-2 : y+5*z;
      var out = g.w-2*pad-6;
      function hit( a1, a2, b1, b2 ) {
        var d = west ? a1-x : x-a2;
        var before = b1<y2&&b2>y1&&d>0;
        if( before ) {
          out = Math.min( out, d-4 );
        }
      }
      n.ports.forEach( function ( k ) {
        var o = G.p[k];
        var w = textWidth( V.ports[k] );
        var m = o.y+o.h/2;
        if( o.side!==q.side&&w ) {
          // two texts that have grown share the width
          w = grown( k ) ? Math.min( w, g.w/2-pad ) : w;
          hit( west ? x+g.w-2*pad-w : x-g.w+2*pad, west ? x+g.w-2*pad : x-g.w+2*pad+w, n.open ? m-11*( V.ports[k].z||1 ) : m-6, n.open ? m-2 : m+5 );
        }
      } );
      if( n.open ) {
        n.kids.forEach( function ( k ) { hit( G.n[k].x, G.n[k].x+G.n[k].w, G.n[k].y, G.n[k].y+G.n[k].h ); } );
        ( inside[n.id]||[] ).forEach( function ( e ) {
          e.lab.forEach( function ( l ) { hit( l.x, l.x+l.w, l.y, l.y+l.h-2 ); } );
          e.pts[0].slice( 1 ).forEach( function ( b, i ) {
            var a = e.pts[0][i];
            hit( Math.min( a[0], b[0] ), Math.max( a[0], b[0] ), Math.min( a[1], b[1] ), Math.max( a[1], b[1] ) );
          } );
        } );
      }
      return out;
    }
  }

  // ------------------------------------------------------------------------
  // everything together
  // ------------------------------------------------------------------------
  /** Draw a view in known places. give: function that arranges the view without
      them, which tells the sizes of new blocks. Returns { G: geometry or null,
      T: the places with everything new, why: 'open', 'room' or 'way', wider:
      did parts of the figure move on to make room? } */
  function* hold( V, S, T, give ) {
    var from_ = T;
    var last = [];
    var D = null;
    var n;
    var r;
    steps = 0;
    limit = STEPS+SPACE*T.w*T.h;
    /** More room at a time where it was not enough the last time */
    function wider( s ) {
      var near = last.filter( function ( q ) { return q.axis===s.axis&&Math.abs( q.at-s.at )<=q.by+U; } )[0];
      return Object.assign( {}, s, { by: near ? Math.max( s.by, Math.min( 2*near.by, WIDE ) ) : s.by } );
    }
    for( n=0; n<=STRIPS; n++ ) {
      r = yield* fitIn( V, S, from_, give ? sizes : null );
      if( r.G||!r.want.length ) {
        break;
      }
      // one strip often helps the others along, so it begins with one. The last
      // one comes first, so that it does not move the places of the others
      last = r.want.slice( 0, n+1 ).map( wider ).sort( function ( a, b ) { return b.at-a.at; } );
      from_ = last.reduce( function ( P, s ) { return widen( P, s ); }, from_ );
    }
    function sizes() {
      D = D||give();
      return D;
    }
    return { G: r.G, T: r.G ? r.T : T, why: r.why, wider: !!r.G&&n>0 };
  }

  function* fitIn( V, S, T, give ) {
    var H = new Figure( V, S, T );
    var D;
    var ok;
    var fresh;
    function no( why ) {
      return { G: null, T: T, why: why, want: steps>limit||why==='open' ? [] : H.want };
    }
    RC.texts( V, S );
    H.rename();
    if( !H.known() ) {
      return no( 'open' );
    }
    if( !H.named() ) {
      return no( 'room' );
    }
    if( H.fresh.n.length ) {
      D = H.fresh.n.length<=MANY&&give ? give() : null;
      ok = !!D&&( yield* H.seat( D ) );
      if( !ok ) {
        return no( 'room' );
      }
    }
    if( !H.fresh.p.every( function ( pid ) { return H.slot( pid ); } ) ) {
      return no( 'room' );
    }
    ok = yield* H.lead();
    if( !ok ) {
      return no( 'way' );
    }
    V.edges.forEach( function ( e ) {
      H.G.e[e.id] = { pts: [H.way[e.a+'>'+e.b].pts], dots: [], lab: [] };
    } );
    RL.dots( V, H.G );
    H.trim();
    V.edges.forEach( function ( e ) {
      var l = e.label ? H.label( e ) : null;
      if( l ) {
        H.G.e[e.id].lab.push( l );
      }
    } );
    fit( V, H.G, T );
    fresh = H.fresh.n.length+H.fresh.p.length+H.fresh.e.length>0||Object.keys( H.as ).length>0||H.twins;
    return { G: H.G, T: fresh ? more( T, V, H.G ) : T, why: '' };
  }

  return { places: places, more: more, widen: widen, hold: hold, fit: fit, pack: pack, unpack: unpack };
}() );
if( typeof module!=='undefined' ) {
  module.exports = RA;
}
