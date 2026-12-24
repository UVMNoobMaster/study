/* rtlsch find : objects of the design by the names that UPF and SDC use.
   An object is { t: 'inst' | 'port' | 'net' | 'reg', p: path, n: name, b: bits }
   For an instance p is its own path, for the others that of the block that
   holds them. */
var RF = ( function () {
  'use strict';

  function has( o, k ) {
    return Object.prototype.hasOwnProperty.call( o, k );
  }

  /** Names that differ only in how a tool writes generate blocks are equal. */
  function plain( s ) {
    return s.replace( /[^\w*?]+/g, '_' ).replace( /_+/g, '_' ).replace( /_$/, '' );
  }

  function wild( s ) {
    return /[*?]/.test( s );
  }

  function Finder( M ) {
    this.M = M;
    this.top = [M.D.tops[0][0]];
    this.memo = {};
    this.index = new Map();
  }

  var P = Finder.prototype;

  P.key = function ( o ) {
    return o.t+'|'+o.p.join( '/' )+'|'+( o.n||'' )+( o.pin ? '|'+o.pin : '' );
  };

  P.mod = function ( path ) {
    var at = this.M.at( path );
    return at ? this.M.mod( at.mid ) : null;
  };

  /** Test for one part of a name that may contain * and ?. A bus index is no
      set of characters here. */
  P.like = function ( pattern ) {
    var re;
    var flat;
    if( !has( this.memo, pattern ) ) {
      if( wild( pattern ) ) {
        re = new RegExp( '^'+pattern.replace( /[.+^${}()|[\]\\]/g, '\\$&' ).replace( /\*/g, '.*' ).replace( /\?/g, '.' )+'$' );
        this.memo[pattern] = function ( s ) { return re.test( s ); };
      } else {
        flat = plain( pattern );
        this.memo[pattern] = function ( s ) { return s===pattern||( s!==''&&plain( s )===flat ); };
      }
    }
    return this.memo[pattern];
  };

  /** Members of a module whose names fit. kind: 'insts', 'ports', 'regs', 'sig' */
  P.members = function ( mod, kind, text ) {
    var self = this;
    var all = this.index.get( mod )||{};
    var ix = all[kind];
    var list;
    if( !ix ) {
      list = kind==='sig' ? Object.keys( mod.sig ).map( function ( n ) { return { n: n, w: mod.sig[n][0], r: mod.sig[n][3] }; } ) : mod[kind];
      ix = { list: list, exact: Object.create( null ), flat: Object.create( null ) };
      list.forEach( function ( q ) {
        var f = plain( q.n );
        ix.exact[q.n] = q;
        ( ix.flat[f] = ix.flat[f]||[] ).push( q );
      } );
      all[kind] = ix;
      this.index.set( mod, all );
    }
    if( wild( text ) ) {
      return ix.list.filter( function ( q ) { return self.like( text )( q.n ); } );
    }
    return ix.exact[text] ? [ix.exact[text]] : ix.flat[plain( text )]||[];
  };

  /** Child blocks that the parts of a name from position i on can start with:
      [[path, next position], ...]. A generate block may be a part of its own. */
  P.kids = function ( path, parts, i ) {
    var self = this;
    var mod = this.mod( path );
    var out = [];
    if( !mod ) {
      return out;
    }
    this.members( mod, 'insts', parts[i] ).forEach( function ( inst ) { out.push( [path.concat( [inst.n] ), i+1] ); } );
    if( !out.length ) {
      mod.insts.forEach( function ( inst ) {
        var sub = inst.n.split( '.' );
        var long = sub.length>1&&i+sub.length<=parts.length;
        if( long&&sub.every( function ( s, k ) { return self.like( parts[i+k] )( s ); } ) ) {
          out.push( [path.concat( [inst.n] ), i+sub.length] );
        }
      } );
    }
    return out;
  };

  /** Blocks inside a generate block that is named without a block in it. */
  P.scope = function ( path, parts, i ) {
    var self = this;
    var mod = this.mod( path );
    return !mod ? [] : mod.insts.filter( function ( inst ) {
      var sub = inst.n.split( '.' );
      return sub.length>parts.length-i&&parts.slice( i ).every( function ( s, k ) { return self.like( s )( sub[k] ); } );
    } ).map( function ( inst ) { return path.concat( [inst.n] ); } );
  };

  P.parts = function ( name ) {
    return name.replace( /\\/g, '' ).replace( /^\/+/, '' ).split( '/' ).filter( function ( s ) { return s!==''&&s!=='.'; } );
  };

  /** Dimensions of a vector, [[left, right], ...], the outermost first. */
  function dims( range, w ) {
    return ( ( range||'' ).match( /\[-?\d+:-?\d+\]/g )||( w>1 ? ['['+( w-1 )+':0]'] : [] ) ).map( function ( s ) { return s.match( /-?\d+/g ).map( Number ); } );
  }

  /** Bits of a signal that an index picks: 'data[3]', 'data[7:0]', 'data[*]'
      The right end of a declared range is the lowest bit, as in [7:0] or [0:7]. */
  function bits( text, range, w ) {
    var idx = text.match( /\[[^\]]*\]/g )||[];
    var all = dims( range, w );
    var lo = 0;
    var size = w;
    var ok = idx.every( function ( s, k ) {
      var d = all[k];
      var q = /^\[(-?\d+)(?::(-?\d+))?\]$/.exec( s );
      var at;
      var n;
      if( s==='[*]' ) {
        return true;
      }
      if( !d||!q ) {
        return false;
      }
      n = Math.abs( d[0]-d[1] )+1;
      size = size/n;
      at = [q[1], q[2]===undefined ? q[1] : q[2]].map( function ( x ) { return d[0]>=d[1] ? Number( x )-d[1] : d[1]-Number( x ); } ).sort( function ( a, b ) { return a-b; } );
      if( at[0]<0||at[1]>=n ) {
        return false;
      }
      lo += at[0]*size;
      size *= at[1]-at[0]+1;
      return true;
    } );
    return ok&&idx.length ? { lo: lo, w: size } : ( ok ? null : false );
  }

  /** Index of one bit as the RTL writes it: '[3]', '' for a single bit. */
  function index( range, w, lo ) {
    var size = w;
    return dims( range, w ).map( function ( d ) {
      var k;
      size /= Math.abs( d[0]-d[1] )+1;
      k = Math.floor( lo/size );
      lo -= k*size;
      return '['+( d[0]>=d[1] ? d[1]+k : d[1]-k )+']';
    } ).join( '' );
  }

  /** Ports or nets of the block at a path, with the bits that are picked. */
  P.signals = function ( t, path, text ) {
    var mod = this.mod( path );
    var kind = t==='port' ? 'ports' : 'sig';
    var base = text.replace( /(\[[^\]]*\])+$/, '' );
    var index = text.slice( base.length );
    var hits = mod ? this.members( mod, kind, text ) : [];
    var exact = !mod||( hits.length&&( index===''||!wild( index ) ) );
    if( exact ) {
      return hits.map( function ( q ) { return { t: t, p: path, n: q.n, b: null }; } );
    }
    return this.members( mod, kind, base ).map( function ( q ) {
      return { t: t, p: path, n: q.n, b: wild( index ) ? null : bits( index, q.r, q.w ) };
    } ).filter( function ( o ) { return o.b!==false; } );
  };

  /** Registers by their RTL name, or by the name of the cell that synthesis
      makes of them: ctrl_q, ctrl_q_reg, ctrl_q_reg[3], ctrl_q_reg_3_ */
  P.regs = function ( path, text ) {
    var self = this;
    var mod = this.mod( path );
    var m = /^(.*)_reg((?:\[[^\]]*\]|_\d+_|\*)*)$/.exec( text );
    var hits;
    if( !mod||!mod.regs.length ) {
      return [];
    }
    hits = this.members( mod, 'regs', text ).map( function ( r ) { return [r, null]; } );
    if( !hits.length&&m ) {
      hits = this.members( mod, 'regs', m[1] ).map( function ( r ) {
        return [r, m[2]&&!wild( m[2] ) ? bits( m[2].replace( /_(\d+)_/g, '[$1]' ), ( mod.sig[r.n]||[] )[3], r.w ) : null];
      } );
    }
    if( !hits.length&&wild( text ) ) {
      hits = mod.regs.filter( function ( r ) { return self.like( text )( r.n+'_reg' )||self.like( text )( r.n+'_reg[0]' ); } ).map( function ( r ) { return [r, null]; } );
    }
    return hits.filter( function ( q ) { return q[1]!==false; } ).map( function ( q ) { return { t: 'reg', p: path, n: q[0].n, b: q[1] }; } );
  };

  /** Objects with a name relative to a block.
      want: kinds in the order of preference, e.g. ['inst', 'port'] */
  P.find = function ( scope, name, want ) {
    var self = this;
    var parts = this.parts( name );
    var out = {};
    var abs = name[0]==='/';
    var from = abs ? this.top : scope;
    var again;
    var rooted;

    function add( list ) {
      list.forEach( function ( o ) { out[self.key( o )] = o; } );
      return list.length>0;
    }
    function last( path, i ) {
      // the first kind that has such a name decides
      if( i===parts.length-1 ) {
        want.some( function ( k ) {
          return k!=='inst'&&add( k==='reg' ? self.regs( path, parts[i] ) : self.signals( k, path, parts[i] ) );
        } );
      }
    }
    function walk( path, i ) {
      var before = Object.keys( out ).length;
      self.kids( path, parts, i ).forEach( function ( q ) {
        if( q[1]===parts.length ) {
          if( want.indexOf( 'inst' )>=0 ) {
            add( [{ t: 'inst', p: q[0], n: '' }] );
          }
        } else {
          walk( q[0], q[1] );
        }
      } );
      if( Object.keys( out ).length===before||wild( parts[i] ) ) {
        last( path, i );
      }
      if( Object.keys( out ).length===before&&want.indexOf( 'inst' )>=0 ) {
        add( self.scope( path, parts, i ).map( function ( p ) { return { t: 'inst', p: p, n: '' }; } ) );
      }
    }
    if( !parts.length ) {
      return want.indexOf( 'inst' )>=0 ? [{ t: 'inst', p: from, n: '' }] : [];
    }
    rooted = abs&&parts[0]===this.top[0]&&parts.length>1;
    if( rooted ) {
      parts.shift();
    }
    walk( from, 0 );
    // names that begin with the top module or its instance in a testbench
    again = !Object.keys( out ).length&&parts.length>1&&( parts[0]===this.top[0]||abs );
    if( again ) {
      parts.shift();
      walk( this.top, 0 );
    }
    return Object.keys( out ).map( function ( k ) { return out[k]; } );
  };

  /** Every block below a path (and the block itself): fn( path, module ) */
  P.each = function ( path, fn ) {
    var M = this.M;
    var at = M.at( path );
    var left = 60000;
    ( function walk( p, mid ) {
      left -= 1;
      if( left<0||fn( p, M.mod( mid ), mid )===false ) {
        return;
      }
      M.mod( mid ).insts.forEach( function ( i ) { walk( p.concat( [i.n] ), i.m ); } );
    }( path, at ? at.mid : null ) );
  };

  return { Finder: Finder, plain: plain, wild: wild, bits: bits, index: index };
}() );
if( typeof module!=='undefined' ) {
  module.exports = RF;
}
