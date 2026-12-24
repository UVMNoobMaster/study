/* rtlsch levels: heights of blocks, ports and wires in one calculation.
   Finds whole numbers y[i] that keep every least distance
     y[b]-y[a] >= d
   and make the sum of all pulls as small as possible:
     w*|y[a]-y[b]-k|   two ends of a wire want the same level
     c*y[a]            a block should not grow without a reason
   The dual of this problem is a minimum cost flow. It is solved by the primal
   network simplex method with a strongly feasible spanning tree, kept as
   thread, reverse thread, number of successors and last successor. The levels
   are the node potentials of the best flow. No DOM access here. */
var RN = ( function () {
  'use strict';

  var FULL = 1e15;     // capacity of an arc without a limit
  var LOWER = 1;
  var TREE = 0;
  var UPPER = -1;
  var UP = 1;          // the arc to the parent leads upwards
  var DOWN = -1;

  var n = 0;           // nodes, and the root of the tree is node n
  var m = 0;           // arcs; the artificial ones follow behind them
  // arcs
  var src = new Int32Array( 1024 );
  var dst = new Int32Array( 1024 );
  var cost = new Float64Array( 1024 );
  var cap = new Float64Array( 1024 );
  var flow = new Float64Array( 1024 );
  var state = new Int8Array( 1024 );
  // nodes
  var sup = new Float64Array( 512 );
  var pot = new Float64Array( 512 );
  var parent = new Int32Array( 512 );
  var pred = new Int32Array( 512 );
  var way = new Int8Array( 512 );
  var thread = new Int32Array( 512 );
  var back = new Int32Array( 512 );
  var count = new Int32Array( 512 );
  var last = new Int32Array( 512 );
  var dirty = new Int32Array( 512 );
  // the pivot
  var enter = 0;
  var join = 0;
  var delta = 0;
  var uIn = 0;
  var vIn = 0;
  var uOut = 0;
  var next = 0;
  var pivots = 0;

  function larger( old, size ) {
    var fresh = new old.constructor( Math.max( size, old.length*2 ) );
    fresh.set( old );
    return fresh;
  }

  function roomForArcs( size ) {
    if( src.length<size ) {
      src = larger( src, size );
      dst = larger( dst, size );
      cost = larger( cost, size );
      cap = larger( cap, size );
      flow = larger( flow, size );
      state = larger( state, size );
    }
  }

  function roomForNodes( size ) {
    if( sup.length<size ) {
      sup = larger( sup, size );
      pot = larger( pot, size );
      parent = larger( parent, size );
      pred = larger( pred, size );
      way = larger( way, size );
      thread = larger( thread, size );
      back = larger( back, size );
      count = larger( count, size );
      last = larger( last, size );
      dirty = larger( dirty, size );
    }
  }

  // ------------------------------------------------------------ the problem
  function begin() {
    n = 0;
    m = 0;
  }

  /** A new unknown level. */
  function node() {
    roomForNodes( n+2 );
    sup[n] = 0;
    n += 1;
    return n-1;
  }

  function arc( a, b, c, u ) {
    roomForArcs( m+1 );
    src[m] = a;
    dst[m] = b;
    cost[m] = c;
    cap[m] = u;
    m += 1;
  }

  // All numbers of a problem are whole: only then the levels are whole, and
  // only then the solver is certain to come to an end.
  /** b lies at least d below a. */
  function below( a, b, d ) {
    arc( a, b, -Math.ceil( d-1e-6 ), FULL );
  }

  /** a wants to lie k below b (k = 0: on the same level), with force w. */
  function pull( a, b, k, w ) {
    var f = Math.max( 1, Math.round( w ) );
    arc( a, b, Math.round( k ), 2*f );
    sup[a] += f;
    sup[b] -= f;
  }

  /** Every step that b moves away from a costs w (b must lie below a). */
  function shrink( a, b, w ) {
    var f = Math.round( w );
    sup[a] += f;
    sup[b] -= f;
  }

  // -------------------------------------------------------------- the solver
  function start() {
    var big = 1;
    var i;
    var e;
    for( e=0; e<m; e++ ) {
      big = Math.max( big, Math.abs( cost[e] ) );
      flow[e] = 0;
      state[e] = LOWER;
    }
    big = ( big+1 )*( n+1 );
    roomForArcs( m+n );
    for( i=0; i<n; i++ ) {
      e = m+i;
      parent[i] = n;
      pred[i] = e;
      thread[i] = i+1;
      back[i+1] = i;
      count[i] = 1;
      last[i] = i;
      state[e] = TREE;
      cap[e] = FULL;
      if( sup[i]>=0 ) {
        way[i] = UP;
        pot[i] = 0;
        src[e] = i;
        dst[e] = n;
        flow[e] = sup[i];
        cost[e] = 0;
      } else {
        way[i] = DOWN;
        pot[i] = big;
        src[e] = n;
        dst[e] = i;
        flow[e] = -sup[i];
        cost[e] = big;
      }
    }
    parent[n] = -1;
    pred[n] = -1;
    thread[n] = 0;
    back[0] = n;
    count[n] = n+1;
    last[n] = n-1;
    pot[n] = 0;
    next = 0;
    pivots = 0;
  }

  /** The arc with the worst price within a block of arcs. */
  function findEnter( block ) {
    // local names, because this is the innermost loop of the program
    var a = src;
    var b = dst;
    var c = cost;
    var s = state;
    var p = pot;
    var size = m;
    var worst = 0;
    var best = -1;
    var left = block;
    var e = next;
    var i;
    var r;
    for( i=0; i<size; i++ ) {
      r = s[e]*( c[e]+p[a[e]]-p[b[e]] );
      if( r<worst ) {
        worst = r;
        best = e;
      }
      e += 1;
      if( e===size ) {
        e = 0;
      }
      left -= 1;
      if( left===0 ) {
        if( best>=0 ) {
          break;
        }
        left = block;
      }
    }
    next = e;
    enter = best;
    return best>=0;
  }

  function findJoin() {
    var u = src[enter];
    var v = dst[enter];
    while( u!==v ) {
      if( count[u]<count[v] ) {
        u = parent[u];
      } else {
        v = parent[v];
      }
    }
    join = u;
  }

  /** The arc that limits the flow around the cycle. */
  function findLeave() {
    var first = state[enter]===LOWER ? src[enter] : dst[enter];
    var second = state[enter]===LOWER ? dst[enter] : src[enter];
    var hit = 0;
    var u;
    var d;
    delta = cap[enter];
    for( u=first; u!==join; u=parent[u] ) {
      d = way[u]===DOWN ? cap[pred[u]]-flow[pred[u]] : flow[pred[u]];
      if( d<delta ) {
        delta = d;
        uOut = u;
        hit = 1;
      }
    }
    for( u=second; u!==join; u=parent[u] ) {
      d = way[u]===UP ? cap[pred[u]]-flow[pred[u]] : flow[pred[u]];
      if( d<=delta ) {
        delta = d;
        uOut = u;
        hit = 2;
      }
    }
    uIn = hit===1 ? first : second;
    vIn = hit===1 ? second : first;
    return hit>0;
  }

  function changeFlow( change ) {
    var val = state[enter]*delta;
    var u;
    if( delta>0 ) {
      flow[enter] += val;
      for( u=src[enter]; u!==join; u=parent[u] ) {
        flow[pred[u]] -= way[u]*val;
      }
      for( u=dst[enter]; u!==join; u=parent[u] ) {
        flow[pred[u]] += way[u]*val;
      }
    }
    if( change ) {
      state[enter] = TREE;
      state[pred[uOut]] = flow[pred[uOut]]===0 ? LOWER : UPPER;
    } else {
      state[enter] = -state[enter];
    }
  }

  function hang( u ) {
    parent[u] = vIn;
    pred[u] = enter;
    way[u] = u===src[enter] ? UP : DOWN;
  }

  /** Cut the tree at uOut and hang the loose part below vIn. */
  function changeTree() {
    var oldBack = back[uOut];
    var oldCount = count[uOut];
    var oldLast = last[uOut];
    var vOut = parent[uOut];
    var limit;
    var tail;
    var u;

    if( uIn===uOut ) {
      hang( uIn );
      if( thread[vIn]!==uOut ) {
        u = thread[oldLast];
        thread[oldBack] = u;
        back[u] = oldBack;
        u = thread[vIn];
        thread[vIn] = uOut;
        back[uOut] = vIn;
        thread[oldLast] = u;
        back[u] = oldLast;
      }
    } else {
      turnStem( oldBack, oldLast );
      count[uIn] = oldCount;
    }

    // last successors on the way from vIn and from vOut to the root
    limit = last[join]===vIn ? join : -1;
    tail = last[uOut];
    for( u=vIn; u!==-1&&last[u]===vIn; u=parent[u] ) {
      last[u] = tail;
    }
    if( join!==oldBack&&vIn!==oldBack ) {
      for( u=vOut; u!==limit&&last[u]===oldLast; u=parent[u] ) {
        last[u] = oldBack;
      }
    } else if( tail!==oldLast ) {
      for( u=vOut; u!==limit&&last[u]===oldLast; u=parent[u] ) {
        last[u] = tail;
      }
    }
    for( u=vIn; u!==join; u=parent[u] ) {
      count[u] += oldCount;
    }
    for( u=vOut; u!==join; u=parent[u] ) {
      count[u] -= oldCount;
    }
  }

  /** The nodes between uIn and uOut change places with their parents. */
  function turnStem( oldBack, oldLast ) {
    var go = oldBack===vIn ? thread[oldLast] : thread[vIn];
    var stem = uIn;
    var above = vIn;
    var end = last[uIn];
    var after = thread[end];
    var k = 0;
    var sum = 0;
    var tail;
    var before;
    var up;
    var u;
    var p;
    var i;

    thread[vIn] = uIn;
    dirty[k] = vIn;
    k += 1;
    while( stem!==uOut ) {
      up = parent[stem];
      thread[end] = up;
      dirty[k] = end;
      k += 1;
      before = back[stem];
      thread[before] = after;
      back[after] = before;
      parent[stem] = above;
      above = stem;
      stem = up;
      end = last[stem]===last[above] ? back[above] : last[stem];
      after = thread[end];
    }
    parent[uOut] = above;
    thread[end] = go;
    back[go] = end;
    last[uOut] = end;
    if( oldBack!==vIn ) {
      thread[oldBack] = after;
      back[after] = oldBack;
    }
    for( i=0; i<k; i++ ) {
      back[thread[dirty[i]]] = dirty[i];
    }
    tail = last[uOut];
    u = uOut;
    p = parent[u];
    while( u!==uIn ) {
      pred[u] = pred[p];
      way[u] = -way[p];
      sum += count[u]-count[p];
      count[u] = sum;
      last[p] = tail;
      u = p;
      p = parent[u];
    }
    hang( uIn );
  }

  function changeLevels() {
    var d = pot[vIn]-pot[uIn]-way[uIn]*cost[enter];
    var end = thread[last[uIn]];
    var u;
    for( u=uIn; u!==end; u=thread[u] ) {
      pot[u] += d;
    }
  }

  /** Best levels, seen from node 0. */
  function solve() {
    var y = new Float64Array( n );
    var block;
    var change;
    var i;
    if( !n ) {
      return y;
    }
    start();
    block = Math.max( 10, Math.floor( Math.sqrt( m ) ) );
    while( findEnter( block ) ) {
      findJoin();
      change = findLeave();
      if( delta>=FULL/2 ) {
        throw new Error( 'levels: the distances contradict each other' );
      }
      changeFlow( change );
      if( change ) {
        changeTree();
        changeLevels();
      }
      pivots += 1;
    }
    for( i=0; i<n; i++ ) {
      y[i] = pot[0]-pot[i];
    }
    return y;
  }

  return {
    begin: begin, node: node, below: below, pull: pull, shrink: shrink, solve: solve
   ,size: function () { return { nodes: n, arcs: m, pivots: pivots }; }
  };
}() );
if( typeof module!=='undefined' ) {
  module.exports = RN;
}
