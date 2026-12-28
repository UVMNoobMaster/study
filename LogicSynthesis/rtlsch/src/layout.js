/* rtlsch layout.
   Arranges a view so that the wires run as straight as possible. Blocks are
   stacked in columns; wires run through the channels between the columns and
   through the gaps between stacked blocks. Three things make wires straight:
     - a port sits on the side of its block that faces its partner,
     - a block may grow, so that its ports reach the levels of their partners,
     - all levels of a figure are calculated together (see level.js), through
       all opened blocks.
   With a ratio the whole figure fills a frame of that shape. Only positions
   change: every block, port, wire and text of the view stays in the figure.
   No DOM access here, so the same file runs in the browser and in node tests.

   Words used below
     column   stacked blocks                channel  space between two columns
     gap      space between stacked blocks  track    place of one wire in it
     pin      a port of a block, or a port of the opened block itself ("own")
     net      all wires that start at the same port
     pass     a net on its way through a gap
     end      a pin or a pass, seen from a channel: A on its left, B on its right.
              The signal comes in through one of them ("from"); every other one
              knows how many receivers lie behind it (n) */
var RL = ( function () {
  'use strict';

  var LV = typeof module!=='undefined'&&typeof require==='function' ? require( './level.js' ) : RN;
  var U = 8;       // lattice: all levels are multiples of U
  var GL = 8;      // size of a port mark
  var PP = 16;     // least pitch of block ports
  var HEAD = 40;   // first level below the title of a block
  var FOOT = 16;   // free space above the lower edge of an opened block
  var CH = 6.05;   // width of a character beside a port
  var CL = 5.5;    // width of a character on a wire
  var BIG = 1e5;   // cost of an order that would lay two nets on one line
  var EDGE = 10;   // margin around the figure
  // shapes that an opened block offers to the block around it (0: any)
  var INNER = [0, 0.55, 1, 1.8, 3.2, 5.6];
  // the shape a figure without a frame starts from
  var WIDE = 1.7;
  // forces between the levels, per step of U
  var WIRE = 120;  // a wire wants to be straight
  var SLACK = 2;   // number of steps after which a bent wire has half of it
  var NEAR = 6;    // blocks of one column that are connected
  var GROW = 4;    // a block does not grow without a reason
  var STIFF = 150; // the symbols of the UPF keep their size
  var HIGH = 8;    // nor does the whole figure
  // The search counts its work instead of looking at the clock, so that the
  // result is the same everywhere. The unit is about 1 us on a desktop PC.
  var work = 0;
  var BUDGET = 5e6;               // for the whole search at effort 1
  var TOURS = [0.2, 0.15, 0.1];   // share for each round through single blocks
  var STEPS = 200;                // most joint steps per opened block
  var GUIDE = 0.35;               // share of moves that bring partners together
  var HEAT = 0.02;                // how much worse a step may be at the start

  function has( o, k ) {
    return Object.prototype.hasOwnProperty.call( o, k );
  }

  function mean( list ) {
    var s = 0;
    var i;
    for( i=0; i<list.length; i++ ) {
      s += list[i];
    }
    return list.length ? s/list.length : 0;
  }

  /** Random numbers that repeat for the same seed. */
  function rng( seed ) {
    var s = ( seed||1 )>>>0;
    return function () {
      var t;
      s = ( s+0x6D2B79F5 )>>>0;
      t = Math.imul( s^( s>>>15 ), 1|s );
      t = ( t+Math.imul( t^( t>>>7 ), 61|t ) )^t;
      return ( ( t^( t>>>14 ) )>>>0 )/4294967296;
    };
  }

  // ------------------------------------------------------------------------
  // problem: the children of one opened block, their pins and the nets
  // ------------------------------------------------------------------------
  function problem( V, id, edges, S, tall ) {
    var node = V.nodes[id];
    var air = S.lay ? S.lay.gap : 1;
    var P = { id: id, items: [], pins: [], nets: [], own: [], of: {}, side: {}, want: {}, links: [], root: id===V.root };
    var netOf = {};

    function pin( pid, item ) {
      var p = V.ports[pid];
      var z = p.z||1;
      var above = V.nodes[p.node].open;
      var o = {
        id: pid, k: P.pins.length, item: item, inp: p.d==='i', nets: [], wired: false, ref: 0
       ,lab: 0, tw: p.text ? RC.room( p )*CH*z+6 : 0, mark: p.kind!=='pin'
        // height of the texts on its wires, and what the text inside a closed
        // block takes above and below the level of the pin
       ,over: Math.max( p.text&&above ? RC.over( z ) : 0, tall[pid]||0 ), up: p.text&&!above ? 4.1*z : 0, down: p.text&&!above ? 5.9*z : 0
      };
      P.of[pid] = o.k;
      P.pins.push( o );
      return o;
    }

    node.ports.forEach( function ( pid ) { P.own.push( pin( pid, -1 ) ); } );
    // air: 0 narrow, 1 normal, 2 wide (setting of the user)
    P.air = [-8, 0, 16][air];
    P.wide = air>1 ? 8 : 0;
    P.min = Math.ceil( titleWidth( node ) );
    // the names at the top and a thick border push everything inwards
    P.pad = Math.ceil( RC.inset( node ) );
    P.foot = Math.max( 0, grid( P.pad-2 ) );
    P.low = RC.nameEnd( node );
    P.head = Math.max( HEAD, grid( P.low+12 ) );
    P.first = Math.max( HEAD, grid( P.low+17 ) );
    node.kids.forEach( function ( kid, i ) {
      var n = V.nodes[kid];
      var pad = RC.inset( n );
      var it = {
        id: kid, k: i, open: !!n.open, small: n.kind!=='inst', reg: n.kind==='reg', pins: [], vars: null, pad: pad
       ,tw: titleWidth( n ), th: 11*RC.title( n ).length*( n.tz||1 )+10+2*pad, low: RC.nameEnd( n ), foot: Math.max( 0, grid( pad-2 ) )
      };
      it.like = n.kind==='inst' ? n.mod+'|'+n.name.replace( /\d+/g, '#' ) : '';
      it.cell = n.kind==='iso'||n.kind==='psw'||n.kind==='ret';
      // a flip-flop is drawn with D on the left and Q on the right, and
      // supplies run from the terminals on the left to the blocks
      it.free = !S.strict&&!it.reg&&!( S.upf&&S.sup==='only' );
      n.ports.forEach( function ( pid ) { it.pins.push( pin( pid, i ) ); } );
      // rough size, enough to choose the arrangements to start from
      it.w = Math.max( it.tw, 90 );
      it.h = 32+PP*Math.max( 1, Math.ceil( it.pins.length/2 ) );
      P.items.push( it );
    } );
    edges.forEach( function ( e ) {
      var a = P.pins[P.of[e.a]];
      var b = P.pins[P.of[e.b]];
      var n = netOf[a.k];
      var apart;
      if( !n ) {
        n = { k: P.nets.length, a: a, pins: [a], edges: [], bus: 1, lab: '', labE: '', lw: 0, lh: 0 };
        netOf[a.k] = n;
        P.nets.push( n );
        a.nets.push( n.k );
        a.ref = a.k;
      }
      n.edges.push( { e: e, b: b } );
      apart = a.item>=0&&b.item>=0&&a.item!==b.item;
      if( apart ) {
        P.links.push( [a.item, b.item] );
      }
      if( n.pins.indexOf( b )<0 ) {
        n.pins.push( b );
        if( !b.nets.length ) {
          // both ends of a wire are sorted by the pin that was declared first
          b.ref = Math.min( a.k, b.k );
          a.ref = Math.min( a.ref, b.k );
        }
        b.nets.push( n.k );
      }
      if( e.cls==='bus' ) {
        n.bus = 1.5;
      }
      if( e.label ) {
        n.lab = e.label;
        n.labE = e.id;
        n.lw = Math.ceil( Math.max( RC.cols( e.label ), e.room||0 )*CL*( e.z||1 )+6 );
        n.lh = RC.over( e.z||1 );
        a.lab = n.lw;
      }
      a.wired = true;
      b.wired = true;
    } );
    P.weight = Math.max( 4, edges.length );
    return P;
  }

  function titleWidth( n ) {
    var z = n.tz||1;
    return Math.max.apply( null, RC.title( n, true ).map( function ( s, i ) { return RC.cols( s )*6.7*z+( n.tag&&!i ? RC.cols( n.tag )*6+8 : 0 )+( n.test&&n.test.tag&&!i ? RC.cols( n.test.tag )*6+14 : 0 ); } ) )+( n.kind==='inst' ? 44 : 22 )+2*RC.inset( n );
  }

  /** The next level of the lattice. */
  function grid( y ) {
    return U*Math.ceil( y/U );
  }

  function slots( first, pitch, count ) {
    var out = [];
    var i;
    for( i=0; i<count; i++ ) {
      out.push( first+pitch*i );
    }
    return out;
  }

  // ------------------------------------------------------------------------
  // channel: order and tracks of the vertical wires between two columns
  // ------------------------------------------------------------------------
  // A wire has levels where it is fed from the left (L) and from the right (R).
  // If t has a left level equal to a right level of s, t must run left of s,
  // or both would lie on one line. Everything else is a matter of crossings.
  var cost = new Float64Array( 4096 );
  var lows = new Float64Array( 64 );
  var highs = new Float64Array( 64 );

  function span( s ) {
    var lo = Infinity;
    var hi = -Infinity;
    var i;
    for( i=0; i<s.L.length; i++ ) {
      lo = Math.min( lo, s.L[i] );
      hi = Math.max( hi, s.L[i] );
    }
    for( i=0; i<s.R.length; i++ ) {
      lo = Math.min( lo, s.R[i] );
      hi = Math.max( hi, s.R[i] );
    }
    s.lo = lo;
    s.hi = hi;
  }

  /** Start order that respects every "must run left of". Splits on cycles. */
  function firstOrder( segs ) {
    var atR = {};
    var need = [];
    var after = [];
    var done = [];
    var out = [];
    var ready = [];
    var jogs = {};
    var k;
    var best;
    var more;

    function push( i ) {
      var s = segs[i];
      var l = s.L.length ? s.L[0] : s.lo;
      var r = s.R.length ? s.R[0] : s.hi;
      // wires that go down open from the outside, wires that go up from inside
      var v = r>l ? -l : BIG+l;
      var p = ready.length;
      while( p>0&&ready[p-1][0]<v ) {
        p -= 1;
      }
      ready.splice( p, 0, [v, i] );
    }
    function release( i ) {
      var j;
      for( j=0; j<after[i].length; j++ ) {
        need[after[i][j]] -= 1;
        if( need[after[i][j]]===0 ) {
          push( after[i][j] );
        }
      }
      after[i] = [];
    }
    // whoever had to run left of a split wire now waits for its right part
    function redirect( from, to ) {
      var i;
      var j;
      for( i=0; i<after.length; i++ ) {
        for( j=0; j<after[i].length; j++ ) {
          if( after[i][j]===from ) {
            after[i][j] = to;
          }
        }
      }
    }
    segs.forEach( function ( s, i ) {
      need.push( 0 );
      after.push( [] );
      done.push( false );
      s.R.forEach( function ( y ) { ( atR[y] = atR[y]||[] ).push( i ); } );
    } );
    segs.forEach( function ( t, i ) {
      t.L.forEach( function ( y ) {
        ( atR[y]||[] ).forEach( function ( j ) {
          if( j!==i ) {
            after[i].push( j );
            need[j] += 1;
          }
        } );
      } );
    } );
    for( k=0; k<segs.length; k++ ) {
      if( need[k]===0 ) {
        push( k );
      }
    }
    while( out.length<segs.length ) {
      if( !ready.length ) {
        // a cycle: the wire that blocks most others gets a step
        best = -1;
        for( k=0; k<segs.length; k++ ) {
          more = !done[k]&&( best<0||after[k].length>after[best].length );
          if( more ) {
            best = k;
          }
        }
        redirect( best, segs.length );
        split( segs, best, jogs );
        need.push( need[best]+1 );
        after.push( [] );
        done.push( false );
        after[best].push( segs.length-1 );
        need[best] = 0;
        push( best );
      }
      k = ready.pop()[1];
      done[k] = true;
      out.push( k );
      release( k );
    }
    return out;
  }

  /** Split a wire into a left and a right part joined by a short level. */
  function split( segs, k, jogs ) {
    var s = segs[k];
    var y = Math.round( ( mean( s.L )+mean( s.R ) )/2/U )*U+U/2;
    var r = { node: s.node, L: [], R: s.R, twin: s, first: false, t: 0, x: 0 };
    while( has( jogs, y ) ) {
      y += U;
    }
    jogs[y] = 1;
    r.L = [y];
    s.R = [y];
    s.twin = r;
    s.first = true;
    s.node.right = r;
    span( s );
    span( r );
    segs.push( r );
  }

  /** Cost table: entry i*n+j is the price of running i left of j. */
  function table( segs ) {
    var n = segs.length;
    var atR = {};
    var i;
    var j;
    var q;
    var s;
    var y;
    var at;
    if( cost.length<n*n ) {
      cost = new Float64Array( n*n*2 );
    }
    if( lows.length<n ) {
      lows = new Float64Array( n*2 );
      highs = new Float64Array( n*2 );
    }
    cost.fill( 0, 0, n*n );
    for( i=0; i<n; i++ ) {
      lows[i] = segs[i].lo;
      highs[i] = segs[i].hi;
    }
    for( i=0; i<n; i++ ) {
      s = segs[i];
      // a level from the left crosses everything that runs further left
      for( q=0; q<s.L.length; q++ ) {
        y = s.L[q];
        at = i;
        for( j=0; j<n; j++ ) {
          if( y>lows[j]&&y<highs[j] ) {
            cost[at] += 1;
          }
          at += n;
        }
      }
      for( q=0; q<s.R.length; q++ ) {
        y = s.R[q];
        at = i*n;
        for( j=0; j<n; j++ ) {
          if( y>lows[j]&&y<highs[j] ) {
            cost[at+j] += 1;
          }
        }
        ( atR[y] = atR[y]||[] ).push( i );
      }
      cost[i*n+i] = 0;
    }
    for( i=0; i<n; i++ ) {
      s = segs[i];
      for( q=0; q<s.L.length; q++ ) {
        at = atR[s.L[q]]||[];
        for( j=0; j<at.length; j++ ) {
          if( at[j]!==i&&segs[at[j]].twin!==s ) {
            cost[at[j]*n+i] += BIG;
          }
        }
      }
      if( s.twin ) {
        cost[i*n+segs.indexOf( s.twin )] = s.first ? 0 : BIG;
      }
    }
  }

  /** Move single wires to better places until nothing improves. */
  function sift( ord, n, rounds ) {
    var total = 0;
    var better = true;
    var at = new Int32Array( n );
    var r;
    var i;
    var p;
    var q;
    var x;
    var d;
    var gain;
    var to;
    for( i=0; i<n; i++ ) {
      at[ord[i]] = i;
    }
    for( r=0; r<rounds&&better; r++ ) {
      better = false;
      for( x=0; x<n; x++ ) {
        p = at[x];
        gain = -1e-9;
        to = p;
        d = 0;
        for( q=p-1; q>=0; q-- ) {
          d += cost[x*n+ord[q]]-cost[ord[q]*n+x];
          if( d<gain ) {
            gain = d;
            to = q;
          }
        }
        d = 0;
        for( q=p+1; q<n; q++ ) {
          d += cost[ord[q]*n+x]-cost[x*n+ord[q]];
          if( d<gain ) {
            gain = d;
            to = q;
          }
        }
        if( to!==p ) {
          better = true;
          for( q=p; q>to; q-- ) {
            ord[q] = ord[q-1];
            at[ord[q]] = q;
          }
          for( q=p; q<to; q++ ) {
            ord[q] = ord[q+1];
            at[ord[q]] = q;
          }
          ord[to] = x;
          at[x] = to;
        }
      }
    }
    for( i=0; i<n; i++ ) {
      for( q=i+1; q<n; q++ ) {
        total += cost[ord[i]*n+ord[q]];
      }
    }
    return total;
  }

  /** Tracks for all wires of a channel; straight ones need no track. */
  function channel( list, rounds ) {
    var segs = [];
    var flat = [];
    var out = { segs: segs, flat: flat, cross: 0, levels: 0, bad: false };
    var ord;
    var n;
    var total;
    var i;
    var j;
    var a;
    var b;
    var t;
    var ia;
    var ib;
    var right;

    list.forEach( function ( s ) {
      span( s );
      ( s.lo===s.hi ? flat : segs ).push( s );
    } );
    if( segs.length ) {
      ord = firstOrder( segs );
      n = segs.length;
      work += 0.2*n*n;
      table( segs );
      total = sift( ord, n, rounds );
      out.cross = total%BIG;
      out.bad = total>=BIG;
      for( i=0; i<n; i++ ) {
        ia = ord[i];
        a = segs[ia];
        t = 0;
        // first track right of every wire that must stay on the left
        for( j=i-1; j>=0; j-- ) {
          ib = ord[j];
          b = segs[ib];
          if( b.t>=t ) {
            right = ( a.lo-6<b.hi&&b.lo-6<a.hi )||cost[ia*n+ib]!==cost[ib*n+ia];
            if( right ) {
              t = b.t+1;
            }
          }
        }
        a.t = t;
        out.levels = Math.max( out.levels, t+1 );
      }
    }
    for( i=0; i<flat.length; i++ ) {
      t = flat[i].lo;
      for( j=0; j<segs.length; j++ ) {
        if( t>segs[j].lo&&t<segs[j].hi ) {
          out.cross += 1;
        }
      }
    }
    return out;
  }

  // ------------------------------------------------------------------------
  // ------------------------------------------------------------------------
  // realize: columns of blocks -> sides, routes, levels and their quality
  // ------------------------------------------------------------------------
  /** plan: { cols: [[item, ...], ...], pick: [shape of every opened item] }
      opt: { w, h: least size, wide: room per channel, fine: more passes } */
  function blank( P, plan, opt ) {
    var n = P.pins.length;
    return {
      P: P, plan: plan, cols: plan.cols, C: plan.cols.length, opt: opt, extra: P.air
     ,w: 0, h: 0, cross: 0, bends: 0, len: 0, back: 0, swaps: 0, turns: 0, bad: false
     ,wI: [], wide: [], lo: [], hI: [], yI: [], y0: [], cI: [], xI: [], colW: [], colX: [], chX: [], pitch: []
     ,east: new Int8Array( n ), lv: new Float64Array( n ), sum: new Float64Array( n ), cnt: new Float64Array( n )
     ,np: new Int32Array( n ), no: new Int32Array( n ), tie: new Int8Array( n ), before: [], load: [], lead: []
     ,oW: [], oE: [], own: [[], []], kid: [], over: null, deep: false
     ,gapY: [], path: [], el: [], box: [], at: [], chans: [], t: 0, b: 0
    };
  }

  function realize( P, plan, opt ) {
    var L = outline( P, plan, opt );
    settle( L );
    if( opt.fine ) {
      order( L );
      settle( L );
    }
    judge( L );
    return L;
  }

  /** Sides, orders and routes for blocks that are only stacked. */
  function outline( P, plan, opt ) {
    var L = blank( P, plan, opt );
    columns( L );
    sides( L );
    stack( L );
    firstLevels( L );
    order( L );
    return L;
  }

  /** Routes and orders for the present levels. */
  function order( L ) {
    route( L );
    fill( L );
    sweep( L, true );
    sweep( L, false );
  }

  /** New levels. The second calculation gives up wires that cannot be straight,
      in favour of others. */
  function settle( L ) {
    lift( L );
    untangle( L );
    loosen( L );
    lift( L );
  }

  function judge( L ) {
    tracks( L );
    widths( L );
    measure( L );
    work += L.el.reduce( function ( n, e ) { return n+1.65*e.length; }, 1.65*L.P.pins.length );
  }

  function shape( L, i ) {
    return L.P.items[i].vars[L.plan.pick[i]||0];
  }

  function columns( L ) {
    L.cols.forEach( function ( list, c ) {
      list.forEach( function ( i ) { L.cI[i] = c; } );
    } );
  }

  /** Side of every port (1 right, -1 left): the one that faces its partners. */
  function sides( L ) {
    var P = L.P;
    var at = L.east;
    var vote = new Float64Array( P.pins.length );

    function col( p ) {
      if( p.item>=0 ) {
        return L.cI[p.item];
      }
      return at[p.k]>0 ? L.C : -1;
    }
    P.pins.forEach( function ( p ) {
      var it = p.item<0 ? null : P.items[p.item];
      var s = 0;
      if( !it ) {
        s = P.side[p.id]||( p.inp ? -1 : 1 );
      } else if( !it.free||!p.nets.length ) {
        s = p.inp ? -1 : 1;
      }
      at[p.k] = s;
    } );
    P.nets.forEach( function ( n ) {
      n.edges.forEach( function ( q ) {
        var d = Math.sign( col( q.b )-col( n.a ) )*n.bus;
        vote[n.a.k] += d;
        vote[q.b.k] -= d;
      } );
    } );
    P.pins.forEach( function ( p ) {
      if( !at[p.k] ) {
        at[p.k] = Math.sign( vote[p.k] );
      }
    } );
    // partners in one column meet on one side, not outside of the last column
    P.nets.forEach( function ( n ) {
      if( !at[n.a.k] ) {
        at[n.a.k] = L.C>1&&L.cI[n.a.item]===L.C-1 ? -1 : 1;
      }
      n.edges.forEach( function ( q ) {
        if( !at[q.b.k] ) {
          at[q.b.k] = at[n.a.k];
        }
      } );
    } );
  }

  /** Ports of opened blocks that need another side than they had inside. */
  function turned( L ) {
    var n = 0;
    L.P.items.forEach( function ( it, i ) {
      var side = it.open&&it.vars[0].side ? shape( L, i ).side : null;
      if( side ) {
        it.pins.forEach( function ( p ) { n += p.nets.length&&side[p.id]!==L.east[p.k] ? 1 : 0; } );
      }
    } );
    return n;
  }

  /** The channel a pin belongs to, and whether it is at its left side. */
  function chanOf( L, p ) {
    if( p.item<0 ) {
      return L.east[p.k]<0 ? 0 : L.C;
    }
    return L.cI[p.item]+( L.east[p.k]>0 ? 1 : 0 );
  }

  function isA( L, p ) {
    return p.item<0 ? L.east[p.k]<0 : L.east[p.k]>0;
  }

  /** Least size of a block; ports of opened blocks are placed inside. */
  function size( L, it, i ) {
    var wide = [0, 0];
    var many = [0, 0];
    var text = [0, 0];
    var s;
    var single;
    if( it.open ) {
      s = shape( L, i );
      L.wI[i] = s.w;
      L.lo[i] = s.h;
      L.pitch[i] = [PP, PP];
      return;
    }
    it.pins.forEach( function ( p ) {
      var k = L.east[p.k]>0 ? 1 : 0;
      many[k] += 1;
      wide[k] = Math.max( wide[k], p.tw );
      text[k] += p.lab ? 1 : 0;
    } );
    if( !it.small ) {
      L.wI[i] = Math.ceil( Math.max( it.tw, wide[0]+wide[1]+22+2*it.pad, 90 ) );
      L.pitch[i] = [PP, PP];
      L.lo[i] = Math.max( 32+PP*Math.max( many[0], many[1], 1 ), grid( it.low+4+it.pad ), stackOf( L, it, i, -1 ), stackOf( L, it, i, 1 ) );
      return;
    }
    // a text on a wire needs room up to the wire above
    s = [text[0]&&many[0]>1 ? PP : U, text[1]&&many[1]>1 ? PP : U];
    L.pitch[i] = s;
    L.wI[i] = Math.ceil( Math.max( it.tw, 44 ) );
    L.lo[i] = Math.max( 32, it.reg ? 0 : grid( it.th ), s[0]*( many[0]-1 )+16, s[1]*( many[1]-1 )+16 )+( it.reg ? 16 : 0 );
    single = it.reg&&many[0]<2&&many[1]<2;
    if( single ) {
      L.lo[i] = 32;
    }
    L.lo[i] = Math.max( L.lo[i], it.reg ? grid( it.low+4+it.pad ) : 0, stackOf( L, it, i, -1 ), stackOf( L, it, i, 1 ) );
  }

  /** Height that the ports of one side need in the order of the RTL. */
  function stackOf( L, it, i, side ) {
    var list = it.pins.filter( function ( p ) { return L.east[p.k]===side; } );
    var y = 0;
    list.forEach( function ( p, r ) { y = r ? y+pace( list[r-1], p, L.pitch[i][side>0 ? 1 : 0] ) : firstOf( it, p ); } );
    return list.length ? y+footOf( it, list[list.length-1] ) : 0;
  }

  /** Level of the first port p below the upper edge. */
  function firstOf( it, p ) {
    var least = HEAD;
    if( !it.small ) {
      return Math.max( least, grid( it.low+5+( p ? p.up : 0 ) ) );
    }
    least = it.reg ? Math.max( 24, grid( it.low+8 ) ) : U;
    // a text on the wire may stand a little higher than the block
    return Math.max( least, p ? grid( p.over-6 ) : 0 );
  }

  /** Room below the last port p. */
  function footOf( it, p ) {
    return Math.max( U, p.down ? grid( p.down+1+it.pad ) : 0, U+it.foot );
  }

  /** Distance between a port and the next one below it. */
  function pace( a, b, pitch ) {
    return Math.max( pitch, grid( a.down+b.up+4 ), grid( b.over+3 ) );
  }

  /** The same three for the ports of the opened block itself. */
  function firstOwn( L, p, side ) {
    if( side ) {
      return Math.max( L.P.head, grid( L.P.low+( p ? p.over : 0 ) ) );
    }
    return Math.max( L.P.first, grid( L.P.low+5+( p ? p.over : 0 ) ) );
  }

  /** Sizes and a first stacking. */
  function stack( L ) {
    L.P.items.forEach( function ( it, i ) {
      size( L, it, i );
      L.hI[i] = L.lo[i];
    } );
    centre( L );
    L.yI = L.y0.slice();
  }

  /** Where the blocks would lie without wires: all columns around a common
      centre line. Blocks with a choice stay close to it. */
  function centre( L ) {
    var head = L.P.head;
    var tall = ( L.opt.h||0 )-head-FOOT;
    var tot = L.cols.map( function ( list ) {
      var t = 24+L.extra;
      return list.reduce( function ( s, i ) { return s+L.hI[i]+t; }, -t );
    } );
    tall = Math.max.apply( null, tot.concat( [tall] ) );
    L.cols.forEach( function ( list, c ) {
      var y = head+Math.floor( ( tall-tot[c] )/16 )*U;
      list.forEach( function ( i ) {
        L.y0[i] = y;
        y += L.hI[i]+24+L.extra;
      } );
    } );
  }

  /** First order of the ports: by the blocks they lead to. */
  function firstLevels( L ) {
    var P = L.P;
    var wish = new Float64Array( P.pins.length );

    function mid( p, self ) {
      return p.item<0 ? self : L.yI[p.item]+L.hI[p.item]/2;
    }
    function order( list ) {
      return list.sort( function ( a, b ) {
        if( a.wired!==b.wired ) {
          return a.wired ? -1 : 1;
        }
        return a.wired ? wish[a.k]-wish[b.k]||a.ref-b.ref||a.k-b.k : a.k-b.k;
      } );
    }
    P.nets.forEach( function ( n ) {
      n.edges.forEach( function ( q ) {
        L.sum[n.a.k] += mid( q.b, mid( n.a, 0 ) );
        L.cnt[n.a.k] += 1;
        L.sum[q.b.k] += mid( n.a, mid( q.b, 0 ) );
        L.cnt[q.b.k] += 1;
      } );
    } );
    P.pins.forEach( function ( p ) {
      wish[p.k] = L.cnt[p.k] ? L.sum[p.k]/L.cnt[p.k] : 0;
      L.sum[p.k] = 0;
      L.cnt[p.k] = 0;
    } );
    P.items.forEach( function ( it, i ) {
      L.oW[i] = it.pins.filter( function ( p ) { return L.east[p.k]<0; } );
      L.oE[i] = it.pins.filter( function ( p ) { return L.east[p.k]>0; } );
      [order( L.oW[i] ), order( L.oE[i] )].forEach( function ( list, s ) {
        list.forEach( function ( p, r ) {
          L.lv[p.k] = r ? L.lv[list[r-1].k]+pace( list[r-1], p, L.pitch[i][s] ) : L.yI[i]+firstOf( it, p );
        } );
      } );
    } );
    // own ports first by what is outside
    P.own.forEach( function ( p ) { wish[p.k] += 1e4*( P.want[p.id]||0 ); } );
    L.own = [-1, 1].map( function ( s ) {
      return order( P.own.filter( function ( p ) { return L.east[p.k]===s; } ) );
    } );
    P.own.forEach( function ( p ) { wish[p.k] -= 1e4*( P.want[p.id]||0 ); } );
    L.own.forEach( function ( list ) {
      var y = L.P.head-PP;
      list.forEach( function ( p, r ) {
        y = Math.max( y+( r ? pace( list[r-1], p, PP ) : PP ), Math.round( wish[p.k]/U )*U );
        L.lv[p.k] = y;
      } );
    } );
  }

  /** Every net is a chain of channels. Choose the gap it uses per column. */
  function route( L ) {
    var used = [];
    L.gapY = L.cols.map( function ( list ) {
      var g = [];
      var r;
      var i;
      if( !list.length ) {
        return [L.P.head];
      }
      g.push( L.yI[list[0]]-16 );
      for( r=1; r<list.length; r++ ) {
        i = list[r-1];
        g.push( ( L.yI[i]+L.hI[i]+L.yI[list[r]] )/2 );
      }
      i = list[list.length-1];
      g.push( L.yI[i]+L.hI[i]+16 );
      return g;
    } );
    L.gapY.forEach( function ( g ) { used.push( new Float64Array( g.length ) ); } );
    L.path = L.P.nets.map( function ( n ) { return chain( L, n, used ); } );
  }

  /** Gaps worth a look: those between the outermost ends, and one more. */
  function near( gaps, lo, hi ) {
    var a = 0;
    var b = gaps.length-1;
    if( lo>hi ) {
      return [a, b];
    }
    while( a<b&&gaps[a+1]<=lo ) {
      a += 1;
    }
    while( b>a&&gaps[b-1]>=hi ) {
      b -= 1;
    }
    return [a, b];
  }

  function chain( L, n, used ) {
    var r = { lo: L.C, hi: 0, g: [], t: [], at: [] };
    var mn = [];
    var mx = [];
    var low = Infinity;
    var high = -Infinity;
    var best = [];
    var from = [];
    var was = [0, 0];
    var now;
    var i;
    var p;
    var h;
    var y;
    var c;
    var m;
    var k;
    var a;
    var b;
    var v;
    var w;
    for( i=0; i<n.pins.length; i++ ) {
      h = chanOf( L, n.pins[i] );
      r.lo = Math.min( r.lo, h );
      r.hi = Math.max( r.hi, h );
    }
    if( r.hi===r.lo ) {
      return r;
    }
    for( h=r.lo; h<=r.hi; h++ ) {
      mn.push( Infinity );
      mx.push( -Infinity );
    }
    for( i=0; i<n.pins.length; i++ ) {
      p = n.pins[i];
      if( p.item>=0 ) {
        h = chanOf( L, p )-r.lo;
        y = L.lv[p.k];
        mn[h] = Math.min( mn[h], y );
        mx[h] = Math.max( mx[h], y );
        low = Math.min( low, y );
        high = Math.max( high, y );
      }
    }
    // shortest vertical way through the gaps, column by column
    for( c=r.lo; c<r.hi; c++ ) {
      i = c-r.lo;
      now = near( L.gapY[c], low, high );
      best.push( [] );
      from.push( [] );
      for( k=now[0]; k<=now[1]; k++ ) {
        y = L.gapY[c][k];
        if( i===0 ) {
          w = Math.max( 0, mx[0]-y, y-mn[0] );
        } else {
          w = Infinity;
          a = Math.min( mn[i], y );
          b = Math.max( mx[i], y );
          for( m=was[0]; m<=was[1]; m++ ) {
            v = L.gapY[c-1][m];
            v = best[i-1][m]+Math.max( b, v )-Math.min( a, v );
            if( v<w ) {
              w = v;
              from[i][k] = m;
            }
          }
        }
        best[i][k] = w+4*used[c][k];
      }
      was = now;
    }
    w = Infinity;
    m = 0;
    i = r.hi-r.lo;
    for( k=was[0]; k<=was[1]; k++ ) {
      y = L.gapY[r.hi-1][k];
      v = best[i-1][k]+Math.max( 0, mx[i]-y, y-mn[i] );
      if( v<w ) {
        w = v;
        m = k;
      }
    }
    for( c=r.hi-1; c>=r.lo; c-- ) {
      r.g[c-r.lo] = m;
      used[c][m] += 1;
      m = c>r.lo ? from[c-r.lo][m] : m;
    }
    return r;
  }

  /** Columns become lists of blocks and passes; channels get nodes with ends. */
  function fill( L ) {
    var P = L.P;
    var pass = L.cols.map( function ( list ) { return slots( 0, 1, list.length+1 ).map( function () { return []; } ); } );
    var h;
    L.el = [];
    L.at = [];
    for( h=0; h<=L.C; h++ ) {
      L.at.push( [] );
    }
    P.nets.forEach( function ( n, k ) {
      var r = L.path[k];
      var ends = [];
      n.pins.forEach( function ( p ) {
        if( p.item>=0 ) {
          ends.push( L.lv[p.k] );
        }
      } );
      ends = ends.length ? mean( ends ) : -1;
      r.t = r.g.map( function ( g, i ) {
        var c = r.lo+i;
        var y = L.gapY[c][g];
        var t = { net: k, i: -1, h: 0, y: 0, n: 0, m: 0, o: 0, tie: 0, before: null, key: ends<0 ? y : ends, small: false };
        pass[c][g].push( t );
        return t;
      } );
    } );
    L.cols.forEach( function ( list, c ) {
      var e = [];
      var r;
      var b;
      for( r=0; r<=list.length; r++ ) {
        pass[c][r].sort( function ( x, y ) { return x.key-y.key||x.net-y.net; } );
        pass[c][r].forEach( spread( L.gapY[c][r], pass[c][r].length ) );
        pass[c][r].forEach( function ( t ) { e.push( t ); } );
        if( r<list.length ) {
          b = { net: -1, i: list[r], h: L.hI[list[r]], y: L.yI[list[r]], n: 0, m: 0, o: 0, tie: 0, before: null, key: 0, small: P.items[list[r]].small };
          L.box[list[r]] = b;
          e.push( b );
        }
      }
      L.el.push( e );
    } );
    P.nets.forEach( function ( n, k ) { ends( L, n, k ); } );
  }

  /** The nodes of a net, one per channel, with all their ends. */
  function ends( L, n, k ) {
    var r = L.path[k];
    var start = chanOf( L, n.a )-r.lo;
    var many = [];
    var sum = 0;
    var before = 0;
    var h;
    r.at = [];
    for( h=r.lo; h<=r.hi; h++ ) {
      r.at.push( { k: k, h: h, A: [], B: [], from: null, f: 1, left: null, right: null } );
      L.at[h].push( r.at[h-r.lo] );
      many.push( 0 );
    }
    n.pins.forEach( function ( p ) {
      var i = chanOf( L, p )-r.lo;
      var end = { e: null, p: p, n: p===n.a ? 0 : 1 };
      ( isA( L, p ) ? r.at[i].A : r.at[i].B ).push( end );
      if( p===n.a ) {
        r.at[i].from = end;
      }
      many[i] += end.n;
      sum += end.n;
    } );
    r.t.forEach( function ( t, i ) {
      var left = { e: t, p: null, n: 0 };
      var right = { e: t, p: null, n: 0 };
      before += many[i];
      r.at[i].B.push( left );
      r.at[i+1].A.push( right );
      if( i>=start ) {
        left.n = sum-before;
        r.at[i+1].from = right;
      } else {
        right.n = before;
        r.at[i].from = left;
      }
    } );
  }

  /** Passes of one gap lie around its middle for a start. */
  function spread( y, n ) {
    return function ( t, i ) { t.y = y+( i-( n-1 )/2 )*0.5; };
  }

  function level( L, a ) {
    return a.p ? L.lv[a.p.k] : a.e.y;
  }

  // ---------------------------------------------------------------- orders
  /** Go through all channels in one direction and sort the ends on the far
      side by the levels on the near side. Goes into opened blocks, too. */
  function sweep( L, right ) {
    var k;
    var h;
    for( k=0; k<=L.C; k++ ) {
      h = right ? k : L.C-k;
      wishes( L, h, right );
      if( right ? h<L.C : h>0 ) {
        sortColumn( L, right ? h : h-1, right );
      } else {
        sortPins( L, L.own[right ? 1 : 0] );
      }
    }
  }

  function wishes( L, h, right ) {
    var list = L.at[h];
    var i;
    var j;
    var q;
    var o;
    var from;
    var to;
    var s;
    var y;
    for( i=0; i<list.length; i++ ) {
      o = list[i];
      from = right ? o.A : o.B;
      to = right ? o.B : o.A;
      s = 0;
      q = from.length ? from : to;
      for( j=0; j<q.length; j++ ) {
        s += level( L, q[j] );
      }
      for( j=0; j<to.length; j++ ) {
        if( from.length ) {
          y = s/from.length;
        } else {
          // only ends on this side: look at the other ones
          y = to.length>1 ? ( s-level( L, to[j] ) )/( to.length-1 ) : s;
        }
        if( to[j].p ) {
          L.sum[to[j].p.k] += y;
          L.cnt[to[j].p.k] += 1;
        } else {
          to[j].e.key = y;
        }
      }
    }
  }

  function sortColumn( L, c, right ) {
    var e = L.el[c];
    var i = 0;
    var j;
    var it;
    var K;
    while( i<e.length ) {
      if( e[i].net>=0 ) {
        j = i+1;
        while( j<e.length&&e[j].net>=0 ) {
          j += 1;
        }
        if( j-i>1 ) {
          sortPasses( e, i, j );
        }
        i = j;
      } else {
        it = e[i].i;
        K = L.kid[it];
        sortPins( L, right ? L.oW[it] : L.oE[it] );
        if( K ) {
          inward( L, it, K, right ? 0 : 1 );
          sweep( K, right );
          outward( L, it, K, right ? 1 : 0 );
        }
        i += 1;
      }
    }
  }

  /** The levels stay where they are, their owners change places. */
  function sortPasses( e, from, to ) {
    var list = e.slice( from, to );
    var y = list.map( function ( t ) { return t.y; } );
    var i;
    list.sort( function ( a, b ) { return a.key-b.key||a.y-b.y; } );
    for( i=0; i<list.length; i++ ) {
      list[i].y = y[i];
      e[from+i] = list[i];
    }
  }

  function sortPins( L, list ) {
    var want = L.P.want;
    var outer = !L.deep&&list.length>0&&list[0].item<0;
    var n = 0;
    var y;
    var part;
    var i;
    while( n<list.length&&list[n].wired ) {
      n += 1;
    }
    if( n>1 ) {
      part = list.slice( 0, n );
      y = part.map( function ( p ) { return L.lv[p.k]; } );
      part.forEach( function ( p ) {
        L.sum[p.k] = L.cnt[p.k] ? L.sum[p.k]/L.cnt[p.k] : L.lv[p.k];
      } );
      part.sort( function ( a, b ) {
        // seen alone, a block keeps to the order of what lies around it
        var far = outer ? ( want[a.id]||0 )-( want[b.id]||0 ) : 0;
        return far||L.sum[a.k]-L.sum[b.k]||a.ref-b.ref||a.k-b.k;
      } );
      for( i=0; i<n; i++ ) {
        list[i] = part[i];
        L.lv[part[i].k] = y[i];
      }
    }
    forget( L, list );
  }

  function forget( L, list ) {
    var i;
    for( i=0; i<list.length; i++ ) {
      L.sum[list[i].k] = 0;
      L.cnt[list[i].k] = 0;
    }
  }

  /** Hand the order of the ports on side s to the opened block K, and back. */
  function inward( L, i, K, s ) {
    K.own[s] = ( s ? L.oE[i] : L.oW[i] ).map( function ( p ) {
      var q = K.P.pins[K.P.of[p.id]];
      K.lv[q.k] = L.lv[p.k]-L.yI[i];
      return q;
    } );
  }

  function outward( L, i, K, s ) {
    var list = K.own[s].map( function ( q ) {
      var p = L.P.pins[L.P.of[q.id]];
      L.lv[p.k] = L.yI[i]+K.lv[q.k];
      return p;
    } );
    if( s ) {
      L.oE[i] = list;
    } else {
      L.oW[i] = list;
    }
  }

  // ---------------------------------------------------------------- levels
  /** All levels of a figure at once, so that the wires become straight. */
  function lift( R ) {
    var y;
    LV.begin();
    R.t = LV.node();
    R.b = LV.node();
    LV.shrink( R.t, R.b, HIGH );
    if( R.opt.h ) {
      LV.below( R.t, R.b, Math.floor( R.opt.h/U ) );
    }
    knit( R );
    y = LV.solve();
    work += 0.45*LV.size().pivots;
    take( R, y );
  }

  /** Wires that run side by side all the way move together: only the first one
      of such a strand gets levels of its own, the others a distance to it. */
  function strands( L ) {
    var P = L.P;
    L.tie.fill( 0 );
    P.pins.forEach( function ( p ) { L.before[p.k] = null; } );
    [L.own, L.oW, L.oE].forEach( function ( set ) {
      set.forEach( function ( list ) {
        var i;
        for( i=1; i<list.length&&list[i].wired; i++ ) {
          L.before[list[i].k] = list[i-1];
        }
      } );
    } );
    L.el.forEach( function ( list ) {
      list.forEach( function ( e, r ) {
        e.tie = 0;
        e.before = r>0&&list[r-1].net>=0 ? list[r-1] : null;
      } );
    } );
    P.nets.forEach( function ( n, k ) {
      L.load[k] = n.bus;
      L.lead[k] = k;
    } );
    P.nets.forEach( function ( n ) {
      var m = partner( L, n );
      if( m ) {
        follow( L, n, m );
      }
    } );
  }

  /** The net above n that takes the same way next to it, or null. */
  function partner( L, n ) {
    var r = L.path[n.k];
    var up = n.pins.length===2 ? L.before[n.a.k] : null;
    var m = up&&up.nets.length===1&&n.a.nets.length===1 ? L.P.nets[up.nets[0]] : null;
    var b = n.pins[1];
    var c;
    var q;
    var i;
    var unlike;
    var forked = !m||m.pins.length!==2||b.nets.length!==1;
    if( forked ) {
      return null;
    }
    c = L.before[b.k];
    q = L.path[m.k];
    unlike = !c||c===up||m.pins.indexOf( c )<0||c.nets.length!==1||q.lo!==r.lo||q.hi!==r.hi;
    if( unlike ) {
      return null;
    }
    for( i=0; i<r.t.length; i++ ) {
      if( r.t[i].before!==q.t[i] ) {
        return null;
      }
    }
    return r.at[0].f===q.at[0].f ? m : null;
  }

  function follow( L, n, m ) {
    var r = L.path[n.k];
    var d = r.t.length ? U : 0;
    var lead = m.k;
    n.pins.forEach( function ( p ) { d = Math.max( d, pace( L.before[p.k], p, pitchOf( L, p ) ) ); } );
    n.pins.forEach( function ( p ) { L.tie[p.k] = d/U; } );
    r.t.forEach( function ( t ) { t.tie = d/U; } );
    // the wire above may follow another one itself
    while( L.lead[lead]!==lead ) {
      lead = L.lead[lead];
    }
    L.lead[n.k] = lead;
    L.load[lead] += L.load[n.k];
    L.load[n.k] = 0;
  }

  function pitchOf( L, p ) {
    return p.item<0 ? PP : L.pitch[p.item][L.east[p.k]>0 ? 1 : 0];
  }

  /** Least distances and pulls of one opened block and of those inside. */
  function knit( L ) {
    var up = L.over;
    strands( L );
    if( up ) {
      // strands outside hold the ports together inside as well
      L.P.own.forEach( function ( p ) {
        var d = up.tie[up.P.of[p.id]];
        L.tie[p.k] = d||L.tie[p.k];
      } );
    }
    LV.below( L.t, L.b, L.P.head/U+2 );
    ownChain( L, 0 );
    ownChain( L, 1 );
    L.el.forEach( function ( list ) {
      var above = L.t;
      var off = 0;
      var d = L.P.head;
      list.forEach( function ( e, r ) {
        if( r>0 ) {
          d = distance( list[r-1], e, L.extra );
        }
        if( e.tie ) {
          e.n = e.before.n;
          e.o = e.before.o+e.tie;
          off = e.o;
          return;
        }
        e.n = LV.node();
        e.o = 0;
        LV.below( above, e.n, d/U+off );
        above = e.n;
        off = 0;
        if( e.i>=0 ) {
          e.m = LV.node();
          knitBlock( L, e );
          above = e.m;
        }
      } );
      if( list.length ) {
        LV.below( above, L.b, ( FOOT+L.P.foot )/U+off );
      }
    } );
    L.at.forEach( function ( list ) {
      list.forEach( function ( o ) {
        if( L.load[o.k] ) {
          ties( L, o, WIRE*L.load[o.k]*o.f );
        }
      } );
    } );
  }

  function knitBlock( L, e ) {
    var it = L.P.items[e.i];
    var K = L.kid[e.i];
    LV.shrink( e.n, e.m, it.cell ? STIFF : GROW );
    LV.pull( e.n, L.t, L.y0[e.i]/U, 1 );
    if( K ) {
      K.t = e.n;
      K.b = e.m;
      knit( K );
      it.pins.forEach( function ( p ) {
        L.np[p.k] = K.np[K.P.of[p.id]];
        L.no[p.k] = K.no[K.P.of[p.id]];
      } );
      return;
    }
    LV.below( e.n, e.m, L.lo[e.i]/U );
    [L.oW[e.i], L.oE[e.i]].forEach( function ( list, s ) {
      if( list.length ) {
        pinChain( L, list, e.n, e.m, firstOf( it, list[0] ), L.pitch[e.i][s], footOf( it, list[list.length-1] ) );
      }
    } );
    if( it.small ) {
      it.pins.forEach( function ( p ) {
        if( p.wired ) {
          LV.pull( L.np[p.k], e.n, Math.floor( L.lo[e.i]/U/2 )-L.no[p.k], 1 );
        }
      } );
    }
  }

  /** Free room between two neighbours of a column, from edge to edge. */
  function distance( a, b, extra ) {
    if( a.net<0&&b.net<0 ) {
      return a.small&&b.small ? Math.max( 16, 16+extra ) : 24+extra;
    }
    return a.net<0||b.net<0 ? 16 : U;
  }

  function ownChain( L, side ) {
    var list = L.own[side];
    if( list.length ) {
      pinChain( L, list, L.t, L.b, firstOwn( L, list[0], side ), PP, U+L.P.foot );
    }
  }

  /** Ports keep their order and pitch; those without a wire come last. */
  function pinChain( L, list, t, b, first, pitch, foot ) {
    var above = t;
    var off = 0;
    var d = first;
    var i = 0;
    var k;
    while( i<list.length&&list[i].wired ) {
      k = list[i].k;
      d = i ? pace( list[i-1], list[i], pitch ) : d;
      if( L.tie[k] ) {
        off += L.tie[k];
        L.np[k] = above;
        L.no[k] = off;
      } else {
        L.np[k] = LV.node();
        L.no[k] = 0;
        LV.below( above, L.np[k], d/U+off );
        above = L.np[k];
        off = 0;
      }
      i += 1;
    }
    d = i ? 0 : d;
    for( k=Math.max( 1, i ); k<list.length; k++ ) {
      d += pace( list[k-1], list[k], pitch );
    }
    LV.below( above, b, ( d+foot )/U+off );
  }

  /** The end where the signal comes in pulls at all other ends. Only those on
      the other side of the channel can lie on the same level. */
  function ties( L, o, force ) {
    var from = o.from;
    var near = o.A.indexOf( from )>=0 ? o.A : o.B;
    var far = near===o.A ? o.B : o.A;
    var all = 0;
    var i;
    for( i=0; i<far.length; i++ ) {
      all += far[i].n;
    }
    for( i=0; i<far.length; i++ ) {
      tie( L, from, far[i], Math.max( 2, force*far[i].n/all ) );
    }
    for( i=0; i<near.length; i++ ) {
      if( near[i]!==from ) {
        tie( L, from, near[i], NEAR );
      }
    }
  }

  function tie( L, a, b, force ) {
    var oa = a.p ? L.no[a.p.k] : a.e.o;
    var ob = b.p ? L.no[b.p.k] : b.e.o;
    LV.pull( a.p ? L.np[a.p.k] : a.e.n, b.p ? L.np[b.p.k] : b.e.n, ob-oa, force );
  }

  /** Read the levels, relative to the upper edge of the opened block. */
  function take( L, y ) {
    var base = y[L.t];
    L.h = ( y[L.b]-base )*U;
    L.el.forEach( function ( list ) {
      list.forEach( function ( e ) {
        var K;
        e.y = ( y[e.n]+e.o-base )*U;
        if( e.i<0 ) {
          return;
        }
        e.h = ( y[e.m]-y[e.n] )*U;
        L.yI[e.i] = e.y;
        L.hI[e.i] = e.h;
        K = L.kid[e.i];
        if( K ) {
          take( K, y );
          outward( L, e.i, K, 0 );
          outward( L, e.i, K, 1 );
          return;
        }
        takePins( L, L.oW[e.i], y, base, e.y+firstOf( L.P.items[e.i], L.oW[e.i][0] ), L.pitch[e.i][0] );
        takePins( L, L.oE[e.i], y, base, e.y+firstOf( L.P.items[e.i], L.oE[e.i][0] ), L.pitch[e.i][1] );
      } );
    } );
    takePins( L, L.own[0], y, base, firstOwn( L, L.own[0][0], 0 ), PP );
    takePins( L, L.own[1], y, base, firstOwn( L, L.own[1][0], 1 ), PP );
  }

  function takePins( L, list, y, base, first, pitch ) {
    var at = first;
    var i;
    for( i=0; i<list.length; i++ ) {
      if( list[i].wired ) {
        at = ( y[L.np[list[i].k]]+L.no[list[i].k]-base )*U;
      } else if( i ) {
        at += pace( list[i-1], list[i], pitch );
      }
      L.lv[list[i].k] = at;
    }
  }

  // ------------------------------------------------- crossings that can go
  /** Crossings and steps that two nets cause in one channel. */
  function knot( L, a, b ) {
    var x = extent( L, a );
    var y = extent( L, b );
    var ab = inside( L, b.A, x )+inside( L, a.B, y );
    var ba = inside( L, a.A, y )+inside( L, b.B, x );
    return Math.min( ab, ba )+( x[1]>x[0] ? 0.4 : 0 )+( y[1]>y[0] ? 0.4 : 0 );
  }

  function extent( L, o ) {
    var lo = Infinity;
    var hi = -Infinity;
    var i;
    var y;
    for( i=0; i<o.A.length; i++ ) {
      y = level( L, o.A[i] );
      lo = Math.min( lo, y );
      hi = Math.max( hi, y );
    }
    for( i=0; i<o.B.length; i++ ) {
      y = level( L, o.B[i] );
      lo = Math.min( lo, y );
      hi = Math.max( hi, y );
    }
    return [lo, hi];
  }

  function inside( L, list, x ) {
    var c = 0;
    var i;
    var y;
    for( i=0; i<list.length; i++ ) {
      y = level( L, list[i] );
      if( y>=x[0]&&y<=x[1] ) {
        c += y>x[0]&&y<x[1] ? 1 : 0.5;
      }
    }
    return c;
  }

  /** Swap neighbouring wires in a gap and neighbouring ports where it helps.
      Returns the number of swaps. */
  function untangle( L ) {
    var n = 0;

    function passes( e ) {
      var i;
      var a;
      var b;
      var ra;
      var rb;
      var c;
      var was;
      var y;
      for( i=1; i<e.length; i++ ) {
        a = e[i-1];
        b = e[i];
        if( a.net>=0&&b.net>=0 ) {
          ra = L.path[a.net];
          rb = L.path[b.net];
          c = ra.t.indexOf( a );
          ra = [ra.at[c], ra.at[c+1]];
          c = rb.t.indexOf( b );
          rb = [rb.at[c], rb.at[c+1]];
          was = knot( L, ra[0], rb[0] )+knot( L, ra[1], rb[1] );
          y = a.y;
          a.y = b.y;
          b.y = y;
          if( knot( L, ra[0], rb[0] )+knot( L, ra[1], rb[1] )<was-0.5 ) {
            e[i-1] = b;
            e[i] = a;
            n += 1;
          } else {
            b.y = a.y;
            a.y = y;
          }
        }
      }
    }
    function ports( list ) {
      var i;
      var a;
      var b;
      var x;
      var y;
      var was;
      var o;
      for( i=1; i<list.length; i++ ) {
        a = list[i-1];
        b = list[i];
        if( a.nets.length===1&&b.nets.length===1 ) {
          x = L.path[a.nets[0]];
          x = x.at[chanOf( L, a )-x.lo];
          y = L.path[b.nets[0]];
          y = y.at[chanOf( L, b )-y.lo];
          was = knot( L, x, y );
          o = L.lv[a.k];
          L.lv[a.k] = L.lv[b.k];
          L.lv[b.k] = o;
          if( knot( L, x, y )<was-0.5 ) {
            list[i-1] = b;
            list[i] = a;
            n += 1;
          } else {
            L.lv[b.k] = L.lv[a.k];
            L.lv[a.k] = o;
          }
        }
      }
    }
    L.el.forEach( passes );
    L.P.items.forEach( function ( it, i ) {
      if( !it.open ) {
        ports( L.oW[i] );
        ports( L.oE[i] );
      }
    } );
    if( L.P.root ) {
      ports( L.own[0] );
      ports( L.own[1] );
    }
    return n;
  }

  // ------------------------------------------------------- tracks and widths
  function tracks( L ) {
    L.cross = 0;
    L.bad = false;
    L.at.forEach( function ( list, h ) {
      var c = channel( list.map( function ( o ) {
        var s = {
          node: o, twin: null, first: false, t: 0, x: 0, lo: 0, hi: 0
         ,L: o.A.map( function ( a ) { return level( L, a ); } )
         ,R: o.B.map( function ( a ) { return level( L, a ); } )
        };
        o.left = s;
        o.right = s;
        return s;
      } ), L.opt.fine ? 8 : 2 );
      L.chans[h] = c;
      L.cross += c.cross;
      L.bad = L.bad||c.bad;
    } );
  }

  /** Columns get their place; a wire keeps clear of texts it would cut. */
  function widths( L ) {
    var P = L.P;
    var x = 0;
    var h;

    // closed blocks fill their column unless that would look odd
    function grow( i ) {
      var it = P.items[i];
      var w = L.colW[L.cI[i]];
      var ok = !it.open&&!it.small&&( w<=L.wI[i]*1.6||w-L.wI[i]<=120 );
      return ok ? w : L.wI[i];
    }
    x = P.pad;
    L.colX = [];
    L.chX = [];
    L.cols.forEach( function ( list, c ) {
      L.colW[c] = list.reduce( function ( w, i ) { return Math.max( w, L.wI[i] ); }, 0 );
    } );
    P.items.forEach( function ( it, i ) {
      L.wide[i] = grow( i );
      L.xI[i] = Math.floor( ( L.colW[L.cI[i]]-L.wide[i] )/2 );
    } );
    for( h=0; h<=L.C; h++ ) {
      x = lane( L, h, x );
    }
    L.w = Math.max( x+P.pad, P.min, L.opt.w||0 );
    P.items.forEach( function ( it, i ) { L.xI[i] += L.colX[L.cI[i]]; } );
  }

  /** Texts at the left (or right) side of a channel: names of own ports, and
      names of wires, which stand beside the port they start at. */
  function texts( L, h, left ) {
    var P = L.P;
    var out = [];
    var c = left ? h-1 : h;
    if( h===( left ? 0 : L.C ) ) {
      L.own[left ? 0 : 1].forEach( function ( p ) {
        if( p.tw ) {
          out.push( { y: L.lv[p.k], w: p.tw+( p.lab ? p.lab+4 : 0 ), h: p.over } );
        }
      } );
    }
    if( c>=0&&c<L.C ) {
      L.cols[c].forEach( function ( i ) {
        // room between the block and the edge of its column
        var air = left ? L.colW[c]-L.xI[i]-L.wide[i] : L.xI[i];
        ( left ? L.oE[i] : L.oW[i] ).forEach( function ( p ) {
          if( p.lab ) {
            out.push( { y: L.lv[p.k], w: p.lab+GL+2-air, h: p.over } );
          }
        } );
      } );
    }
    return out;
  }

  function lane( L, h, from ) {
    var segs = L.chans[h].segs;
    var wide = ( L.opt.wide||0 )+L.P.wide;
    var start = from+( h>0 ? GL : 0 );
    var end = h<L.C ? GL : 0;
    var base = start+U+wide;
    var to = start+U;
    var left = texts( L, h, true );

    function cuts( t, s ) {
      return t.y+2>s.lo&&t.y-t.h-1<s.hi;
    }
    left.forEach( function ( t ) {
      segs.forEach( function ( s ) {
        if( cuts( t, s ) ) {
          base = Math.max( base, from+t.w+4-s.t*U );
        }
      } );
      to = Math.max( to, from+t.w+U );
    } );
    base = Math.ceil( base );
    L.chX.push( base );
    to = Math.max( to, base+Math.max( 0, L.chans[h].levels-1 )*U+U+wide )+end;
    // texts at the right side stand left of the block or of the border
    texts( L, h, false ).forEach( function ( t ) {
      segs.forEach( function ( s ) {
        if( cuts( t, s ) ) {
          to = Math.max( to, base+s.t*U+t.w+4 );
        }
      } );
      left.forEach( function ( q ) {
        var beside = q.y-q.h<t.y+2&&t.y-t.h<q.y+2;
        if( beside ) {
          to = Math.max( to, from+q.w+t.w+6 );
        }
      } );
      to = Math.max( to, from+GL+t.w+4 );
    } );
    to = Math.ceil( to );
    if( h<L.C ) {
      L.colX.push( to );
      return to+L.colW[h];
    }
    return to;
  }

  function pinX( L, p ) {
    var i = p.item;
    var mark = p.mark ? GL : 0;
    if( i<0 ) {
      return L.east[p.k]<0 ? 0 : L.w;
    }
    return L.east[p.k]<0 ? L.xI[i]-mark : L.xI[i]+L.wide[i]+mark;
  }

  /** Wire length, bends, wires against the reading direction, and blocks of
      the same kind in odd order. */
  function measure( L ) {
    L.len = 0;
    L.bends = 0;
    L.back = 0;
    L.swaps = 0;
    L.chans.forEach( function ( c, h ) {
      c.segs.forEach( function ( s ) {
        s.x = L.chX[h]+s.t*U;
        L.len += s.hi-s.lo;
      } );
      c.flat.forEach( function ( s ) { s.x = L.chX[h]; } );
    } );
    L.P.nets.forEach( function ( n, k ) {
      var r = L.path[k];
      n.pins.forEach( function ( p ) { L.len += Math.abs( pinX( L, p )-L.chX[chanOf( L, p )] ); } );
      r.t.forEach( function ( t, i ) { L.len += L.chX[r.lo+i+1]-L.chX[r.lo+i]; } );
      r.at.forEach( function ( o ) { L.bends += steps( L, o ); } );
      n.edges.forEach( function ( q ) { L.back += place( L, q.b )<place( L, n.a ) ? 1 : 0; } );
    } );
    L.cols.forEach( function ( list ) {
      var last = {};
      list.forEach( function ( i ) {
        var key = L.P.items[i].like;
        if( key ) {
          if( last[key]>i ) {
            L.swaps += 1;
          }
          last[key] = i;
        }
      } );
    } );
  }

  /** Bends in one channel, summed over all receivers behind it. */
  function steps( L, o ) {
    var y = level( L, o.from );
    var n = 0;
    function look( a ) {
      n += level( L, a )!==y ? 2*a.n : 0;
    }
    o.A.forEach( look );
    o.B.forEach( look );
    // a wire in two parts has a step more
    return n+( o.left!==o.right ? 2 : 0 );
  }

  function place( L, p ) {
    if( p.item>=0 ) {
      return L.cI[p.item];
    }
    return L.east[p.k]<0 ? -1 : L.C;
  }

  // ------------------------------------------------------------------------
  // emit: drawing data of one opened block
  // ------------------------------------------------------------------------
  function emit( L, ox, oy, G ) {
    var P = L.P;

    function port( p, x ) {
      var s = p.mark ? GL : 0;
      var west = L.east[p.k]<0;
      G.p[p.id] = { x: ox+x-( west ? s : 0 ), y: oy+L.lv[p.k]-s/2, w: s, h: s, side: west ? 'W' : 'E' };
    }
    G.n[P.id] = { x: ox, y: oy, w: L.w, h: L.h };
    P.own.forEach( function ( p ) { port( p, L.east[p.k]<0 ? 0 : L.w ); } );
    P.items.forEach( function ( it, i ) {
      if( !it.open ) {
        G.n[it.id] = { x: ox+L.xI[i], y: oy+L.yI[i], w: L.wide[i], h: L.hI[i] };
        it.pins.forEach( function ( p ) { port( p, L.xI[i]+( L.east[p.k]<0 ? 0 : L.wide[i] ) ); } );
      }
    } );
    P.nets.forEach( function ( n, k ) { wires( L, n, L.path[k], ox, oy, G ); } );
  }

  /** Lines and the text of one net. */
  function wires( L, n, r, ox, oy, G ) {
    var next = {};
    var pts = {};
    var src;

    function key( x, y ) {
      return x+','+y;
    }
    function link( x1, y1, x2, y2 ) {
      var a = key( x1, y1 );
      var b = key( x2, y2 );
      if( a!==b ) {
        pts[a] = [x1, y1];
        pts[b] = [x2, y2];
        next[a] = next[a]||{};
        next[b] = next[b]||{};
        next[a][b] = 1;
        next[b][a] = 1;
      }
    }
    function rail( s ) {
      var ys = s.L.concat( s.R ).sort( function ( a, b ) { return a-b; } );
      var i;
      for( i=1; i<ys.length; i++ ) {
        link( s.x, ys[i-1], s.x, ys[i] );
      }
    }
    r.at.forEach( function ( o ) {
      rail( o.left );
      if( o.left!==o.right ) {
        rail( o.right );
        link( o.left.x, o.left.R[0], o.right.x, o.right.L[0] );
      }
    } );
    r.t.forEach( function ( t, i ) { link( r.at[i].right.x, t.y, r.at[i+1].left.x, t.y ); } );
    n.pins.forEach( function ( p ) {
      var o = r.at[chanOf( L, p )-r.lo];
      link( pinX( L, p ), L.lv[p.k], ( isA( L, p ) ? o.left : o.right ).x, L.lv[p.k] );
    } );
    src = key( pinX( L, n.a ), L.lv[n.a.k] );
    n.edges.forEach( function ( q ) {
      var line = trace( next, src, key( pinX( L, q.b ), L.lv[q.b.k] ) );
      line = straight( line.map( function ( a ) { return pts[a]; } ) );
      G.e[q.e.id] = { pts: [line.map( function ( v ) { return [v[0]+ox, v[1]+oy]; } )], dots: [], lab: [] };
    } );
    if( n.lw ) {
      // beside the port, or beside the name of an own port
      src = n.a.item<0 ? n.a.tw+L.P.pad : 1;
      src = isA( L, n.a ) ? src : -src-n.lw;
      G.e[n.labE].lab.push( { t: n.lab, x: ox+pinX( L, n.a )+src, y: oy+L.lv[n.a.k]-n.lh, w: n.lw, h: n.lh } );
    }
  }

  function trace( next, src, goal ) {
    var from = {};
    var queue = [src];
    var out = [];
    var a;
    function visit( b ) {
      if( !has( from, b ) ) {
        from[b] = a;
        queue.push( b );
      }
    }
    from[src] = '';
    while( queue.length&&!has( from, goal ) ) {
      a = queue.shift();
      Object.keys( next[a]||{} ).forEach( visit );
    }
    a = has( from, goal ) ? goal : '';
    while( a!=='' ) {
      out.unshift( a );
      a = from[a];
    }
    return out;
  }

  /** Drop the points that lie on a straight line. */
  function straight( line ) {
    return line.filter( function ( q, i ) {
      var a = line[i-1];
      var b = line[i+1];
      if( !a||!b ) {
        return true;
      }
      return !( ( a[0]===q[0]&&q[0]===b[0] )||( a[1]===q[1]&&q[1]===b[1] ) );
    } );
  }

  function passes( pts, x, y ) {
    var i;
    var inX;
    var inY;
    for( i=1; i<pts.length; i++ ) {
      inX = x>=Math.min( pts[i-1][0], pts[i][0] )&&x<=Math.max( pts[i-1][0], pts[i][0] );
      inY = y>=Math.min( pts[i-1][1], pts[i][1] )&&y<=Math.max( pts[i-1][1], pts[i][1] );
      if( inX&&inY ) {
        return true;
      }
    }
    return false;
  }

  /** Dots where wires with a port in common part or meet. A thick wire owns the
      dot, so that it is drawn in its size. */
  function dots( V, G ) {
    var hubs = {};
    var seen = {};
    V.edges.forEach( function ( e ) {
      G.e[e.id].dots = [];
      [e.a, e.b].forEach( function ( p ) {
        var k = e.box+'\n'+p;
        ( hubs[k] = hubs[k]||[] ).push( e );
      } );
    } );
    Object.keys( hubs ).filter( function ( k ) { return hubs[k].length>1; } ).forEach( function ( k ) {
      var list = hubs[k];
      var at = { rows: {}, cols: {} };   // corners and ends by their level and by x
      var next = {};
      function link( a, b ) {
        var i = a.join( ',' );
        var j = b.join( ',' );
        next[i] = next[i]||{ q: a, to: {} };
        next[j] = next[j]||{ q: b, to: {} };
        next[i].to[j] = 1;
        next[j].to[i] = 1;
      }
      list.forEach( function ( e ) {
        G.e[e.id].pts[0].forEach( function ( q ) {
          ( at.rows[q[1]] = at.rows[q[1]]||[] ).push( q );
          ( at.cols[q[0]] = at.cols[q[0]]||[] ).push( q );
        } );
      } );
      list.forEach( function ( e ) {
        var pts = G.e[e.id].pts[0];
        pts.slice( 1 ).forEach( function ( b, i ) {
          var a = pts[i];
          var c = a[1]===b[1] ? 0 : 1;
          // from one of the points on this piece to the next one
          var on = ( c ? at.cols[a[0]] : at.rows[a[1]] ).filter( function ( q ) { return q[c]>=Math.min( a[c], b[c] )&&q[c]<=Math.max( a[c], b[c] ); } );
          on.sort( function ( p, q ) { return p[c]-q[c]; } ).forEach( function ( q, n ) {
            if( n&&q[c]!==on[n-1][c] ) {
              link( on[n-1], q );
            }
          } );
        } );
      } );
      Object.keys( next ).forEach( function ( j ) {
        var q = next[j].q;
        var id = list[0].box+'\n'+j;
        var on;
        if( seen[id]||Object.keys( next[j].to ).length<3 ) {
          return;
        }
        seen[id] = 1;
        on = list.filter( function ( e ) { return passes( G.e[e.id].pts[0], q[0], q[1] ); } );
        G.e[( on.filter( function ( e ) { return e.cls==='bus'; } )[0]||on[0] ).id].dots.push( [q[0], q[1]] );
      } );
    } );
  }

  // ------------------------------------------------------------------------
  // search for the best arrangement
  // ------------------------------------------------------------------------
  // what every wire having a crossing, a bend, or running against the reading
  // direction costs, as a share of the size of the figure
  var CROSS = 1;
  var BEND = 2;
  var BACK = 0.2;
  var FULL = 0.5;

  /** Width of the frame around a figure. Without a frame (ratio 0) a wide
      figure is as good as a tall one is bad, near the usual shape of a screen. */
  function scale( w, h, ratio ) {
    return ratio ? Math.max( w, h*ratio ) : Math.sqrt( ( w*w+WIDE*WIDE*h*h )/2 );
  }

  /** Lower is better: the size needed in the frame, then the wiring. */
  function price( P, m, ratio, margin ) {
    var n = P.weight;
    var size = scale( m.w+margin, m.h+margin, ratio );
    var sum = size*( 1+CROSS*m.cross/n+BEND*( m.bends+0.5*m.turns )/n+BACK*m.back/n+0.0005*m.swaps )+0.3*m.len/n;
    // in a frame the size decides how large the texts are
    return ( ratio ? sum*Math.pow( size/1000, FULL ) : sum )+( m.bad ? 1e6 : 0 );
  }

  function sign( plan ) {
    return plan.cols.map( function ( c ) { return c.join( ',' ); } ).join( '|' )+'#'+plan.pick.join( ',' );
  }

  /** Items in the order of the signal flow, with their distance from the input. */
  function flow( P ) {
    var n = P.items.length;
    var out = [];
    var rank = new Array( n ).fill( 0 );
    var din = new Array( n ).fill( 0 );
    var dout = new Array( n ).fill( 0 );
    var open = {};
    var left = [];
    var right = [];
    var pos = [];
    var seq;
    var i;
    for( i=0; i<n; i++ ) {
      out.push( {} );
      open[i] = 1;
    }
    P.nets.forEach( function ( t ) {
      t.edges.forEach( function ( e ) {
        var a = t.a.item;
        var b = e.b.item;
        var ok = a>=0&&b>=0&&a!==b;
        if( ok ) {
          out[a][b] = ( out[a][b]||0 )+t.bus;
          dout[a] += t.bus;
          din[b] += t.bus;
        }
      } );
    } );
    function take( k ) {
      delete open[k];
      Object.keys( open ).forEach( function ( q ) {
        din[q] -= out[k][q]||0;
        dout[q] -= out[q][k]||0;
      } );
    }
    function step() {
      var keys = Object.keys( open );
      var sinks = keys.filter( function ( k ) { return dout[k]<1e-9; } );
      var best;
      if( sinks.length&&sinks.length<keys.length ) {
        sinks.forEach( function ( k ) {
          right.unshift( Number( k ) );
          take( k );
        } );
        return;
      }
      best = keys.filter( function ( k ) { return din[k]<1e-9; } )[0];
      if( best===undefined ) {
        // a loop: start where most wires leave and few arrive
        best = keys.reduce( function ( a, b ) { return dout[b]-din[b]>dout[a]-din[a]+1e-9 ? b : a; } );
      }
      left.push( Number( best ) );
      take( best );
    }
    while( Object.keys( open ).length ) {
      step();
    }
    seq = left.concat( right );
    seq.forEach( function ( k, r ) { pos[k] = r; } );
    seq.forEach( function ( k ) {
      Object.keys( out[k] ).forEach( function ( q ) {
        if( pos[q]>pos[k] ) {
          rank[q] = Math.max( rank[q], rank[k]+1 );
        }
      } );
    } );
    seq.sort( function ( a, b ) { return rank[a]-rank[b]||pos[a]-pos[b]; } );
    return { seq: seq, rank: rank };
  }


  /** Arrangements to start from. */
  function seeds( P, ratios, old ) {
    var f = flow( P );
    var n = P.items.length;
    var top = Math.max.apply( null, f.rank.concat( [0] ) )+1;
    var list = old ? [old] : [];
    var high = P.items.map( function ( it ) { return ( it.open ? it.vars[0].h : it.h )+24; } );
    var wide = P.items.map( function ( it ) { return ( it.open ? it.vars[0].w : it.w )+60; } );
    var total = high.reduce( function ( a, b ) { return a+b; }, 0 );
    var pick = P.items.map( function () { return 0; } );
    var counts = {};
    var first = 1;

    function add( cols ) {
      list.push( { cols: cols.filter( function ( q ) { return q.length>0; } ), pick: pick.slice() } );
    }
    // neighbours in the flow fill one column after the other
    function fold( order, k ) {
      var cols = [[]];
      var acc = 0;
      order.forEach( function ( i ) {
        var full = acc+high[i]/2>total/k&&cols.length<k;
        if( full ) {
          cols.push( [] );
          acc = 0;
        }
        cols[cols.length-1].push( i );
        acc += high[i];
      } );
      add( cols );
    }
    // the flow starts again at the left when the frame is full
    function wrap( k ) {
      var cols = slots( 0, 1, k ).map( function () { return []; } );
      f.seq.forEach( function ( i ) { cols[f.rank[i]%k].push( i ); } );
      add( cols );
    }
    if( !n ) {
      add( [] );
      return list;
    }
    // the most likely number of columns comes first
    ratios.forEach( function ( r, i ) {
      var mid = Math.round( Math.sqrt( ( r||WIDE )*total/mean( wide ) ) );
      var k;
      first = i ? first : mid;
      for( k=mid-3; k<=mid+4; k++ ) {
        counts[Math.max( 1, Math.min( n, k ) )] = 1;
      }
    } );
    counts[Math.min( n, top )] = 1;
    Object.keys( counts ).map( Number ).sort( function ( a, b ) { return Math.abs( a-first )-Math.abs( b-first ); } ).forEach( function ( k ) {
      fold( f.seq, k );
      if( k<top ) {
        wrap( k );
      }
      if( n>12 ) {
        fold( f.seq.slice().sort( function ( a, b ) { return wide[b]-wide[a]; } ), k );
      }
    } );
    return list;
  }

  /** A random neighbour of an arrangement. */
  function mutate( P, plan, rand, opens ) {
    var q = { cols: plan.cols.map( function ( c ) { return c.slice(); } ), pick: plan.pick.slice() };
    var n = P.items.length;
    var r = rand();
    var a;
    var b;
    var t;
    var c;

    function any( k ) {
      return Math.floor( rand()*k );
    }
    function find( i ) {
      var k;
      for( k=0; k<q.cols.length; k++ ) {
        if( q.cols[k].indexOf( i )>=0 ) {
          return [k, q.cols[k].indexOf( i )];
        }
      }
      return null;
    }
    if( opens.length&&r<0.2 ) {
      a = opens[any( opens.length )];
      q.pick[a] = any( P.items[a].vars.length );
      if( n<2||rand()<0.6 ) {
        return q;
      }
      r = rand();
    }
    /** One of two connected blocks goes beside the other one. */
    function beside( e, turn ) {
      var other = e[turn ? 0 : 1];
      var self = e[turn ? 1 : 0];
      var from = find( self );
      var at;
      var high;
      var k;
      var i = 0;
      var alone;
      q.cols[from[0]].splice( from[1], 1 );
      at = find( other );
      high = q.cols[at[0]].slice( 0, at[1] ).reduce( above, 0 );
      k = at[0]+( rand()<0.5 ? -1 : 1 );
      alone = k<0||k===q.cols.length||rand()<0.1;
      if( alone ) {
        q.cols.splice( Math.max( at[0], k ), 0, [self] );
        return;
      }
      while( i<q.cols[k].length&&high>0 ) {
        high = high-above( 0, q.cols[k][i] );
        i += high>-above( 0, q.cols[k][i] )/2 ? 1 : 0;
      }
      q.cols[k].splice( i, 0, self );
    }
    function above( sum, i ) {
      var it = P.items[i];
      return sum+24+( it.open ? it.vars[q.pick[i]||0].h : it.h );
    }
    if( n<2 ) {
      return q;
    }
    if( P.links.length&&rand()<GUIDE ) {
      beside( P.links[any( P.links.length )], rand()<0.5 );
    } else if( r<0.45 ) {
      // one block to another place
      a = any( n );
      t = find( a );
      q.cols[t[0]].splice( t[1], 1 );
      if( rand()<0.14 ) {
        q.cols.splice( any( q.cols.length+1 ), 0, [a] );
      } else {
        c = rand()<0.55 ? t[0]+any( 3 )-1 : any( q.cols.length );
        c = Math.max( 0, Math.min( q.cols.length-1, c ) );
        q.cols[c].splice( any( q.cols[c].length+1 ), 0, a );
      }
    } else if( r<0.76 ) {
      // two blocks change places
      a = find( any( n ) );
      b = find( any( n ) );
      t = q.cols[a[0]][a[1]];
      q.cols[a[0]][a[1]] = q.cols[b[0]][b[1]];
      q.cols[b[0]][b[1]] = t;
    } else if( r<0.87 ) {
      // two columns change places
      a = any( q.cols.length );
      b = any( q.cols.length );
      t = q.cols[a];
      q.cols[a] = q.cols[b];
      q.cols[b] = t;
    } else {
      // the end of one column goes to its neighbour
      a = any( q.cols.length );
      b = a+( rand()<0.5 ? -1 : 1 );
      t = q.cols[a].splice( any( q.cols[a].length ) );
      if( b<0||b>=q.cols.length ) {
        q.cols.splice( Math.max( 0, b ), 0, t );
      } else {
        q.cols[b] = rand()<0.5 ? t.concat( q.cols[b] ) : q.cols[b].concat( t );
      }
    }
    q.cols = q.cols.filter( function ( list ) { return list.length>0; } );
    return q;
  }


  /** Share of the blocks that sit in another place. */
  function differ( a, b ) {
    var at = {};
    var n = 0;
    var d = 0;
    a.cols.forEach( function ( c, k ) { c.forEach( function ( i, r ) { at[i] = k+':'+r; } ); } );
    b.cols.forEach( function ( c, k ) {
      c.forEach( function ( i, r ) {
        n += 1;
        d += at[i]===k+':'+r ? 0 : 1;
      } );
    } );
    return n ? d/n : 0;
  }

  /** Neighbourhoods of an arrangement: [upper, lower, 0] and [left, right, 1]. */
  function relations( plan ) {
    var out = [];
    plan.cols.forEach( function ( c, k ) {
      var next = plan.cols[k+1];
      c.forEach( function ( i, r ) {
        if( r>0 ) {
          out.push( [c[r-1], i, 0] );
        }
        if( next ) {
          out.push( [i, next[Math.min( r, next.length-1 )], 1] );
        }
      } );
    } );
    return out;
  }

  /** Share of these neighbourhoods that another arrangement breaks. */
  function broken( rel, plan ) {
    var col = [];
    var row = [];
    var n = 0;
    plan.cols.forEach( function ( c, k ) {
      c.forEach( function ( i, r ) {
        col[i] = k;
        row[i] = r;
      } );
    } );
    rel.forEach( function ( q ) {
      var kept = q[2] ? col[q[0]]<col[q[1]] : col[q[0]]===col[q[1]]&&row[q[0]]<row[q[1]];
      n += kept ? 0 : 1;
    } );
    return rel.length ? n/rel.length : 0;
  }


  /** Simulated annealing over the arrangements of one opened block. Returns
      for each ratio a list of good ones, best first. A generator, so that the
      caller can pause it. */
  function* explore( P, ratios, opt ) {
    var memo = {};
    var all = [];
    var opens = [];
    var start = seeds( P, ratios, opt.old );
    var rand = opt.rand;
    var out = [];
    var i;
    var k;
    var m;
    var runs;
    var cur;
    var next;
    var temp;
    var cool;
    var steps;
    var begun = work;
    var many = opt.runs;
    // a known arrangement is kept unless a new one is clearly better
    var rel = opt.old&&opt.stay ? relations( opt.old ) : null;

    function look( plan ) {
      var id = sign( plan );
      var L;
      var o;
      if( !has( memo, id ) ) {
        L = realize( P, plan, {} );
        o = { plan: plan, w: L.w, h: L.h, cross: L.cross, bends: L.bends, len: L.len, back: L.back, swaps: L.swaps, turns: turned( L ), bad: L.bad };
        o.far = rel ? broken( rel, plan ) : 0;
        P.items.forEach( function ( it, q ) {
          var v;
          if( it.open ) {
            v = it.vars[plan.pick[q]||0];
            o.cross += v.cross;
            o.bends += v.bends;
            o.len += v.len;
            o.back += v.back;
          }
        } );
        memo[id] = o;
        all.push( o );
      }
      return memo[id];
    }
    function rate( o, r ) {
      return price( P, o, r, opt.margin )*( 1+o.far*( opt.stay||0 ) );
    }
    function sorted( r ) {
      return all.slice().sort( function ( a, b ) { return rate( a, r )-rate( b, r ); } );
    }
    P.items.forEach( function ( it, q ) {
      if( it.open&&it.vars.length>1 ) {
        opens.push( q );
      }
    } );
    for( i=0; i<start.length&&( i<2||work-begun<opt.units/2 ); i++ ) {
      look( start[i] );
      yield all.length;
    }
    // so many steps fit into the budget; if few, all from the best start
    steps = Math.floor( ( opt.units-work+begun )*all.length/( ( work-begun )*ratios.length*many ) );
    if( steps<40 ) {
      steps *= many;
      many = 1;
    }
    steps = Math.max( 0, Math.min( opt.steps, steps ) );
    cool = Math.pow( 0.02, 1/Math.max( 1, steps ) );
    for( k=0; k<ratios.length; k++ ) {
      runs = sorted( ratios[k] ).slice( 0, many );
      for( m=0; m<runs.length; m++ ) {
        cur = runs[m];
        temp = 0.04*rate( cur, ratios[k] );
        for( i=0; i<steps; i++ ) {
          next = look( mutate( P, cur.plan, rand, opens ) );
          if( rand()<Math.exp( ( rate( cur, ratios[k] )-rate( next, ratios[k] ) )/temp ) ) {
            cur = next;
          }
          temp *= cool;
          yield all.length;
        }
      }
      out.push( choose( sorted( ratios[k] ), ratios[k] ) );
    }
    // the best one, followed by good ones that look different
    function choose( list, r ) {
      var good = [];
      var q;
      for( q=0; q<list.length&&good.length<opt.keep; q++ ) {
        if( good.length&&rate( list[q], r )>1.5*rate( good[0], r ) ) {
          break;
        }
        if( good.every( apart( list[q] ) ) ) {
          good.push( list[q] );
        }
      }
      return good;
    }
    function apart( a ) {
      return function ( b ) { return differ( a.plan, b.plan )>=0.5; };
    }
    return out;
  }

  // ------------------------------------------------------------------------
  // whole view
  // ------------------------------------------------------------------------
  /** Opened blocks from the inside to the outside, with their problems. */
  function prepare( V, S ) {
    var box = {};
    var at = {};
    var tall = {};
    var list;
    RC.texts( V, S );
    V.edges.forEach( function ( e ) {
      ( box[e.box] = box[e.box]||[] ).push( e );
      // a text stands on the wire beside the port where the wire starts
      if( e.label ) {
        tall[e.a] = Math.max( tall[e.a]||0, RC.over( e.z||1 ) );
      }
    } );
    list = V.order.filter( function ( id ) { return V.nodes[id].open; } ).reverse().map( function ( id ) {
      at[id] = problem( V, id, box[id]||[], S, tall );
      return at[id];
    } );
    list.forEach( function ( P ) {
      P.items.forEach( function ( it ) {
        it.sub = it.open ? at[it.id] : null;
        if( it.sub ) {
          // a port of an opened block may have its wires outside or inside
          it.pins.forEach( function ( p ) {
            var q = it.sub.pins[it.sub.of[p.id]];
            q.wired = p.wired||q.wired;
            p.wired = q.wired;
          } );
          P.weight += it.sub.weight;
        }
      } );
      guessSize( P );
    } );
    return list;
  }

  /** A size for the first arrangements around an opened block. */
  function guessSize( P ) {
    var area = 0;
    P.items.forEach( function ( it ) {
      var v = it.sub ? it.sub.guess : it;
      it.vars = it.sub ? [v] : null;
      area += ( v.w+60 )*( v.h+40 );
    } );
    P.guess = { w: Math.max( P.min, Math.ceil( Math.sqrt( area*2 ) ) ), h: U*Math.ceil( ( 60+Math.max( Math.sqrt( area/2 ), PP*P.own.length/2 ) )/U ) };
  }

  /** The arrangement of P: from the names, else a first guess. */
  function planOf( P, map, ratio ) {
    var known = fromName( P, map );
    return known ? known.plan : seeds( P, [ratio], null )[0];
  }

  /** Turn the ports of opened blocks to their partners, from the outside to
      the inside. Returns how many wired ones have changed their side. */
  function turn( list, map, ratio ) {
    var n = 0;
    list.slice().reverse().forEach( function ( P ) {
      var L = P.items.some( function ( it ) { return it.open; } ) ? outline( P, planOf( P, map, ratio ), {} ) : null;
      P.items.forEach( function ( it ) {
        var at = {};
        if( it.sub ) {
          it.pins.forEach( function ( p ) {
            n += p.nets.length&&it.sub.side[p.id]!==L.east[p.k] ? 1 : 0;
            it.sub.side[p.id] = L.east[p.k];
            if( p.nets.length ) {
              at[p.id] = outside( L, p );
            }
          } );
          it.sub.want = ranks( at );
        }
      } );
    } );
    return n;
  }

  /** Whole numbers from 1 on in the order of the values. */
  function ranks( at ) {
    var out = {};
    var keys = Object.keys( at ).sort( function ( a, b ) { return at[a]-at[b]; } );
    keys.forEach( function ( k, i ) {
      var last = i ? keys[i-1] : '';
      out[k] = i ? out[last]+( at[k]>at[last] ? 1 : 0 ) : 1;
    } );
    return out;
  }

  /** Where the partners of a port lie: the middle of their blocks. */
  function outside( L, p ) {
    var list = [];
    p.nets.forEach( function ( k ) {
      var r = L.path[k];
      var o = r.at[chanOf( L, p )-r.lo];
      var far = isA( L, p ) ? o.B : o.A;
      ( far.length ? far : o.A.concat( o.B ) ).forEach( function ( a ) {
        if( a.p&&a.p.item>=0 ) {
          list.push( L.yI[a.p.item]+L.hI[a.p.item]/2 );
        } else {
          list.push( level( L, a ) );
        }
      } );
    } );
    return Math.round( mean( list ) );
  }

  /** What the block around an opened block needs to know about it. */
  function face( L, o ) {
    var side = {};
    L.P.own.forEach( function ( p ) { side[p.id] = L.east[p.k]; } );
    return { w: L.w, h: L.h, side: side, cross: o.cross, bends: o.bends, len: o.len, back: o.back };
  }

  /** Arrangement by names, so that it survives in the saved view. */
  function byName( P, plan, map ) {
    map[P.id] = plan.cols.map( function ( c ) {
      return c.map( function ( i ) { return P.items[i].id.slice( P.id.length ); } );
    } );
    P.items.forEach( function ( it, i ) {
      if( it.open ) {
        Object.assign( map, it.vars[plan.pick[i]||0].map );
      }
    } );
    return map;
  }

  /** Read such an arrangement. Blocks that are new get a place at the end,
      blocks that are gone or listed twice are passed over. */
  function fromName( P, map ) {
    var at = {};
    var seen = {};
    var cols;
    var rest;
    if( !map||!map[P.id] ) {
      return null;
    }
    P.items.forEach( function ( it ) { at[it.id.slice( P.id.length )] = it.k; } );
    cols = map[P.id].map( function ( c ) {
      var got = [];
      c.forEach( function ( n ) {
        if( has( at, n )&&!seen[at[n]] ) {
          seen[at[n]] = 1;
          got.push( at[n] );
        }
      } );
      return got;
    } ).filter( function ( c ) { return c.length>0; } );
    rest = P.items.map( function ( it ) { return it.k; } ).filter( function ( k ) { return !seen[k]; } );
    if( rest.length ) {
      cols.push( rest );
    }
    return { plan: { cols: cols, pick: P.items.map( function () { return 0; } ) }, exact: !rest.length };
  }

  /** Search an arrangement. ratio 0: no frame. opt: { seed, effort, old, stay };
      stay is the advantage that a new arrangement needs over the old one.
      Returns a list of arrangements (by name), best first. */
  function* search( V, S, ratio, opt ) {
    var list = prepare( V, S );
    var rand = rng( opt.seed );
    var units = BUDGET*( opt.effort||1 );
    var until = work+units;
    var nested = list.length>1;
    var map = opt.old||null;
    var out = [];
    var k;
    turn( list, map, ratio );
    // the sides of an opened block follow from its place, its place depends on
    // its size, and that on the sides: a few rounds settle this
    for( k=0; k<3; k++ ) {
      out = yield* tour( list, ratio, {
        rand: rand, units: nested ? units*TOURS[k] : units*0.6, old: map, stay: opt.stay||0
      } );
      if( !nested||!turn( list, out[0], ratio ) ) {
        break;
      }
      map = out[0];
    }
    return yield* refine( list, out, ratio, { rand: rand, units: until-work, old: opt.old, stay: opt.stay||0, effort: opt.effort||1 } );
  }

  /** The tours look at one opened block after the other. Now all of them are
      seen together: small changes anywhere, judged by the whole figure. */
  function* refine( list, maps, ratio, opt ) {
    var rated = [];
    var store = {};
    var begun = work;
    var rel;
    var steps;
    var i;
    var cur;
    var best;
    var next;
    var map;

    // a known arrangement is kept unless a new one is clearly better
    function strayed( map ) {
      var n = 0;
      var far = 0;
      list.forEach( function ( P, k ) {
        if( rel[k] ) {
          n += rel[k].length;
          far += rel[k].length*broken( rel[k], planOf( P, map, ratio ) );
        }
      } );
      return n ? far/n : 0;
    }
    function look( map ) {
      return { map: map, price: compose( list, map, ratio, 0, store ).got.price*( 1+opt.stay*strayed( map ) ) };
    }
    rel = list.map( function ( P ) {
      var known = opt.stay ? fromName( P, opt.old ) : null;
      return known ? relations( known.plan ) : null;
    } );
    for( i=0; i<maps.length&&( !i||work-begun<opt.units/3 ); i++ ) {
      rated.push( look( maps[i] ) );
      yield i;
    }
    rated.sort( function ( a, b ) { return a.price-b.price; } );
    steps = Math.floor( Math.min( opt.effort*STEPS*list.length, ( opt.units-work+begun )*i/( work-begun ) ) );
    cur = rated[0];
    best = cur;
    for( i=0; i<steps; i++ ) {
      map = change( list, cur.map, ratio, opt.rand );
      if( map ) {
        next = look( map );
        if( next.price<cur.price||opt.rand()<Math.exp( ( cur.price-next.price )/( HEAT*cur.price*( 1-i/steps ) ) ) ) {
          cur = next;
          best = cur.price<best.price ? cur : best;
        }
      }
      yield i;
    }
    rated[0] = best;
    return rated.map( function ( q ) { return q.map; } ).concat( maps.slice( rated.length ) );
  }

  /** The same arrangement with a change in one of the opened blocks. */
  function change( list, map, ratio, rand ) {
    var total = list.reduce( function ( n, P ) { return n+P.items.length; }, 0 );
    var at = rand()*total;
    var k = 0;
    var P;
    var plan;
    var next;
    while( at>=list[k].items.length ) {
      at -= list[k].items.length;
      k += 1;
    }
    P = list[k];
    plan = planOf( P, map, ratio );
    next = mutate( P, plan, rand, [] );
    if( sign( next )===sign( plan ) ) {
      return null;
    }
    map = Object.assign( {}, map );
    map[P.id] = next.cols.map( function ( c ) {
      return c.map( function ( i ) { return P.items[i].id.slice( P.id.length ); } );
    } );
    return map;
  }

  /** One search through all opened blocks, from the inside to the outside. */
  function* tour( list, ratio, opt ) {
    var share = budget( list, opt.units );
    var faces = {};
    var begun = work;
    var due = 0;
    var k;
    var P;
    var old;
    var found;
    function give( it ) {
      if( it.open ) {
        it.vars = faces[it.id];
      }
    }
    function shapeOf( good ) {
      var b = good[0];
      var f = face( realize( P, b.plan, { fine: true } ), b );
      f.map = byName( P, b.plan, {} );
      return f;
    }
    for( k=0; k<list.length; k++ ) {
      P = list[k];
      P.items.forEach( give );
      old = fromName( P, opt.old );
      // what the blocks before did not use is left for this one
      due += share[k].units;
      found = yield* explore( P, P.root ? [ratio] : INNER, {
        margin: P.root ? 2*EDGE : 0, runs: P.root ? 3 : 2, steps: share[k].steps, units: Math.max( 1, due-work+begun ), keep: P.root ? 8 : 1
       ,rand: opt.rand, old: old ? old.plan : null, stay: opt.stay
      } );
      if( P.root ) {
        return found[0].map( function ( g ) { return byName( P, g.plan, {} ); } );
      }
      faces[P.id] = unique( found.map( shapeOf ) );
      yield 0;
    }
    return [];
  }

  function unique( list ) {
    return list.filter( function ( a, i ) {
      return list.every( function ( b, j ) { return i===j||!( b.w<=a.w&&b.h<=a.h )||( b.w===a.w&&b.h===a.h&&i<j ); } );
    } );
  }

  /** Most steps per run for every opened block, and its part of the units. */
  function budget( list, units ) {
    var want = list.map( function ( P, k ) {
      var n = P.items.length;
      var last = k===list.length-1;
      return { steps: n<2 ? 0 : Math.ceil( Math.min( 420, 45*n )*( last ? 1 : 0.4 ) ), size: ( last ? 1 : 2 )*( P.pins.length+P.items.length+1 ) };
    } );
    var sum = want.reduce( function ( n, q ) { return n+q.size*( q.steps+1 ); }, 0 );
    want.forEach( function ( q ) { q.units = units*q.size*( q.steps+1 )/sum; } );
    return want;
  }

  // ------------------------------------------------------------------------
  // the figure
  // ------------------------------------------------------------------------
  /** Realize an arrangement of all opened blocks. What a block looks like when
      it is seen alone is kept in the store and used again. */
  function compose( list, map, ratio, rounds, store ) {
    var at = {};
    var all;
    turn( list, map, ratio );
    all = list.map( function ( P ) {
      var L;
      P.items.forEach( function ( it ) { it.vars = it.open ? [at[it.id].face] : null; } );
      L = alone( P, planOf( P, map, ratio ), store );
      P.items.forEach( function ( it, i ) {
        L.kid[i] = it.open ? at[it.id] : null;
        if( it.open ) {
          at[it.id].over = L;
        }
      } );
      at[P.id] = L;
      return L;
    } );
    all.forEach( function ( L ) { L.deep = true; } );
    return { all: all, R: all[all.length-1], got: polish( all, all[all.length-1], ratio, rounds ) };
  }

  function alone( P, plan, store ) {
    var key = '';
    var L;
    if( store ) {
      key = P.id+'#'+sign( plan )+'#'+P.own.map( function ( p ) { return P.side[p.id]+','+P.want[p.id]; } ).join( ' ' );
      key += '#'+P.items.map( function ( it ) { return it.open ? it.vars[0].w+'x'+it.vars[0].h : ''; } ).join( ',' );
      L = store[key];
    }
    if( L ) {
      L.deep = false;
      restore( L, L.first );
      return L;
    }
    L = realize( P, plan, { fine: !store } );
    L.face = face( L, L );
    if( store ) {
      L.first = keep( L );
      store[key] = L;
    }
    return L;
  }

  /** Draw an arrangement. With a ratio the figure gets exactly this ratio. */
  function draw( V, S, ratio, map ) {
    var c = compose( prepare( V, S ), map, ratio, 3 );
    var R = c.R;
    var G;
    if( ratio ) {
      stretch( c, ratio );
    }
    G = { n: {}, p: {}, e: {}, w: R.w+2*EDGE, h: R.h+2*EDGE, cross: c.got.cross, bends: c.got.bends };
    ( function walk( L, x, y ) {
      emit( L, x, y, G );
      L.kid.forEach( function ( K, i ) {
        if( K ) {
          walk( K, x+L.xI[i], y+L.yI[i] );
        }
      } );
    }( R, EDGE, EDGE ) );
    dots( V, G );
    return G;
  }

  /** Improve the orders and levels of all opened blocks together. Without
      rounds this is only a quick look, good enough to compare arrangements. */
  function polish( all, R, ratio, rounds ) {
    var best = null;
    var begun = work;
    var k;

    function rated() {
      var got = rateAll( all, R, ratio );
      if( !best||got.price<best.price-1e-9 ) {
        best = got;
        best.kept = all.map( keep );
      }
    }
    if( !rounds ) {
      all.forEach( firm );
      sweep( R, true );
      sweep( R, false );
      lift( R );
      all.forEach( untangle );
      all.forEach( loosen );
      lift( R );
      return rateAll( all, R, ratio );
    }
    for( k=0; k<rounds&&work-begun<BUDGET/4; k++ ) {
      if( k ) {
        all.forEach( route );
        all.forEach( fill );
      }
      all.forEach( firm );
      sweep( R, true );
      sweep( R, false );
      liftAll( all, R );
      rated();
      all.forEach( loosen );
      liftAll( all, R );
      rated();
    }
    all.forEach( function ( L, i ) { restore( L, best.kept[i] ); } );
    return rateAll( all, R, ratio );
  }

  function liftAll( all, R ) {
    lift( R );
    if( all.reduce( function ( n, L ) { return n+untangle( L ); }, 0 ) ) {
      lift( R );
    }
  }

  /** Give the figure exactly the ratio: free height goes between the blocks,
      free width into the channels. */
  function stretch( c, ratio ) {
    var R = c.R;
    var need = Math.max( R.w+2*EDGE, ( R.h+2*EDGE )*ratio );
    var W = Math.round( need )-2*EDGE;
    var H = Math.round( need/ratio )-2*EDGE;
    var most = Math.max.apply( null, R.cols.map( function ( list ) { return list.length; } ).concat( [1] ) );
    var gap = Math.max( 0, Math.min( 64, Math.floor( ( H-R.h )/( most+1 )/U )*U ) );

    if( !taller( c, ratio, W, H, gap )&&gap ) {
      taller( c, ratio, W, H, 0 );
    }
    R.opt.w = W;
    R.opt.wide = Math.max( 0, Math.floor( ( W-R.w )/( 2*R.C+2 ) ) );
    judge( R );
    R.w = Math.max( R.w, W );
    R.h = Math.max( R.h, H );
  }

  /** Try the full height of the frame. False if this makes the wires worse. */
  function taller( c, ratio, W, H, gap ) {
    var R = c.R;
    var kept = c.all.map( keep );
    var tall = Math.floor( H/U )*U;
    var got;
    var fits;
    var same;
    if( tall<=R.h ) {
      return true;
    }
    R.opt.h = tall;
    R.extra += gap;
    centre( R );
    liftAll( c.all, R );
    got = rateAll( c.all, R, ratio );
    fits = R.w<=W&&R.h<=tall;
    same = got.bends<=c.got.bends&&got.cross<=c.got.cross+1&&!got.bad;
    if( fits&&same ) {
      c.got = got;
      return true;
    }
    R.opt.h = 0;
    R.extra -= gap;
    centre( R );
    c.all.forEach( function ( L, i ) { restore( L, kept[i] ); } );
    rateAll( c.all, R, ratio );
    return false;
  }

  /** All wires pull with full force. */
  function firm( L ) {
    L.at.forEach( function ( list ) {
      list.forEach( function ( o ) { o.f = 1; } );
    } );
  }

  /** Wires that cannot be straight give way to those that can. */
  function loosen( L ) {
    L.at.forEach( function ( list ) {
      list.forEach( function ( o ) {
        var x = extent( L, o );
        o.f = SLACK/( SLACK+( x[1]-x[0] )/U );
      } );
    } );
  }

  /** Tracks and widths from the inside to the outside, and the price of all. */
  function rateAll( all, R, ratio ) {
    var o = { w: 0, h: 0, cross: 0, bends: 0, len: 0, back: 0, swaps: 0, turns: 0, bad: false, price: 0 };
    all.forEach( function ( L ) {
      L.kid.forEach( function ( K, i ) {
        if( K ) {
          L.wI[i] = K.w;
        }
      } );
      judge( L );
      o.cross += L.cross;
      o.bends += L.bends;
      o.len += L.len;
      o.back += L.back;
      o.swaps += L.swaps;
      o.bad = o.bad||L.bad;
    } );
    o.w = R.w;
    o.h = R.h;
    o.price = price( R.P, o, ratio, 2*EDGE );
    return o;
  }

  /** Remember all levels and orders of an opened block. */
  function keep( L ) {
    return {
      h: L.h, lv: L.lv.slice(), yI: L.yI.slice(), hI: L.hI.slice(), oW: L.oW.map( copy ), oE: L.oE.map( copy ), own: L.own.map( copy )
     ,path: L.path, at: L.at, box: L.box, el: L.el.map( copy ), y: L.el.map( function ( e ) { return e.map( function ( t ) { return [t.y, t.h]; } ); } )
    };
  }

  function copy( list ) {
    return list.slice();
  }

  function restore( L, q ) {
    L.h = q.h;
    L.lv.set( q.lv );
    L.yI = q.yI.slice();
    L.hI = q.hI.slice();
    L.oW = q.oW.map( copy );
    L.oE = q.oE.map( copy );
    L.own = q.own.map( copy );
    L.path = q.path;
    L.at = q.at;
    L.box = q.box;
    L.el = q.el.map( copy );
    L.el.forEach( function ( e, c ) {
      e.forEach( function ( t, i ) {
        t.y = q.y[c][i][0];
        t.h = q.y[c][i][1];
      } );
    } );
  }

  /** Compare two drawings of the same view: lower is better. */
  function quality( V, G, ratio ) {
    var n = Math.max( 4, V.edges.length );
    return scale( G.w, G.h, ratio )*( 1+CROSS*G.cross/n+BEND*G.bends/n );
  }

  return { search: search, draw: draw, dots: dots, quality: quality, rng: rng };
}() );
if( typeof module!=='undefined' ) {
  module.exports = RL;
}
