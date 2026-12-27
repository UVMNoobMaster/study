/* rtlsch upf : power intent (IEEE 1801) bound to the design. No DOM access. */
var RU = ( function () {
  'use strict';

  function has( o, k ) {
    return Object.prototype.hasOwnProperty.call( o, k );
  }

  function join( path ) {
    return path.join( '/' );
  }

  function uniq( v, i, a ) {
    return a.indexOf( v )===i;
  }

  // ------------------------------------------------------------------------
  // options
  // ------------------------------------------------------------------------
  // options that stand alone; all others take a value
  var FLAGS = '-update -reuse -include_scope -simulation_only -no_isolation -force_isolation -no_shift -force_shift -no_retention -legal -illegal -hide_globals -atomic -supply -domain -group -model -instance -use_retention_as_primary -override -resolve_as -exact -casesensitive -regexp -leaf_only -non_leaf -ignore_case -reference_gnd'.split( ' ' );
  // the same word is an option with a value in other commands
  var VALUED = { '-domain': /^(set_|create_supply|create_power_switch|map_|use_)/, '-supply': /^create_power_domain$/, '-instance': /^set_/ };

  function options( cmd, args ) {
    var out = { _: [] };
    var i;
    var k;
    var flag;
    var value;
    var split;
    for( i=0; i<args.length; i++ ) {
      k = args[i];
      if( !/^-[a-zA-Z]/.test( k ) ) {
        out._.push( k );
        continue;
      }
      flag = FLAGS.indexOf( k )>=0&&!( has( VALUED, k )&&VALUED[k].test( cmd ) );
      out[k] = out[k]||[];
      if( flag||i+1>=args.length ) {
        out[k].push( 'TRUE' );
        continue;
      }
      i += 1;
      value = args[i];
      // older form: -state NAME {-supply_expr ...}
      split = k==='-state'&&/^\s*[\w.]+\s*$/.test( value )&&/^\s*-/.test( args[i+1]||'' )&&/\s/.test( ( args[i+1]||'' ).trim() );
      if( split ) {
        i += 1;
        value += ' '+args[i];
      }
      out[k].push( value );
    }
    return out;
  }

  function one( o, k ) {
    return o[k] ? o[k][o[k].length-1] : '';
  }

  function yes( o, k ) {
    return !!o[k]&&!/^(false|0|no)$/i.test( one( o, k ) );
  }

  // ------------------------------------------------------------------------
  // three-valued logic of control expressions
  // ------------------------------------------------------------------------
  var TOKEN = /\d*'s?[bhdo]?[0-9a-fA-FxXzZ_]+|\\?[A-Za-z_](?:[\w$./\\]|::)*(?:\[[^\]]*\])*|\d+|===|!==|==|!=|&&|\|\||~\^|\^~|[!~&|^()?:]/g;
  // from weak to strong
  var LEVEL = [['||'], ['&&'], ['|'], ['^', '~^', '^~'], ['&'], ['==', '!=', '===', '!==']];

  /** Value of an expression: 0, 1 or null when it cannot be told.
      get( name ) gives the value of a signal, is( name, other ) tells whether
      a vector equals a constant, null when it does not know. */
  function logic( text, get, is ) {
    var tok = [];
    var i = 0;
    var rest = String( text ).replace( /[{}`]/g, ' ' ).replace( TOKEN, function ( t ) {
      tok.push( t.replace( /\\/g, '' ) );
      return ' ';
    } );
    var v;

    function pick() {
      var c = level( 0 );
      var a;
      var b;
      if( tok[i]!=='?' ) {
        return c;
      }
      i += 1;
      a = pick();
      i += tok[i]===':' ? 1 : 0;
      b = pick();
      return c===null ? ( a===b ? a : null ) : ( c ? a : b );
    }
    function join2( o, a, b ) {
      if( o==='||'||o==='|' ) {
        return a===1||b===1 ? 1 : ( a===0&&b===0 ? 0 : null );
      }
      if( o==='&&'||o==='&' ) {
        return a===0||b===0 ? 0 : ( a===1&&b===1 ? 1 : null );
      }
      if( a===null||b===null ) {
        return null;
      }
      return ( o==='^'||o==='!='||o==='!==' )===( a!==b ) ? 1 : 0;
    }
    function level( k ) {
      var at = i;
      var a;
      var b;
      var o;
      var hit;
      if( k===LEVEL.length ) {
        return unary();
      }
      a = level( k+1 );
      while( LEVEL[k].indexOf( tok[i] )>=0 ) {
        o = tok[i];
        // a vector and a constant, with nothing between them and the operator
        hit = is&&k===LEVEL.length-1&&i===at+1 ? is( tok[at], tok[i+1]||'' ) : null;
        i += 1;
        b = level( k+1 );
        a = hit===null ? join2( o, a, b ) : ( o[0]==='=' ? hit : 1-hit );
      }
      return a;
    }
    function unary() {
      var t = tok[i];
      var a;
      i += 1;
      if( t==='!'||t==='~' ) {
        a = unary();
        return a===null ? null : 1-a;
      }
      if( t==='('  ) {
        a = pick();
        i += tok[i]===')' ? 1 : 0;
        return a;
      }
      if( t==='|'||t==='&' ) {
        // all bits of a vector: known for a single bit only
        return unary();
      }
      if( t===undefined||/^[^\w']/.test( t ) ) {
        return null;
      }
      if( /^\d*'/.test( t ) ) {
        a = t.replace( /^\d*'s?[bhdo]?/, '' );
        return /[xz]/i.test( a ) ? null : ( /[1-9a-f]/i.test( a ) ? 1 : 0 );
      }
      if( /^\d+$/.test( t ) ) {
        return Number( t ) ? 1 : 0;
      }
      return get( t );
    }
    // a part that is not understood makes the value unknown
    if( !tok.length||/\S/.test( rest ) ) {
      return null;
    }
    v = pick();
    return i===tok.length&&v!==undefined ? v : null;
  }

  // ------------------------------------------------------------------------
  // reading the files
  // ------------------------------------------------------------------------
  /** Places of the statements: line numbers from positions in the text. */
  function lines( text ) {
    var out = [0];
    var i = text.indexOf( '\n' );
    while( i>=0 ) {
      out.push( i+1 );
      i = text.indexOf( '\n', i+1 );
    }
    return out;
  }

  function lineOf( starts, pos ) {
    var lo = 0;
    var hi = starts.length;
    var mid;
    while( hi-lo>1 ) {
      mid = ( lo+hi )>>1;
      if( starts[mid]<=pos ) {
        lo = mid;
      } else {
        hi = mid;
      }
    }
    return lo+1;
  }

  /** Reader that both UPF and SDC are built on. table: { command: function }
      how: where names begin, as for the finder */
  function Reader( M, files, table, how ) {
    var self = this;
    var short = RT.tails( files.map( function ( f ) { return f.n; } ) );
    this.M = M;
    this.F = new RF.Finder( M, how );
    this.files = files.map( function ( f, i ) { return { n: f.n, s: short[i], t: f.t, by: f.by, env: f.env, at: lines( f.t ) }; } );
    this.stmts = [];
    this.warns = [];
    this.unknown = {};
    this.words = Object.keys( table );
    this.T = new RT.Interp( this.files, { call: function ( name, args ) {
      var out = has( table, name ) ? table[name].call( self, args, name ) : undefined;
      return out===undefined&&has( table, name ) ? '' : out;
    }, names: function () { return Object.keys( table ); } } );
  }

  /** Remember a statement: every command of the text that led to it. */
  Reader.prototype.note = function ( name, cat, refs ) {
    var self = this;
    var at = this.T.where().map( function ( q ) {
      return { f: q.f, a: lineOf( self.files[q.f].at, q.a ), b: lineOf( self.files[q.f].at, Math.max( q.a, q.b-1 ) ), n: q.n };
    } );
    var last = at[at.length-1]||{ f: -1, a: 0, b: 0 };
    var st = { id: this.stmts.length, n: name, cat: cat, f: last.f, a: last.a, b: last.b, at: at, refs: refs||[], say: '', bad: [] };
    this.stmts.push( st );
    return st;
  };

  Reader.prototype.miss = function ( st, text ) {
    if( st.bad.indexOf( text )<0 ) {
      st.bad.push( text );
      this.warns.push( { f: st.f, a: st.a, m: text } );
    }
  };

  Reader.prototype.finish = function () {
    var self = this;
    this.T.start();
    this.T.warns.forEach( function ( w ) {
      var name = /^unknown command "(.*)"$/.exec( w.m );
      if( name ) {
        self.unknown[name[1]] = ( self.unknown[name[1]]||0 )+1;
      }
      self.warns.push( { f: w.f, a: w.f<0 ? 0 : lineOf( self.files[w.f].at, w.a ), m: name ? '対応していないコマンド: '+name[1] : say( w.m ) } );
    } );
    // statements that name the same object
    this.index = {};
    this.stmts.forEach( function ( st ) {
      st.refs.filter( uniq ).forEach( function ( r ) { ( self.index[r] = self.index[r]||[] ).push( st.id ); } );
    } );
  };

  /** Messages of the Tcl reader in the language of the page. */
  function say( m ) {
    var q = /^file not available: (.*)$/.exec( m );
    if( q ) {
      return '読み込むファイルがありません: '+q[1];
    }
    q = /^can't read "(?:::)?env\((.*)\)": no such variable$/.exec( m );
    if( q ) {
      return '環境変数が決まっていません: '+q[1]+' (値を設定してから、この HTML を作り直してください)';
    }
    q = /^can't read "(.*)": no such variable$/.exec( m );
    if( q ) {
      return '変数が決まっていません: '+q[1];
    }
    return 'Tcl を解釈できません: '+m;
  }

  // ------------------------------------------------------------------------
  // power intent
  // ------------------------------------------------------------------------
  /** how: { root: top module of the figure or path of the design in it, at:
      path of the design in a testbench that the figure lacks }. Without it,
      the files are read in the way that fits. */
  function Power( M, files, how ) {
    var self = this;
    if( !how ) {
      return fitting( M, files );
    }
    this.at = how.at||null;
    this.scope = [].concat( this.at ? RF.OUTSIDE : how.root );
    this.sure = false;   // the outermost file names the top of the figure as its own
    this.claim = 0;      // does the file for the design name it as its top? 1 yes, -1 another
    this.astray = [];    // scopes that the design lacks: { p: path, s: only that of load_upf -scope }
    this.version = null; // that of the file being read
    this.doms = {};
    this.up = {};
    this.nets = {};
    this.sports = {};
    this.sets = {};
    this.sw = [];
    this.iso = [];
    this.ls = [];
    this.ret = [];
    this.vals = {};
    this.psts = [];
    this.ps = [];
    this.wired = {};
    this.memo = {};
    this.sm = {};
    this.og = {};
    Reader.call( this, M, files, CMD, how );
    this.finish();
    // how well this reading suits the design: names that it finds, domains
    this.fits = Object.keys( this.F.hits ).length+CHANCE*( this.claim+( this.at&&this.named() ? 1 : 0 ) );
    this.shows = Object.keys( this.doms ).filter( function ( k ) { return self.doms[k].els.length>0; } ).length;
  }

  var P = Power.prototype = Object.create( Reader.prototype );
  var CHANCE = 3; // so many names of a design are found by chance

  /** Blocks at which the names of a file can begin. With a testbench: the
      design under test, then the testbench as a whole and its modules. */
  function starts( M ) {
    var top = M.D.tops[0];
    if( !M.D.uvm ) {
      return M.D.tops.slice( 0, 20 ).map( function ( t ) { return [t[0]]; } );
    }
    return [[top[0]].concat( M.D.uvm.dut ), [top[0]]].concat( M.mod( top[1] ).insts.filter( function ( i ) { return !M.mod( i.m ).u; } ).map( function ( i ) { return [top[0], i.n]; } ) );
  }

  /** The reading that suits the design. First names begin in the first top
      module of the figure, then in the others, and at last in a testbench that
      the figure lacks: load_upf dut.upf -scope tb/u_dut
      A design that lacks one of its blocks looks alike, but then most names are
      found all the same, and it has power domains of its own. */
  function fitting( M, files ) {
    var roots = starts( M );
    var best = new Power( M, files, { root: roots[0] } );
    var other = null;
    var more;
    var suits;
    if( best.fits<=CHANCE ) {
      roots.slice( 1 ).forEach( function ( root ) {
        var next = new Power( M, files, { root: root } );
        best = next.fits>best.fits ? next : best;
      } );
    }
    best.astray.filter( function ( q ) { return q.p.length>0&&( q.s ? best.fits<=CHANCE : !best.sure ); } ).map( function ( q ) { return join( q.p ); } ).filter( uniq ).slice( 0, 8 ).forEach( function ( path ) {
      ( best.fits<=CHANCE ? roots : [best.F.root] ).forEach( function ( root ) {
        var next = new Power( M, files, { root: root, at: path.split( '/' ) } );
        other = !other||next.fits>other.fits ? next : other;
      } );
    } );
    // names that it must find in addition when the first reading shows something
    more = best.fits ? CHANCE : CHANCE-1;
    suits = other&&other.shows&&other.fits>=best.fits+( best.shows ? more : 0 );
    best = suits ? other : best;
    best.complete();
    return best;
  }

  /** Does the instance in the testbench have the name of the design, or dut? */
  P.named = function () {
    var name = this.F.mod( this.F.root ).name.replace( /\W/g, '\\$&' );
    return new RegExp( '(^|_)(dut|'+name+')\\d*(_|$)', 'i' ).test( this.at[this.at.length-1] );
  };

  P.outside = function ( scope ) {
    return scope[0]===RF.OUTSIDE;
  };

  /** Is a supply, by its key 'n:soc_top/VDD', part of the figure? */
  P.inside = function ( k ) {
    return k.slice( 2, 2+RF.OUTSIDE.length+1 )!==RF.OUTSIDE+'/';
  };

  /** What is said outside of the figure has nothing that could be missing. For
      a block whose RTL was not read, the reason is told. */
  P.miss = function ( st, text, scope ) {
    var at = scope||this.scope;
    var mod = this.outside( at ) ? null : this.F.mod( at );
    var closed = mod&&mod.bb&&/^(設計|制御信号)/.test( text );
    if( !this.outside( at ) ) {
      Reader.prototype.miss.call( this, st, closed ? text+' ('+at[at.length-1]+' の RTL を読んでいないため)' : text );
    }
  };

  /** Scope for the name that set_scope gives. One that the figure lacks lies
      outside: what is said there changes nothing in the figure. */
  P.move = function ( name ) {
    var F = this.F;
    var path = F.going( this.scope, name==='.'||name==='..' ? '' : name );
    var hit;
    if( name==='..' ) {
      // a file cannot leave the block that it was loaded for
      path = path.length>F.base().length ? path.slice( 0, -1 ) : path;
      hit = F.reach( path, ['inst'] )[0];
    } else {
      hit = F.find( this.scope, name==='.' ? '' : name, ['inst'], true )[0];
    }
    return hit ? hit.p : [RF.OUTSIDE].concat( path );
  };

  // ---- names ----
  /** Full name of an object that lives in a scope of the design. */
  P.full = function ( name, scope ) {
    var i = name.lastIndexOf( '/' );
    var at = scope||this.scope;
    var where;
    var hit;
    if( i<0 ) {
      return join( at )+'/'+name;
    }
    where = name.slice( 0, i )||'/';
    hit = this.F.find( at, where, ['inst'], true )[0];
    // not a block: a switch, as in SW/out, or one that the design lacks
    return join( hit ? hit.p : ( i&&name[0]!=='/' ? at.concat( [where] ) : [RF.OUTSIDE].concat( this.F.going( at, where ) ) ) )+'/'+name.slice( i+1 );
  };

  /** Name in a table, first in this scope and then in those above it. One with
      / in front that the block of the file lacks may be meant from the chip. */
  P.look = function ( table, name ) {
    var at = this.scope.slice();
    var k = this.full( name );
    var least = this.outside( at ) ? 1 : this.F.root.length;
    while( !has( table, k )&&at.length>least ) {
      at.pop();
      k = this.full( name, at );
    }
    if( !has( table, k )&&name[0]==='/' ) {
      k = this.full( name.slice( 1 ), this.F.root );
    }
    return has( table, k ) ? k : '';
  };

  P.short = function ( full ) {
    var top = join( this.F.root )+'/';
    var out = RF.OUTSIDE+'/';
    return full.indexOf( top )===0 ? full.slice( top.length ) : ( full.indexOf( out )===0 ? full.slice( out.length ) : full );
  };

  // ---- supplies: nets and ports that are connected are one rail ----
  P.root = function ( k ) {
    while( this.up[k]!==undefined&&this.up[k]!==k ) {
      k = this.up[k];
    }
    return k;
  };

  P.unite = function ( a, b ) {
    var x = this.root( a );
    var y = this.root( b );
    this.up[x] = x;
    this.up[y] = y;
    if( x!==y ) {
      this.up[y] = x;
    }
  };

  /** Key of a supply by the name of a net, a port, or a function of a set. */
  P.supply = function ( name, st ) {
    var k = this.look( this.nets, name );
    var i = name.lastIndexOf( '.' );
    if( k ) {
      return 'n:'+k;
    }
    k = this.look( this.sports, name );
    if( k ) {
      return 'p:'+k;
    }
    if( i>0 ) {
      k = this.look( this.sets, name.slice( 0, i ) );
      if( k ) {
        return 's:'+k+'.'+name.slice( i+1 );
      }
    }
    if( st ) {
      this.miss( st, '電源ネットが見つかりません: '+name );
    }
    return '';
  };

  P.set = function ( full ) {
    this.sets[full] = this.sets[full]||{ n: full, fn: {}, same: '' };
    return this.sets[full];
  };

  /** Supply net behind a function of a supply set. */
  P.fn = function ( full, name, depth ) {
    var s = this.sets[full];
    var k;
    if( !s||depth>20 ) {
      return '';
    }
    k = s.fn[name];
    if( k ) {
      return k.slice( 0, 2 )==='s:' ? this.fn( k.slice( 2, k.lastIndexOf( '.' ) ), k.slice( k.lastIndexOf( '.' )+1 ), ( depth||0 )+1 )||k : k;
    }
    return s.same ? this.fn( s.same, name, ( depth||0 )+1 ) : '';
  };

  // ---- design signals ----
  /** A control signal: { p, n } in the RTL. UPF logic ports lead to one. */
  P.signal = function ( name, st, scope ) {
    var at = scope||this.scope;
    var k = this.full( name, at );
    var hit = this.F.find( at, name, ['port', 'net'] )[0];
    if( !hit&&!has( this.wired, k ) ) {
      this.miss( st, '制御信号が見つかりません: '+name );
      return null;
    }
    return hit ? { p: hit.p, n: hit.n, t: name, b: hit.b } : { k: k, t: name };
  };

  /** Value of a test input while the chip is running: 0 or 1, null for other
      signals. The same rule as in rtlsch.py. */
  var TEST = /(^|_)(scan|dft|atpg|[ml]?bist|te?st|tm|te)_?(mode|en|ena|enable|test|shift|i|in|n|b)*(_|$)/i;
  var EVENT = /done|ack|ready|rdy|valid|vld|req|pass|fail|busy|start|finish/i;

  function calm( name ) {
    if( !TEST.test( name )||EVENT.test( name ) ) {
      return null;
    }
    return /(_n|_b|_x|_n_?i)$/i.test( name ) ? 1 : 0;
  }

  /** Bit of a vector that a control signal is, 0 for a signal with one bit. */
  function bitOf( s ) {
    return s.b ? s.b.lo : 0;
  }

  /** RTL signals behind a control signal, [[path, net, bit], ...] */
  P.seeds = function ( s, seen ) {
    var self = this;
    var out = [];
    seen = seen||{};
    if( !s ) {
      return out;
    }
    if( s.p ) {
      return [[s.p, s.n, bitOf( s )]];
    }
    if( seen[s.k] ) {
      return out;
    }
    seen[s.k] = 1;
    ( this.wired[s.k]||[] ).forEach( function ( q ) { out = out.concat( self.seeds( q, seen ) ); } );
    return out;
  };

  /** Key of a control signal: two blocks can use the same name inside. */
  function idOf( s ) {
    return s.p ? join( s.p )+'|'+s.n+( s.b ? '['+s.b.lo+( s.b.w>1 ? '+:'+s.b.w : '' )+']' : '' ) : s.k;
  }

  P.id = idOf;

  /** All names of a control signal in the hierarchy: { 'path|net': 1 } */
  P.names = function ( s ) {
    var id = this.id( s );
    var list;
    if( !has( this.memo, id ) ) {
      list = this.seeds( s );
      this.memo[id] = list.length ? this.M.trace( list ) : {};
    }
    return this.memo[id];
  };

  /** Are two control signals the same one, by whatever names? */
  P.equal = function ( a, b ) {
    var x = this.origin( a );
    return this.id( a )===this.id( b )||( x!==''&&x===this.origin( b ) );
  };

  /** The bit of the RTL signal where a control signal begins: 'path|net|bit' */
  P.origin = function ( s ) {
    this.source( s );
    return this.og[this.id( s )];
  };

  // ---- commands ----
  function list( t ) {
    return RT.toList( t );
  }

  P.domain = function ( name, st ) {
    var k = this.look( this.doms, name );
    var self = this;
    var all;
    if( !k ) {
      all = Object.keys( this.doms ).filter( function ( x ) { return self.doms[x].n===name; } );
      k = all.length===1 ? all[0] : '';
    }
    if( !k&&st ) {
      this.miss( st, '電源ドメインが見つかりません: '+( name||'(指定なし)' ) );
    }
    return k ? this.doms[k] : null;
  };

  /** Elements of a strategy or a domain, as objects of the design. */
  P.elements = function ( text, st, want, scope ) {
    var self = this;
    var out = [];
    list( text ).forEach( function ( name ) {
      var hit = self.F.find( scope||self.scope, name==='.' ? '' : name, want );
      if( !hit.length ) {
        self.miss( st, '設計に見つかりません: '+name );
      }
      out = out.concat( hit );
      hit.forEach( function ( o ) { st.refs.push( self.F.key( o ) ); } );
    } );
    return out;
  };

  /** A strategy is made by its first command and completed by later ones. */
  P.strategy = function ( table, name, o, st ) {
    var dom = this.domain( one( o, '-domain' ), st );
    var full = ( dom ? dom.full : join( this.scope ) )+'.'+name;
    var s = table.filter( function ( q ) { return q.full===full; } )[0];
    if( !s ) {
      s = { n: name, full: full, dom: dom, scope: this.scope, st: [] };
      table.push( s );
    }
    s.st.push( st.id );
    if( dom ) {
      st.refs.push( 'dom|'+dom.full );
    }
    return s;
  };

  function guard( kind, table, self, args, cmd ) {
    var o = options( cmd, args );
    var st = self.note( cmd, kind );
    var s = self.strategy( self[table], o._[0]||'?', o, st );
    st.refs.push( table+'|'+s.full );
    ( o['-elements']||[] ).forEach( function ( t ) { s.els = ( s.els||[] ).concat( self.elements( t, st, ['inst', 'port', 'net', 'reg'] ) ); } );
    ( o['-exclude_elements']||[] ).forEach( function ( t ) { s.ex = ( s.ex||[] ).concat( self.elements( t, st, ['inst', 'port', 'net', 'reg'] ) ); } );
    ( o['-instance']||[] ).forEach( function ( t ) { s.inst = t; } );
    if( o['-applies_to'] ) {
      s.to = one( o, '-applies_to' ).toLowerCase();
    }
    if( o['-location'] ) {
      s.loc = one( o, '-location' ).toLowerCase();
    }
    if( o['-source'] ) {
      s.src = one( o, '-source' );
    }
    if( o['-sink'] ) {
      s.snk = one( o, '-sink' );
    }
    if( yes( o, '-diff_supply_only' ) ) {
      s.diff = true;
    }
    s.ver = self.version;
    return { o: o, s: s, st: st };
  }

  function control( self, s, o, st ) {
    var sense = list( one( o, '-isolation_sense' ) );
    list( one( o, '-isolation_signal' ) ).forEach( function ( name, i ) {
      var q = self.signal( name, st );
      s.sig = i ? s.sig : [];
      if( q ) {
        q.on = /low/i.test( sense[i]||sense[0]||'high' ) ? 0 : 1;
        s.sig.push( q );
        st.refs.push( 'sig|'+q.t );
        st.sig = ( st.sig||[] ).concat( [q] );
      }
    } );
    if( o['-isolation_sense']&&!o['-isolation_signal'] ) {
      ( s.sig||[] ).forEach( function ( q ) { q.on = /low/i.test( sense[0] ) ? 0 : 1; } );
    }
  }

  /** The supply that a strategy uses, given as a set or as a net. */
  function backup( self, s, o, st, key ) {
    var name = one( o, key+'_supply_set' )||one( o, key+'_supply' );
    var net = one( o, key+'_power_net' );
    var k;
    if( name ) {
      name = list( name )[0]||'';
      k = self.look( self.sets, name );
      if( !k ) {
        self.miss( st, '電源の組が見つかりません: '+name );
        return;
      }
      s.set = k;
      st.refs.push( 'set|'+k );
    } else if( net ) {
      k = self.supply( net, st );
      s.net = k;
      st.refs.push( 'sup|'+k );
    }
  }

  function saved( self, s, o, st ) {
    [['save', '-save_signal'], ['restore', '-restore_signal']].forEach( function ( q ) {
      var t = list( one( o, q[1] ) );
      var sig = t.length ? self.signal( t[0], st ) : null;
      if( sig ) {
        sig.on = /neg|low/i.test( t[1]||'' ) ? 0 : 1;
        sig.edge = /edge/i.test( t[1]||'' );
        s[q[0]] = sig;
        st.sig = ( st.sig||[] ).concat( [sig] );
      }
    } );
    [['save', '-save_condition'], ['restore', '-restore_condition'], ['hold', '-retention_condition']].forEach( function ( q ) {
      var t = one( o, q[1] );
      var names = t.match( /[A-Za-z_][\w./]*/g )||[];
      var sig;
      if( !t||s[q[0]] ) {
        return;
      }
      sig = names.length ? self.signal( names[0], st ) : null;
      if( sig ) {
        sig.on = /^\s*[({]*\s*[!~]/.test( t ) ? 0 : 1;
        s[q[0]] = sig;
        st.sig = ( st.sig||[] ).concat( [sig] );
      }
    } );
  }

  var CMD = {
    upf_version: function ( a, n ) {
      if( a[0] ) {
        this.version = parseFloat( a[0] )||null;
        this.note( n, 'other' ).say = 'UPF の版: '+a[0];
      }
      return String( this.version||'' );
    }
   ,set_design_top: function ( a, n ) {
      var st = this.note( n, 'other' );
      // set_design_top TB -testbench: an option of some simulators
      var name = ( a.filter( function ( s ) { return s[0]!=='-'; } )[0]||'' ).split( '/' ).pop();
      var M = this.M;
      var hit = null;
      var F = this.F;
      var out = this.outside( this.scope );
      var here = F.mod( this.scope );
      var own = !!here&&here.name===name; // a file that was loaded for this block
      var known = !out&&( name===F.mod( F.root ).name||name===F.root[F.root.length-1] );
      var top;
      this.sure = this.sure||( known&&!this.F.deep );
      top = !!this.at&&!out&&this.scope.length===F.root.length;
      if( top ) {
        // the instance in a testbench can have another name: tb/u_dut
        this.claim = own||name===this.at[this.at.length-1] ? 1 : ( /\//.test( a.join( ' ' ) ) ? this.claim : -1 );
      }
      if( known&&!own ) {
        this.scope = F.top.slice();
      }
      if( own||known ) {
        F.hits['top|'+join( this.scope )] = 1;
      } else if( !this.F.deep&&!out ) {
        // the power intent of a block that is part of this design
        F.each( F.top, function ( p, mod ) {
          if( !hit&&mod.name===name ) {
            hit = p;
          }
        } );
        if( hit ) {
          this.scope = hit;
          F.top = hit;
        }
      }
      st.say = '対象の最上位: '+name+( hit ? ' (この図では '+join( hit )+')' : '' );
      if( !this.outside( this.scope ) ) {
        st.refs.push( 'inst|'+join( this.scope )+'|' );
      }
    }
   ,set_scope: function ( a, n ) {
      var F = this.F;
      var was = this.scope;
      var back = '/'+join( F.path( was ).slice( F.base().length ) );
      var name = a[0]||'/';
      var st = this.note( n, 'other' );
      var path;
      var lost;
      this.scope = this.move( name );
      path = F.path( this.scope );
      if( !this.outside( this.scope ) ) {
        st.say = '以降の名前の基準: '+join( this.scope );
        st.refs.push( 'inst|'+join( this.scope )+'|' );
        return back;
      }
      // a place that the design should have, and not one of the testbench
      lost = F.within( path );
      st.say = '以降の名前の基準: '+( lost ? '図に無い ' : 'テストベンチの ' )+( join( path )||'最上位' );
      if( lost ) {
        this.miss( st, '設計に見つかりません: '+name, name[0]==='/' ? F.top : was );
      }
      if( !this.F.deep ) {
        this.astray.push( { p: path, s: false } );
      }
      return back;
    }
   ,load_upf: function ( a, n ) {
      var o = options( n, a );
      var was = this.scope;
      var top = this.F.top;
      var st = this.note( n, 'other' );
      var self = this;
      var version = this.version;
      var bench = this.at&&!this.F.deep;
      function load( scope ) {
        self.scope = scope;
        try {
          if( !self.T.include( o._[0]||'' ) ) {
            Reader.prototype.miss.call( self, st, '読み込むファイルがありません: '+o._[0] );
          }
        } finally {
          self.scope = was;
          self.version = version;
          self.F.top = top;
        }
      }
      st.say = 'UPF を読み込む: '+o._[0]+( o['-scope'] ? ' (対象 '+one( o, '-scope' )+')' : '' );
      if( !o['-scope'] ) {
        // as if the text stood here
        load( was );
        return;
      }
      list( one( o, '-scope' ) ).forEach( function ( name ) {
        var hit = self.F.find( was, name==='.' ? '' : name, ['inst'], true );
        if( !hit.length ) {
          if( !self.F.deep ) {
            self.astray.push( { p: self.F.going( was, name ), s: true } );
          }
          self.miss( st, '設計に見つかりません: '+name );
          st.say += self.outside( was ) ? ' 図の外' : '';
          return;
        }
        // names that begin with / are those of the block now
        hit.forEach( function ( q ) {
          st.refs.push( 'inst|'+join( q.p )+'|' );
          self.F.top = q.p;
          self.F.deep += 1;
          try {
            load( q.p );
          } finally {
            self.F.deep -= 1;
          }
        } );
        if( bench&&hit[0].p.length===self.F.root.length ) {
          st.say = 'UPF を読み込む: '+o._[0]+' (対象 '+name+' = この図の '+hit[0].p[hit[0].p.length-1]+')';
        }
      } );
    }
   ,create_power_domain: function ( a, n ) {
      var self = this;
      var o = options( n, a );
      var st = this.note( n, 'domain' );
      var scope = o['-scope'] ? ( this.F.find( this.scope, one( o, '-scope' ), ['inst'] )[0]||{ p: this.scope } ).p : this.scope;
      var full = this.full( o._[0]||'?', scope );
      var d = this.doms[full];
      var bare;
      var whole;
      if( !d ) {
        d = { n: o._[0], full: full, scope: scope, els: [], ex: [], st: [], k: Object.keys( this.doms ).length };
        this.doms[full] = d;
        ['primary', 'default_isolation', 'default_retention'].forEach( function ( h ) { self.set( full+'.'+h ); } );
        this.sets[full+'.default_isolation'].same = full+'.primary';
        this.sets[full+'.default_retention'].same = full+'.primary';
      }
      d.st.push( st.id );
      st.refs.push( 'dom|'+full );
      ( o['-elements']||[] ).forEach( function ( t ) {
        self.elements( t, st, ['inst'], scope ).forEach( function ( q ) { d.els.push( q.p ); } );
      } );
      ( o['-exclude_elements']||[] ).forEach( function ( t ) {
        self.elements( t, st, ['inst'], scope ).forEach( function ( q ) { d.ex.push( q.p ); } );
      } );
      bare = !o['-elements']&&!yes( o, '-update' );
      whole = ( bare||yes( o, '-include_scope' ) )&&!this.outside( scope );
      if( whole ) {
        d.els.push( scope );
        st.refs.push( 'inst|'+join( scope )+'|' );
      }
      ( o['-supply']||[] ).forEach( function ( t ) {
        var q = list( t );
        var h = self.set( full+'.'+q[0] );
        self.modern = true;
        var k = q[1] ? self.look( self.sets, q[1] ) : '';
        if( q[1]&&!k ) {
          self.miss( st, '電源の組が見つかりません: '+q[1] );
        }
        h.same = k||h.same;
        st.refs.push( 'set|'+( k||h.n ) );
      } );
      st.say = '電源ドメイン '+d.n+' を作る。対象: '+( d.els.map( function ( p ) { return p.length>self.F.top.length ? p.slice( self.F.top.length ).join( '/' ) : p[p.length-1]; } ).filter( uniq ).join( ', ' )||( this.outside( scope ) ? '図の外' : 'なし' ) );
      return o._[0]||'';
    }
   ,create_supply_port: function ( a, n ) {
      var o = options( n, a );
      var d = o['-domain'] ? this.domain( one( o, '-domain' ) ) : null;
      var full = this.full( o._[0]||'?', d ? d.scope : null );
      var st = this.note( n, 'supply', ['sup|p:'+full] );
      this.sports[full] = { n: o._[0], d: one( o, '-direction' )||'in', scope: ( d ? d.scope : this.scope ), st: st.id };
      this.unite( 'p:'+full, 'p:'+full );
      st.say = '電源端子 '+o._[0]+' を作る ('+( { out: '出力', inout: '入出力' }[one( o, '-direction' )]||'入力' )+')';
      return o._[0]||'';
    }
   ,create_supply_net: function ( a, n ) {
      var o = options( n, a );
      var d = o['-domain'] ? this.domain( one( o, '-domain' ) ) : null;
      var full = this.full( o._[0]||'?', d ? d.scope : null );
      var st = this.note( n, 'supply', ['sup|n:'+full] );
      if( d ) {
        st.refs.push( 'dom|'+d.full );
      }
      this.nets[full] = this.nets[full]||{ n: o._[0], scope: d ? d.scope : this.scope, st: st.id };
      this.unite( 'n:'+full, 'n:'+full );
      st.say = '電源ネット '+o._[0]+( yes( o, '-reuse' ) ? ' を '+one( o, '-domain' )+' でも使う' : ' を作る' );
      return o._[0]||'';
    }
   ,connect_supply_net: function ( a, n ) {
      var self = this;
      var o = options( n, a );
      var st = this.note( n, 'supply' );
      var k = this.supply( o._[0]||'', st );
      var names = [];
      if( !k ) {
        return;
      }
      st.refs.push( 'sup|'+k );
      ( o['-ports']||[] ).forEach( function ( t ) {
        list( t ).forEach( function ( name ) {
          var p = self.look( self.sports, name );
          var pin = p ? null : self.F.find( self.scope, name, ['port'] )[0];
          names.push( name );
          if( p ) {
            self.unite( k, 'p:'+p );
            st.refs.push( 'sup|p:'+p );
          } else if( pin ) {
            self.pins = ( self.pins||[] ).concat( [{ k: k, p: pin.p, n: pin.n }] );
            st.refs.push( self.F.key( pin ) );
          } else {
            self.miss( st, '電源端子が見つかりません: '+name );
          }
        } );
      } );
      st.say = '電源ネット '+o._[0]+' をつなぐ: '+( names.join( ', ' )||'-' );
    }
   ,set_domain_supply_net: function ( a, n ) {
      var o = options( n, a );
      var st = this.note( n, 'domain' );
      var d = this.domain( o._[0]||one( o, '-domain' ), st );
      var p = this.supply( one( o, '-primary_power_net' ), st );
      var g = one( o, '-primary_ground_net' ) ? this.supply( one( o, '-primary_ground_net' ), st ) : '';
      if( d ) {
        this.sets[d.full+'.primary'].fn = { power: p, ground: g };
        st.refs.push( 'dom|'+d.full, 'sup|'+p, 'sup|'+g );
        st.say = d.n+' の電源: '+one( o, '-primary_power_net' )+' / '+one( o, '-primary_ground_net' );
      }
    }
   ,create_supply_set: function ( a, n ) {
      var self = this;
      var o = options( n, a );
      var st = this.note( n, 'supply' );
      var name = o._[0]||'?';
      var full = this.look( this.sets, name )||this.full( name );
      var s = this.set( full );
      var out = [];
      st.refs.push( 'set|'+full );
      ( o['-function']||[] ).forEach( function ( t ) {
        var q = list( t );
        var k = q[1] ? self.supply( q[1], st ) : '';
        s.fn[q[0]] = k;
        st.refs.push( 'sup|'+k );
        out.push( q[0]+' = '+( q[1]||'-' ) );
      } );
      st.say = '電源の組 '+name+( out.length ? ' ('+out.join( ', ' )+')' : '' );
      return name;
    }
   ,associate_supply_set: function ( a, n ) {
      var self = this;
      var o = options( n, a );
      var st = this.note( n, 'supply' );
      var names = list( o._[0]||'' ).concat( ( o['-handle']||[] ).reduce( function ( all, t ) { return all.concat( list( t ) ); }, [] ) );
      var keys = names.map( function ( x ) { return self.look( self.sets, x ); } );
      names.forEach( function ( x, i ) {
        if( !keys[i] ) {
          self.miss( st, '電源の組が見つかりません: '+x );
        } else {
          st.refs.push( 'set|'+keys[i] );
          if( i&&keys[0] ) {
            self.sets[keys[i]].same = keys[0];
          }
        }
      } );
      st.say = names.slice( 1 ).join( ', ' )+' に '+names[0]+' を使う';
    }
   ,connect_supply_set: function ( a, n ) {
      var o = options( n, a );
      var st = this.note( n, 'supply' );
      var k = this.look( this.sets, o._[0]||'' );
      if( k ) {
        st.refs.push( 'set|'+k );
      }
      if( o['-elements'] ) {
        this.elements( one( o, '-elements' ), st, ['inst', 'port'] );
      }
      st.say = '電源の組 '+o._[0]+' をつなぐ';
    }
   ,create_power_switch: function ( a, n ) {
      var self = this;
      var o = options( n, a );
      var st = this.note( n, 'switch' );
      var name = o._[0]||'?';
      var full = this.full( name );
      var d = o['-domain'] ? this.domain( one( o, '-domain' ), st ) : null;
      var s = this.sw.filter( function ( q ) { return q.full===full; } )[0];
      if( !s ) {
        s = { n: name, full: full, scope: this.scope, dom: d, ins: [], outs: [], ctl: [], on: [], off: [], ack: [], st: [] };
        this.sw.push( s );
      }
      s.st.push( st.id );
      st.refs.push( 'sw|'+full );
      if( d ) {
        st.refs.push( 'dom|'+d.full );
      }
      [['-input_supply_port', 'ins'], ['-output_supply_port', 'outs']].forEach( function ( p ) {
        ( o[p[0]]||[] ).forEach( function ( t ) {
          var q = list( t );
          var k = q[1] ? self.supply( q[1], st ) : '';
          var own = full+'/'+q[0];
          self.sports[own] = { n: q[0], d: p[1]==='ins' ? 'in' : 'out', scope: self.scope, sw: full, st: st.id };
          self.unite( k||'p:'+own, 'p:'+own );
          s[p[1]].push( { n: q[0], k: k||'p:'+own, t: q[1]||'' } );
          st.refs.push( 'sup|'+( k||'p:'+own ) );
        } );
      } );
      ( o['-control_port']||[] ).forEach( function ( t ) {
        var q = list( t );
        var sig = q[1] ? self.signal( q[1], st ) : null;
        s.ctl.push( { n: q[0], sig: sig, t: q[1]||'' } );
        if( sig ) {
          st.sig = ( st.sig||[] ).concat( [sig] );
        }
      } );
      ( o['-ack_port']||[] ).forEach( function ( t ) {
        var q = list( t );
        s.ack.push( { n: q[0], t: q[1]||'', x: q[2]||'' } );
      } );
      ( o['-on_state']||[] ).concat( o['-on_partial_state']||[] ).forEach( function ( t ) {
        var q = list( t );
        s.on.push( { n: q[0], x: q.slice( 2 ).join( ' ' ) } );
      } );
      ( o['-off_state']||[] ).forEach( function ( t ) {
        var q = list( t );
        s.off.push( { n: q[0], x: q.slice( 1 ).join( ' ' ) } );
      } );
      st.say = 'パワースイッチ '+name+': '+s.ins.map( function ( q ) { return q.t; } ).join( ', ' )+' → '+s.outs.map( function ( q ) { return q.t; } ).join( ', ' )+'。制御信号 '+s.ctl.map( function ( q ) { return q.t; } ).join( ', ' );
      return name;
    }
   ,add_port_state: function ( a, n ) {
      var self = this;
      var o = options( n, a );
      var st = this.note( n, 'state' );
      var k = this.supply( o._[0]||'', st );
      var out = [];
      if( !k ) {
        return;
      }
      st.refs.push( 'sup|'+k );
      ( o['-state']||[] ).forEach( function ( t ) {
        var q = list( t );
        var v = q.slice( 1 ).join( ' ' );
        self.vals[k] = self.vals[k]||{};
        self.vals[k][q[0]] = { off: /off/i.test( v )||( v===''&&/off/i.test( q[0] ) ), v: volt( q.slice( 1 ) ) };
        out.push( q[0]+' = '+( v||'-' ) );
      } );
      st.say = o._[0]+' の取りうる状態: '+out.join( ', ' );
    }
   ,create_pst: function ( a, n ) {
      var self = this;
      var o = options( n, a );
      var st = this.note( n, 'state', ['pst|'+o._[0]] );
      var names = list( one( o, '-supplies' ).replace( /,/g, ' ' ) );
      this.psts.push( { n: o._[0], cols: names.map( function ( x ) { return { n: x, k: self.supply( x, st ) }; } ), rows: [], st: st.id, scope: this.scope } );
      this.psts[this.psts.length-1].cols.forEach( function ( c ) { st.refs.push( 'sup|'+c.k ); } );
      st.say = '電源状態の表 '+o._[0]+' (列: '+names.join( ', ' )+')';
      return o._[0]||'';
    }
   ,add_pst_state: function ( a, n ) {
      var o = options( n, a );
      var st = this.note( n, 'state' );
      var t = this.psts.filter( function ( q ) { return q.n===one( o, '-pst' ); } )[0]||( o['-pst'] ? null : this.psts[this.psts.length-1] );
      var vals = list( one( o, '-state' ).replace( /,/g, ' ' ) );
      if( !t ) {
        this.miss( st, '電源状態の表が見つかりません: '+one( o, '-pst' ) );
        return;
      }
      if( vals.length!==t.cols.length ) {
        this.miss( st, '状態の数 ('+vals.length+') が表の列数 ('+t.cols.length+') と違います' );
      }
      t.rows.push( { n: o._[0], v: vals, st: st.id } );
      st.refs.push( 'pst|'+t.n, 'row|'+t.n+'|'+o._[0] );
      st.say = '電源状態 '+o._[0]+': '+t.cols.map( function ( c, i ) { return c.n+' = '+( vals[i]||'?' ); } ).join( ', ' );
    }
   ,add_power_state: function ( a, n ) {
      var o = options( n, a );
      var st = this.note( n, 'state' );
      var name = o._[0]||'?';
      var set = this.look( this.sets, name );
      var d = set ? null : this.domain( name );
      var full = set ? 'set|'+set : ( d ? 'dom|'+d.full : 'grp|'+this.full( name ) );
      var q = this.ps.filter( function ( x ) { return x.full===full; } )[0];
      if( !q ) {
        q = { n: name, full: full, scope: this.scope, rows: [], st: [] };
        this.ps.push( q );
      }
      q.st.push( st.id );
      st.refs.push( full );
      ( o['-state']||[] ).forEach( function ( t ) {
        var w = list( t );
        var p = options( n, w.length===2&&/^\s*-/.test( w[1] ) ? [w[0]].concat( list( w[1] ) ) : w );
        var row = q.rows.filter( function ( x ) { return x.n===p._[0]; } )[0];
        if( !row ) {
          row = { n: p._[0], sup: '', log: '', sim: '', st: st.id };
          q.rows.push( row );
        }
        row.sup = one( p, '-supply_expr' )||row.sup;
        row.log = one( p, '-logic_expr' )||row.log;
        row.sim = one( p, '-simstate' )||row.sim;
        row.bad = row.bad||yes( p, '-illegal' );
        st.refs.push( 'row|'+full+'|'+row.n );
      } );
      st.say = name+' の電源状態: '+q.rows.map( function ( r ) { return r.n; } ).join( ', ' );
    }
   ,set_isolation: function ( a, n ) {
      var g = guard( 'isolation', 'iso', this, a, n );
      // UPF 1.0 gives the control signal with a command of its own
      this.modern = this.modern||!!( g.o['-isolation_signal']||g.o['-isolation_supply_set']||g.o['-isolation_supply'] );
      if( g.o['-clamp_value'] ) {
        g.s.clamp = one( g.o, '-clamp_value' );
      }
      if( yes( g.o, '-no_isolation' ) ) {
        g.s.none = true;
      }
      control( this, g.s, g.o, g.st );
      backup( this, g.s, g.o, g.st, '-isolation' );
      g.st.say = sayIso( g.s );
    }
   ,set_isolation_control: function ( a, n ) {
      var g = guard( 'isolation', 'iso', this, a, n );
      control( this, g.s, g.o, g.st );
      g.st.say = sayIso( g.s );
    }
   ,set_level_shifter: function ( a, n ) {
      var g = guard( 'level', 'ls', this, a, n );
      if( g.o['-rule'] ) {
        g.s.rule = one( g.o, '-rule' );
      }
      if( g.o['-threshold'] ) {
        g.s.least = Math.min.apply( null, ( one( g.o, '-threshold' ).match( /\d*\.?\d+/g )||['0'] ).map( Number ) );
      }
      g.s.none = yes( g.o, '-no_shift' )||g.s.none;
      g.s.force = yes( g.o, '-force_shift' )||g.s.force;
      g.st.say = g.s.none ? 'レベルシフタ '+g.s.n+': 入れない' : 'レベルシフタ '+g.s.n+': '+( g.s.dom ? g.s.dom.n+' の' : '' )+TO[g.s.to||'both']+'に入れる'+( g.s.rule ? ' ('+g.s.rule+')' : '' )+'。セルの位置は '+( g.s.loc||'self (既定)' );
      g.st.more = g.s.none||g.s.force ? '' : '電圧が分かっていて、変換の要らない信号には入れません。';
    }
   ,set_retention: function ( a, n ) {
      var g = guard( 'retention', 'ret', this, a, n );
      if( yes( g.o, '-no_retention' ) ) {
        g.s.none = true;
      }
      saved( this, g.s, g.o, g.st );
      backup( this, g.s, g.o, g.st, '-retention' );
      g.st.say = sayRet( g.s );
    }
   ,set_retention_control: function ( a, n ) {
      var g = guard( 'retention', 'ret', this, a, n );
      saved( this, g.s, g.o, g.st );
      g.st.say = sayRet( g.s );
    }
   ,create_logic_port: function ( a, n ) {
      var o = options( n, a );
      var full = this.full( o._[0]||'?' );
      this.wired[full] = this.wired[full]||[];
      this.note( n, 'other', ['lg|'+full] ).say = '制御信号の端子 '+o._[0]+' を UPF で作る ('+( one( o, '-direction' )||'in' )+')';
    }
   ,create_logic_net: function ( a, n ) {
      var o = options( n, a );
      var full = this.full( o._[0]||'?' );
      this.wired[full] = this.wired[full]||[];
      this.note( n, 'other', ['lg|'+full] ).say = '制御信号のネット '+o._[0]+' を UPF で作る';
    }
   ,connect_logic_net: function ( a, n ) {
      var self = this;
      var o = options( n, a );
      var st = this.note( n, 'other' );
      var from = this.signal( o._[0]||'', st );
      var names = [];
      ( o['-ports']||[] ).forEach( function ( t ) {
        list( t ).forEach( function ( name ) {
          var to = self.signal( name, st );
          names.push( name );
          if( !from||!to ) {
            return;
          }
          st.sig = ( st.sig||[] ).concat( [from, to] );
          // the connection counts in both directions
          if( to.k ) {
            self.wired[to.k].push( from );
          }
          if( from.k ) {
            self.wired[from.k].push( to );
          }
        } );
      } );
      st.say = '制御信号 '+o._[0]+' をつなぐ: '+names.join( ', ' );
    }
   ,find_objects: function ( a, n ) {
      var o = options( n, a );
      var type = one( o, '-object_type' )||'inst';
      var want = /port/.test( type ) ? ['port'] : ( /net/.test( type ) ? ['net'] : ( /process|reg/.test( type ) ? ['reg'] : ['inst'] ) );
      var base = this.F.find( this.scope, o._[0]==='.' ? '' : o._[0]||'', ['inst'] )[0];
      var scope = this.scope;
      var F = this.F;
      var pats = list( one( o, '-pattern' )||'*' );
      var out = [];
      var dir = one( o, '-direction' );
      if( !base ) {
        return '';
      }
      F.each( base.p, function ( p ) {
        pats.forEach( function ( q ) { out = out.concat( F.find( p, q, want ) ); } );
        return yes( o, '-transitive' );
      } );
      return RT.fromList( out.filter( function ( q ) { return !dir||!/^(in|out|inout)$/.test( dir )||F.mod( q.p ).ports.some( function ( x ) { return x.n===q.n&&x.d==={ 'in': 'i', out: 'o', inout: 'io' }[dir]; } ); } ).map( function ( q ) {
        return q.p.slice( scope.length ).concat( q.n ? [q.n] : [] ).join( '/' );
      } ).filter( uniq ) );
    }
  };

  // commands that the schematic does not use, but that belong to UPF
  var REST = {
    load_upf_protected: 'load_upf', load_simstate_behavior: '', map_isolation_cell: 'アイソレーションに使うセル', map_level_shifter_cell: 'レベルシフタに使うセル', map_retention_cell: 'リテンションに使うセル'
   ,map_power_switch: 'パワースイッチに使うセル', use_interface_cell: '境界に使うセル', set_retention_elements: '', name_format: 'UPF で作る名前の付け方', set_port_attributes: 'ポートの電源の属性'
   ,set_design_attributes: '設計の属性', set_related_supply_net: 'ポートに関係する電源', set_pin_related_supply: 'ピンに関係する電源', set_simstate_behavior: 'シミュレーションでの扱い', save_upf: '', bind_checker: '検証用のチェッカ'
   ,create_hdl2upf_vct: '', create_upf2hdl_vct: '', set_partial_on_translation: '', describe_state_transition: '状態の移り方', add_state_transition: '状態の移り方', create_power_state_group: '電源状態のグループ'
   ,set_repeater: 'リピータ', set_equivalent: '等価な電源', set_variation: '', set_correlated: '', begin_power_model: '', end_power_model: '', define_power_model: '', apply_power_model: '', add_parameter: ''
   ,create_composite_domain: '複数のドメインの組', set_power_switch: '', add_supply_state: '', set_voltage: '', set_operating_conditions: '', set_level_shifter_strategy: '', set_level_shifter_threshold: '', upf_dut_top: '', set_sim_statics: '', sim_replay_control: ''
  };
  Object.keys( REST ).forEach( function ( name ) {
    if( !has( CMD, name ) ) {
      CMD[name] = function ( a, n ) {
        var st = this.note( n, 'other' );
        st.say = REST[name] ? REST[name]+' (図には反映しません)' : '図には反映しません';
        st.idle = true;
        return '';
      };
    }
  } );
  // the variables of the loaded file stay in it
  CMD.load_upf_protected = function ( a, n ) {
    var self = this;
    this.T.apart( function () { CMD.load_upf.call( self, a, n ); } );
  };
  CMD.add_supply_state = CMD.add_port_state;

  var TO = { inputs: '入力', outputs: '出力', both: '入力と出力' };

  function volt( words ) {
    var n = words.join( ' ' ).match( /-?\d+(\.\d+)?/g );
    // minimum, nominal, maximum: the middle one counts
    return n ? Number( n[n.length===3 ? 1 : 0] ) : null;
  }

  function sayIso( s ) {
    var where = s.els ? s.els.map( function ( o ) { return ( o.n||o.p[o.p.length-1] ); } ).filter( uniq ).slice( 0, 4 ).join( ', ' ) : TO[target( s )];
    if( s.none ) {
      return 'アイソレーション '+s.n+': '+where+' には入れない';
    }
    return 'アイソレーション '+s.n+': '+( s.dom ? s.dom.n+' の'+( s.els ? ' ' : '' ) : '' )+where+( s.els ? ' ' : '' )+'を、'+( ( s.sig||[] ).map( function ( q ) { return q.t+' = '+q.on; } ).join( ', ' )||'(制御信号なし)' )+' の間 '+clampOf( s )+' に固定する。セルの位置は '+( s.loc||'self (既定)' );
  }

  function sayRet( s ) {
    if( s.none ) {
      return 'リテンション '+s.n+': 使わない';
    }
    return 'リテンション '+s.n+': '+( s.els ? s.els.map( function ( o ) { return o.n||o.p[o.p.length-1]; } ).filter( uniq ).slice( 0, 4 ).join( ', ' ) : ( s.dom ? s.dom.n+' のすべて' : '-' ) )+' の FF の値を、電源を切っている間も保持する'+( s.save ? '。保存 '+s.save.t : '' )+( s.restore ? '、復帰 '+s.restore.t : '' )+( s.hold ? '。保持 '+s.hold.t : '' );
  }

  function clampOf( s ) {
    return ( s.clamp===undefined ? '0' : s.clamp ).replace( /^\s*\{?\s*|\s*\}?\s*$/g, '' );
  }

  /** Direction a strategy applies to. Without an option: outputs in UPF 1.0,
      both directions since UPF 2.0. */
  function target( s ) {
    return s.to||( s.old ? 'outputs' : 'both' );
  }

  // ------------------------------------------------------------------------
  // the finished picture
  // ------------------------------------------------------------------------
  // commands that came with UPF 2.0
  var MODERN = /^(create_supply_set|associate_supply_set|connect_supply_set|add_power_state|load_upf|find_objects|use_interface_cell)$/;

  /** Power intent of the testbench, or of a block that the design lacks, has
      no place in the figure. Supplies stay, they can feed the design. */
  P.forget = function () {
    var self = this;
    function here( q ) {
      return !self.outside( ( q.dom||q ).scope );
    }
    Object.keys( this.doms ).forEach( function ( k ) {
      if( !here( self.doms[k] ) ) {
        delete self.doms[k];
      }
    } );
    ['sw', 'iso', 'ls', 'ret'].forEach( function ( k ) { self[k] = self[k].filter( here ); } );
    this.psts = this.psts.filter( function ( t ) {
      return here( t )||t.cols.some( function ( c ) { return c.k&&self.rail( c.k ).mem.some( function ( m ) { return self.inside( m ); } ); } );
    } );
    this.stmts.forEach( function ( st ) {
      st.refs = st.refs.filter( function ( r ) { return !/^(dom|sw|iso|ls|ret|lg)\|\.\.\//.test( r ); } );
    } );
  };

  P.complete = function () {
    var self = this;
    var depth;
    var pads;
    var modern = this.modern||this.stmts.some( function ( st ) { return MODERN.test( st.n ); } );
    this.roots = {};
    this.rails = {};
    this.forget();
    // without upf_version the commands tell which rules hold
    this.iso.concat( this.ls, this.ret ).forEach( function ( s ) { s.old = s.ver===null ? !modern : s.ver<2; } );
    this.iso.forEach( function ( s ) { s.st.forEach( function ( i ) { self.stmts[i].say = sayIso( s ); } ); } );
    Object.keys( this.doms ).forEach( function ( k ) {
      var d = self.doms[k];
      d.els.forEach( function ( p ) {
        var old = self.roots[join( p )];
        if( old&&old!==d ) {
          self.miss( self.stmts[d.st[d.st.length-1]], p[p.length-1]+' は '+old.n+' と '+d.n+' の両方に入っています' );
        }
        self.roots[join( p )] = d;
      } );
    } );
    Object.keys( this.doms ).forEach( function ( k ) {
      var d = self.doms[k];
      d.ex.forEach( function ( p ) {
        if( !self.roots[join( p )]||self.roots[join( p )]===d ) {
          self.roots[join( p )] = null;
        }
      } );
    } );
    // rails: one object for everything that is connected
    Object.keys( this.up ).forEach( function ( k ) { self.rail( k ); } );
    Object.keys( this.doms ).forEach( function ( k ) {
      var d = self.doms[k];
      d.rail = self.rail( self.fn( k+'.primary', 'power' )||'s:'+k+'.primary.power' );
      d.gnd = self.fn( k+'.primary', 'ground' ) ? self.rail( self.fn( k+'.primary', 'ground' ) ) : null;
      d.gnd = d.gnd&&d.gnd.id!==d.rail.id ? d.gnd : null;
      d.rail.doms.push( d );
      if( d.gnd ) {
        d.gnd.gnd = true;
      }
    } );
    Object.keys( this.sets ).forEach( function ( k ) {
      var g = self.fn( k, 'ground' );
      if( g ) {
        self.rail( g ).gnd = true;
      }
    } );
    this.sw.forEach( function ( s ) {
      s.outs.forEach( function ( q ) {
        self.rail( q.k ).from.push( s );
      } );
      s.ins.forEach( function ( q ) { self.rail( q.k ).to.push( s ); } );
    } );
    // terminals of the chip, or of the block the power intent is written for
    pads = Object.keys( this.sports ).filter( function ( k ) {
      var p = self.sports[k];
      return !p.sw&&p.d!=='out'&&!self.outside( p.scope );
    } );
    depth = Math.min.apply( null, pads.map( function ( k ) { return self.sports[k].scope.length; } ) );
    pads = pads.filter( function ( k ) { return self.sports[k].scope.length===depth; } ).map( function ( k ) { return 'p:'+k; } );
    Object.keys( this.rails ).forEach( function ( id ) {
      var r = self.rails[id];
      r.gate = r.from.length>0;
      r.pads = r.mem.filter( function ( k ) { return pads.indexOf( k )>=0; } );
    } );
    [this.iso, this.ret].forEach( function ( table ) {
      table.forEach( function ( s ) {
        var h = table===self.iso ? '.default_isolation' : '.default_retention';
        var k = s.net||( s.set ? self.fn( s.set, 'power' ) : ( s.dom ? self.fn( s.dom.full+h, 'power' ) : '' ) );
        s.rail = k ? self.rail( k ) : null;
      } );
    } );
    // references to a supply count for the whole rail
    this.stmts.forEach( function ( st ) {
      st.refs = st.refs.map( function ( r ) {
        var m = /^sup\|(.*)$/.exec( r );
        return m ? ( m[1] ? 'rail|'+self.root( m[1] ) : '' ) : r;
      } ).filter( Boolean );
      st.refs.slice().forEach( function ( r ) {
        var m = /^set\|(.*)$/.exec( r );
        var p = m ? self.fn( m[1], 'power' ) : '';
        var g = m ? self.fn( m[1], 'ground' ) : '';
        if( p ) {
          st.refs.push( 'rail|'+self.root( p ) );
        }
        if( g ) {
          st.refs.push( 'rail|'+self.root( g ) );
        }
      } );
      st.refs = st.refs.filter( uniq );
    } );
    this.index = {};
    this.stmts.forEach( function ( st ) {
      st.refs.forEach( function ( r ) { ( self.index[r] = self.index[r]||[] ).push( st.id ); } );
    } );
    this.tables();
    this.bind();
    this.label();
  };

  /** Names for lists: with the place where the same name is used twice. */
  P.label = function () {
    var self = this;
    function all( table ) {
      return Object.keys( table ).map( function ( k ) { return table[k]; } );
    }
    [[all( this.doms ), 'full'], [all( this.rails ), 'key'], [this.sw, 'full'], [this.iso, 'full'], [this.ls, 'full'], [this.ret, 'full']].forEach( function ( q ) {
      q[0].forEach( function ( x ) {
        var twice = q[0].filter( function ( y ) { return y.n===x.n; } ).length>1;
        x.show = twice ? self.short( x[q[1]] ) : x.n;
      } );
    } );
  };

  P.rail = function ( k ) {
    var self = this;
    var id = this.root( k );
    var r = this.rails[id];
    var names;
    if( !r ) {
      r = { id: id, mem: [], from: [], to: [], doms: [], vals: {}, v: null, gnd: false };
      this.rails[id] = r;
      r.mem = Object.keys( this.up ).filter( function ( x ) { return self.root( x )===id; } );
      if( r.mem.indexOf( id )<0 ) {
        r.mem.push( id );
      }
      r.mem.forEach( function ( x ) {
        Object.keys( self.vals[x]||{} ).forEach( function ( s ) {
          r.vals[s] = self.vals[x][s];
          if( !r.vals[s].off&&r.v===null ) {
            r.v = r.vals[s].v;
          }
        } );
      } );
      // the net that lies highest gives the name
      names = r.mem.filter( function ( x ) { return x[0]==='n'; } ).concat( r.mem.filter( function ( x ) { return x[0]==='p'; } ) );
      names.sort( function ( a, b ) { return self.inside( b )-self.inside( a )||a.split( '/' ).length-b.split( '/' ).length; } );
      r.n = names.length ? names[0].slice( 2 ).split( '/' ).pop() : this.short( id.slice( 2 ) ).replace( /\.(primary\.)?power$/, '' );
      r.key = ( names[0]||id ).slice( 2 );
      r.set = !names.length;
    }
    return r;
  };

  /** Domain of a block: that of the nearest block above it with one. */
  P.domainOf = function ( path ) {
    var k = join( path );
    var out = null;
    var i;
    if( !this.dm ) {
      this.dm = {};
    }
    if( has( this.dm, k ) ) {
      return this.dm[k];
    }
    for( i=path.length; i>0&&!out; i-- ) {
      if( has( this.roots, path.slice( 0, i ).join( '/' ) ) ) {
        out = this.roots[path.slice( 0, i ).join( '/' )];
        if( !out ) {
          break;
        }
      }
    }
    this.dm[k] = out;
    return out;
  };

  /** Blocks below a path at which another domain begins. */
  P.inner = function ( path ) {
    var k = join( path )+'/';
    return Object.keys( this.roots ).filter( function ( r ) { return r.indexOf( k )===0; } );
  };

  // ------------------------------------------------------------------------
  // cells at the borders of the domains
  // ------------------------------------------------------------------------
  function covers( list, path, port, nets ) {
    var best = 0;
    var k = join( path );
    ( list||[] ).forEach( function ( o ) {
      var here = join( o.p )===k;
      var named = o.t==='port'&&here&&o.n===port;
      if( named ) {
        best = 3;
      } else if( o.t==='net'&&nets[join( o.p )+'|'+o.n] ) {
        best = Math.max( best, 3 );
      } else if( o.t==='inst'&&here ) {
        best = Math.max( best, 2 );
      }
    } );
    return best;
  }

  /** Other ends of a port, seen from the level that holds the block:
      domains of the blocks and of the logic it is connected to. */
  P.partners = function ( path, port, depth ) {
    var self = this;
    var up = path.slice( 0, -1 );
    var at = up.length ? this.M.at( up ) : null;
    var out = {};
    var i;
    if( !at||depth>12 ) {
      return out;
    }
    i = this.M.mod( at.mid ).insts.map( function ( q ) { return q.n; } ).indexOf( path[path.length-1] );
    this.M.conn( at.mid ).E.forEach( function ( e ) {
      [[e.s, e.d], [e.d, e.s]].forEach( function ( q ) {
        var d;
        var other = q[0].t!=='I'||q[0].i!==i||q[0].p!==port;
        if( other ) {
          return;
        }
        if( q[1].t==='P'&&up.length>1 ) {
          Object.assign( out, self.partners( up, q[1].p, ( depth||0 )+1 ) );
          return;
        }
        // what lies beyond the terminals of the chip has the supply of the top
        d = self.domainOf( q[1].t==='I' ? up.concat( [self.M.mod( at.mid ).insts[q[1].i].n] ) : up );
        if( d ) {
          out[d.full] = d;
        }
      } );
    } );
    return out;
  };

  /** Voltages a supply can have while it is on, none when they are not told. */
  function volts( r ) {
    var all = Object.keys( r.vals ).map( function ( k ) { return r.vals[k]; } );
    all = all.filter( function ( q ) { return !q.off&&q.v!==null; } ).map( function ( q ) { return q.v; } );
    return all.concat( r.v===null ? [] : [r.v] ).filter( uniq );
  }

  /** Has a level shifter something to do at a port? Tools put none where the
      voltages are equal or change the other way. A voltage that is not told
      counts as a reason. */
  P.shifts = function ( s, path, p, upper ) {
    var out = p.d==='o'===upper;
    var both = p.d==='io'||!!p['if'];
    var ends = upper ? this.partners( path, p.n, 0 ) : { own: this.domainOf( path ) };
    var list = Object.keys( ends ).map( function ( k ) { return ends[k]; } );
    var mine = volts( s.dom.rail );

    function differ( a, b ) {
      var fits = !/^(low_to_high|high_to_low)$/.test( s.rule||'' )||( s.rule==='low_to_high' )===( b>a );
      return fits&&Math.abs( b-a )>( s.least||0 )+1e-6;
    }
    function need( from, to ) {
      return !from.length||!to.length||from.some( function ( a ) { return to.some( function ( b ) { return differ( a, b ); } ); } );
    }
    return !!s.force||!list.length||list.some( function ( d ) {
      var other = d&&d.rail ? volts( d.rail ) : [];
      return ( ( out||both )&&need( mine, other ) )||( ( !out||both )&&need( other, mine ) );
    } );
  };

  P.powers = function ( text, d ) {
    var k = this.look( this.doms, text );
    var s = this.look( this.sets, text );
    var rail = k ? this.doms[k].rail : ( s&&this.fn( s, 'power' ) ? this.rail( this.fn( s, 'power' ) ) : null );
    return !!rail&&!!d&&d.rail===rail;
  };

  /** Cells at the ports of a block where a domain begins:
      { port: [{ s: strategy, k: 'ISO' | 'LS', side: 'out' | 'in' }] } */
  P.cells = function ( path ) {
    var self = this;
    var key = join( path );
    var out = {};
    var own;
    var outer;
    var at;
    var mod;
    this.cl = this.cl||{};
    if( has( this.cl, key ) ) {
      return this.cl[key];
    }
    this.cl[key] = out;
    own = this.domainOf( path );
    outer = path.length>1 ? this.domainOf( path.slice( 0, -1 ) ) : null;
    at = this.M.at( path );
    if( !at||own===outer ) {
      return out;
    }
    mod = this.M.mod( at.mid );
    mod.ports.forEach( function ( p ) {
      var nets = {};
      var conn = at.inst&&at.inst.c[p.n] ? at.inst.c[p.n].p||[] : [];
      conn.forEach( function ( q ) { nets[join( path.slice( 0, -1 ) )+'|'+q[2]] = 1; } );
      [['ISO', self.iso], ['LS', self.ls]].forEach( function ( q ) {
        [[own, true], [outer, false]].forEach( function ( side ) {
          var best = null;
          var rank = -1;
          var idle;
          q[1].forEach( function ( s ) {
            var hit;
            if( !side[0]||s.dom!==side[0] ) {
              return;
            }
            hit = self.applies( s, path, p, nets, side[1] );
            if( hit>=rank&&hit>=0 ) {
              best = s;
              rank = hit;
            }
          } );
          idle = !best||best.none||( q[0]==='LS'&&!self.shifts( best, path, p, side[1] ) );
          if( !idle ) {
            out[p.n] = out[p.n]||[];
            out[p.n].push( { s: best, k: q[0], side: place( best, side[1] ) } );
          }
        } );
      } );
    } );
    return out;
  };

  /** Which side of the block border a cell stands on. */
  function place( s, upper ) {
    var loc = s.loc||'self';
    if( upper ) {
      return loc==='self' ? 'in' : 'out';
    }
    return loc==='other'||loc==='fanout' ? 'in' : 'out';
  }

  /** How specific a strategy is for a port, -1 when it does not apply. */
  P.applies = function ( s, path, p, nets, upper ) {
    var self = this;
    // seen from the domain of the strategy a signal leaves or enters it
    var leaves = p.d==='o'===upper;
    var dir = p.d==='io'||!!p['if'];
    var to = target( s );
    var rank = 0;
    var ends;
    var filter;
    var noSource;
    var noSink;
    var inner;
    var against;
    if( s.els ) {
      rank = covers( s.els, path, p.n, nets );
      if( !rank ) {
        return -1;
      }
    }
    if( covers( s.ex, path, p.n, nets ) ) {
      return -1;
    }
    // a port that is named takes part whatever its direction
    if( rank<3||s.to ) {
      against = !dir&&to!=='both'&&( to==='outputs' )!==leaves;
      if( against ) {
        return -1;
      }
    }
    filter = s.src||s.snk||s.diff;
    if( filter ) {
      ends = this.partners( path, p.n, 0 );
      ends = Object.keys( ends ).map( function ( k ) { return ends[k]; } );
      if( s.diff&&!ends.some( function ( d ) { return d.rail!==( upper ? self.domainOf( path ) : s.dom ).rail; } ) ) {
        return -1;
      }
      // the end inside the domain has to fit as well as the one outside
      inner = ( s.src&&leaves&&!self.powers( s.src, s.dom ) )||( s.snk&&!leaves&&!self.powers( s.snk, s.dom ) );
      if( inner ) {
        return -1;
      }
      noSink = s.snk&&leaves&&!( upper ? ends : [this.domainOf( path )] ).some( function ( d ) { return self.powers( s.snk, d ); } );
      if( noSink ) {
        return -1;
      }
      noSource = s.src&&!leaves&&!( upper ? ends : [this.domainOf( path )] ).some( function ( d ) { return self.powers( s.src, d ); } );
      if( noSource ) {
        return -1;
      }
      rank += 0.5;
    }
    return rank;
  };

  /** Retention strategy of a register, or null. */
  P.kept = function ( path, reg ) {
    var d = this.domainOf( path );
    var k = join( path );
    var best = null;
    var rank = -1;
    this.ret.forEach( function ( s ) {
      var hit = -1;
      if( !d||s.dom!==d ) {
        return;
      }
      if( !s.els ) {
        hit = 0;
      }
      ( s.els||[] ).forEach( function ( o ) {
        var q = join( o.p );
        var named = ( o.t==='reg'||o.t==='net'||o.t==='port' )&&q===k&&o.n===reg.n;
        var around = o.t==='inst'&&( k===q||k.indexOf( q+'/' )===0 );
        if( named ) {
          hit = 1000;
        } else if( around ) {
          hit = Math.max( hit, o.p.length );
        }
      } );
      ( s.ex||[] ).forEach( function ( o ) {
        var q = join( o.p );
        var excluded = ( o.t==='inst'&&( k===q||k.indexOf( q+'/' )===0 ) )||( q===k&&o.n===reg.n );
        if( excluded ) {
          hit = -1;
        }
      } );
      if( hit>=rank&&hit>=0 ) {
        best = s;
        rank = hit;
      }
    } );
    return best&&!best.none ? best : null;
  };

  /** Retention inside a block: { full name: { s, n: registers, w: bits } } */
  P.keptIn = function ( path ) {
    var self = this;
    var key = join( path );
    var out = {};
    function near( p ) {
      var q = join( p );
      return q===key||q.indexOf( key+'/' )===0||key.indexOf( q+'/' )===0;
    }
    this.rm = this.rm||{};
    if( has( this.rm, key ) ) {
      return this.rm[key];
    }
    this.rm[key] = out;
    if( !this.ret.some( function ( s ) { return s.dom&&s.dom.els.some( near ); } ) ) {
      return out;
    }
    this.F.each( path, function ( p, mod ) {
      mod.regs.forEach( function ( r ) {
        var s = self.kept( p, r );
        if( s ) {
          out[s.full] = out[s.full]||{ s: s, n: 0, w: 0 };
          out[s.full].n += 1;
          out[s.full].w += r.w;
        }
      } );
    } );
    return out;
  };

  // ------------------------------------------------------------------------
  // power states
  // ------------------------------------------------------------------------
  // the voltage in a supply expression: power == {FULL_ON 0.8}
  var FULL = /\bpower\s*==\s*[`'{\s]*FULL_ON[\s,]+([\d.]+)/i;

  /** Tables of power states: rows with the state of every rail or domain. */
  P.tables = function () {
    var self = this;
    var used = {};
    this.tabs = this.psts.map( function ( t ) {
      return { n: t.n, k: 'pst', st: t.st, rows: t.rows.map( function ( r ) {
        var rail = {};
        t.cols.forEach( function ( c, i ) {
          var q;
          var v;
          var empty = !c.k||!r.v[i]||r.v[i]==='*'||r.v[i]==='-';
          if( empty ) {
            return;
          }
          q = self.rail( c.k );
          v = q.vals[r.v[i]]||{ off: /off/i.test( r.v[i] ), v: null };
          rail[q.id] = { on: !v.off, v: v.v, n: r.v[i] };
        } );
        return { n: r.n, st: r.st, rail: rail, dom: {} };
      } ) };
    } );
    // voltages that the states of supply sets give
    this.ps.forEach( function ( q ) {
      var k = q.full.slice( 0, 4 )==='set|' ? self.fn( q.full.slice( 4 ), 'power' )||'s:'+q.full.slice( 4 )+'.power' : '';
      var r = k ? self.rail( k ) : null;
      q.rows.forEach( function ( x ) {
        var m = r ? FULL.exec( x.sup ) : null;
        if( m ) {
          r.vals[x.n] = r.vals[x.n]||{ off: false, v: Number( m[1] ) };
          r.v = r.v===null ? Number( m[1] ) : r.v;
        }
      } );
    } );
    // states of domains and groups that are described by states of others
    this.ps.forEach( function ( q ) {
      q.rows.forEach( function ( r ) {
        r.refs = atoms( r.log ).map( function ( x ) { return { o: self.statesOf( x[0], q ), s: x[1], y: x[2] }; } ).filter( function ( x ) { return x.o; } );
        r.refs.forEach( function ( x ) { used[x.o.full] = 1; } );
      } );
    } );
    this.ps.forEach( function ( q ) {
      var system = q.rows.some( function ( r ) { return r.refs.length>0; } )&&!used[q.full];
      if( system ) {
        self.tabs.push( { n: self.short( q.full.replace( /^\w+\|/, '' ) ), k: 'ps', st: q.st[0], rows: q.rows.filter( function ( r ) { return !r.bad; } ).map( function ( r ) {
          var row = { n: r.n, st: r.st, rail: {}, dom: {} };
          self.apply( q, r, row, 0 );
          return row;
        } ) } );
      }
    } );
    // states of single supplies when nothing describes the whole
    if( !this.tabs.length ) {
      this.ps.forEach( function ( q ) {
        self.tabs.push( { n: self.short( q.full.replace( /^\w+\|/, '' ) ), k: 'ps', st: q.st[0], rows: q.rows.map( function ( r ) {
          var row = { n: r.n, st: r.st, rail: {}, dom: {} };
          self.apply( q, r, row, 0 );
          return row;
        } ) } );
      } );
    }
  };

  /** Comparisons in an expression: [[name, state, is equal], ...] Only those
      that must all hold, so nothing is taken from a choice (||). */
  function atoms( text ) {
    var out = [];
    if( /\|\|/.test( text ) ) {
      return out;
    }
    String( text ).replace( /([A-Za-z_][\w./]*)\s*(==|!=)\s*([A-Za-z_]\w*)/g, function ( all, a, o, b ) {
      out.push( [a, b, o==='=='] );
      return all;
    } );
    return out;
  }

  /** The object whose states a name means, seen from the object q. */
  P.statesOf = function ( name, q ) {
    var self = this;
    var was = this.scope;
    var base = q.full.replace( /^\w+\|/, '' );
    var keys;
    var hit;
    this.scope = q.scope;
    keys = ['set|'+base+'.'+name, 'set|'+this.look( this.sets, name ), 'dom|'+this.look( this.doms, name ), 'grp|'+this.full( name )];
    this.scope = was;
    keys.some( function ( k ) {
      hit = self.ps.filter( function ( x ) { return x.full===k&&x!==q; } )[0];
      return !!hit;
    } );
    return hit||null;
  };

  /** Write what a state means for rails and domains into a row. */
  P.apply = function ( q, r, row, depth ) {
    var self = this;
    var kind = q.full.split( '|' )[0];
    var full = q.full.slice( kind.length+1 );
    var on = null;
    var m;
    var open;
    if( depth>10 ) {
      return;
    }
    if( /\bpower\s*==\s*[`'{\s]*OFF/i.test( r.sup ) ) {
      on = false;
    } else if( /\bpower\s*==\s*[`'{\s]*(FULL_ON|PARTIAL_ON)/i.test( r.sup ) ) {
      on = true;
    } else if( /^CORRUPT$/i.test( r.sim ) ) {
      on = false;
    } else if( r.sim ) {
      on = true;
    }
    m = FULL.exec( r.sup );
    if( kind==='set'&&on!==null ) {
      m = m ? Number( m[1] ) : null;
      row.rail[self.rail( self.fn( full, 'power' )||'s:'+full+'.power' ).id] = { on: on, v: m, n: r.n };
    }
    if( kind==='dom' ) {
      row.dom[full] = { on: on, n: r.n };
    }
    r.refs.forEach( function ( x ) {
      var hit = x.y ? x.o.rows.filter( function ( y ) { return y.n===x.s; } )[0] : null;
      if( hit ) {
        self.apply( x.o, hit, row, depth+1 );
      }
    } );
    open = kind==='dom'&&on===null&&self.doms[full];
    if( open ) {
      m = row.rail[self.doms[full].rail.id];
      row.dom[full].on = m ? m.on : ( /off|shut|down/i.test( r.n ) ? false : null );
    }
  };

  // ------------------------------------------------------------------------
  // state machines of the RTL that make the control signals
  // ------------------------------------------------------------------------
  P.bind = function () {
    var self = this;
    this.fsm = [];
    this.ctl = [];
    function add( s, what, of ) {
      if( s&&self.names( s ) ) {
        self.ctl.push( { s: s, k: what, of: of } );
        self.source( s );
      }
    }
    this.sw.forEach( function ( q ) { q.ctl.forEach( function ( c ) { add( c.sig, 'sw', q ); } ); } );
    this.iso.forEach( function ( q ) { ( q.sig||[] ).forEach( function ( s ) { add( s, 'iso', q ); } ); } );
    this.ret.forEach( function ( q ) { ['save', 'restore', 'hold'].forEach( function ( k ) { add( q[k], k, q ); } ); } );
    this.ps.forEach( function ( q ) {
      q.rows.forEach( function ( r ) {
        r.sigs = {};
        String( r.log ).replace( /[A-Za-z_][\w./]*(?:\[\d+\])*/g, function ( name ) {
          var hit = self.F.find( q.scope, name, ['port', 'net'] )[0];
          if( hit&&!self.statesOf( name, q ) ) {
            r.sigs[name] = { p: hit.p, n: hit.n, b: hit.b, t: name, on: 1 };
            add( r.sigs[name], 'ps', q );
          }
          return name;
        } );
      } );
    } );
    this.fsm.sort( function ( a, b ) { return a.id.localeCompare( b.id, 'en', { numeric: true } ); } );
  };

  /** What makes a control signal, found against the flow of the signal, or
      null. m: machines whose states tell its value, as { f: machine, c: column
      of its table } or { f: machine, b: bit of its register }. x: expression
      in the block p with the signals ins. v: value of a test input n */
  P.source = function ( s ) {
    var id = this.id( s );
    var todo = this.seeds( s );
    var seen = {};
    var out = null;
    var last = '';
    var q;
    var wide;
    if( has( this.sm, id ) ) {
      return this.sm[id];
    }
    // a loop through logic ends here
    this.sm[id] = null;
    this.og[id] = '';
    wide = s.b&&s.b.w>1||!s.b&&s.p&&this.widthOf( s.p, s.n )>1;
    if( wide ) {
      return null;
    }
    while( todo.length&&!out ) {
      q = todo.shift();
      last = join( q[0] )+'|'+q[1]+'|'+q[2];
      if( !has( seen, last ) ) {
        seen[last] = 1;
        out = this.maker( q[0], q[1], q[2], todo );
      }
    }
    this.og[id] = last;
    if( !out ) {
      Object.keys( seen ).some( function ( k ) {
        var n = k.split( '|' )[1];
        var v = calm( n );
        out = v===null ? null : { v: v, n: n };
        return !!out;
      } );
    }
    this.sm[id] = out;
    return out;
  };

  /** Record of a net: [width, interface, line, declared range] */
  P.netOf = function ( path, net ) {
    var at = this.M.at( path );
    return at&&this.M.mod( at.mid ).sig[net]||[1];
  };

  P.widthOf = function ( path, net ) {
    return this.netOf( path, net )[0];
  };

  /** What makes one bit of a net. Other names of it are added to the list. */
  P.maker = function ( path, net, bit, todo ) {
    var self = this;
    var at = this.M.at( path );
    var mod = at ? this.M.mod( at.mid ) : null;
    var name = this.widthOf( path, net )>1 ? net+'['+bit+']' : net;
    var out = null;
    var port;
    var up;

    function logicOf( text, where, ins ) {
      out = Object.assign( out||{ m: [] }, { x: text, p: where, ins: ins } );
      ins.forEach( function ( q ) { self.source( { p: where, n: q[0], b: { lo: q[1], w: 1 }, t: q[0] } ); } );
    }
    if( !mod ) {
      return null;
    }
    ( mod.fsm||[] ).forEach( function ( f ) {
      var c = f.sig.indexOf( name );
      if( c>=0||f.r===net ) {
        out = out||{ m: [] };
        out.m.push( c>=0 ? { f: self.machine( path, f ), c: c } : { f: self.machine( path, f ), b: bit } );
      }
    } );
    // the expression helps where one machine alone does not decide
    mod.comb.some( function ( c ) {
      var simple = c.k==='assign'&&c.out.length===1&&c.out[0][0]===net&&c.out[0][1]===bit&&c.out[0][2]===1&&!/\.\.\.$/.test( c.tx );
      if( simple ) {
        logicOf( c.tx.replace( /^[^=]*=\s*/, '' ), path, c['in'] );
      }
      return simple;
    } );
    if( out ) {
      return out;
    }
    mod.alias.forEach( function ( a ) {
      var covers = a[0]===net&&a[1]<=bit&&bit<a[1]+a[2];
      if( covers ) {
        todo.push( [path, a[3], a[4]+bit-a[1]] );
      }
    } );
    mod.insts.forEach( function ( inst ) {
      self.M.mod( inst.m ).ports.forEach( function ( p ) {
        var c = inst.c[p.n];
        var drives = p.d!=='i'&&c&&c.p&&!c.x;
        if( drives ) {
          c.p.forEach( function ( q ) {
            var covers = q[2]===net&&q[3]<=bit&&bit<q[3]+q[1];
            if( covers ) {
              todo.push( [path.concat( [inst.n] ), p.n, q[0]+bit-q[3]] );
            }
          } );
        }
      } );
    } );
    port = mod.ports.filter( function ( p ) { return p.n===net; } )[0];
    up = port&&port.d!=='o'&&at.inst ? at.inst.c[net] : null;
    if( up&&up.p ) {
      if( up.x&&up.w===1 ) {
        logicOf( up.x, path.slice( 0, -1 ), up.p.map( function ( q ) { return [q[2], q[3], q[4]]; } ) );
      } else if( !up.x ) {
        up.p.forEach( function ( q ) {
          if( q[0]<=bit&&bit<q[0]+q[1] ) {
            todo.push( [path.slice( 0, -1 ), q[2], q[3]+bit-q[0]] );
          }
        } );
      }
    }
    return out;
  };

  /** The part of a net that a name in an expression of the RTL means. */
  P.operand = function ( q, name ) {
    var base = name.replace( /(\[[^\]]*\])+$/, '' );
    var index = name.slice( base.length );
    var list = q.ins.filter( function ( x ) { return x[0]===base||x[0].slice( -base.length-1 )==='.'+base; } );
    var b;
    var only = list.length===1&&( !index||list[0][2]===1 );
    if( only ) {
      return { p: q.p, n: list[0][0], b: { lo: list[0][1], w: list[0][2] }, t: name };
    }
    // several bits of a vector: which one is told by a number
    b = list.length&&index ? RF.bits( index, this.netOf( q.p, list[0][0] )[3], this.widthOf( q.p, list[0][0] ) ) : null;
    return b ? { p: q.p, n: list[0][0], b: b, t: name } : null;
  };

  /** Is a vector in an expression equal to a constant? Known for registers of
      state machines and the names of their states. */
  P.inState = function ( q, name, label, at ) {
    var s = this.operand( q, name );
    var ends = s&&s.b.w>1&&s.b.w===this.widthOf( s.p, s.n ) ? [this.source( { p: s.p, n: s.n, b: { lo: 0, w: 1 }, t: name } ), this.source( { p: s.p, n: s.n, b: { lo: s.b.w-1, w: 1 }, t: name } )] : [];
    var m = ends[0]&&ends[1]&&ends[0].m&&ends[1].m ? [ends[0].m[0], ends[1].m[0]] : [];
    var f;
    var now;
    var unsure = !m[0]||!m[1]||m[0].f!==m[1].f||m[0].b!==0||m[1].b!==s.b.w-1;
    if( unsure ) {
      return null;
    }
    f = m[0].f.f;
    label = label.split( '::' ).pop();
    now = f.st[has( at, m[0].f.id ) ? at[m[0].f.id] : start( m[0].f )];
    return now&&f.st.some( function ( x ) { return x[0]===label; } )||( f.un||[] ).indexOf( label )>=0 ? ( now[0]===label ? 1 : 0 ) : null;
  };

  /** State machines that a control signal depends on, also through logic. */
  P.behind = function ( s, depth ) {
    var self = this;
    var q = this.source( s );
    var out = [];
    var end = !q||q.v!==undefined||depth>8;
    if( end ) {
      return out;
    }
    out = q.m.map( function ( m ) { return m.f; } );
    ( q.ins||[] ).forEach( function ( x ) {
      out = out.concat( self.behind( { p: q.p, n: x[0], b: { lo: x[1], w: 1 }, t: x[0] }, ( depth||0 )+1 ) );
    } );
    return out.filter( uniq );
  };

  /** Test inputs whose values are assumed: { name: value } */
  P.assumed = function () {
    var self = this;
    var out = {};
    this.fsm.forEach( function ( m ) { ( m.f.as||[] ).forEach( function ( q ) { out[q[0]] = q[1]; } ); } );
    Object.keys( this.sm ).forEach( function ( k ) {
      if( self.sm[k]&&self.sm[k].v!==undefined ) {
        out[self.sm[k].n] = self.sm[k].v;
      }
    } );
    return out;
  };

  P.machine = function ( path, f ) {
    var id = join( path )+'#'+f.r;
    var m = this.fsm.filter( function ( q ) { return q.id===id; } )[0];
    if( !m ) {
      m = { id: id, p: path, f: f, n: this.short( join( path ) )+'.'+f.r };
      this.fsm.push( m );
    }
    return m;
  };

  /** State in which a machine starts, or its first one. */
  function start( m ) {
    return Math.max( 0, m.f.rst );
  }

  /** Value of a signal when every machine is in the given state. */
  P.value = function ( s, at, depth ) {
    var self = this;
    var q = this.source( s );
    var v = null;
    if( !q||depth>8 ) {
      return null;
    }
    if( q.v!==undefined ) {
      return q.v;
    }
    q.m.some( function ( m ) {
      var i = has( at, m.f.id ) ? at[m.f.id] : start( m.f );
      var bit = 'x';
      if( m.f.f.st[i] ) {
        bit = m.b===undefined ? m.f.f.v[i][m.c] : m.f.f.st[i][1].slice( -1-m.b )[0];
      }
      v = bit==='x' ? null : Number( bit );
      return v!==null;
    } );
    if( v!==null||q.x===undefined ) {
      return v;
    }
    return logic( q.x, function ( name ) {
      var o = self.operand( q, name );
      return o ? self.value( o, at, ( depth||0 )+1 ) : null;
    }, function ( name, label ) { return self.inState( q, name, label, at ); } );
  };

  /** Everything that a chosen state decides.
      pick: { t: 'row', tab, row } or { t: 'fsm', at: { machine: state } } */
  P.evaluate = function ( pick ) {
    var self = this;
    var out = { rail: {}, volt: {}, dom: {}, sig: {}, iso: {}, name: '' };
    var row = pick.t==='row' ? ( ( this.tabs[pick.tab]||{ rows: [] } ).rows[pick.row]||null ) : null;
    var again = true;
    var n = 0;
    var done = {};
    if( pick.t==='row'&&!row ) {
      return null;
    }
    out.name = row ? row.n : '';
    Object.keys( this.rails ).forEach( function ( id ) {
      var r = self.rails[id];
      if( row&&row.rail[id] ) {
        out.rail[id] = row.rail[id].on ? 'on' : 'off';
        out.volt[id] = row.rail[id].v;
        done[id] = 1;
      } else {
        out.rail[id] = r.from.length ? '?' : 'on';
      }
    } );
    if( !row ) {
      this.ctl.forEach( function ( c ) { out.sig[self.id( c.s )] = self.value( c.s, pick.at, 0 ); } );
      this.ps.forEach( function ( q ) {
        var id = q.full.slice( 0, 4 )==='set|' ? self.rail( self.fn( q.full.slice( 4 ), 'power' )||'s:'+q.full.slice( 4 )+'.power' ).id : '';
        q.rows.forEach( function ( r ) {
          var hit = id&&Object.keys( r.sigs ).length&&!self.rails[id].from.length ? logic( r.log, function ( name ) { return r.sigs[name] ? self.value( r.sigs[name], pick.at, 0 ) : null; } ) : null;
          var res = { rail: {}, dom: {} };
          if( hit===1 ) {
            self.apply( q, r, res, 10 );
            if( res.rail[id] ) {
              out.rail[id] = res.rail[id].on ? 'on' : 'off';
            }
          }
        } );
      } );
    }
    // switched rails follow their input and the switch, step by step
    while( again&&n<20 ) {
      again = false;
      n += 1;
      Object.keys( this.rails ).forEach( function ( id ) {
        var r = self.rails[id];
        var v;
        if( done[id]||!r.from.length ) {
          return;
        }
        v = r.from.map( function ( s ) { return self.through( s, out, row, pick.at ); } );
        v = v.indexOf( 'on' )>=0 ? 'on' : ( v.every( function ( x ) { return x==='off'; } ) ? 'off' : '?' );
        if( out.rail[id]!==v ) {
          out.rail[id] = v;
          again = true;
        }
      } );
    }
    Object.keys( this.doms ).forEach( function ( k ) {
      var d = self.doms[k];
      var q = row ? row.dom[k] : null;
      out.dom[k] = q&&q.on!==null&&q.on!==undefined ? ( q.on ? 'on' : 'off' ) : out.rail[d.rail.id];
      if( d.gnd&&out.rail[d.gnd.id]==='off' ) {
        out.dom[k] = 'off';
      }
    } );
    this.iso.forEach( function ( s ) {
      var v = row ? ( s.dom ? { on: 0, off: 1 }[out.dom[s.dom.full]] : undefined ) : ( s.sig||[] ).map( function ( q ) {
        var x = self.value( q, pick.at, 0 );
        return x===null ? null : ( x===q.on ? 1 : 0 );
      } ).reduce( function ( a, b ) { return a===1||b===1 ? 1 : ( a===null||b===null ? null : 0 ); }, 0 );
      out.iso[s.full] = v===undefined ? null : v;
    } );
    return out;
  };

  /** State behind a switch. */
  P.through = function ( s, out, row, at ) {
    var self = this;
    var from = s.ins.map( function ( q ) { return out.rail[self.rail( q.k ).id]; } );
    var on;
    var off;
    var opened;
    function get( name ) {
      var c = s.ctl.filter( function ( q ) { return q.n===name; } )[0];
      return c&&c.sig ? self.value( c.sig, at, 0 ) : null;
    }
    if( from.length&&from.every( function ( v ) { return v==='off'; } ) ) {
      return 'off';
    }
    if( row ) {
      return '?';
    }
    on = s.on.map( function ( q ) { return logic( q.x, get ); } );
    off = s.off.map( function ( q ) { return logic( q.x, get ); } );
    if( on.indexOf( 1 )>=0 ) {
      return from.indexOf( 'on' )>=0 ? 'on' : '?';
    }
    opened = off.indexOf( 1 )>=0||( on.length&&on.every( function ( v ) { return v===0; } ) );
    if( opened ) {
      return 'off';
    }
    return '?';
  };

  /** Rows of the tables that agree with a result of evaluate(). */
  P.match = function ( res ) {
    var out = [];
    var self = this;
    this.tabs.forEach( function ( t, i ) {
      t.rows.forEach( function ( r, j ) {
        var rails = Object.keys( r.rail );
        var doms = Object.keys( r.dom );
        var ok = rails.every( function ( id ) { return res.rail[id]==='?'||( res.rail[id]==='on' )===r.rail[id].on||( !self.rails[id].from.length&&!self.rails[id].doms.some( function ( d ) { return d.rail.from.length; } ) ); } );
        ok = ok&&doms.every( function ( k ) { return r.dom[k].on===null||res.dom[k]==='?'||( res.dom[k]==='on' )===r.dom[k].on; } );
        if( ok&&rails.length+doms.length ) {
          out.push( { tab: i, row: j, n: r.n } );
        }
      } );
    } );
    return out;
  };

  /** UPF or SDC of a design. Kind: Power or RS.Times. A file that another one
      reads is no start of its own. When that shows only now, because the name
      was made from objects of the design, all is read once more. */
  function open( Kind, M, files ) {
    var out = new Kind( M, files );
    var twice = Object.keys( out.T.first ).filter( function ( k ) { return out.T.inner[k]; } );
    if( !twice.length ) {
      return out;
    }
    return new Kind( M, files.map( function ( f, k ) { return twice.indexOf( String( k ) )<0 ? f : Object.assign( {}, f, { by: 1 } ); } ) );
  }

  return { Power: Power, Reader: Reader, open: open, options: options, one: one, yes: yes, logic: logic, clampOf: clampOf, target: target, idOf: idOf, bitOf: bitOf, start: start, join: join, uniq: uniq, lineOf: lineOf };
}() );
if( typeof module!=='undefined' ) {
  module.exports = RU;
}
