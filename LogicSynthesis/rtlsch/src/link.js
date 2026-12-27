/* rtlsch link : what belongs together in the figure and in the texts.
   onto()  figure elements of a statement        (text -> figure)
   from()  statements of a figure element        (figure -> UPF, SDC)
   code()  lines of RTL of a figure element      (figure -> RTL)
   word()  figure elements of a place in the RTL (RTL -> figure)
   Figure elements are { n: blocks, p: ports, e: wires } with ids as keys, far
   lists what lies deeper than the figure shows. No DOM access. */
var RK = ( function () {
  'use strict';

  var join = RU.join;
  var uniq = RU.uniq;

  function has( o, k ) {
    return Object.prototype.hasOwnProperty.call( o, k );
  }

  function none() {
    return { n: {}, p: {}, e: {}, far: [] };
  }

  function count( r ) {
    return Object.keys( r.n ).length+Object.keys( r.p ).length+Object.keys( r.e ).length;
  }

  function names( p ) {
    return ( p.members||( p.src ? [p.src] : [] ) ).map( function ( q ) { return q.n; } );
  }

  // ------------------------------------------------------------------------
  // objects of the design in the figure
  // ------------------------------------------------------------------------
  /** Deepest block of the figure on the way to a path: [id, is the block] */
  function nearest( V, path ) {
    var i;
    var id;
    for( i=path.length; i>0; i-- ) {
      id = join( path.slice( 0, i ) );
      if( V.nodes[id] ) {
        return [id, i===path.length];
      }
    }
    return null;
  }

  /** need: the block has to be open to show the object. */
  function deeper( V, path, out, need, o ) {
    var at = nearest( V, path );
    out.far.push( { p: path, open: need, o: o, out: !at } );
    if( at&&at[0]!==V.root ) {
      out.n[at[0]] = 1;
    }
  }

  function atPort( V, pid, out ) {
    out.p[pid] = 1;
    V.edges.forEach( function ( e ) {
      if( e.a===pid||e.b===pid ) {
        out.e[e.id] = 1;
      }
    } );
  }

  /** Add an object { t, p, n } to the elements. */
  function locate( V, M, o, out ) {
    var id = join( o.p );
    var n = V.nodes[id];
    var hit = false;
    var mod;
    var i;
    var shown;
    if( o.t==='inst' ) {
      if( n ) {
        out.n[id] = 1;
      } else {
        deeper( V, o.p, out, false, o );
      }
      return;
    }
    if( o.t==='port'&&n ) {
      n.ports.forEach( function ( pid ) {
        if( names( V.ports[pid] ).indexOf( o.n )>=0 ) {
          atPort( V, pid, out );
          hit = true;
        }
      } );
      if( !hit ) {
        out.n[id] = 1;
      }
      return;
    }
    shown = o.t==='reg'&&n&&n.open&&!n.semi;
    if( shown ) {
      mod = M.mod( n.mid );
      i = mod.regs.map( function ( r ) { return r.n; } ).indexOf( o.n );
      n.kids.forEach( function ( k ) {
        var q = V.nodes[k];
        var holds = ( q.kind==='reg'&&q.name===o.n )||( q.kind==='cloud'&&q.regs.indexOf( i )>=0 );
        if( holds ) {
          out.n[k] = 1;
          hit = true;
        }
      } );
      if( !hit ) {
        out.n[id] = 1;
      }
      return;
    }
    if( o.t==='net'&&n ) {
      wires( V, id, [o.n], out );
      return;
    }
    deeper( V, o.p, out, o.t!=='port', o );
  }

  /** Wires and ports with some nets at one level. */
  function wires( V, box, nets, out ) {
    var n = V.nodes[box];
    var before = count( out );
    V.edges.forEach( function ( e ) {
      var carries = e.box===box&&!e.upf&&nets.some( function ( x ) { return has( e.nets, x ); } );
      if( carries ) {
        out.e[e.id] = 1;
        out.p[e.a] = 1;
        out.p[e.b] = 1;
      }
    } );
    n.ports.concat( n.open&&!n.semi ? n.kids.reduce( function ( all, k ) { return all.concat( V.nodes[k].ports ); }, [] ) : [] ).forEach( function ( pid ) {
      var p = V.ports[pid];
      var carries = ( p.node===box&&names( p ).some( function ( x ) { return nets.indexOf( x )>=0; } ) )||( p.node!==box&&nets.indexOf( p.net )>=0 );
      if( carries ) {
        out.p[pid] = 1;
      }
    } );
    if( count( out )===before&&box!==V.root ) {
      out.n[box] = 1;
    }
  }

  /** Everything in the figure that carries one of the signals 'path|net'. */
  function signal( V, set, out ) {
    Object.keys( V.ports ).forEach( function ( pid ) {
      var p = V.ports[pid];
      var n = V.nodes[p.node];
      if( n.kind==='inst'&&names( p ).some( function ( x ) { return has( set, join( n.path )+'|'+x ); } ) ) {
        out.p[pid] = 1;
      }
    } );
    V.edges.forEach( function ( e ) {
      var box = join( V.nodes[e.box].path );
      if( !e.upf&&Object.keys( e.nets ).some( function ( x ) { return has( set, box+'|'+x ); } ) ) {
        out.e[e.id] = 1;
      }
    } );
  }

  // ------------------------------------------------------------------------
  // statement -> figure
  // ------------------------------------------------------------------------
  function byKey( r ) {
    var m = /^(inst|port|net|reg)\|([^|]*)\|(.*)$/.exec( r );
    return m ? { t: m[1], p: m[2].split( '/' ), n: m[3] } : null;
  }

  /** Blocks of a domain, without those inside another one of them. */
  function ofDomain( V, U, full, out ) {
    var top = V.nodes[V.root];
    ( function walk( id ) {
      var n = V.nodes[id];
      var d = U.domainOf( n.path );
      var inner = n.open&&!n.semi;
      var fits = d&&d.full===full&&( n!==top||!inner );
      if( fits ) {
        out.n[id] = 1;
        return;
      }
      n.kids.forEach( function ( k ) {
        if( V.nodes[k].kind==='inst' ) {
          walk( k );
        }
      } );
    }( V.root ) );
  }

  function intent( V, M, U, st, out ) {
    var only = {};
    var whole;
    function steered( q ) {
      signal( V, U.names( q ), out );
      V.edges.forEach( function ( e ) {
        var steers = e.upf==='ctl'&&e.sig&&U.equal( e.sig, q );
        if( steers ) {
          out.e[e.id] = 1;
          out.p[e.a] = 1;
          out.p[e.b] = 1;
        }
      } );
    }
    st.refs.forEach( function ( r ) {
      var i = r.indexOf( '|' );
      var kind = r.slice( 0, i );
      var name = r.slice( i+1 );
      var o = byKey( r );
      only[kind] = 1;
      if( o ) {
        locate( V, M, o, out );
      } else if( kind==='iso'||kind==='ls' ) {
        cells( V, U, kind, name, out );
      } else if( kind==='ret' ) {
        keepers( V, U, name, out );
      } else if( kind==='sw' ) {
        gate( V, U, name, out );
      } else if( kind==='lg' ) {
        steered( { k: name, t: name } );
      }
    } );
    ( st.sig||[] ).forEach( steered );
    // supplies, unless they are only mentioned by a domain or a strategy
    st.refs.forEach( function ( r ) {
      var id = /^rail\|/.test( r ) ? r.slice( 5 ) : '';
      var alone = id&&!only.iso&&!only.ret&&!only.ls&&!only.sw;
      if( alone ) {
        rail( V, U, id, out );
      }
    } );
    whole = only.dom&&!only.inst&&!only.iso&&!only.ls&&!only.ret&&!only.sw;
    if( whole ) {
      st.refs.forEach( function ( r ) {
        if( /^dom\|/.test( r ) ) {
          ofDomain( V, U, r.slice( 4 ), out );
        }
      } );
    }
    if( only.row ) {
      off( V, U, st, out );
    }
  }

  function cells( V, U, kind, full, out ) {
    var drawn = false;
    V.order.forEach( function ( id ) {
      var n = V.nodes[id];
      if( n.kind==='iso'&&n.hits.some( function ( h ) { return h.s.full===full; } ) ) {
        out.n[id] = 1;
        attached( V, id, out );
        drawn = true;
      }
    } );
    // the cells are not drawn: the ports they stand at
    V.order.forEach( function ( id ) {
      var n = V.nodes[id];
      var map = n.kind==='inst' ? U.cells( n.path ) : {};
      n.ports.forEach( function ( pid ) {
        var hit = names( V.ports[pid] ).some( function ( x ) { return ( map[x]||[] ).some( function ( c ) { return c.s.full===full; } ); } );
        var visible = hit&&( !drawn||V.ports[pid].cells );
        if( visible ) {
          out.p[pid] = 1;
        }
      } );
    } );
  }

  function keepers( V, U, full, out ) {
    var before = count( out );
    V.order.forEach( function ( id ) {
      var n = V.nodes[id];
      if( ( n.ret||[] ).some( function ( q ) { return q.s.full===full; } ) ) {
        out.n[id] = 1;
      }
    } );
    if( count( out )===before ) {
      V.order.forEach( function ( id ) {
        var n = V.nodes[id];
        var keeps = n.kind==='inst'&&!( n.open&&!n.semi )&&U.keptIn( n.path )[full];
        if( keeps ) {
          out.n[id] = 1;
        }
      } );
    }
  }

  /** The wires at a cell: the signal before and behind it, its control. */
  function attached( V, id, out ) {
    V.edges.forEach( function ( e ) {
      if( V.ports[e.a].node===id||V.ports[e.b].node===id ) {
        out.e[e.id] = 1;
        out.p[e.a] = 1;
        out.p[e.b] = 1;
      }
    } );
  }

  /** A power switch with its wires, else the blocks that it feeds. */
  function gate( V, U, full, out ) {
    var hit = false;
    V.order.forEach( function ( id ) {
      var n = V.nodes[id];
      if( n.kind==='psw'&&n.sw.full===full ) {
        hit = true;
        out.n[id] = 1;
        attached( V, id, out );
      }
    } );
    if( !hit ) {
      U.sw.filter( function ( s ) { return s.full===full; } ).forEach( function ( s ) {
        s.outs.forEach( function ( q ) {
          U.rail( q.k ).doms.forEach( function ( d ) { ofDomain( V, U, d.full, out ); } );
        } );
      } );
    }
  }

  function rail( V, U, id, out ) {
    var before = count( out );
    var r = U.rails[id];
    V.edges.forEach( function ( e ) {
      if( e.rail===id ) {
        out.e[e.id] = 1;
      }
    } );
    Object.keys( V.ports ).forEach( function ( pid ) {
      if( V.ports[pid].rail===id ) {
        out.p[pid] = 1;
      }
    } );
    // without supplies in the figure: the blocks that live on it
    if( count( out )===before&&r ) {
      r.doms.forEach( function ( d ) { ofDomain( V, U, d.full, out ); } );
    }
  }

  /** Blocks without power in the state that a statement describes. */
  function off( V, U, st, out ) {
    U.tabs.forEach( function ( t, i ) {
      t.rows.forEach( function ( r, j ) {
        var res = r.st===st.id ? U.evaluate( { t: 'row', tab: i, row: j } ) : null;
        if( res ) {
          Object.keys( res.dom ).forEach( function ( k ) {
            if( res.dom[k]==='off' ) {
              ofDomain( V, U, k, out );
            }
          } );
        }
      } );
    } );
  }

  /** Exceptions at the wires, also when the figure does not show them. */
  function tagged( V, M, S ) {
    var map = {};
    var W;
    if( S.sdc ) {
      V.edges.forEach( function ( e ) { map[e.id] = e; } );
      return map;
    }
    W = RC.build( M, Object.assign( {}, S, { sdc: true, upf: false, sdk: { exception: true } } ) );
    W.edges.forEach( function ( e ) { map[e.id] = e; } );
    return map;
  }

  function timing( V, M, S, C, st, out ) {
    var tags;
    var x = C.exc.filter( function ( q ) { return q.st===st.id; } )[0];
    var path = x ? C.path( x ) : null;
    var pairs = !!x||C.groups.some( function ( g ) { return g.st===st.id; } );
    var own = st.refs.some( function ( r ) { return !/^clk\|/.test( r ); } );
    // the clock of an external delay is a side issue
    var clocks = !pairs&&!( own&&/^set_(input|output)_delay$/.test( st.n ) );
    st.refs.forEach( function ( r ) {
      var o = byKey( r );
      if( o ) {
        // the design as a whole is not worth a highlight
        if( o.t!=='inst'||o.p.length>C.top.length ) {
          locate( V, M, o, out );
        }
      } else if( clocks ) {
        clock( V, C, r.slice( 4 ), out );
      }
    } );
    if( path ) {
      V.edges.forEach( function ( e ) {
        var box = join( V.nodes[e.box].path );
        if( ( e.ix||[] ).some( function ( i ) { return path[box+'#'+i]; } ) ) {
          out.e[e.id] = 1;
        }
      } );
    } else if( pairs ) {
      tags = tagged( V, M, S );
      V.edges.forEach( function ( e ) {
        if( tags[e.id]&&( tags[e.id].tags||[] ).some( function ( t ) { return t.st===st.id; } ) ) {
          out.e[e.id] = 1;
          out.p[e.a] = 1;
          out.p[e.b] = 1;
        }
      } );
    }
  }

  function clock( V, C, name, out ) {
    if( C.clocks[name] ) {
      signal( V, C.clocks[name].area, out );
    }
  }

  /** Elements of statements. src: 'upf' or 'sdc', ids: numbers of statements */
  function onto( V, M, S, src, ids ) {
    var out = none();
    var T = src==='upf' ? M.U : M.C;
    ids.forEach( function ( i ) {
      if( src==='upf' ) {
        intent( V, M, T, T.stmts[i], out );
      } else {
        timing( V, M, S, T, T.stmts[i], out );
      }
    } );
    return out;
  }

  // ------------------------------------------------------------------------
  // figure -> statements
  // ------------------------------------------------------------------------
  /** Collects statements: strong ones name the element, weak ones concern it. */
  function Bag( T ) {
    this.T = T;
    this.v = {};
  }

  Bag.prototype.ref = function ( r, strong ) {
    var self = this;
    ( this.T.index[r]||[] ).forEach( function ( i ) { self.add( i, strong ); } );
  };

  Bag.prototype.add = function ( i, strong ) {
    this.v[i] = this.v[i]||!!strong;
  };

  Bag.prototype.done = function () {
    var self = this;
    var ids = Object.keys( this.v ).map( Number ).sort( function ( a, b ) { return a-b; } );
    return { strong: ids.filter( function ( i ) { return self.v[i]; } ), weak: ids.filter( function ( i ) { return !self.v[i]; } ) };
  };

  /** References to a block or to anything inside it. */
  function under( T, bag, path ) {
    var k = join( path );
    Object.keys( T.index ).forEach( function ( r ) {
      var m = /^(inst|port|net|reg)\|([^|]*)\|/.exec( r );
      var inside = m&&( m[2]===k||m[2].indexOf( k+'/' )===0 );
      if( inside ) {
        bag.ref( r, true );
      }
    } );
  }

  function edgeOf( V, hit ) {
    return V.edges.filter( function ( e ) { return hit.k ? e.a+'>'+e.b===hit.k : e.id===hit.id; } )[0];
  }

  function fromPower( V, U, hit ) {
    var bag = new Bag( U );
    var n = hit.t==='n' ? V.nodes[hit.id] : null;
    var p = hit.t==='p' ? V.ports[hit.id] : null;
    var e = hit.t==='e' ? edgeOf( V, hit ) : null;

    /** Statements about a supply. Cells and switches that only take their
        power from it are a side issue. */
    function rail( id ) {
      var made = U.rails[id].from.reduce( function ( all, s ) { return all.concat( s.st ); }, [] );
      ( U.index['rail|'+id]||[] ).forEach( function ( i ) {
        bag.add( i, !/^(isolation|retention|level|switch)$/.test( U.stmts[i].cat )||made.indexOf( i )>=0 );
      } );
    }
    function control( s ) {
      U.stmts.forEach( function ( st ) {
        if( ( st.sig||[] ).some( function ( q ) { return U.equal( q, s ); } ) ) {
          bag.add( st.id, true );
        }
      } );
    }
    function sig( set, strong ) {
      U.stmts.forEach( function ( st ) {
        if( ( st.sig||[] ).some( function ( q ) { return Object.keys( U.names( q ) ).some( function ( k ) { return has( set, k ); } ); } ) ) {
          bag.add( st.id, strong );
        }
      } );
    }
    function strategies( list ) {
      list.forEach( function ( s ) {
        s.st.forEach( function ( i ) { bag.add( i, true ); } );
        if( s.dom ) {
          s.dom.st.forEach( function ( i ) { bag.add( i, false ); } );
        }
      } );
    }
    function port( q, x ) {
      var set = {};
      var map = x.kind==='inst' ? U.cells( x.path ) : {};
      if( q.upf==='pwr' ) {
        rail( q.rail );
        return;
      }
      if( q.upf==='ctl' ) {
        control( q.sig );
        return;
      }
      names( q ).forEach( function ( m ) {
        set[join( x.path )+'|'+m] = 1;
        bag.ref( 'port|'+join( x.path )+'|'+m, true );
        strategies( ( map[m]||[] ).map( function ( c ) { return c.s; } ) );
      } );
      sig( set, true );
    }
    if( n&&n.kind==='inst' ) {
      under( U, bag, n.path );
      n.ports.forEach( function ( pid ) {
        var map = U.cells( n.path );
        names( V.ports[pid] ).forEach( function ( m ) { ( map[m]||[] ).forEach( function ( c ) { c.s.st.forEach( function ( i ) { bag.add( i, false ); } ); } ); } );
      } );
      Object.keys( U.keptIn( n.path ) ).forEach( function ( k ) { U.keptIn( n.path )[k].s.st.forEach( function ( i ) { bag.add( i, false ); } ); } );
      if( U.domainOf( n.path ) ) {
        bag.ref( 'dom|'+U.domainOf( n.path ).full, false );
        U.domainOf( n.path ).st.forEach( function ( i ) { bag.add( i, true ); } );
      }
    } else if( n&&n.kind==='iso' ) {
      strategies( n.hits.map( function ( h ) { return h.s; } ) );
    } else if( n&&n.kind==='psw' ) {
      n.sw.st.forEach( function ( i ) { bag.add( i, true ); } );
      n.sw.outs.concat( n.sw.ins ).forEach( function ( q ) { bag.ref( 'rail|'+U.rail( q.k ).id, false ); } );
    } else if( n ) {
      strategies( ( n.ret||[] ).map( function ( q ) { return q.s; } ) );
      if( n.kind==='reg' ) {
        bag.ref( 'reg|'+join( V.nodes[n.parent].path )+'|'+n.name, true );
      }
    }
    if( p&&V.nodes[p.node].kind==='inst' ) {
      port( p, V.nodes[p.node] );
    }
    if( e&&e.upf==='pwr' ) {
      rail( e.rail );
    } else if( e&&e.upf==='ctl' ) {
      control( e.sig );
    } else if( e ) {
      sig( Object.keys( e.nets ).reduce( function ( o, k ) {
        o[join( V.nodes[e.box].path )+'|'+k] = 1;
        return o;
      }, {} ), true );
      [e.a, e.b].forEach( function ( pid ) {
        var x = V.nodes[V.ports[pid].node];
        if( x.kind==='iso' ) {
          strategies( x.hits.map( function ( h ) { return h.s; } ) );
        } else if( x.kind==='inst' ) {
          port( V.ports[pid], x );
        }
      } );
    }
    if( e&&e.upf ) {
      // a wire at a switch belongs to the switch
      [e.a, e.b].forEach( function ( pid ) {
        var x = V.nodes[V.ports[pid].node];
        if( x.kind==='psw' ) {
          x.sw.st.forEach( function ( i ) { bag.add( i, true ); } );
        }
      } );
    }
    return bag.done();
  }

  function fromTiming( V, M, S, C, hit ) {
    var bag = new Bag( C );
    var n = hit.t==='n' ? V.nodes[hit.id] : null;
    var p = hit.t==='p' ? V.ports[hit.id] : null;
    var e = hit.t==='e' ? edgeOf( V, hit ) : null;
    var t;
    var wired;
    var real;

    /** Statements that make or describe clocks. Delays and exceptions that
        only refer to a clock do not belong to everything it reaches. */
    function clk( list, strong ) {
      list.forEach( function ( c ) {
        ( C.index['clk|'+c]||[] ).forEach( function ( i ) {
          if( C.stmts[i].cat==='clock' ) {
            bag.add( i, strong );
          }
        } );
      } );
    }
    function port( q, x ) {
      names( q ).forEach( function ( m ) {
        bag.ref( 'port|'+join( x.path )+'|'+m, true );
        clk( q.cls==='clk' ? C.at( x.path, m ) : [], true );
      } );
    }
    if( n&&n.kind==='inst' ) {
      under( C, bag, n.path );
      clk( C.inside( n.path ), false );
    } else if( n&&n.kind==='reg' ) {
      bag.ref( 'reg|'+join( V.nodes[n.parent].path )+'|'+n.name, true );
      clk( C.at( V.nodes[n.parent].path, n.reg.ck[0] ), false );
    } else if( n&&n.kind==='cloud' ) {
      n.regs.forEach( function ( i ) {
        var r = M.mod( n.mid ).regs[i];
        bag.ref( 'reg|'+join( V.nodes[n.parent].path )+'|'+r.n, true );
        clk( C.at( V.nodes[n.parent].path, r.ck[0] ), false );
      } );
    }
    real = p&&V.nodes[p.node].kind==='inst'&&!p.upf;
    if( real ) {
      port( p, V.nodes[p.node] );
    }
    // exceptions of the wires at a port, or of the wire itself
    wired = ( p||e )&&!( e&&e.upf );
    if( wired ) {
      t = tagged( V, M, S );
      V.edges.filter( function ( q ) { return e ? q===e : q.a===p.id||q.b===p.id; } ).forEach( function ( q ) {
        var w = t[q.id];
        ( w&&w.tags||[] ).forEach( function ( g ) { bag.add( g.st, e ? g.n>0 : false ); } );
        if( w&&e ) {
          clk( ( w.from||[] ).concat( w.to||[] ).filter( uniq ), false );
          Object.keys( q.nets ).forEach( function ( net ) { clk( C.at( V.nodes[q.box].path, net ), true ); } );
        }
      } );
      if( e ) {
        [e.a, e.b].forEach( function ( pid ) {
          if( V.nodes[V.ports[pid].node].kind==='inst' ) {
            port( V.ports[pid], V.nodes[V.ports[pid].node] );
          }
        } );
      }
    }
    return bag.done();
  }

  /** Statements that name an element of the figure (strong), and those that
      only concern it (weak). src: 'upf' or 'sdc' */
  function from( V, M, S, src, hit ) {
    if( !( src==='upf' ? M.U : M.C ) ) {
      return { strong: [], weak: [] };
    }
    return src==='upf' ? fromPower( V, M.U, hit ) : fromTiming( V, M, S, M.C, hit );
  }

  /** Statements that name one of several elements. */
  function about( V, M, S, src, out ) {
    var ids = {};
    var hits = Object.keys( out.p ).map( function ( id ) { return { t: 'p', id: id }; } );
    if( !hits.length ) {
      hits = Object.keys( out.n ).map( function ( id ) { return { t: 'n', id: id }; } );
    }
    hits.slice( 0, 12 ).forEach( function ( h ) {
      from( V, M, S, src, h ).strong.forEach( function ( i ) { ids[i] = 1; } );
    } );
    return Object.keys( ids ).map( Number );
  }

  // ------------------------------------------------------------------------
  // figure <-> RTL
  // ------------------------------------------------------------------------
  function linesOf( M, f ) {
    M.txt = M.txt||{};
    if( !has( M.txt, f ) ) {
      M.txt[f] = M.D.src&&M.D.src[f] ? M.D.src[f].split( '\n' ) : [];
    }
    return M.txt[f];
  }

  /** Lines between a and b in which one of the words stands. */
  function search( M, f, a, b, words, before ) {
    var text = linesOf( M, f );
    var set = {};
    var out = [];
    var re;
    var i;
    if( !words.length ) {
      return out;
    }
    words.forEach( function ( w ) { set[w.replace( /\[.*$/, '' ).split( '.' ).pop()] = 1; } );
    re = new RegExp( ( before||'' )+'([A-Za-z_]\\w*)', 'g' );
    for( i=a; i<=Math.min( b, text.length ); i++ ) {
      String( text[i-1] ).replace( /\/\/.*$/, '' ).replace( re, function ( all, w ) {
        if( has( set, w )&&out[out.length-1]!==i ) {
          out.push( i );
        }
        return all;
      } );
    }
    return out;
  }

  /** Lines of RTL of an object of the design. */
  function lines( M, o, add ) {
    var at = M.at( o.p );
    var mod = at ? M.mod( at.mid ) : null;
    var q;
    var line;
    if( !mod ) {
      return;
    }
    if( o.t==='inst' ) {
      if( at.inst ) {
        add( at.inst.loc, true );
      }
      if( !mod.unk ) {
        add( [mod.loc[0], mod.loc[1]], !at.inst );
      }
    } else if( o.t==='reg' ) {
      mod.regs.filter( function ( r ) { return r.n===o.n; } ).forEach( function ( r ) { add( r.loc, true ); } );
    } else {
      q = mod.ports.filter( function ( p ) { return p.n===o.n; } )[0];
      line = q&&q.l ? q.l : ( mod.sig[o.n]||[] )[2];
      if( mod.unk&&at.inst ) {
        search( M, at.inst.loc[0], at.inst.loc[1], at.inst.loc[2]||at.inst.loc[1], [o.n], '\\.\\s*' ).forEach( function ( l ) { add( [at.inst.loc[0], l], true ); } );
      } else if( line ) {
        add( [mod.loc[0], line], true );
      }
    }
  }

  /** Lines of RTL that statements name. */
  function codeOf( M, src, ids ) {
    var T = src==='upf' ? M.U : M.C;
    var out = [];
    function add( loc, strong ) {
      out.push( { f: loc[0], a: loc[1], b: loc[2]||loc[1], s: strong } );
    }
    ids.forEach( function ( i ) {
      var st = T.stmts[i];
      st.refs.forEach( function ( r ) {
        var o = byKey( r );
        var placed = o&&( o.t!=='inst'||o.p.length>1 );
        if( placed ) {
          lines( M, o, add );
        } else if( /^clk\|/.test( r )&&T.clocks[r.slice( 4 )] ) {
          T.clocks[r.slice( 4 )].src.forEach( function ( q ) { lines( M, q, add ); } );
        }
      } );
      ( st.sig||[] ).forEach( function ( q ) {
        M.U.seeds( q ).forEach( function ( x ) { lines( M, { t: 'net', p: x[0], n: x[1] }, add ); } );
      } );
    } );
    return out;
  }

  /** Lines of RTL that belong to an element: [{ f, a, b, s: strong }], the
      most telling one first. */
  function code( V, M, hit ) {
    var out = [];
    var n = hit.t==='n' ? V.nodes[hit.id] : null;
    var p = hit.t==='p' ? V.ports[hit.id] : null;
    var e = hit.t==='e' ? edgeOf( V, hit ) : null;
    var real;

    function add( loc, strong ) {
      var q = { f: loc[0], a: loc[1], b: loc[2]||loc[1], s: strong };
      if( !out.some( function ( x ) { return x.f===q.f&&x.a===q.a&&x.b===q.b; } ) ) {
        out.push( q );
      }
    }
    function nets( mod, list ) {
      var decl = {};
      function at( x ) {
        return ( mod.sig[x]||[] )[2]||0;
      }
      list.slice().sort( function ( x, y ) { return at( x )-at( y ); } ).forEach( function ( x ) {
        var q = mod.sig[x]||[];
        if( q[4] ) {
          // a wire of a testbench: the statements that make the connection
          ( q[5]||[] ).forEach( function ( l ) { add( l, true ); } );
          list = list.filter( function ( y ) { return y!==x; } );
        } else if( q[2] ) {
          decl[q[2]] = 1;
          add( [mod.loc[0], q[2]], true );
        }
      } );
      search( M, mod.loc[0], mod.loc[1], mod.loc[2]||mod.loc[1], list ).forEach( function ( l ) {
        if( !decl[l] ) {
          add( [mod.loc[0], l], false );
        }
      } );
    }
    if( n&&n.kind==='inst' ) {
      if( !n.unk ) {
        add( [M.mod( n.mid ).loc[0], M.mod( n.mid ).loc[1]], true );
        out[0].all = M.mod( n.mid ).loc[2]||0;
      }
      if( M.at( n.path ).inst ) {
        add( M.at( n.path ).inst.loc, true );
      }
      return out;
    }
    if( n&&n.kind==='reg' ) {
      add( n.reg.loc, true );
    } else if( n&&n.kind==='comb' ) {
      add( n.comb.loc, true );
    } else if( n&&n.kind==='cloud' ) {
      n.regs.forEach( function ( i ) { add( M.mod( n.mid ).regs[i].loc, true ); } );
      n.combs.forEach( function ( i ) { add( M.mod( n.mid ).comb[i].loc, true ); } );
    } else if( n&&n.kind==='iso' ) {
      return V.ports[n.at] ? code( V, M, { t: 'p', id: n.at } ) : [];
    } else if( n&&n.kind==='ret' ) {
      M.U.F.each( V.nodes[n.parent].path, function ( path, mod ) {
        mod.regs.forEach( function ( r ) {
          if( n.ret.some( function ( q ) { return M.U.kept( path, r )===q.s; } ) ) {
            add( r.loc, true );
          }
        } );
      } );
    } else if( n&&n.kind==='psw' ) {
      n.sw.ctl.forEach( function ( c ) { control( c.sig ); } );
    }
    function control( q ) {
      M.U.seeds( q ).forEach( function ( x ) {
        var at = M.at( x[0] );
        if( at ) {
          nets( M.mod( at.mid ), [x[1]] );
        }
      } );
    }
    if( p&&p.upf==='ctl' ) {
      control( p.sig );
    }
    real = p&&!p.upf&&V.nodes[p.node].kind==='inst';
    if( real ) {
      ( function ( x ) {
        var mod = M.mod( x.mid );
        var at = M.at( x.path );
        var defined;
        if( p.src&&p.src.k ) {
          // a port of a component: its variable and the wires at it
          if( p.src.at ) {
            add( p.src.at, true );
          }
          nets( mod, [p.src.n] );
          if( at.inst&&at.inst.c[p.src.n] ) {
            nets( M.mod( at.parent ), ( at.inst.c[p.src.n].p||[] ).map( function ( s ) { return s[2]; } ) );
          }
          return;
        }
        ( x.unk ? [] : ( p.members||[p.src] ).slice().sort( function ( a, b ) { return a.l-b.l; } ) ).forEach( function ( m ) { add( [mod.loc[0], m.l||mod.loc[1]], true ); } );
        if( at.inst ) {
          search( M, at.inst.loc[0], at.inst.loc[1], at.inst.loc[2]||at.inst.loc[1], names( p ), '\\.\\s*' ).forEach( function ( l ) { add( [at.inst.loc[0], l], true ); } );
        }
        defined = p.src&&p.src['if']&&M.D.ifs&&M.D.ifs[p.src['if']];
        if( defined ) {
          add( M.D.ifs[p.src['if']].slice( 0, 2 ), false );
        }
      }( V.nodes[p.node] ) );
    }
    if( e&&e.upf==='ctl' ) {
      control( e.sig );
    } else if( e&&!e.upf ) {
      nets( M.mod( V.nodes[e.box].mid ), Object.keys( e.nets ) );
    }
    return out;
  }

  /** Modules whose text covers a line. */
  function modules( M, f, l ) {
    return Object.keys( M.D.mods ).filter( function ( k ) {
      var loc = M.mod( k ).loc;
      return !M.mod( k ).unk&&loc[0]===f&&loc[1]<=l&&l<=( loc[2]||loc[1] );
    } );
  }

  /** Elements for a word in line l of file f. near: a path that is preferred
      when the module is used several times. paths: all blocks of the design */
  function word( V, M, f, l, w, near, paths ) {
    var out = none();
    var mids = modules( M, f, l );
    var at;
    var mod;
    var inst;
    var k;

    function covers( q ) {
      return q.loc[0]===f&&q.loc[1]<=l&&l<=( q.loc[2]||q.loc[1] );
    }
    function every( fn ) {
      at.forEach( function ( path ) { fn( path ); } );
    }
    if( !mids.length ) {
      return out;
    }
    at = V.order.filter( function ( id ) { return V.nodes[id].kind==='inst'&&mids.indexOf( V.nodes[id].mid )>=0; } ).map( function ( id ) { return V.nodes[id].path; } );
    if( !at.length ) {
      // the module is not in the figure: the first place where it is used
      at = paths.filter( function ( q ) { return mids.indexOf( q.mid )>=0; } ).slice( 0, 1 ).map( function ( q ) { return q.path; } );
    }
    k = near ? join( near ) : '';
    if( k&&at.some( function ( p ) { return k===join( p )||k.indexOf( join( p )+'/' )===0; } ) ) {
      at = at.filter( function ( p ) { return k===join( p )||k.indexOf( join( p )+'/' )===0; } );
    }
    mod = M.mod( mids[0] );
    inst = mod.insts.filter( covers )[0];
    if( inst&&w ) {
      k = M.mod( inst.m ).ports.filter( function ( p ) { return p.n===w; } )[0];
      if( k&&new RegExp( '\\.\\s*'+w+'\\b' ).test( linesOf( M, f )[l-1]||'' ) ) {
        every( function ( path ) { locate( V, M, { t: 'port', p: path.concat( [inst.n] ), n: w }, out ); } );
        out.say = 'ポート '+w;
        return out;
      }
    }
    k = w ? Object.keys( mod.sig ).filter( function ( n ) { return n===w||n.split( '.' ).pop()===w; } ) : [];
    if( k.length ) {
      every( function ( path ) {
        k.forEach( function ( n ) {
          var here = V.nodes[join( path )];
          var closed = !here||( ( !here.open||here.semi )&&!mod.ports.some( function ( p ) { return p.n===n; } ) );
          if( closed ) {
            deeper( V, path, out, true, { t: 'net', p: path, n: n } );
          } else {
            wires( V, join( path ), [n], out );
          }
        } );
      } );
      out.say = '信号 '+w;
      return out;
    }
    if( inst ) {
      every( function ( path ) { locate( V, M, { t: 'inst', p: path.concat( [inst.n] ), n: '' }, out ); } );
      out.say = 'ブロック '+inst.n;
      return out;
    }
    k = mod.regs.filter( covers );
    if( k.length ) {
      every( function ( path ) { k.forEach( function ( r ) { locate( V, M, { t: 'reg', p: path, n: r.n }, out ); } ); } );
      out.say = 'FF '+k.map( function ( r ) { return r.n; } ).join( ', ' );
      return out;
    }
    mod.comb.forEach( function ( c, i ) {
      if( !covers( c ) ) {
        return;
      }
      every( function ( path ) {
        var here = V.nodes[join( path )];
        var closed = !here||!here.open||here.semi;
        if( closed ) {
          deeper( V, path, out, true, { t: 'comb', p: path, n: '' } );
          return;
        }
        here.kids.forEach( function ( q ) {
          var x = V.nodes[q];
          var holds = ( x.kind==='comb'&&x.comb===c )||( x.kind==='cloud'&&x.combs.indexOf( i )>=0 );
          if( holds ) {
            out.n[q] = 1;
          }
        } );
        wires( V, join( path ), c.out.map( function ( o ) { return o[0]; } ), out );
      } );
      out.say = '組合せ論理';
    } );
    if( out.say ) {
      return out;
    }
    every( function ( path ) { locate( V, M, { t: 'inst', p: path, n: '' }, out ); } );
    out.say = 'module '+mod.name;
    return out;
  }

  return { onto: onto, from: from, about: about, code: code, codeOf: codeOf, word: word, count: count, names: names, nearest: nearest, none: none, locate: locate, deeper: deeper, wires: wires };
}() );
if( typeof module!=='undefined' ) {
  module.exports = RK;
}
