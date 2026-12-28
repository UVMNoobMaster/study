/* rtlsch sdc : timing constraints bound to the design. No DOM access. */
var RS = ( function () {
  'use strict';

  var join = RU.join;
  var uniq = RU.uniq;
  var one = RU.one;
  var yes = RU.yes;

  function has( o, k ) {
    return Object.prototype.hasOwnProperty.call( o, k );
  }

  // ------------------------------------------------------------------------
  // paths of signals through the design
  // ------------------------------------------------------------------------
  function epKey( ep ) {
    return ep.t+'|'+( ep.t==='P' ? ep.p : ( ep.t==='I' ? ep.i+'|'+ep.p : ep.i ) );
  }

  /** Follows wires and combinational logic across the levels of the design.
      A point is [path, endpoint]; an edge is 'path#number' (RC conn().E) */
  function Cone( M ) {
    this.M = M;
    this.ix = {};
  }

  Cone.prototype.links = function ( mid ) {
    var out;
    if( !has( this.ix, mid ) ) {
      out = { from: {}, to: {}, E: this.M.conn( mid ).E, at: {} };
      out.E.forEach( function ( e, i ) {
        var s = epKey( e.s );
        var d = epKey( e.d );
        ( out.from[s] = out.from[s]||[] ).push( i );
        ( out.to[d] = out.to[d]||[] ).push( i );
      } );
      this.M.mod( mid ).insts.forEach( function ( q, i ) { out.at[q.n] = i; } );
      this.ix[mid] = out;
    }
    return this.ix[mid];
  };

  /** starts: points. fwd: with or against the direction of the signals.
      stop: edges at which the way ends.
      Returns { e: edges, ends: [[path, endpoint, 'async'?]], hit: a stop was
      reached, cut: too large } */
  Cone.prototype.run = function ( starts, fwd, limit, stop ) {
    var self = this;
    var out = { e: {}, ends: [], hit: false, cut: false };
    var seen = {};
    var todo = starts.slice();
    var steps = 0;
    var at = {};

    function where( path ) {
      var k = join( path );
      if( !has( at, k ) ) {
        at[k] = self.M.at( path );
      }
      return at[k];
    }
    function visit( path, ep ) {
      var here = where( path );
      var L;
      if( !here ) {
        return;
      }
      L = self.links( here.mid );
      ( ( fwd ? L.from : L.to )[epKey( ep )]||[] ).forEach( function ( i ) {
        var e = L.E[i];
        var q = fwd ? e.d : e.s;
        // the clock pin of a register is no part of a data path
        if( e.d.ck ) {
          return;
        }
        out.e[join( path )+'#'+i] = 1;
        if( stop&&stop[join( path )+'#'+i] ) {
          out.hit = true;
          return;
        }
        arrive( path, q, e.d.rs ? 'async' : '' );
      } );
    }
    /** At the far side of an edge: an end, or a point to go on from. */
    function arrive( path, q, how ) {
      var sub;
      var up;
      if( q.t==='R' ) {
        out.ends.push( [path, q, how] );
      } else if( q.t==='C' ) {
        todo.push( [path, q] );
      } else if( q.t==='I' ) {
        sub = self.M.mod( where( path ).mid ).insts[q.i];
        if( self.M.mod( sub.m ).bb ) {
          out.ends.push( [path.concat( [sub.n] ), { t: 'P', p: q.p }, ''] );
        } else {
          todo.push( [path.concat( [sub.n] ), { t: 'P', p: q.p }] );
        }
      } else if( path.length===1 ) {
        out.ends.push( [path, q, ''] );
      } else {
        up = where( path.slice( 0, -1 ) );
        todo.push( [path.slice( 0, -1 ), { t: 'I', i: self.links( up.mid ).at[path[path.length-1]], p: q.p }] );
      }
    }
    if( starts.tip ) {
      // the starts are the far sides of edges
      todo = [];
      starts.forEach( function ( q ) { arrive( q[0], q[1], '' ); } );
    }
    while( todo.length ) {
      ( function ( q ) {
        var k = join( q[0] )+'#'+epKey( q[1] );
        if( !seen[k] ) {
          seen[k] = 1;
          steps += 1;
          visit( q[0], q[1] );
        }
      }( todo.pop() ) );
      if( steps>( limit||20000 ) ) {
        out.cut = true;
        break;
      }
    }
    return out;
  };

  // ------------------------------------------------------------------------
  // objects and collections
  // ------------------------------------------------------------------------
  var PIN = { ck: /^(CK|CP|CLK|CLOCK|clocked_on|C|G|EN|enable)$/, q: /^(Q|QN|QB|Q_N|ZN?|O)(\[\d+\])?$/, rs: /^(R|S|RN|SN|RB|SB|CDN|SDN|CLR|CLRN|PRE|PREN|SET|RST|RESET|async_.*|CLR_N)$/i };

  function Times( M, files ) {
    this.sets = [];
    this.clocks = {};
    this.groups = [];
    this.io = {};
    this.exc = [];
    this.fix = {};
    this.still = {};
    this.off = [];
    this.attr = {};
    this.unit = 1; // of the times, in ns
    this.cone = new Cone( M );
    // in a testbench, constraints belong to the design under test
    RU.Reader.call( this, M, files, CMD, M.D.uvm ? { root: [M.D.tops[0][0]].concat( M.D.uvm.dut ) } : null );
    this.top = this.F.top;
    this.X = M.twin ? new RF.Finder( M.twin, null ) : null;
    this.finish();
    this.complete();
  }

  var P = Times.prototype = Object.create( RU.Reader.prototype );

  P.wrap = function ( list ) {
    this.sets.push( list );
    return '_col'+( this.sets.length-1 );
  };

  function key( o ) {
    return o.t==='clock' ? 'clk|'+o.n : o.t+'|'+join( o.p )+'|'+( o.n||'' );
  }

  function nameOf( o, top ) {
    var bits = o.b&&o.b.w===1 ? '['+o.b.lo+']' : '';
    if( o.t==='clock'||o.as ) {
      return o.as||o.n;
    }
    return RC.clean( o.p.slice( top.length ).concat( o.n ? [o.n+( o.t==='reg' ? '_reg' : '' )+bits] : [] ).concat( o.pin ? [o.pin] : [] ).join( '/' )||o.p[o.p.length-1] );
  }

  P.port = function ( name ) {
    return this.F.signals( 'port', this.top, name.replace( /\\/g, '' ) );
  };

  P.pin = function ( name, from ) {
    var parts = name.replace( /\\/g, '' ).split( '/' );
    var last = parts.pop();
    var hit = parts.length ? this.F.find( from||this.top, name, ['port'] ) : [];
    if( !hit.length&&parts.length ) {
      hit = this.F.find( from||this.top, parts.join( '/' ), ['reg'] ).map( function ( o ) { return Object.assign( {}, o, { pin: last } ); } );
    }
    return hit;
  };

  P.clock = function ( name ) {
    var self = this;
    var like = RT.glob( name );
    return Object.keys( this.clocks ).filter( function ( n ) { return n===name||like.test( n ); } ).map( function ( n ) { return { t: 'clock', p: self.top, n: n }; } );
  };

  P.cell = function ( name, from ) {
    return this.F.find( from||this.top, name, ['reg'] ).concat( this.F.find( from||this.top, name, ['inst'] ) );
  };

  /** Objects with a name. deep: below every block of the design */
  P.look = function ( kind, name, deep ) {
    var self = this;
    var hit = [];
    if( !deep ) {
      return this[kind]( name );
    }
    this.F.each( this.top, function ( p ) {
      // a pin can be named without its cell in a search through all levels
      var bare = kind==='pin'&&name.indexOf( '/' )<0;
      if( !bare ) {
        hit = hit.concat( self[kind]( name, p ) );
      } else if( p.length>self.top.length ) {
        hit = hit.concat( self.F.find( p, name, ['port'] ) );
      }
    } );
    return hit;
  };

  /** The same in the RTL that the stage reads, when the figure shows another
      one. Standard cells and SRAM macros are often only there, and constraints
      name their pins. */
  P.twin = function ( kind, name, deep ) {
    var self = this;
    var F = this.F;
    var hit;
    if( !this.X||kind==='clock' ) {
      return [];
    }
    this.F = this.X;
    hit = this.look( kind, name, deep );
    this.F = F;
    return hit.map( function ( o ) { return self.around( o ); } );
  };

  /** Where the figure can show an object that only the RTL of the stage has: at
      the port of the wrapper to which the pin of the cell is wired, or else at
      the block that holds it. as: its own name */
  P.around = function ( o ) {
    var T = this.X.M;
    var path = o.p;
    var out = null;
    var mid;
    var n;
    while( !this.F.mod( path ) ) {
      path = path.slice( 0, -1 );
    }
    if( o.t==='port'&&path.length===o.p.length-1 ) {
      mid = T.at( path ).mid;
      n = T.mod( mid ).insts.map( function ( i ) { return i.n; } ).indexOf( o.p[path.length] );
      T.conn( mid ).E.forEach( function ( e ) {
        var into = e.d.t==='I'&&e.d.i===n&&e.d.p===o.n;
        var from = e.s.t==='I'&&e.s.i===n&&e.s.p===o.n;
        var far = into ? e.s : ( from ? e.d : null );
        var port = far&&far.t==='P' ? portOf( this.F.mod( path ), far.p ) : null;
        if( port&&!out ) {
          out = { t: 'port', p: path, n: port.n, b: part( e, port, o.b&&portOf( this.X.mod( o.p ), o.n ).w===e.w ? o.b : null ) };
        }
      }, this );
    }
    return Object.assign( out||{ t: 'inst', p: path, n: '', b: null }, { as: nameOf( o, this.top ) } );
  };

  function portOf( mod, name ) {
    return mod.ports.filter( function ( p ) { return p.n===name; } )[0]||null;
  }

  /** Bits of a port that a wire takes to a pin of a cell, null for all of them.
      bits: those of the pin that are meant */
  function part( e, port, bits ) {
    var lo = e.lo+( bits ? bits.lo : 0 );
    var w = bits ? bits.w : e.w;
    // one name for the driver and the load: the bits are those of the port
    return e.net===port.n&&w<port.w ? { lo: lo, w: w } : null;
  }

  /** Objects behind an argument: collections, or names of the given kinds. */
  P.objs = function ( text, want, st ) {
    var self = this;
    var out = {};
    RT.toList( text ).forEach( function ( w ) {
      var m = /^_col(\d+)$/.exec( w );
      var hit = m ? self.sets[Number( m[1] )] : [];
      if( !m ) {
        ['look', 'twin'].some( function ( way ) {
          return want.some( function ( k ) {
            hit = self[way]( k, w );
            return hit.length>0;
          } );
        } );
        if( !hit.length&&st ) {
          self.miss( st, '設計に見つかりません: '+w );
        }
      }
      hit.forEach( function ( o ) { out[key( o )+( o.pin||'' )+( o.b ? o.b.lo+','+o.b.w : '' )] = o; } );
    } );
    return Object.keys( out ).map( function ( k ) { return out[k]; } );
  };

  /** Search of a get_ command, with its options. */
  P.query = function ( kind, args, cmd ) {
    var self = this;
    var o = opts( cmd, args );
    var out = [];
    var names = o._.reduce( function ( all, t ) { return all.concat( RT.toList( t ) ); }, [] );
    var deep = o['-hierarchical']||o['-hier']||o['-hsc'];
    if( o['-of_objects'] ) {
      out = this.of( kind, this.objs( one( o, '-of_objects' ), ['cell', 'pin', 'port'] ) );
      names = [];
    }
    names.forEach( function ( name ) {
      var m = /^_col(\d+)$/.exec( name );
      var hit = m ? self.sets[Number( m[1] )] : self.look( kind, name, deep );
      var missing;
      if( !m&&!hit.length ) {
        hit = self.twin( kind, name, deep );
      }
      missing = !hit.length&&!m&&!o['-quiet'];
      if( missing ) {
        self.lost = ( self.lost||[] ).concat( [name] );
      }
      out = out.concat( hit );
    } );
    if( o['-filter'] ) {
      out = this.filter( out, one( o, '-filter' ) );
    }
    return this.wrap( out );
  };

  P.net = function ( name, from ) {
    return this.F.find( from||this.top, name, ['net'] );
  };

  /** Objects that belong to others: pins of cells, cells of pins, ... */
  P.of = function ( kind, list ) {
    var self = this;
    var out = [];
    list.forEach( function ( o ) {
      var mod = self.F.mod( o.p );
      if( kind==='pin'&&o.t==='inst' ) {
        out = out.concat( mod.ports.map( function ( p ) { return { t: 'port', p: o.p, n: p.n, b: null }; } ) );
      } else if( kind==='pin'&&o.t==='reg' ) {
        out = out.concat( ['D', 'CK', 'Q'].map( function ( n ) { return Object.assign( {}, o, { pin: n } ); } ) );
      } else if( kind==='cell' ) {
        out.push( o.t==='port' ? { t: 'inst', p: o.p, n: '' } : Object.assign( {}, o, { pin: '' } ) );
      } else {
        out.push( o );
      }
    } );
    return out;
  };

  P.filter = function ( list, text ) {
    var self = this;
    var tests = [];
    String( text ).replace( /@?([\w.]+)\s*(==|!=|=~|!~)\s*("[^"]*"|\{[^}]*\}|[^\s&|)]+)/g, function ( all, k, o, v ) {
      tests.push( [k, o, v.replace( /^["{]|["}]$/g, '' )] );
      return all;
    } );
    return list.filter( function ( q ) {
      return tests.every( function ( t ) {
        var v = self.property( q, t[0] );
        var hit = /~/.test( t[1] ) ? RT.glob( t[2] ).test( v ) : v===t[2];
        return hit===!/^!/.test( t[1] );
      } );
    } );
  };

  P.property = function ( q, name ) {
    var mod = q.t==='clock' ? null : this.F.mod( q.p );
    var port = q.t==='port'&&mod ? mod.ports.filter( function ( p ) { return p.n===q.n; } )[0] : null;
    if( /^(full_name|name|hierarchical_name)$/.test( name ) ) {
      return nameOf( q, this.top );
    }
    if( /direction/.test( name ) ) {
      return port ? { i: 'in', o: 'out', io: 'inout' }[port.d] : ( PIN.q.test( q.pin||'' ) ? 'out' : 'in' );
    }
    if( name==='period'&&q.t==='clock' ) {
      return RT.show( { d: true, v: this.clocks[q.n].per||0 } );
    }
    if( name==='ref_name'||name==='ref_lib_cell_name' ) {
      return q.t==='inst'&&mod ? mod.name : '';
    }
    if( name==='is_hierarchical' ) {
      return q.t==='inst' ? 'true' : 'false';
    }
    return '';
  };

  // options of SDC commands that stand alone
  var ALONE = '-add -add_delay -asynchronous -physically_exclusive -logically_exclusive -allow_paths -setup -hold -rise -fall -max -min -clock_fall -level_sensitive -network_latency_included -source_latency_included -start -end -invert -combinational -quiet -hierarchical -hier -hsc -regexp -exact -nocase -leaf -no_clocks -dont_scale -early -late -clock_path -data_path -source -low -high -no_design_rule -reset_path -verbose -edge_triggered -data_pins -clock_pins -async_pins -output_pins -cells -pin_load -wire_load -subtract_pin_load -no_propagate -clock_gating_setup -physical -probe -ignore_clock_latency -datapath_only'.split( ' ' );
  // the same word takes a value elsewhere
  var WITH = { '-source': /^create_generated_clock$/, '-setup': /^set_clock_gating_check$/, '-hold': /^set_clock_gating_check$/, '-rise': /^set_clock_gating/, '-clock_path': /^$/, '-cells': /^$/, '-max': /^set_operating/, '-min': /^set_operating/ };

  function opts( cmd, args ) {
    var out = { _: [] };
    var i;
    var k;
    var alone;
    for( i=0; i<args.length; i++ ) {
      k = args[i];
      if( !/^-[a-zA-Z]/.test( k ) ) {
        out._.push( k );
        continue;
      }
      out[k] = out[k]||[];
      alone = ( ALONE.indexOf( k )>=0&&!( has( WITH, k )&&WITH[k].test( cmd ) ) )||i+1>=args.length;
      if( alone ) {
        out[k].push( 'TRUE' );
      } else {
        i += 1;
        out[k].push( args[i] );
      }
    }
    return out;
  }

  // ------------------------------------------------------------------------
  // commands
  // ------------------------------------------------------------------------
  /** Numbers as they are written, without superfluous digits. */
  function num( v ) {
    return String( Number( Number( v ).toPrecision( 6 ) ) );
  }

  P.ns = function ( v ) {
    return Number( v )*this.unit;
  };

  P.time = function ( v ) {
    return num( this.ns( v ) )+' ns';
  };

  /** Period in ns -> '400 MHz' */
  function freq( per ) {
    var mhz = 1000/per;
    if( !per||!isFinite( mhz ) ) {
      return '';
    }
    if( mhz>=1000 ) {
      return Number( ( mhz/1000 ).toPrecision( 4 ) )+' GHz';
    }
    return mhz>=1 ? Number( mhz.toPrecision( 4 ) )+' MHz' : Number( ( mhz*1000 ).toPrecision( 4 ) )+' kHz';
  }

  P.start = function ( cmd, cat ) {
    var self = this;
    var st = this.note( cmd, cat );
    // names that the search inside the statement did not find
    ( this.lost||[] ).forEach( function ( n ) { self.miss( st, '設計に見つかりません: '+n ); } );
    this.lost = [];
    return st;
  };

  P.names = function ( list ) {
    var top = this.top;
    var out = list.map( function ( o ) { return nameOf( o, top ); } ).filter( uniq );
    return out.length>4 ? out.slice( 0, 3 ).join( ', ' )+' ほか '+( out.length-3 )+' 個' : out.join( ', ' )||'(対象なし)';
  };

  function refs( st, list ) {
    list.forEach( function ( o ) {
      st.refs.push( key( o ) );
      st.cell = st.cell||!!o.as;
    } );
  }

  function delay( self, a, n, dir ) {
    var o = opts( n, a );
    var st = self.start( n, 'delay' );
    var v = Number( o._[0] );
    var list = self.objs( o._.slice( 1 ).join( ' ' ), ['port', 'pin'], st );
    var clk = o['-clock'] ? self.objs( one( o, '-clock' ), ['clock'], st )[0] : null;
    var both = !yes( o, '-max' )&&!yes( o, '-min' );
    var fall = yes( o, '-clock_fall' );
    var departs;
    var arrives;
    var left;
    refs( st, list );
    if( clk ) {
      st.refs.push( 'clk|'+clk.n );
    }
    list.forEach( function ( q ) {
      var k = key( q );
      var rec = { dir: dir, clk: clk ? clk.n : '', st: st.id, b: q.b, max: both||yes( o, '-max' ) ? self.ns( v ) : null, min: both||yes( o, '-min' ) ? self.ns( v ) : null };
      if( !yes( o, '-add_delay' ) ) {
        // a later value replaces the earlier one, maximum and minimum each
        self.io[k] = ( self.io[k]||[] ).filter( function ( x ) {
          var old = x.dir===dir&&same( x.b, q.b );
          x.max = old&&rec.max!==null ? null : x.max;
          x.min = old&&rec.min!==null ? null : x.min;
          return x.max!==null||x.min!==null;
        } );
      }
      ( self.io[k] = self.io[k]||[] ).push( rec );
    } );
    st.say = ( dir==='in' ? '入力' : '出力' )+'の外部遅延 '+self.time( v )+( both ? '' : ( yes( o, '-max' ) ? ' (最大)' : ' (最小)' ) )+( clk ? '、クロック '+clk.n : '' )+': '+self.names( list );
    arrives = dir==='in'&&clk&&( both||yes( o, '-max' ) )&&self.clocks[clk.n].per;
    // from the falling edge there is only a part of the period
    left = arrives||0;
    left -= fall&&arrives ? ( self.clocks[clk.n].wave||[0, left/2] )[1] : 0;
    if( arrives&&fall ) {
      st.more = '信号は '+clk.n+' の立下りから最大 '+self.time( v )+' 遅れて届きます。次の立上りで受けるとき、チップ内で使えるのは残り '+num( left-self.ns( v ) )+' ns です。';
    } else if( arrives ) {
      st.more = '信号は '+clk.n+' の立上りから最大 '+self.time( v )+' 遅れて届きます。チップ内で使えるのは、周期 '+num( self.clocks[clk.n].per )+' ns から引いた残り '+num( self.clocks[clk.n].per-self.ns( v ) )+' ns です。';
    }
    departs = dir==='out'&&clk&&( both||yes( o, '-max' ) )&&self.clocks[clk.n].per;
    if( departs&&fall ) {
      st.more = 'チップの外で最大 '+self.time( v )+' 使い、'+clk.n+' の立下りで受けます。';
    } else if( departs ) {
      st.more = 'チップの外で最大 '+self.time( v )+' 使います。チップ内で使えるのは、周期 '+num( self.clocks[clk.n].per )+' ns から引いた残り '+num( self.clocks[clk.n].per-self.ns( v ) )+' ns です。';
    }
  }

  function same( a, b ) {
    return a===b||( !!a&&!!b&&a.lo===b.lo&&a.w===b.w );
  }

  var ENDS = [['-from', 'from'], ['-rise_from', 'from'], ['-fall_from', 'from'], ['-to', 'to'], ['-rise_to', 'to'], ['-fall_to', 'to']];

  /** False paths, multicycle paths, minimum and maximum delays. */
  function exception( self, a, n, kind ) {
    var o = opts( n, a );
    var st = self.start( n, 'exception' );
    var x = { k: kind, st: st.id, from: null, to: null, thr: [], v: o._.length ? Number( o._[0] ) : null, setup: yes( o, '-setup' ), hold: yes( o, '-hold' ) };
    var txt = [];
    var late;
    ENDS.forEach( function ( q ) {
      ( o[q[0]]||[] ).forEach( function ( t ) { x[q[1]] = ( x[q[1]]||[] ).concat( self.objs( t, ['clock', 'port', 'pin', 'cell'], st ) ); } );
    } );
    ['-through', '-rise_through', '-fall_through'].forEach( function ( k ) {
      ( o[k]||[] ).forEach( function ( t ) { x.thr.push( self.objs( t, ['pin', 'port', 'net', 'cell'], st ) ); } );
    } );
    [x.from, x.to].concat( x.thr ).forEach( function ( list ) {
      refs( st, list||[] );
      // an end that is named but not found leaves no path
      x.none = x.none||( !!list&&!list.length );
    } );
    self.exc.push( x );
    if( kind==='fp'||kind==='mcp' ) {
      late = self.outputs( x.from );
      if( late.length ) {
        self.miss( st, '-from の端子が経路の始点ではありません: '+self.names( late )+'。無視されることがあるので、ブロックの出力は -through に書きます' );
      }
    }
    if( x.from ) {
      txt.push( self.names( x.from )+' から' );
    }
    x.thr.forEach( function ( t ) { txt.push( self.names( t )+' を通り' ); } );
    if( x.to ) {
      txt.push( self.names( x.to )+' まで' );
    }
    txt = txt.join( '、' );
    if( kind==='fp' ) {
      st.say = 'タイミングを見ない経路 (false path)'+( x.setup===x.hold ? '' : ( x.setup ? ' (setup だけ)' : ' (hold だけ)' ) )+': '+txt;
    } else if( kind==='mcp' ) {
      st.say = ( x.hold&&!x.setup ? 'hold の確認を '+num( x.v )+' サイクル戻す (multicycle)' : num( x.v )+' サイクルかけてよい経路 (multicycle)' )+( yes( o, '-start' ) ? '、送る側のクロックで数える' : ( yes( o, '-end' ) ? '、受ける側のクロックで数える' : '' ) )+': '+txt;
    } else {
      st.say = ( kind==='max' ? '最大' : '最小' )+'遅延 '+self.time( x.v )+': '+txt;
      x.v = self.ns( x.v );
    }
  }

  /** Outputs of blocks and macros. A path begins at an input of the chip, at a
      clock, or at a register, and only runs through these. */
  P.outputs = function ( list ) {
    var self = this;
    return ( list||[] ).filter( function ( o ) {
      var inner = o.t==='port'&&o.p.length>self.top.length;
      var port = inner ? portOf( self.F.mod( o.p ), o.n ) : null;
      return !!port&&port.d==='o';
    } );
  };

  /** Multicycle paths that move the check of setup alone: that of hold follows,
      and asks for a delay that nobody wants. */
  P.pairs = function () {
    var self = this;
    var all = this.exc.filter( function ( x ) { return x.k==='mcp'; } );
    function objs( x ) {
      return [].concat.apply( x.from||[], [x.to||[]].concat( x.thr ) ).map( key );
    }
    all.filter( function ( x ) { return x.v>1&&!x.hold; } ).forEach( function ( x ) {
      var mine = objs( x );
      var pair = all.some( function ( y ) {
        return y.hold&&objs( y ).some( function ( k ) { return mine.indexOf( k )>=0; } );
      } );
      if( !pair ) {
        self.miss( self.stmts[x.st], 'hold の指定がありません。このままだと hold の確認も '+num( x.v-1 )+' サイクル後ろへずれます。ふつうは、同じ経路に -hold '+num( x.v-1 )+' も書きます' );
      }
    } );
  };

  /** Values that are kept with a clock. */
  function onClocks( self, a, n, put, word ) {
    var o = opts( n, a );
    var st = self.start( n, 'clock' );
    var v = o._[0];
    var rest = o._.slice( 1 ).join( ' ' );
    var list = self.objs( [rest, one( o, '-from' ), one( o, '-to' )].filter( Boolean ).join( ' ' ), ['clock', 'port', 'pin'], st );
    refs( st, list );
    list.forEach( function ( q ) {
      if( q.t==='clock' ) {
        put( self.clocks[q.n], self.ns( v ), o );
      }
    } );
    st.say = word+' '+self.time( v )+( yes( o, '-setup' )&&!yes( o, '-hold' ) ? ' (setup)' : ( yes( o, '-hold' )&&!yes( o, '-setup' ) ? ' (hold)' : '' ) )+': '+self.names( list );
  }

  /** Attributes of ports that are only listed. bare: there is no value */
  function onPorts( word, unit, bare ) {
    return function ( a, n ) {
      var self = this;
      var o = opts( n, a );
      var st = this.start( n, 'global' );
      var v = o['-lib_cell'] ? one( o, '-lib_cell' ) : ( bare ? '' : o._[0]||'' );
      var rest = o['-lib_cell'] ? o._ : ( bare ? o._.slice( 0, 1 ) : o._.slice( 1 ) );
      var list = this.objs( rest.join( ' ' ), ['port', 'pin', 'net', 'cell'], st );
      refs( st, list );
      list.forEach( function ( q ) {
        var k = key( q );
        self.attr[k] = self.attr[k]||{};
        self.attr[k][n] = { t: word+( v ? ' '+v : '' )+( unit ? ' '+( unit==='ns' ? 'ns' : self.cap||unit ) : '' ), st: st.id };
      } );
      st.say = word+( v ? ' ' : '' )+( unit==='ns' ? this.time( v ) : v+( unit ? ' '+( this.cap||unit ) : '' ) )+': '+( list.some( function ( q ) { return q.t==='inst'&&q.p.length===self.top.length; } ) ? '設計全体' : this.names( list ) );
    };
  }

  var CMD = {
    // ---- objects ----
    get_ports: function ( a, n ) { return this.query( 'port', a, n ); }
   ,get_port: function ( a, n ) { return this.query( 'port', a, n ); }
   ,get_pins: function ( a, n ) { return this.query( 'pin', a, n ); }
   ,get_pin: function ( a, n ) { return this.query( 'pin', a, n ); }
   ,get_cells: function ( a, n ) { return this.query( 'cell', a, n ); }
   ,get_cell: function ( a, n ) { return this.query( 'cell', a, n ); }
   ,get_nets: function ( a, n ) { return this.query( 'net', a, n ); }
   ,get_net: function ( a, n ) { return this.query( 'net', a, n ); }
   ,get_clocks: function ( a, n ) { return this.query( 'clock', a, n ); }
   ,get_clock: function ( a, n ) { return this.query( 'clock', a, n ); }
   ,all_inputs: function ( a ) {
      var self = this;
      var skip = a.indexOf( '-no_clocks' )>=0;
      return this.wrap( this.F.mod( this.top ).ports.filter( function ( p ) { return p.d!=='o'&&!( skip&&self.clockAt( p.n ) ); } ).map( function ( p ) { return { t: 'port', p: self.top, n: p.n, b: null }; } ) );
    }
   ,all_outputs: function () {
      var self = this;
      return this.wrap( this.F.mod( this.top ).ports.filter( function ( p ) { return p.d!=='i'; } ).map( function ( p ) { return { t: 'port', p: self.top, n: p.n, b: null }; } ) );
    }
   ,all_clocks: function () { return this.wrap( this.clock( '*' ) ); }
   ,all_registers: function ( a, n ) {
      var out = [];
      var o = opts( n, a );
      var pin = yes( o, '-clock_pins' ) ? 'CK' : ( yes( o, '-data_pins' ) ? 'D' : ( yes( o, '-output_pins' ) ? 'Q' : '' ) );
      this.F.each( this.top, function ( p, mod ) {
        mod.regs.forEach( function ( r ) { out.push( pin ? { t: 'reg', p: p, n: r.n, b: null, pin: pin } : { t: 'reg', p: p, n: r.n, b: null } ); } );
      } );
      return this.wrap( out );
    }
   ,current_design: function () { return this.wrap( [{ t: 'inst', p: this.top, n: '' }] ); }
   ,current_instance: function () { return ''; }
   ,read_sdc: function ( a, n ) {
      var name = a.filter( function ( s ) { return s[0]!=='-'; } ).pop()||'';
      var st = this.note( n, 'other' );
      st.say = 'SDC を読み込む: '+name;
      if( !this.T.include( name ) ) {
        this.miss( st, '読み込むファイルがありません: '+name );
      }
    }
   ,get_object_name: function ( a ) {
      var top = this.top;
      return RT.fromList( this.objs( a[0], ['port', 'pin', 'cell', 'clock'] ).map( function ( o ) { return nameOf( o, top ); } ) );
    }
   ,sizeof_collection: function ( a ) { return String( this.objs( a[0]||'', ['port'] ).length ); }
   ,add_to_collection: function ( a, n ) {
      var o = opts( n, a );
      return this.wrap( this.objs( o._.join( ' ' ), ['port', 'pin', 'cell', 'clock'] ) );
    }
   ,append_to_collection: function ( a, n ) {
      var o = opts( n, a );
      return this.T.set( o._[0], this.wrap( this.objs( ( this.T.look( o._[0] )||'' )+' '+o._[1], ['port', 'pin', 'cell', 'clock'] ) ) );
    }
   ,remove_from_collection: function ( a, n ) {
      var o = opts( n, a );
      var gone = {};
      this.objs( o._[1]||'', ['port', 'pin', 'cell', 'clock'] ).forEach( function ( q ) { gone[key( q )+( q.pin||'' )] = 1; } );
      return this.wrap( this.objs( o._[0]||'', ['port', 'pin', 'cell', 'clock'] ).filter( function ( q ) { return !gone[key( q )+( q.pin||'' )]; } ) );
    }
   ,filter_collection: function ( a, n ) {
      var o = opts( n, a );
      return this.wrap( this.filter( this.objs( o._[0]||'', ['port', 'pin', 'cell', 'clock'] ), o._[1]||'' ) );
    }
   ,index_collection: function ( a ) { return this.wrap( this.objs( a[0], ['port'] ).slice( Number( a[1] ), Number( a[2]===undefined ? a[1] : a[2] )+1 ) ); }
   ,copy_collection: function ( a ) { return a[0]; }
   ,sort_collection: function ( a ) { return a.filter( function ( t ) { return /^_col/.test( t ); } )[0]||''; }
   ,get_property: function ( a, n ) {
      var o = opts( n, a );
      var q = this.objs( o._[0]||'', ['port', 'pin', 'cell', 'clock'] )[0];
      return q ? this.property( q, o._[1]||'' ) : '';
    }
   ,get_attribute: function ( a, n ) { return CMD.get_property.call( this, a, n ); }
   ,_items: function ( a ) {
      var self = this;
      return this.objs( a[0], ['port', 'pin', 'cell', 'clock'] ).map( function ( q ) { return self.wrap( [q] ); } ).join( ' ' );
    }
    // ---- global ----
   ,set_units: function ( a, n ) {
      var o = opts( n, a );
      var st = this.start( n, 'global' );
      var m = /^([\d.]*)\s*(s|ms|us|ns|ps|fs)$/.exec( one( o, '-time' ) );
      if( m ) {
        this.unit = Number( m[1]||1 )*{ s: 1e9, ms: 1e6, us: 1e3, ns: 1, ps: 1e-3, fs: 1e-6 }[m[2]];
      }
      if( o['-capacitance'] ) {
        this.cap = one( o, '-capacitance' ).replace( /^1(\.0)?/, '' );
      }
      st.say = '単位: '+Object.keys( o ).filter( function ( k ) { return k!=='_'; } ).map( function ( k ) { return k.slice( 1 )+' '+one( o, k ); } ).join( ', ' );
    }
   ,set_max_fanout: onPorts( '最大ファンアウト', '' )
   ,set_max_transition: onPorts( '最大遷移時間', 'ns' )
   ,set_max_capacitance: onPorts( '最大容量', 'pF' )
   ,set_min_capacitance: onPorts( '最小容量', 'pF' )
   ,set_load: onPorts( '負荷', 'pF' )
   ,set_input_transition: onPorts( '入力の遷移時間', 'ns' )
   ,set_driving_cell: onPorts( '駆動セル', '' )
   ,set_drive: onPorts( '駆動抵抗', '' )
   ,set_dont_touch: onPorts( '最適化しない', '', true )
   ,set_ideal_network: onPorts( '理想ネット', '', true )
   ,group_path: function ( a, n ) {
      var self = this;
      var o = opts( n, a );
      var st = this.start( n, 'global' );
      var all = [];
      ['-from', '-to', '-through'].forEach( function ( k ) { all = all.concat( self.objs( one( o, k ), ['clock', 'port', 'pin', 'cell'], st ) ); } );
      refs( st, all );
      st.say = 'パスのグループ '+one( o, '-name' )+( all.length ? ': '+this.names( all ) : '' );
    }
    // ---- clocks ----
   ,create_clock: function ( a, n ) {
      var o = opts( n, a );
      var st = this.start( n, 'clock' );
      var src = this.objs( o._.join( ' ' ), ['port', 'pin', 'net'], st );
      var name = one( o, '-name' )||( src[0] ? nameOf( src[0], this.top ) : '?' );
      var per = this.ns( one( o, '-period' ) );
      var wave = RT.toList( one( o, '-waveform' ) ).map( Number );
      var self = this;
      if( !( per>0 ) ) {
        this.miss( st, '周期が読めません' );
        per = null;
      }
      if( !yes( o, '-add' ) ) {
        // a new clock at the same place replaces the old one
        Object.keys( this.clocks ).forEach( function ( k ) {
          var old = self.clocks[k];
          if( src.length&&old.src.some( function ( q ) { return src.some( function ( p ) { return key( p )===key( q )&&same( p.b, q.b ); } ); } ) ) {
            delete self.clocks[k];
          }
        } );
      }
      this.clocks[name] = { n: name, per: per, wave: wave.length>1 ? wave.map( function ( v ) { return self.ns( v ); } ) : [0, per/2], src: src, gen: null, st: st.id };
      refs( st, src );
      st.refs.push( 'clk|'+name );
      st.say = 'クロック '+name+': 周期 '+num( per )+' ns ('+freq( per )+')、'+( src.length ? '入る場所 '+this.names( src ) : '設計の中に入る場所はない (仮想クロック)' );
      st.more = '立上り '+num( this.clocks[name].wave[0] )+' ns、立下り '+num( this.clocks[name].wave[1] )+' ns です。';
      return this.wrap( [{ t: 'clock', p: this.top, n: name }] );
    }
   ,create_generated_clock: function ( a, n ) {
      var o = opts( n, a );
      var st = this.start( n, 'clock' );
      var src = this.objs( o._.join( ' ' ), ['port', 'pin', 'net'], st );
      var name = one( o, '-name' )||( src[0] ? nameOf( src[0], this.top ) : '?' );
      var from = this.objs( one( o, '-source' ), ['pin', 'port', 'net'], st );
      var edges = RT.toList( one( o, '-edges' ) ).map( Number );
      var master = o['-master_clock'] ? this.objs( one( o, '-master_clock' ), ['clock'], st )[0] : null;
      this.clocks[name] = { n: name, per: null, wave: null, src: src, st: st.id, add: yes( o, '-add' ), gen: {
        from: from, master: master ? master.n : '', div: Number( one( o, '-divide_by' )||1 ), mul: Number( one( o, '-multiply_by' )||1 ), inv: yes( o, '-invert' ), edges: edges
      } };
      if( edges.length===3 ) {
        this.clocks[name].gen.div = ( edges[2]-edges[0] )/2;
      }
      refs( st, src.concat( from ) );
      st.refs.push( 'clk|'+name );
      this.resolve( this.clocks[name] );
      st.say = this.sayGen( this.clocks[name] );
      return this.wrap( [{ t: 'clock', p: this.top, n: name }] );
    }
   ,set_clock_uncertainty: function ( a, n ) {
      onClocks( this, a, n, function ( c, v, o ) {
        c.unc = c.unc||{};
        if( yes( o, '-setup' )||!yes( o, '-hold' ) ) {
          c.unc.setup = v;
        }
        if( yes( o, '-hold' )||!yes( o, '-setup' ) ) {
          c.unc.hold = v;
        }
      }, 'クロックのばらつきの余裕' );
    }
   ,set_clock_latency: function ( a, n ) { onClocks( this, a, n, function ( c, v ) { c.lat = v; }, 'クロックが届くまでの遅れ' ); }
   ,set_clock_transition: function ( a, n ) { onClocks( this, a, n, function ( c, v ) { c.tran = v; }, 'クロックの遷移時間' ); }
   ,set_propagated_clock: function ( a, n ) {
      var st = this.start( n, 'clock' );
      var list = this.objs( a.join( ' ' ), ['clock', 'port', 'pin'], st );
      refs( st, list );
      st.say = 'クロックの遅れを実際の配線から計算する: '+this.names( list );
    }
   ,set_clock_sense: function ( a, n ) {
      var o = opts( n, a );
      var st = this.start( n, 'clock' );
      var list = this.objs( o._.join( ' ' ), ['pin', 'port'], st );
      refs( st, list );
      st.say = 'クロックの伝わり方: '+this.names( list );
    }
   ,set_clock_gating_check: function ( a, n ) {
      var o = opts( n, a );
      var st = this.start( n, 'clock' );
      var list = this.objs( o._.join( ' ' ), ['clock', 'pin', 'cell'], st );
      refs( st, list );
      st.say = 'クロックゲートの確認: setup '+( one( o, '-setup' )||'-' )+' / hold '+( one( o, '-hold' )||'-' );
    }
   ,set_clock_groups: function ( a, n ) {
      var self = this;
      var o = opts( n, a );
      var st = this.start( n, 'clock' );
      var list = ( o['-group']||[] ).map( function ( t ) { return self.objs( t, ['clock'], st ).map( function ( q ) { return q.n; } ).filter( uniq ); } );
      var kind = yes( o, '-asynchronous' ) ? 'async' : ( yes( o, '-physically_exclusive' ) ? 'phys' : 'excl' );
      this.groups.push( { k: kind, g: list, st: st.id, name: one( o, '-name' ) } );
      list.forEach( function ( g ) { g.forEach( function ( c ) { st.refs.push( 'clk|'+c ); } ); } );
      st.say = ( kind==='async' ? '互いに非同期のクロック' : '同時には動かないクロック' )+': '+list.map( function ( g ) { return '('+g.join( ', ' )+')'; } ).join( ' と ' );
      st.more = 'グループをまたぐ経路は、タイミングを確認しません。';
    }
    // ---- delays ----
   ,set_input_delay: function ( a, n ) { delay( this, a, n, 'in' ); }
   ,set_output_delay: function ( a, n ) { delay( this, a, n, 'out' ); }
    // ---- exceptions ----
   ,set_false_path: function ( a, n ) { exception( this, a, n, 'fp' ); }
   ,set_multicycle_path: function ( a, n ) { exception( this, a, n, 'mcp' ); }
   ,set_max_delay: function ( a, n ) { exception( this, a, n, 'max' ); }
   ,set_min_delay: function ( a, n ) { exception( this, a, n, 'min' ); }
   ,set_case_analysis: function ( a, n ) {
      var self = this;
      var o = opts( n, a );
      var st = this.start( n, 'exception' );
      var list = this.objs( o._.slice( 1 ).join( ' ' ), ['port', 'pin'], st );
      refs( st, list );
      list.forEach( function ( q ) { self.fix[key( q )] = { v: o._[0], st: st.id, b: q.b, o: q }; } );
      st.say = self.names( list )+' を '+o._[0]+' に固定して解析する (case analysis)';
    }
   ,set_disable_timing: function ( a, n ) {
      var o = opts( n, a );
      var st = this.start( n, 'exception' );
      var list = this.objs( o._.join( ' ' ), ['cell', 'pin', 'port'], st );
      refs( st, list );
      this.off.push( { o: list, from: one( o, '-from' ), to: one( o, '-to' ), st: st.id } );
      st.say = 'タイミングを計算しないセルかピン: '+this.names( list )+( o['-from']||o['-to'] ? ' ('+one( o, '-from' )+' → '+one( o, '-to' )+')' : '' );
    }
  };

  var REST = {
    set_operating_conditions: ['global', '動作条件 (温度、電圧、プロセス)'], set_wire_load_model: ['global', '配線負荷モデル'], set_wire_load_mode: ['global', '配線負荷モデルの使い方'], set_wire_load_selection_group: ['global', '配線負荷モデルの選択']
   ,set_max_area: ['global', '面積の上限'], set_timing_derate: ['global', '遅延の補正係数'], set_hierarchy_separator: ['global', '階層の区切り文字'], set_bus_naming_style: ['global', ''], sdc_version: ['global', 'SDC の版'], set_sdc_version: ['global', 'SDC の版']
   ,set_max_dynamic_power: ['global', ''], set_max_leakage_power: ['global', ''], set_max_time_borrow: ['clock', 'ラッチの time borrow の上限'], set_min_pulse_width: ['clock', 'クロックの最小パルス幅'], set_data_check: ['exception', 'データ間の確認']
   ,set_size_only: ['global', '大きさだけを変えてよいセル'], set_dont_use: ['global', '使わないセル'], set_dont_touch_network: ['clock', '最適化しないネット'], set_ideal_latency: ['clock', '理想ネットの遅れ'], set_ideal_transition: ['clock', '理想ネットの遷移時間']
   ,set_fanout_load: ['global', 'ファンアウトの重み'], set_port_fanout_number: ['global', ''], set_resistance: ['global', '配線抵抗'], set_voltage: ['global', '電圧'], create_voltage_area: ['global', ''], set_level_shifter_strategy: ['global', ''], set_level_shifter_threshold: ['global', '']
   ,set_disable_clock_gating_check: ['clock', 'クロックゲートの確認をしない'], remove_propagated_clock: ['clock', ''], set_attribute: ['global', '属性'], set_db: ['global', '属性'], set_app_var: ['global', ''], set_interactive_constraint_modes: ['global', ''], set_logic_zero: ['exception', '常に 0'], set_logic_one: ['exception', '常に 1'], set_logic_dc: ['exception', '']
  };
  Object.keys( REST ).forEach( function ( name ) {
    CMD[name] = function ( a, n ) {
      var st = this.start( n, REST[name][0] );
      st.say = ( REST[name][1]||n )+' (図には反映しません)';
      st.idle = true;
      return '';
    };
  } );
  ['get_lib_cells', 'get_libs', 'get_lib_pins', 'get_designs', 'get_timing_paths', 'suppress_message', 'unsuppress_message', 'set_message_info', 'getenv', 'define_design_lib', 'remove_sdc', 'report_clock', 'check_timing'].forEach( function ( name ) {
    CMD[name] = function () { return ''; };
  } );

  // ------------------------------------------------------------------------
  // clocks
  // ------------------------------------------------------------------------
  P.clockAt = function ( name ) {
    var self = this;
    var k = 'port|'+join( this.top )+'|'+name;
    return Object.keys( this.clocks ).some( function ( n ) { return self.clocks[n].src.some( function ( q ) { return key( q )===k; } ); } );
  };

  /** Nets at which a clock starts, [[path, net], ...] */
  P.seeds = function ( list ) {
    var self = this;
    var out = [];
    list.forEach( function ( o ) {
      var mod = self.F.mod( o.p );
      var bit;
      if( !mod ) {
        return;
      }
      bit = o.b&&o.b.w===1 ? o.b : null;
      if( o.t==='reg'&&bit ) {
        // one bit of a register: only the names of this bit
        mod.alias.forEach( function ( a ) {
          var fits = a[3]===o.n&&a[2]===1&&a[4]===bit.lo;
          if( fits ) {
            out.push( [o.p, a[0]] );
          }
        } );
        if( !out.length ) {
          mod.insts.forEach( function ( q ) {
            Object.keys( q.c ).forEach( function ( p ) {
              ( q.c[p].p||[] ).forEach( function ( s ) {
                var fits = s[2]===o.n&&s[3]===bit.lo&&s[1]===1;
                if( fits ) {
                  out.push( [o.p.concat( [q.n] ), p] );
                }
              } );
            } );
          } );
        }
        return;
      }
      if( o.t!=='inst' ) {
        out.push( [o.p, o.n] );
      }
    } );
    return out;
  };

  /** Everything a clock reaches: { 'path|net': 1 }, through gates and muxes,
      but not beyond the start of a clock that is derived from it. */
  P.reach = function ( seeds, stop ) {
    var self = this;
    var out = {};
    var todo = seeds.slice();
    var n = 0;
    while( todo.length&&n<20000 ) {
      ( function ( q ) {
        var names;
        n += 1;
        if( has( out, join( q[0] )+'|'+q[1] )||has( stop, join( q[0] )+'|'+q[1] ) ) {
          return;
        }
        names = self.M.trace( [q] );
        Object.keys( names ).forEach( function ( k ) {
          var i;
          var path;
          var net;
          var at;
          var mod;
          if( has( out, k )||has( stop, k ) ) {
            return;
          }
          out[k] = 1;
          i = k.lastIndexOf( '|' );
          path = k.slice( 0, i ).split( '/' );
          net = k.slice( i+1 );
          at = self.M.at( path );
          mod = at ? self.M.mod( at.mid ) : null;
          if( !mod ) {
            return;
          }
          mod.comb.forEach( function ( c ) {
            var used = c['in'].some( function ( x ) { return x[0]===net; } )&&!self.stopped( path, c, net );
            c.out.forEach( function ( x ) {
              if( used&&mod.clk.indexOf( x[0] )>=0 ) {
                todo.push( [path, x[0]] );
              }
            } );
          } );
          // a cell without source hands its clock on
          if( mod.bb&&mod.unk ) {
            mod.ports.forEach( function ( p ) {
              if( p.d==='o'&&mod.clk.indexOf( p.n )>=0 ) {
                todo.push( [path, p.n] );
              }
            } );
          }
        } );
      }( todo.pop() ) );
    }
    return out;
  };

  /** Period of a derived clock from the clock it is made of. */
  P.resolve = function ( c ) {
    var self = this;
    var g = c.gen;
    var from;
    var master;
    if( !g ) {
      return;
    }
    if( !g.master ) {
      from = this.seeds( g.from ).map( function ( q ) { return join( q[0] )+'|'+q[1]; } );
      Object.keys( this.clocks ).forEach( function ( n ) {
        var q = self.clocks[n];
        var skip = n===c.n||g.master||!q.src.length;
        if( skip ) {
          return;
        }
        q.area = q.area||self.reach( self.seeds( q.src ), {} );
        if( from.some( function ( k ) { return has( q.area, k ); } ) ) {
          g.master = n;
        }
      } );
    }
    master = this.clocks[g.master];
    if( master&&master.per ) {
      c.per = master.per*g.div/g.mul;
      c.wave = [0, c.per/2];
    }
  };

  P.sayGen = function ( c ) {
    var g = c.gen;
    return '派生クロック '+c.n+': '+( g.master||'?' )+' を'+( g.div>1 ? ' '+num( g.div )+' 分周' : '' )+( g.mul>1 ? ' '+num( g.mul )+' 逓倍' : '' )+( g.div===1&&g.mul===1 ? 'そのまま使う' : '' )+( g.inv ? '、反転' : '' )+( c.per ? '。周期 '+num( c.per )+' ns ('+freq( c.per )+')' : '' )+'、できる場所 '+this.names( c.src );
  };

  /** Signals with a constant value, { 'path|net': 0 or 1 } */
  P.constants = function () {
    var self = this;
    var out = {};
    Object.keys( this.fix ).forEach( function ( k ) {
      var v = { 0: 0, 1: 1, zero: 0, one: 1 }[self.fix[k].v];
      if( v!==undefined&&!self.fix[k].b ) {
        Object.keys( self.M.trace( self.seeds( [self.fix[k].o] ) ) ).forEach( function ( n ) { out[n] = v; } );
      }
    } );
    return out;
  };

  /** Does a clock end at an assignment, because a constant chooses another
      signal? Found by trying all values of the signals in it. */
  P.stopped = function ( path, c, net ) {
    var self = this;
    var at = join( path )+'|';
    var known = c['in'].filter( function ( x ) { return has( self.still, at+x[0] ); } );
    var open = c['in'].filter( function ( x ) { return x[0]!==net&&!has( self.still, at+x[0] ); } ).map( function ( x ) { return x[0]; } );
    var text = c.tx.replace( /^[^=]*=\s*/, '' );
    var simple = c.k==='assign'&&known.length>0&&open.length<7&&!/\.\.\.$/.test( c.tx )&&c['in'].concat( c.out ).every( function ( x ) { return x[2]===1; } );
    var i;

    function value( v ) {
      return RU.logic( text, function ( name ) {
        var hit = c['in'].filter( function ( x ) { return x[0]===name||x[0].slice( -name.length-1 )==='.'+name; } );
        var n = hit.length===1 ? hit[0][0] : '';
        if( n===net||has( self.still, at+n ) ) {
          return n===net ? v : self.still[at+n];
        }
        return open.indexOf( n )>=0 ? i>>open.indexOf( n )&1 : null;
      } );
    }
    if( !simple ) {
      return false;
    }
    for( i=0; i<1<<open.length; i++ ) {
      if( value( 0 )===null||value( 0 )!==value( 1 ) ) {
        return false;
      }
    }
    return true;
  };

  P.complete = function () {
    var self = this;
    var names = Object.keys( this.clocks );
    var starts = {};
    this.of1 = {};
    this.still = this.constants();
    names.forEach( function ( n, i ) {
      var c = self.clocks[n];
      c.k = i;
      c.seed = self.seeds( c.src );
      if( c.gen&&!c.add ) {
        // the clock before it ends here, with all names of the net
        c.seed.forEach( function ( q ) { Object.keys( self.M.trace( [q] ) ).forEach( function ( k ) { starts[k] = n; } ); } );
        c.src.forEach( function ( o ) { starts[join( o.p )+'|'+o.n] = n; } );
      }
    } );
    names.forEach( function ( n ) {
      var c = self.clocks[n];
      var stop = {};
      Object.keys( starts ).forEach( function ( k ) {
        if( starts[k]!==n ) {
          stop[k] = 1;
        }
      } );
      c.area = self.reach( c.seed, stop );
      Object.keys( c.area ).forEach( function ( k ) { ( self.of1[k] = self.of1[k]||[] ).push( n ); } );
      if( c.gen ) {
        self.resolve( c );
        self.stmts[c.st].say = self.sayGen( c );
      }
    } );
    this.memo = { from: {}, to: {}, path: {} };
    this.pairs();
    this.stmts.forEach( function ( st ) {
      if( st.cell ) {
        st.more = ( st.more ? st.more+' ' : '' )+'図の RTL に無いセルは、それを包むブロックの端子で示しています。';
      }
    } );
  };

  /** Clocks at a net. */
  P.at = function ( path, net ) {
    return this.of1[join( path )+'|'+net]||[];
  };

  /** Clocks that a block uses: [names], also from the levels inside it. */
  P.inside = function ( path ) {
    var self = this;
    var k = join( path );
    var out = {};
    Object.keys( this.clocks ).forEach( function ( n ) {
      var area = self.clocks[n].area;
      var hit = Object.keys( area ).some( function ( q ) { return q.indexOf( k )===0&&( q[k.length]==='|'||q[k.length]==='/' ); } );
      if( hit ) {
        out[n] = 1;
      }
    } );
    return Object.keys( out );
  };

  // ------------------------------------------------------------------------
  // relations between clocks, and paths of exceptions
  // ------------------------------------------------------------------------
  /** What the constraints say about paths from clock a to clock b. */
  P.relation = function ( a, b ) {
    var out = [];
    function names( list ) {
      return ( list||[] ).filter( function ( o ) { return o.t==='clock'; } ).map( function ( o ) { return o.n; } );
    }
    function only( list ) {
      return !list||list.every( function ( o ) { return o.t==='clock'; } );
    }
    this.groups.forEach( function ( g ) {
      var x = -1;
      var y = -1;
      var apart;
      g.g.forEach( function ( q, i ) {
        x = q.indexOf( a )>=0 ? i : x;
        y = q.indexOf( b )>=0 ? i : y;
      } );
      // a single group is cut off from all clocks that are not in it
      apart = x!==y&&( ( x>=0&&y>=0 )||g.g.length===1 );
      if( apart ) {
        out.push( { k: g.k==='async' ? 'async' : 'excl', st: g.st } );
      }
    } );
    this.exc.forEach( function ( x ) {
      var from = names( x.from );
      var to = names( x.to );
      var whole = !x.none&&!x.thr.length&&only( x.from )&&only( x.to )&&( from.length||to.length );
      var fits = whole&&( !x.from||from.indexOf( a )>=0 )&&( !x.to||to.indexOf( b )>=0 );
      if( fits ) {
        out.push( { k: x.k, v: x.v, st: x.st, setup: x.setup, hold: x.hold } );
      }
    } );
    return out;
  };

  /** Where the signals of a connection come from (dir 'from', q its source)
      or go to (dir 'to', q its destination): result of Cone.run */
  P.tips = function ( path, q, dir, stop ) {
    var k = join( path )+'#'+epKey( q );
    var memo = this.memo[dir];
    var start = [[path, q]];
    if( !stop&&has( memo, k ) ) {
      return memo[k];
    }
    start.tip = true;
    q = this.cone.run( start, dir==='to', 1500, stop );
    if( !stop ) {
      memo[k] = q;
    }
    return q;
  };

  P.clocksOf = function ( tips ) {
    var self = this;
    var out = {};
    if( !tips.clk ) {
      tips.ends.forEach( function ( q ) { self.clocksAt( q[0], q[1] ).forEach( function ( n ) { out[n] = 1; } ); } );
      tips.clk = Object.keys( out );
    }
    return tips.clk;
  };

  /** Clocks of a register, of a port of the chip, or of a block without source. */
  P.clocksAt = function ( path, ep ) {
    var self = this;
    var mod = this.F.mod( path );
    var out = [];
    if( !mod ) {
      return out;
    }
    if( ep.t==='R' ) {
      return this.at( path, mod.regs[ep.i].ck[0] );
    }
    if( ep.t==='P'&&path.length===this.top.length ) {
      ( this.io['port|'+join( path )+'|'+ep.p]||[] ).forEach( function ( q ) {
        if( q.clk&&out.indexOf( q.clk )<0 ) {
          out.push( q.clk );
        }
      } );
      return out;
    }
    mod.clk.forEach( function ( n ) { out = out.concat( self.at( path, n ) ); } );
    return out.filter( uniq );
  };

  /** Points at which paths start (or end) that begin at the given objects. */
  P.points = function ( list, fwd ) {
    var self = this;
    var out = [];
    ( list||[] ).forEach( function ( o ) {
      var mod = o.t==='clock' ? null : self.F.mod( o.p );
      var up = o.p.slice( 0, -1 );
      var at;
      var i;
      if( !mod ) {
        return;
      }
      if( o.t==='reg' ) {
        i = mod.regs.map( function ( r ) { return r.n; } ).indexOf( o.n );
        out.push( [o.p, { t: 'R', i: i }] );
        return;
      }
      if( o.t==='port'&&o.p.length===self.top.length ) {
        out.push( [o.p, { t: 'P', p: o.n }] );
        return;
      }
      if( o.t==='port' ) {
        at = self.M.at( up );
        i = self.cone.links( at.mid ).at[o.p[o.p.length-1]];
        i = { t: 'I', i: i, p: o.n };
        // a pin is passed from outside or from inside
        at = mod.ports.filter( function ( p ) { return p.n===o.n; } )[0];
        out.push( ( at.d==='o' )===fwd||mod.bb ? [up, i] : [o.p, { t: 'P', p: o.n }] );
        return;
      }
      if( o.t==='net' ) {
        self.cone.links( self.M.at( o.p ).mid ).E.forEach( function ( e ) {
          if( e.net===o.n||e.lnet===o.n ) {
            out.push( [o.p, fwd ? e.s : e.d] );
          }
        } );
        return;
      }
      if( mod.bb&&o.p.length>1 ) {
        i = self.cone.links( self.M.at( up ).mid ).at[o.p[o.p.length-1]];
        mod.ports.forEach( function ( p ) {
          if( ( p.d==='o' )===fwd ) {
            out.push( [up, { t: 'I', i: i, p: p.n }] );
          }
        } );
        return;
      }
      // a block: all registers in it
      self.F.each( o.p, function ( p, m ) { m.regs.forEach( function ( r, k ) { out.push( [p, { t: 'R', i: k }] ); } ); } );
    } );
    return out;
  };

  /** Edges on the paths of an exception: { 'path#number': 1 }, or null when it
      is only about clocks. */
  P.path = function ( x ) {
    var self = this;
    var stops = [];
    var out = {};
    var cut = false;
    var plain = function ( list ) { return !!list&&list.some( function ( o ) { return o.t!=='clock'; } ); };
    var general;
    if( has( this.memo.path, x.st ) ) {
      return this.memo.path[x.st];
    }
    if( x.none ) {
      this.memo.path[x.st] = {};
      return {};
    }
    general = !plain( x.from )&&!plain( x.to )&&!x.thr.length;
    if( general ) {
      this.memo.path[x.st] = null;
      return null;
    }
    stops.push( plain( x.from ) ? x.from : null );
    x.thr.forEach( function ( t ) { stops.push( t ); } );
    stops.push( plain( x.to ) ? x.to : null );
    stops.slice( 1 ).forEach( function ( to, i ) {
      var from = stops[i];
      var a = from ? self.cone.run( self.points( from, true ), true ) : null;
      var b = to ? self.cone.run( self.points( to, false ), false ) : null;
      cut = cut||!!( a&&a.cut )||!!( b&&b.cut );
      Object.keys( ( a||b||{ e: {} } ).e ).forEach( function ( k ) {
        var both = !a||!b||( a.e[k]&&b.e[k] );
        if( both ) {
          out[k] = 1;
        }
      } );
    } );
    this.memo.path[x.st] = out;
    if( cut ) {
      this.stmts[x.st].bad.push( '経路が多いため、一部だけを図に示しています' );
    } else if( !Object.keys( out ).length ) {
      this.stmts[x.st].bad.push( '当てはまる経路が設計にありません' );
    }
    return out;
  };

  function endKey( q ) {
    return join( q[0] )+'#'+epKey( q[1] );
  }

  /** Ends that an exception names: { key: 1 }, null when it names none. */
  P.named = function ( list ) {
    var self = this;
    var out = {};
    if( !list ) {
      return null;
    }
    list.forEach( function ( o ) {
      var mod = o.t==='clock' ? null : self.F.mod( o.p );
      if( !mod ) {
        return;
      }
      if( o.t==='reg' ) {
        out[join( o.p )+'#R|'+mod.regs.map( function ( r ) { return r.n; } ).indexOf( o.n )] = 1;
      } else if( o.t==='port' ) {
        out[join( o.p )+'#P|'+o.n] = 1;
      } else if( o.t==='inst' ) {
        mod.ports.forEach( function ( p ) { out[join( o.p )+'#P|'+p.n] = 1; } );
        self.F.each( o.p, function ( p, m ) { m.regs.forEach( function ( r, i ) { out[join( p )+'#R|'+i] = 1; } ); } );
      }
    } );
    return out;
  };

  /** Edges at the pins that an exception goes through. */
  P.gates = function ( x, more ) {
    var self = this;
    var out = {};
    x.thr.concat( more ).forEach( function ( list ) {
      list.forEach( function ( o ) {
        var up = o.p.slice( 0, -1 );
        var i;
        function add( path, test ) {
          var at = self.M.at( path );
          ( at ? self.cone.links( at.mid ).E : [] ).forEach( function ( e, k ) {
            if( test( e ) ) {
              out[join( path )+'#'+k] = 1;
            }
          } );
        }
        if( o.t==='net' ) {
          add( o.p, function ( e ) { return e.net===o.n||e.lnet===o.n; } );
        } else if( o.t==='port' ) {
          add( o.p, function ( e ) { return ( e.s.t==='P'&&e.s.p===o.n )||( e.d.t==='P'&&e.d.p===o.n ); } );
          if( up.length>=self.top.length ) {
            i = self.cone.links( self.M.at( up ).mid ).at[o.p[o.p.length-1]];
            add( up, function ( e ) { return ( e.s.t==='I'&&e.s.i===i&&e.s.p===o.n )||( e.d.t==='I'&&e.d.i===i&&e.d.p===o.n ); } );
          }
        }
      } );
    } );
    return out;
  };

  /** Does an exception hold for every path over a connection, or for some? */
  P.whole = function ( x, path, i ) {
    var self = this;
    var e = this.cone.links( this.M.at( path ).mid ).E[i];
    var stop;
    var b;
    var f;
    var at = join( path )+'#'+i;
    var beside;
    function all( ends, set ) {
      return !set||ends.every( function ( q ) { return has( set, endKey( q ) ); } );
    }
    function beyond( dir, set ) {
      // starts of the paths that arrive at the gates
      var ends = [];
      Object.keys( x.gate ).forEach( function ( k ) {
        var c = k.lastIndexOf( '#' );
        var p = k.slice( 0, c ).split( '/' );
        var g = self.cone.links( self.M.at( p ).mid ).E[Number( k.slice( c+1 ) )];
        ends = ends.concat( self.tips( p, dir==='from' ? g.s : g.d, dir ).ends );
      } );
      return all( ends, set );
    }
    /** Pins of blocks inside the design lie on the way of a path, they are
        not where it starts or ends. */
    function inner( list ) {
      return ( list||[] ).filter( function ( o ) { return o.t==='port'&&o.p.length>self.top.length&&!self.F.mod( o.p ).bb; } );
    }
    if( !x.gate ) {
      x.mid = [inner( x.from ), inner( x.to )];
      x.gate = this.gates( x, x.mid );
      x.set1 = x.mid[0].length ? null : this.named( x.from );
      x.set2 = x.mid[1].length ? null : this.named( x.to );
    }
    stop = x.thr.length+x.mid[0].length+x.mid[1].length ? x.gate : null;
    b = this.tips( path, e.s, 'from', stop );
    f = this.tips( path, e.d, 'to', stop );
    if( b.cut||f.cut ) {
      return false;
    }
    beside = stop&&!stop[at]&&!( b.hit&&!b.ends.length )&&!( f.hit&&!f.ends.length );
    if( beside ) {
      return false;
    }
    return all( b.ends, x.set1 )&&all( f.ends, x.set2 )&&( !b.hit||beyond( 'from', x.set1 ) )&&( !f.hit||beyond( 'to', x.set2 ) );
  };

  return { Times: Times, Cone: Cone, key: key, nameOf: nameOf, num: num, freq: freq, epKey: epKey };
}() );
if( typeof module!=='undefined' ) {
  module.exports = RS;
}
