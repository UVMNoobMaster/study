/* rtlsch weave : adds power intent and timing constraints to a view.
   power()  puts the cells of the UPF into the wires, connects their control
            signals, and draws supplies from the VDD terminals to the blocks
   timing() writes clocks, delays and exceptions of the SDC to ports and wires
   Both only add to the view of RC.build(). No DOM access. */
var RW = ( function () {
  'use strict';

  var join = RU.join;
  var uniq = RU.uniq;
  // colours of power domains, light enough for black text
  var DOMS = ['#f4c95d', '#8ecae6', '#a5d6a7', '#f3a6b0', '#c3b1e1', '#f6b26b', '#80cbc4', '#d4d49a', '#b0bec5', '#e6b8a2'];
  // colours of clocks, all of them green as long as there are few
  var CLKS = ['#12893b', '#0e8f8f', '#6f8f00', '#00695c', '#4c9a2a', '#2f7f6f', '#8a7a00', '#3a7d44'];

  function has( o, k ) {
    return Object.prototype.hasOwnProperty.call( o, k );
  }

  function domColour( d ) {
    return DOMS[d.k%DOMS.length];
  }

  // ------------------------------------------------------------------------
  // power intent
  // ------------------------------------------------------------------------
  function power( M, S, V ) {
    var U = M.U;
    var state = S.pw ? U.evaluate( S.pw ) : null;
    var only = S.sup==='only';
    var count = 0;
    var ends = {};
    var made = {};

    V.pw = state;
    V.edges.forEach( function ( e ) {
      ( ends[e.a] = ends[e.a]||[] ).push( e );
      ( ends[e.b] = ends[e.b]||[] ).push( e );
    } );

    // ---- building blocks ----
    function node( id, box, o ) {
      var up = V.nodes[box];
      o.id = id;
      o.parent = box;
      o.mid = up.mid;
      o.mod = up.mod;
      o.ports = [];
      o.kids = [];
      V.nodes[id] = o;
      V.order.push( id );
      up.kids.push( id );
      return o;
    }
    function port( id, key, o ) {
      var pid = id+'|'+key;
      if( !has( V.ports, pid ) ) {
        o.id = pid;
        o.key = key;
        o.node = id;
        o.range = '';
        o.nc = false;
        V.ports[pid] = o;
        V.nodes[id].ports.push( pid );
      }
      return pid;
    }
    function pin( id, key, d, cls ) {
      return port( id, key, { kind: 'pin', name: '', d: d, cls: cls, w: 1, pin: key } );
    }
    function edge( box, a, b, o ) {
      var e = Object.assign( { id: 'u'+count, a: a, b: b, box: box, mod: V.nodes[box].mod, nets: {}, label: '', ix: [] }, o );
      count += 1;
      V.edges.push( e );
      ( ends[a] = ends[a]||[] ).push( e );
      ( ends[b] = ends[b]||[] ).push( e );
      return e;
    }
    /** A closed block that shows only what the UPF puts into it. */
    function semi( n ) {
      if( !n.open ) {
        n.open = true;
        n.semi = true;
      }
    }

    // ---- cells at the borders of domains ----
    function border( n ) {
      var map = U.cells( n.path );
      if( !Object.keys( map ).length ) {
        return;
      }
      n.ports.slice().forEach( function ( pid ) {
        var p = V.ports[pid];
        var names = ( p.members||( p.src ? [p.src] : [] ) ).map( function ( q ) { return q.n; } );
        ['out', 'in'].forEach( function ( side ) {
          var hits = [];
          var box = side==='out' ? n.parent : n.id;
          var wires;
          var bare;
          names.forEach( function ( name ) {
            ( map[name]||[] ).forEach( function ( c ) {
              var old = hits.filter( function ( h ) { return h.s===c.s; } )[0];
              if( c.side!==side ) {
                return;
              }
              if( !old ) {
                old = { s: c.s, k: c.k, list: [] };
                hits.push( old );
              }
              old.list.push( name );
            } );
          } );
          if( !hits.length||!box ) {
            return;
          }
          wires = ( ends[pid]||[] ).filter( function ( e ) { return e.box===box; } );
          // without a wire in the figure only a remark is left
          bare = !wires.length&&( side==='out'||p.word||( n.open&&!n.semi ) );
          if( bare ) {
            if( n.id!==V.root||side==='in' ) {
              p.note = ( p.note ? p.note+' ' : '' )+'['+kinds( hits )+']';
              p.cells = ( p.cells||[] ).concat( hits );
            }
            return;
          }
          if( side==='in' ) {
            semi( n );
          }
          insert( n, p, side, box, hits, names.length, wires );
        } );
      } );
    }
    function kinds( hits ) {
      return hits.map( function ( h ) { return h.k; } ).filter( uniq ).join( '+' );
    }
    function insert( n, p, side, box, hits, of, wires ) {
      var id = p.id+'~'+side;
      var cls = p.kind==='bus' ? 'bus' : p.cls;
      var c = node( id, box, { kind: 'iso', name: hits[0].s.n, hits: hits, of: of, at: p.id, side: side } );
      var near = '';
      var far = '';
      var nets = {};
      var out = p.d==='o'===( side==='out' );
      // the signal runs from the block to the cell, or the other way round
      var first = wires.filter( function ( e ) { return e.a===p.id; } ).length>0||( !wires.length&&!out );
      near = pin( id, 'n', first ? 'i' : 'o', cls );
      far = pin( id, 'f', first ? 'o' : 'i', cls );
      wires.forEach( function ( e ) {
        var t;
        if( ( e.a===p.id )!==first ) {
          // an undirected bundle can be drawn from either end
          t = e.a;
          e.a = e.b;
          e.b = t;
        }
        if( first ) {
          e.a = far;
        } else {
          e.b = far;
        }
        ( ends[far] = ends[far]||[] ).push( e );
        Object.assign( nets, e.nets );
      } );
      ends[p.id] = ( ends[p.id]||[] ).filter( function ( e ) { return wires.indexOf( e )<0; } );
      if( !wires.length ) {
        ( p.members||[p.src] ).forEach( function ( q ) { nets[q.n] = [0, q.w]; } );
      }
      edge( box, first ? p.id : near, first ? near : p.id, {
        cls: wires.length ? wires[0].cls : cls, nets: nets, ix: wires.reduce( function ( all, e ) { return all.concat( e.ix||[] ); }, [] ).filter( uniq ), cut: wires.length>0&&wires.every( function ( e ) { return e.cut; } )
      } );
      c.on = activity( hits.map( function ( h ) { return h.k==='ISO' ? h.s : null; } ).filter( Boolean ) );
      hits.forEach( function ( h ) {
        ( h.s.sig||[] ).forEach( function ( q ) { control( q, box, id, 'en:'+q.t, c ); } );
      } );
    }
    function activity( list ) {
      var v = state ? list.map( function ( s ) { return state.iso[s.full]; } ) : [];
      if( !v.length ) {
        return null;
      }
      return v.indexOf( 1 )>=0 ? 1 : ( v.indexOf( null )>=0 ? null : 0 );
    }

    // ---- control signals ----
    function control( q, box, id, key, c ) {
      var pid;
      if( only&&c.kind!=='psw' ) {
        return;
      }
      if( S.upc!=='line' ) {
        c.ctl = ( c.ctl||[] ).concat( [q.t.split( '/' ).pop()] ).filter( uniq );
        return;
      }
      pid = source( q, box );
      if( pid ) {
        wire( box, pid, pin( id, key, 'i', 'ctl' ), q );
      }
    }
    function wire( box, a, b, q ) {
      var k = a+'>'+b;
      var name = q.t.split( '/' ).pop();
      var nets = {};
      if( made[k] ) {
        return;
      }
      made[k] = 1;
      nets[name] = [0, 1];
      edge( box, a, b, { cls: 'ctl', upf: 'ctl', nets: nets, sig: q, on: state&&has( state.sig, U.id( q ) ) ? state.sig[U.id( q )] : null } );
    }
    /** Where a control signal can be taken at a level: an output of a block, an
        input of the outer block, or a port that only the UPF asks for. */
    function source( q, box ) {
      var names = U.names( q );
      var id = U.origin( q )||q.t;
      var k = box+'#'+id;
      var short = q.t.split( '/' ).pop();
      var n = V.nodes[box];
      var hit = '';
      var kid;
      if( has( made, k ) ) {
        return made[k];
      }
      made[k] = '';
      hit = driver( n, names );
      if( !hit ) {
        kid = n.semi ? null : n.kids.map( function ( x ) { return V.nodes[x]; } ).filter( function ( x ) { return x.kind==='inst'&&below( x.path, names ); } )[0];
        if( kid ) {
          // the signal is made deeper inside and gets no port in the RTL
          hit = port( kid.id, '~'+short, { kind: 'port', name: short, d: 'o', cls: 'ctl', w: 1, upf: 'ctl', sig: q } );
          if( kid.open&&!kid.semi ) {
            made[k] = hit;
            kid = source( q, kid.id );
            if( kid&&kid!==hit ) {
              wire( V.ports[hit].node, kid, hit, q );
            }
          }
        } else {
          hit = port( box, '~'+short, { kind: 'port', name: short, d: 'i', cls: 'ctl', w: 1, upf: 'ctl', sig: q } );
          if( n.parent ) {
            kid = source( q, n.parent );
            if( kid&&kid!==hit ) {
              wire( n.parent, kid, hit, q );
            }
          }
        }
      }
      made[k] = hit;
      return hit;
    }
    function below( path, names ) {
      var k = join( path );
      return Object.keys( names ).some( function ( x ) { return x.indexOf( k+'/' )===0||x.indexOf( k+'|' )===0; } );
    }
    function driver( n, names ) {
      var hit = '';
      function carries( pid, d ) {
        var p = V.ports[pid];
        var x = V.nodes[p.node];
        var list = p.members||( p.src ? [p.src] : [] );
        return !p.upf&&list.some( function ( m ) { return names[join( x.path )+'|'+m.n]&&( m.d===d||m.d==='io' ); } );
      }
      n.ports.some( function ( pid ) {
        hit = carries( pid, 'i' ) ? pid : '';
        return !!hit;
      } );
      if( hit||n.semi ) {
        return hit;
      }
      n.kids.some( function ( kid ) {
        var k = V.nodes[kid];
        var regs;
        if( k.kind==='inst' ) {
          k.ports.some( function ( pid ) {
            hit = carries( pid, 'o' ) ? pid : '';
            return !!hit;
          } );
        } else if( k.kind==='reg' ) {
          hit = names[join( n.path )+'|'+k.name] ? pin( kid, 'q:', 'o', 'sig' ) : '';
        } else if( k.kind==='cloud' ) {
          regs = M.mod( n.mid ).regs;
          hit = k.regs.some( function ( i ) { return names[join( n.path )+'|'+regs[i].n]; } )||k.combs.some( function ( i ) { return M.mod( n.mid ).comb[i].out.some( function ( o ) { return names[join( n.path )+'|'+o[0]]; } ); } ) ? pin( kid, 'q:~', 'o', 'sig' ) : '';
        } else if( k.kind==='comb' ) {
          hit = k.comb.out.some( function ( o ) { return names[join( n.path )+'|'+o[0]]; } ) ? pin( kid, 'q:~', 'o', 'sig' ) : '';
        }
        return !!hit;
      } );
      return hit;
    }

    // ---- retention ----
    function keep( n ) {
      var regs = M.mod( n.mid ).regs;
      var in1;
      if( n.open&&!n.semi ) {
        n.kids.slice().forEach( function ( kid ) {
          var k = V.nodes[kid];
          var list = k.kind==='reg' ? [k.reg] : ( k.kind==='cloud' ? k.regs.map( function ( i ) { return regs[i]; } ) : [] );
          var seen = {};
          list.forEach( function ( r ) {
            var s = U.kept( n.path, r );
            if( s ) {
              seen[s.full] = seen[s.full]||{ s: s, n: 0, w: 0 };
              seen[s.full].n += 1;
              seen[s.full].w += r.w;
            }
          } );
          retain( k, Object.keys( seen ).map( function ( x ) { return seen[x]; } ), n.id );
        } );
        return;
      }
      in1 = U.keptIn( n.path );
      Object.keys( in1 ).forEach( function ( x ) {
        var c;
        semi( n );
        c = node( n.id+'~ret:'+in1[x].s.n, n.id, { kind: 'ret', name: in1[x].s.n } );
        retain( c, [in1[x]], n.id );
      } );
    }
    function retain( k, list, box ) {
      if( !list.length ) {
        return;
      }
      k.ret = list;
      list.forEach( function ( q ) {
        ['save', 'restore', 'hold'].forEach( function ( w ) {
          if( q.s[w] ) {
            control( q.s[w], box, k.id, w, k );
          }
        } );
        if( S.sup&&q.s.rail ) {
          k.rails = ( k.rails||[] ).concat( [q.s.rail] ).filter( uniq );
        }
      } );
    }

    // ---- supplies ----
    /** Rails that a part of the design needs from outside. */
    function needs( path ) {
      var k = join( path );
      var out = {};
      var doms = {};
      function add( r, why ) {
        out[r.id] = out[r.id]||{ r: r, main: false };
        out[r.id].main = out[r.id].main||why;
      }
      [k].concat( U.inner( path ) ).forEach( function ( x ) {
        var d = U.domainOf( x.split( '/' ) );
        if( d ) {
          doms[d.full] = d;
        }
      } );
      Object.keys( doms ).forEach( function ( x ) {
        add( doms[x].rail, true );
        if( S.gnd&&doms[x].gnd ) {
          add( doms[x].gnd, true );
        }
      } );
      Object.keys( U.keptIn( path ) ).forEach( function ( x ) {
        if( U.keptIn( path )[x].s.rail ) {
          add( U.keptIn( path )[x].s.rail, false );
        }
      } );
      U.sw.forEach( function ( s ) {
        var at = join( s.scope );
        if( at===k||at.indexOf( k+'/' )===0 ) {
          s.outs.forEach( function ( q ) { delete out[U.rail( q.k ).id]; } );
          s.ins.forEach( function ( q ) { add( U.rail( q.k ), true ); } );
        }
      } );
      return Object.keys( out ).map( function ( x ) { return out[x]; } );
    }
    function railText( r ) {
      var volt = state&&state.volt[r.id]!==null&&state.volt[r.id]!==undefined ? state.volt[r.id] : r.v;
      if( state&&state.rail[r.id]==='off' ) {
        return r.n+' OFF';
      }
      return r.n+( volt!==null&&!r.gnd ? ' '+volt+' V' : '' );
    }
    /** The longest text that any state gives a supply. */
    function railRoom( r ) {
      return Math.max.apply( null, [RC.cols( r.n+' OFF' ), RC.cols( r.n+( r.v!==null&&!r.gnd ? ' '+r.v+' V' : '' ) )].concat( Object.keys( r.vals ).map( function ( k ) {
        return r.vals[k].v===null||r.gnd ? 0 : RC.cols( r.n+' '+r.vals[k].v+' V' );
      } ) ) );
    }
    /** Name of the supply at a block: that of its own UPF port, if it has one. */
    function padName( r, path ) {
      var k = join( path );
      var own = r.mem.map( function ( m ) { return m.slice( 0, 2 )==='p:' ? U.sports[m.slice( 2 )] : null; } ).filter( function ( q ) { return q&&!q.sw&&join( q.scope )===k; } )[0];
      return own ? own.n : r.n;
    }
    function supplyPort( id, r, d, text, most ) {
      return port( id, '~v:'+r.id, { kind: 'port', name: text, d: d, cls: r.gnd ? 'gnd' : 'pwr', w: 1, upf: 'pwr', rail: r.id, pw: state ? state.rail[r.id] : '', room: most||0 } );
    }
    function strand( box, a, b, r ) {
      var nets = {};
      var k = a+'>'+b;
      if( made[k] ) {
        return;
      }
      made[k] = 1;
      nets[r.n] = [0, 1];
      // a supply that is made here gets its name on the wire
      edge( box, a, b, { cls: r.gnd ? 'gnd' : 'pwr', upf: 'pwr', rail: r.id, nets: nets, pw: state ? state.rail[r.id] : '', label: V.ports[a].kind==='pin' ? railText( r ) : '', room: V.ports[a].kind==='pin' ? railRoom( r ) : 0 } );
    }
    function feed( box ) {
      var n = V.nodes[box];
      var from = {};
      var here = n.semi ? [] : U.sw.filter( function ( s ) { return join( s.scope )===join( n.path ); } );
      function take( r ) {
        if( !from[r.id] ) {
          from[r.id] = box===V.root ? supplyPort( box, r, 'i', railText( r ), railRoom( r ) ) : supplyPort( box, r, 'i', padName( r, n.path ), 0 );
        }
        return from[r.id];
      }
      here.forEach( function ( s ) {
        var id = box+'~sw:'+s.n;
        var c = node( id, box, { kind: 'psw', name: s.n, sw: s } );
        s.outs.forEach( function ( q ) {
          var r = U.rail( q.k );
          from[r.id] = pin( id, 'out:'+q.n, 'o', 'pwr' );
          c.on = state ? state.rail[r.id] : '';
        } );
      } );
      here.forEach( function ( s ) {
        var id = box+'~sw:'+s.n;
        s.ins.forEach( function ( q ) { strand( box, take( U.rail( q.k ) ), pin( id, 'in:'+q.n, 'i', 'pwr' ), U.rail( q.k ) ); } );
        s.ctl.forEach( function ( q ) {
          if( q.sig ) {
            control( q.sig, box, id, 'c:'+q.n, V.nodes[id] );
          }
        } );
      } );
      n.kids.slice().forEach( function ( kid ) {
        var k = V.nodes[kid];
        var list;
        var split;
        if( k.role&&k.role.k==='out' ) {
          // no part of the netlist, so nothing to supply
          return;
        }
        if( k.kind==='inst' ) {
          list = needs( k.path );
          list.forEach( function ( q ) { strand( box, take( q.r ), supplyPort( kid, q.r, 'i', padName( q.r, k.path ) ), q.r ); } );
          split = k.semi||( k.open&&( list.length>( S.gnd ? 2 : 1 )||U.inner( k.path ).length ) );
          if( split ) {
            feed( kid );
          }
        } else if( k.rails ) {
          k.rails.forEach( function ( r ) { strand( box, take( r ), pin( kid, 'v:'+r.id, 'i', 'pwr' ), r ); } );
        }
      } );
    }

    // ---- everything together ----
    var insts = V.order.filter( function ( id ) { return V.nodes[id].kind==='inst'; } );
    if( only ) {
      strip( V );
      ends = {};
    } else {
      insts.forEach( function ( id ) { border( V.nodes[id] ); } );
    }
    insts.forEach( function ( id ) { keep( V.nodes[id] ); } );
    if( S.sup ) {
      feed( V.root );
    }
    if( only ) {
      V.order.forEach( function ( id ) {
        // only ports that take part in the power supply stay
        V.nodes[id].ports = V.nodes[id].ports.filter( function ( pid ) { return ends[pid]; } );
      } );
      Object.keys( V.ports ).forEach( function ( pid ) {
        if( !ends[pid] ) {
          delete V.ports[pid];
        }
      } );
    }
    insts.forEach( function ( id ) {
      var n = V.nodes[id];
      var d = U.domainOf( n.path );
      var more = U.inner( n.path ).map( function ( k ) { return U.domainOf( k.split( '/' ) ); } ).filter( function ( x ) { return x&&x!==d; } ).filter( uniq );
      if( d ) {
        n.pd = d;
        n.pdc = domColour( d );
        n.pdn = more.length;
        n.pw = state ? state.dom[d.full] : '';
      }
    } );
  }

  /** Leave out everything but the blocks. */
  function strip( V ) {
    V.edges.length = 0;
    V.order = V.order.filter( function ( id ) {
      var n = V.nodes[id];
      if( n.kind==='inst' ) {
        n.kids = n.kids.filter( function ( k ) { return V.nodes[k].kind==='inst'; } );
        n.ports.forEach( function ( pid ) { V.ports[pid].net = ''; } );
        return true;
      }
      n.ports.forEach( function ( pid ) { delete V.ports[pid]; } );
      delete V.nodes[id];
      return false;
    } );
  }

  // ------------------------------------------------------------------------
  // timing constraints
  // ------------------------------------------------------------------------
  var TAG = { fp: 'FP', async: '非同期', excl: '排他' };

  function clockColour( C, name ) {
    return CLKS[C.clocks[name].k%CLKS.length];
  }

  function range( lo, hi ) {
    if( lo===null||lo===hi ) {
      return RS.num( hi )+' ns';
    }
    return hi===null ? '≥'+RS.num( lo )+' ns' : RS.num( lo )+'〜'+RS.num( hi )+' ns';
  }

  /** Text for the delays of a port or a bundle: 'in 0.1〜1 ns', or
      'in/out 0.1〜1 ns' where both are equal */
  function delays( list ) {
    var out = [];
    var text = ['in', 'out'].map( function ( dir ) {
      var hi = null;
      var lo = null;
      list.forEach( function ( q ) {
        if( q.dir===dir ) {
          hi = q.max===null ? hi : Math.max( hi===null ? q.max : hi, q.max );
          lo = q.min===null ? lo : Math.min( lo===null ? q.min : lo, q.min );
        }
      } );
      return hi!==null||lo!==null ? range( lo, hi ) : '';
    } );
    if( text[0]&&text[0]===text[1] ) {
      return 'in/out '+text[0];
    }
    ['in ', 'out '].forEach( function ( dir, i ) {
      if( text[i] ) {
        out.push( dir+text[i] );
      }
    } );
    return out.join( ', ' );
  }

  function timing( M, S, V ) {
    var C = M.C;
    var on = S.sdk;
    var many = Object.keys( C.clocks ).length>1;

    function add( p, text ) {
      p.note = ( p.note ? p.note+' ' : '' )+text;
    }
    V.order.forEach( function ( id ) {
      var n = V.nodes[id];
      var root = id===V.root&&n.path.length===C.top.length;
      if( n.kind!=='inst' ) {
        if( n.kind==='reg' ) {
          n.clks = C.at( V.nodes[n.parent].path, n.reg.ck[0] );
        }
        return;
      }
      n.ports.forEach( function ( pid ) {
        var p = V.ports[pid];
        var names = ( p.members||( p.src ? [p.src] : [] ) ).map( function ( q ) { return q.n; } );
        var io = [];
        var fix = [];
        var attr = [];
        var clks = p.cls==='clk'&&names.length===1 ? C.at( n.path, names[0] ) : [];
        var say;
        var noted;
        if( on.clock&&clks.length ) {
          p.clks = clks;
          p.ckc = clockColour( C, clks[0] );
          say = clks.map( function ( c ) {
            // the frequency stands where the clock enters or is made
            return ( c===p.name||c===p.net ? [] : [c] ).concat( id===V.root||p.d==='o' ? [RS.freq( C.clocks[c].per )] : [] ).join( ' ' );
          } ).filter( Boolean ).join( ', ' );
          if( say ) {
            add( p, '⟨'+say+'⟩' );
          }
        }
        names.forEach( function ( m ) {
          var k = 'port|'+join( n.path )+'|'+m;
          io = io.concat( C.io[k]||[] );
          if( has( C.fix, k ) ) {
            fix.push( C.fix[k].v );
          }
          Object.keys( C.attr[k]||{} ).forEach( function ( x ) { attr.push( C.attr[k][x].t ); } );
        } );
        if( on.delay&&io.length ) {
          p.io = io;
          add( p, '⟨'+delays( io )+( many ? ' @'+io.map( function ( q ) { return q.clk; } ).filter( uniq ).join( ', ' ) : '' )+'⟩' );
        }
        if( on.exception&&fix.length ) {
          p.fix = fix;
          add( p, '⟨='+fix.filter( uniq ).join( '/' )+' 固定⟩' );
        }
        noted = on.global&&attr.length&&root;
        if( noted ) {
          add( p, '⟨'+attr.filter( uniq ).join( ', ' )+'⟩' );
        }
      } );
    } );
    if( on.exception ) {
      exceptions( M, C, V, add );
    }
  }

  /** Exceptions at the wires. A wire can stand for many connections, and each
      of them for many paths: 'all' tells that an exception holds for all of
      them, 'some' that it holds for all paths of at least one connection. */
  function exceptions( M, C, V, add ) {
    var paths = C.exc.map( function ( x ) { return { x: x, p: C.path( x ) }; } ).filter( function ( q ) { return q.p; } );
    var said = {};
    V.edges.forEach( function ( e ) {
      var path = V.nodes[e.box].path;
      var box = join( path );
      var E = M.conn( V.nodes[e.box].mid ).E;
      var ix = ( e.ix||[] ).slice( 0, 128 );
      var from = {};
      var to = {};
      var tags = {};
      var cuts = 0;
      var p = V.ports[e.b];
      var text;

      function tag( q, full ) {
        var k = q.k+'|'+q.v+'|'+q.st;
        tags[k] = tags[k]||{ k: q.k, v: q.v, st: q.st, setup: q.setup, hold: q.hold, n: 0 };
        tags[k].n += full ? 1 : 0;
        return full&&has( TAG, q.k )&&( !q.setup===!q.hold );
      }
      function one( i ) {
        var a = C.clocksOf( C.tips( path, E[i].s, 'from' ) );
        var b = C.clocksOf( C.tips( path, E[i].d, 'to' ) );
        var pairs = [];
        var cut = false;
        a.forEach( function ( x ) { from[x] = 1; } );
        b.forEach( function ( y ) { to[y] = 1; } );
        paths.forEach( function ( q ) {
          if( q.p[box+'#'+i] ) {
            cut = tag( q.x, C.whole( q.x, path, i ) )||cut;
          }
        } );
        a.forEach( function ( x ) {
          b.forEach( function ( y ) { pairs.push( x===y ? [] : C.relation( x, y ) ); } );
          e.cross = e.cross||b.some( function ( y ) { return x!==y; } );
        } );
        pairs.forEach( function ( list, k ) {
          list.forEach( function ( q ) {
            // each statement once, and full when it holds for all pairs
            var first = !pairs.slice( 0, k ).some( function ( l ) { return l.some( function ( r ) { return r.st===q.st; } ); } );
            if( first ) {
              cut = tag( q, pairs.every( function ( l ) { return l.some( function ( r ) { return r.st===q.st; } ); } ) )||cut;
            }
          } );
        } );
        cuts += cut ? 1 : 0;
      }
      // nothing is constrained outside of the design, in a testbench
      if( e.cls==='clk'||path.length<C.top.length ) {
        return;
      }
      ix.forEach( one );
      e.from = Object.keys( from );
      e.to = Object.keys( to );
      e.cut = ix.length>0&&cuts===ix.length;
      e.tags = Object.keys( tags ).map( function ( k ) {
        tags[k].all = tags[k].n===ix.length;
        return tags[k];
      } );
      text = e.tags.filter( function ( q ) {
        return !( q.hold&&!q.setup )&&( has( TAG, q.k ) ? e.cut&&q.n>0 : q.n>0 );
      } ).map( function ( q ) {
        return TAG[q.k]||( q.k==='mcp' ? 'MCP '+q.v : q.k+' '+RS.num( q.v )+' ns' );
      } ).filter( uniq ).join( ', ' );
      if( !text ) {
        return;
      }
      // the remark stands at the receiving block; symbols of logic have no text
      if( p.kind==='pin' ) {
        if( e.label ) {
          e.label += ' ⟨'+text+'⟩';
        }
      } else if( !said[e.b+text] ) {
        said[e.b+text] = 1;
        add( p, '⟨'+text+'⟩' );
      }
    } );
  }

  return { power: power, timing: timing, domColour: domColour, clockColour: clockColour, delays: delays, TAG: TAG };
}() );
if( typeof module!=='undefined' ) {
  module.exports = RW;
}
