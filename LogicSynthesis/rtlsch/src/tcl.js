/* rtlsch tcl : the part of the Tcl language that UPF and SDC files use.
   A script can only compute: there are no files, processes or networks here.
   Every command knows where it stands in the text. */
var RT = ( function () {
  'use strict';

  var LIMIT = 400000; // commands, so that an endless loop ends

  function Stop( kind, value ) {
    this.kind = kind;
    this.value = value;
  }

  // ------------------------------------------------------------------------
  // lists
  // ------------------------------------------------------------------------
  var ESC = { n: '\n', t: '\t', r: '\r', a: '\x07', b: '\b', f: '\f', v: '\v' };

  function unescape( c ) {
    return Object.prototype.hasOwnProperty.call( ESC, c ) ? ESC[c] : c;
  }

  /** Text of a Tcl list -> array of its elements. */
  function toList( text ) {
    var s = String( text );
    var out = [];
    var i = 0;
    var n = s.length;
    var depth;
    var cur;
    while( i<n ) {
      while( i<n&&/\s/.test( s[i] ) ) {
        i += 1;
      }
      if( i>=n ) {
        break;
      }
      cur = '';
      if( s[i]==='{' ) {
        depth = 1;
        i += 1;
        while( i<n ) {
          if( s[i]==='\\' ) {
            cur += s[i]+( s[i+1]||'' );
            i += 2;
            continue;
          }
          depth += s[i]==='{' ? 1 : ( s[i]==='}' ? -1 : 0 );
          if( depth===0 ) {
            break;
          }
          cur += s[i];
          i += 1;
        }
        i += 1;
      } else if( s[i]==='"' ) {
        i += 1;
        while( i<n&&s[i]!=='"' ) {
          if( s[i]==='\\' ) {
            i += 1;
            cur += unescape( s[i]||'' );
          } else {
            cur += s[i];
          }
          i += 1;
        }
        i += 1;
      } else {
        while( i<n&&!/\s/.test( s[i] ) ) {
          if( s[i]==='\\' ) {
            i += 1;
            cur += unescape( s[i]||'' );
          } else {
            cur += s[i];
          }
          i += 1;
        }
      }
      out.push( cur );
    }
    return out;
  }

  function balanced( s ) {
    var depth = 0;
    var i;
    for( i=0; i<s.length; i++ ) {
      if( s[i]==='\\' ) {
        i += 1;
        if( i>=s.length ) {
          return false;
        }
      } else {
        depth += s[i]==='{' ? 1 : ( s[i]==='}' ? -1 : 0 );
        if( depth<0 ) {
          return false;
        }
      }
    }
    return depth===0;
  }

  /** One element in the form in which it may stand in a list. */
  function quote( v, first ) {
    var s = String( v );
    var simple;
    if( s==='' ) {
      return '{}';
    }
    simple = !/[\s{}"\\$[\];]/.test( s )&&!( first&&s[0]==='#' );
    if( simple ) {
      return s;
    }
    if( balanced( s ) ) {
      return '{'+s+'}';
    }
    return s.replace( /[\s{}"\\$[\];]/g, function ( c ) { return c==='\n' ? '\\n' : ( c==='\t' ? '\\t' : '\\'+c ); } );
  }

  function fromList( list ) {
    return list.map( function ( v, i ) { return quote( v, i===0 ); } ).join( ' ' );
  }

  /** Pattern with * ? [a-z] -> regular expression. */
  function glob( pattern, nocase ) {
    var out = '';
    var i;
    var k;
    var c;
    for( i=0; i<pattern.length; i++ ) {
      c = pattern[i];
      k = c==='[' ? pattern.indexOf( ']', i+1 ) : -1;
      if( c==='*' ) {
        out += '[\\s\\S]*';
      } else if( c==='?' ) {
        out += '[\\s\\S]';
      } else if( k>0 ) {
        out += '['+pattern.slice( i+1, k ).replace( /[\\\]^]/g, '\\$&' )+']';
        i = k;
      } else if( c==='\\' ) {
        i += 1;
        out += ( pattern[i]||'\\' ).replace( /[.*+?^${}()|[\]\\/]/g, '\\$&' );
      } else {
        out += c.replace( /[.*+?^${}()|[\]\\/]/g, '\\$&' );
      }
    }
    return new RegExp( '^'+out+'$', nocase ? 'i' : '' );
  }

  // ------------------------------------------------------------------------
  // numbers
  // ------------------------------------------------------------------------
  /** { d: is a floating point number, v: value }, or null for other texts. */
  function number( text ) {
    var s = String( text ).trim();
    if( /^[+-]?\d+$/.test( s ) ) {
      return { d: false, v: Number( s ) };
    }
    if( /^[+-]?0[xX][0-9a-fA-F]+$/.test( s ) ) {
      return { d: false, v: s[0]==='-' ? -Number( s.slice( 1 ) ) : Number( s.replace( '+', '' ) ) };
    }
    if( /^[+-]?0[bB][01]+$/.test( s ) ) {
      return { d: false, v: ( s[0]==='-' ? -1 : 1 )*parseInt( s.replace( /^[+-]?0[bB]/, '' ), 2 ) };
    }
    if( /^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$/.test( s ) ) {
      return { d: true, v: Number( s ) };
    }
    return null;
  }

  function show( q ) {
    var s;
    if( typeof q==='string' ) {
      return q;
    }
    s = String( q.v );
    if( q.d&&Math.abs( q.v )>=1e17 ) {
      return q.v.toExponential();
    }
    return q.d&&/^-?\d+$/.test( s ) ? s+'.0' : s;
  }

  function truth( text ) {
    var s = String( text ).trim().toLowerCase();
    var q = number( s );
    var no;
    var yes;
    if( q ) {
      return q.v!==0;
    }
    yes = s==='true'||s==='yes'||s==='on';
    if( yes ) {
      return true;
    }
    no = s==='false'||s==='no'||s==='off';
    if( no ) {
      return false;
    }
    throw new Error( 'expected boolean value but got "'+text+'"' );
  }

  // ------------------------------------------------------------------------
  // the interpreter
  // ------------------------------------------------------------------------
  /** files: [{ n: name, t: text, by: 1 for a file that another one reads,
      env: values of the environment variables that it uses }]
      host: { call( name, args ) } returns the result, or undefined when it does
      not know the command. The commands of the language itself come first. */
  function Interp( files, host ) {
    var self = this;
    this.files = files;
    this.host = host;
    this.global = Object.create( null );
    files.forEach( function ( f ) {
      if( f.env ) {
        self.global.env = Object.assign( self.global.env||Object.create( null ), f.env );
      }
    } );
    this.frames = [this.global];
    this.procs = Object.create( null );
    this.trail = [];
    this.warns = [];
    this.count = 0;
    this.reading = [];
    this.used = {};
    this.first = {}; // files that were started by themselves
    this.inner = {}; // files that another one has read
  }

  var P = Interp.prototype;

  P.warn = function ( msg ) {
    var at = this.where();
    var last = at[at.length-1];
    this.warns.push( { m: msg, f: last ? last.f : -1, a: last ? last.a : 0 } );
  };

  /** Commands that are being executed, the outermost first: { f, a, b, n } */
  P.where = function () {
    return this.trail.filter( function ( q ) { return q.f>=0; } );
  };

  // ---- reading the text ----
  function blank( c ) {
    return c===' '||c==='\t'||c==='\r'||c==='\f'||c==='\v';
  }

  /** Position after a braced word that starts at i. */
  function braces( t, i, end ) {
    var depth = 0;
    while( i<end ) {
      if( t[i]==='\\' ) {
        i += 2;
        continue;
      }
      depth += t[i]==='{' ? 1 : ( t[i]==='}' ? -1 : 0 );
      i += 1;
      if( depth===0 ) {
        return i;
      }
    }
    throw new Error( 'missing close-brace' );
  }

  function quotes( t, i, end ) {
    i += 1;
    while( i<end ) {
      if( t[i]==='\\' ) {
        i += 2;
      } else if( t[i]==='[' ) {
        i = brackets( t, i, end );
      } else if( t[i]==='"' ) {
        return i+1;
      } else {
        i += 1;
      }
    }
    throw new Error( 'missing "' );
  }

  /** Position after a command in brackets that starts at i. */
  function brackets( t, i, end ) {
    var start = true;
    i += 1;
    while( i<end ) {
      if( t[i]==='\\' ) {
        i += 2;
        start = false;
      } else if( t[i]===']' ) {
        return i+1;
      } else if( t[i]==='[' ) {
        i = brackets( t, i, end );
        start = false;
      } else if( t[i]==='{'&&start ) {
        i = braces( t, i, end );
        start = false;
      } else if( t[i]==='"'&&start ) {
        i = quotes( t, i, end );
        start = false;
      } else {
        start = blank( t[i] )||t[i]==='\n'||t[i]===';';
        i += 1;
      }
    }
    throw new Error( 'missing close-bracket' );
  }

  /** One command from position i: { w: words, a, b: text range, n: next position }
      A word is { k: kind, a, b: range of its contents, x: to be expanded } */
  function command( t, i, end ) {
    var words = [];
    var a = -1;
    var b = i;
    var w;
    var j;
    var spread;
    var skip;
    while( i<end ) {
      if( t[i]==='\\'&&t[i+1]==='\n' ) {
        i += 2;
        continue;
      }
      skip = blank( t[i] )||( !words.length&&( t[i]==='\n'||t[i]===';' ) );
      if( skip ) {
        i += 1;
        continue;
      }
      if( t[i]==='\n'||t[i]===';' ) {
        i += 1;
        break;
      }
      if( t[i]==='#'&&!words.length ) {
        while( i<end&&t[i]!=='\n' ) {
          i += t[i]==='\\' ? 2 : 1;
        }
        continue;
      }
      if( a<0 ) {
        a = i;
      }
      w = { k: 'bare', a: i, b: i, x: false };
      spread = t.slice( i, i+3 )==='{*}'&&i+3<end&&!/\s/.test( t[i+3] );
      if( spread ) {
        w.x = true;
        i += 3;
        w.a = i;
      }
      if( t[i]==='{' ) {
        j = braces( t, i, end );
        w.k = 'brace';
        w.a = i+1;
        w.b = j-1;
        i = j;
      } else if( t[i]==='"' ) {
        j = quotes( t, i, end );
        w.k = 'quote';
        w.a = i+1;
        w.b = j-1;
        i = j;
      } else {
        i = bare( t, i, end );
        w.b = i;
      }
      b = i;
      words.push( w );
    }
    return { w: words, a: a, b: b, n: i };
  }

  function bare( t, i, end ) {
    while( i<end ) {
      if( t[i]==='\\' ) {
        if( t[i+1]==='\n' ) {
          break;
        }
        i += 2;
      } else if( t[i]==='[' ) {
        i = brackets( t, i, end );
      } else if( t[i]==='$'&&t[i+1]==='{' ) {
        i = t.indexOf( '}', i )+1||end;
      } else if( /[\s;]/.test( t[i] ) ) {
        break;
      } else {
        i += 1;
      }
    }
    return Math.min( i, end );
  }

  // ---- variables ----
  function split( name ) {
    var m = /^([^(]*)\(([\s\S]*)\)$/.exec( name );
    return m ? [m[1], m[2]] : [name, null];
  }

  P.frame = function ( name ) {
    var top = this.frames[this.frames.length-1];
    if( name.slice( 0, 2 )==='::' ) {
      return [this.global, name.slice( 2 )];
    }
    if( top.$link&&top.$link[name] ) {
      return top.$link[name];
    }
    return [top, name];
  };

  P.look = function ( name ) {
    var q = split( name );
    var f = this.frame( q[0] );
    var v = f[0][f[1]];
    if( q[1]===null ) {
      return typeof v==='string' ? v : undefined;
    }
    return v&&typeof v==='object' ? v[q[1]] : undefined;
  };

  P.get = function ( name ) {
    var v = this.look( name );
    if( v===undefined ) {
      throw new Error( 'can\'t read "'+name+'": no such variable' );
    }
    return v;
  };

  P.set = function ( name, value ) {
    var q = split( name );
    var f = this.frame( q[0] );
    if( q[1]===null ) {
      f[0][f[1]] = value;
    } else {
      if( !f[0][f[1]]||typeof f[0][f[1]]!=='object' ) {
        f[0][f[1]] = Object.create( null );
      }
      f[0][f[1]][q[1]] = value;
    }
    return value;
  };

  P.unset = function ( name ) {
    var q = split( name );
    var f = this.frame( q[0] );
    if( q[1]===null ) {
      delete f[0][f[1]];
    } else if( f[0][f[1]] ) {
      delete f[0][f[1]][q[1]];
    }
  };

  // ---- substitution ----
  /** Value of $name, ${name} or $name(index) at position i: [value, next] */
  P.variable = function ( src, i, end ) {
    var t = src.t;
    var m;
    var j;
    if( t[i+1]==='{' ) {
      j = t.indexOf( '}', i );
      return [this.get( t.slice( i+2, j ) ), j+1];
    }
    m = /^(?:::)?\w+(?:::\w+)*/.exec( t.slice( i+1, end ) );
    if( !m ) {
      return ['$', i+1];
    }
    j = i+1+m[0].length;
    if( t[j]==='('&&j<end ) {
      m[1] = close( t, j, end );
      return [this.get( m[0]+'('+this.subst( src, j+1, m[1] )+')' ), m[1]+1];
    }
    return [this.get( m[0] ), j];
  };

  function close( t, i, end ) {
    var depth = 0;
    while( i<end ) {
      if( t[i]==='\\' ) {
        i += 1;
      } else {
        depth += t[i]==='(' ? 1 : ( t[i]===')' ? -1 : 0 );
        if( depth===0 ) {
          return i;
        }
      }
      i += 1;
    }
    throw new Error( 'missing )' );
  }

  P.subst = function ( src, a, b ) {
    var t = src.t;
    var out = '';
    var i = a;
    var q;
    var j;
    while( i<b ) {
      if( t[i]==='\\' ) {
        if( t[i+1]==='\n' ) {
          i += 2;
          while( i<b&&blank( t[i] ) ) {
            i += 1;
          }
          out += ' ';
        } else {
          out += unescape( t[i+1]||'\\' );
          i += 2;
        }
      } else if( t[i]==='$' ) {
        q = this.variable( src, i, b );
        out += q[0];
        i = q[1];
      } else if( t[i]==='[' ) {
        j = brackets( t, i, b );
        out += this.script( src, i+1, j-1 );
        i = j;
      } else {
        out += t[i];
        i += 1;
      }
    }
    return out;
  };

  /** Value of a word, together with the place it comes from. */
  P.word = function ( src, w ) {
    var v;
    if( w.k==='brace' ) {
      v = src.t.slice( w.a, w.b );
      return { v: v.indexOf( '\\\n' )<0 ? v : v.replace( /\\\n[ \t]*/g, ' ' ), src: src, a: w.a, b: w.b };
    }
    return { v: this.subst( src, w.a, w.b ), src: null, a: 0, b: 0 };
  };

  // ---- execution ----
  P.script = function ( src, a, b ) {
    var i = a;
    var out = '';
    var c;
    while( i<b ) {
      c = command( src.t, i, b );
      i = c.n;
      if( c.w.length ) {
        out = this.step( src, c );
      }
    }
    return out;
  };

  /** Run the text of a word as a script. */
  P.body = function ( w ) {
    return w.src ? this.script( w.src, w.a, w.b ) : this.script( { t: w.v, f: -1 }, 0, w.v.length );
  };

  P.step = function ( src, c ) {
    var self = this;
    var words = [];
    var out;
    this.count += 1;
    if( this.count>LIMIT ) {
      throw new Stop( 'limit', '' );
    }
    this.trail.push( { f: src.f, a: c.a, b: c.b, n: '' } );
    try {
      c.w.forEach( function ( w ) {
        var v = self.word( src, w );
        if( w.x ) {
          toList( v.v ).forEach( function ( x ) { words.push( { v: x, src: null, a: 0, b: 0 } ); } );
        } else {
          words.push( v );
        }
      } );
      this.trail[this.trail.length-1].n = words[0].v;
      out = this.run( words );
    } finally {
      this.trail.pop();
    }
    return out;
  };

  P.run = function ( words ) {
    var name = words[0].v.replace( /^::/, '' );
    var args = words.slice( 1 );
    var out;
    var texts;
    if( this.procs[name] ) {
      return this.proc( name, args );
    }
    if( Object.prototype.hasOwnProperty.call( CMD, name ) ) {
      out = CMD[name].call( this, args );
      return out===undefined ? '' : String( out );
    }
    texts = args.map( function ( w ) { return w.v; } );
    out = this.host.call( name, texts );
    if( out===undefined ) {
      // a bus index without braces: data[3] or data[*]
      if( /^-?\d+(:-?\d+)?$|^\*$/.test( name )&&!args.length ) {
        return '['+name+']';
      }
      throw new Error( 'unknown command "'+name+'"' );
    }
    return String( out );
  };

  P.proc = function ( name, args ) {
    var self = this;
    var p = this.procs[name];
    var frame = Object.create( null );
    var out = '';
    frame.$link = Object.create( null );
    p.args.forEach( function ( q, i ) {
      if( i===p.args.length-1&&q[0]==='args' ) {
        frame.args = fromList( args.slice( i ).map( function ( w ) { return w.v; } ) );
      } else if( args[i] ) {
        frame[q[0]] = args[i].v;
      } else if( q.length>1 ) {
        frame[q[0]] = q[1];
      } else {
        throw new Error( 'wrong # args: should be "'+name+' '+p.args.map( function ( x ) { return x[0]; } ).join( ' ' )+'"' );
      }
    } );
    if( this.frames.length>200 ) {
      throw new Error( 'too many nested calls' );
    }
    this.frames.push( frame );
    try {
      out = self.body( p.body );
    } catch( err ) {
      if( !( err instanceof Stop )||err.kind!=='return' ) {
        throw err;
      }
      out = err.value;
    } finally {
      this.frames.pop();
    }
    return out;
  };

  /** Parts of a path without . and .., null when it leads out of the texts. */
  function tidy( parts ) {
    var out = [];
    var lost = false;
    parts.forEach( function ( s ) {
      if( s==='..' ) {
        lost = lost||!out.length;
        out.pop();
      } else if( s&&s!=='.' ) {
        out.push( s );
      }
    } );
    return lost ? null : out;
  }

  /** Parts of a path that is relative to the file that is being read. */
  P.near = function ( path ) {
    var here = this.reading.length ? this.files[this.reading[this.reading.length-1]].n.split( '/' ).slice( 0, -1 ) : [];
    return path[0]==='/' ? null : tidy( here.concat( path.split( '/' ) ) );
  };

  /** Read a file that belongs to the texts. It is looked for beside the file
      that names it. Folders can have been moved: otherwise the longest common
      end of the path decides. */
  P.include = function ( name ) {
    var path = name.replace( /\\/g, '/' );
    var want = path.split( '/' ).filter( function ( s ) { return s&&s!=='.'&&s!=='..'; } );
    var exact = [this.near( path ), tidy( path.split( '/' ) )].map( function ( q ) { return q ? q.join( '/' ) : ''; } );
    var best = -1;
    var size = 0;
    exact.forEach( function ( q ) {
      best = best<0&&q ? this.files.map( function ( f ) { return f.n; } ).indexOf( q ) : best;
    }, this );
    if( best>=0 ) {
      this.file( best );
      return true;
    }
    this.files.forEach( function ( f, i ) {
      var have = f.n.split( '/' );
      var n = 0;
      while( n<want.length&&n<have.length&&want[want.length-1-n]===have[have.length-1-n] ) {
        n += 1;
      }
      if( n>size ) {
        best = i;
        size = n;
      }
    } );
    if( best<0 ) {
      return false;
    }
    this.file( best );
    return true;
  };

  P.file = function ( k ) {
    if( this.reading.indexOf( k )>=0 ) {
      throw new Error( 'the file reads itself: '+this.files[k].n );
    }
    this.used[k] = 1;
    ( this.reading.length ? this.inner : this.first )[k] = 1;
    this.reading.push( k );
    try {
      this.text( { t: this.files[k].t, f: k } );
    } finally {
      this.reading.pop();
    }
  };

  /** Do something that leaves the variables as they were. */
  P.apart = function ( fn ) {
    var all = this.global;
    var was = Object.create( null );
    Object.keys( all ).forEach( function ( n ) { was[n] = all[n]&&typeof all[n]==='object' ? Object.assign( Object.create( null ), all[n] ) : all[n]; } );
    try {
      return fn();
    } finally {
      Object.keys( all ).forEach( function ( n ) { delete all[n]; } );
      Object.assign( all, was );
    }
  };

  /** All commands of a file. An error ends one command, not the file. */
  P.text = function ( src ) {
    var i = 0;
    var c;
    while( i<src.t.length ) {
      try {
        c = command( src.t, i, src.t.length );
      } catch( err ) {
        this.warns.push( { m: err.message, f: src.f, a: i } );
        return;
      }
      i = c.n;
      if( !c.w.length ) {
        continue;
      }
      try {
        this.step( src, c );
      } catch( err ) {
        if( err instanceof Stop ) {
          if( err.kind==='limit' ) {
            throw err;
          }
          if( err.kind==='return' ) {
            return;
          }
        } else {
          this.warns.push( { m: err.message, f: src.f, a: c.a } );
        }
      }
    }
  };

  P.start = function () {
    var self = this;
    try {
      this.files.forEach( function ( f, k ) {
        if( !f.by&&!self.used[k] ) {
          self.file( k );
        }
      } );
    } catch( err ) {
      if( !( err instanceof Stop ) ) {
        throw err;
      }
      this.warns.push( { m: 'stopped after '+LIMIT+' commands', f: -1, a: 0 } );
    }
    return this;
  };

  // ------------------------------------------------------------------------
  // expressions
  // ------------------------------------------------------------------------
  var LEVELS = [['||'], ['&&'], ['|'], ['^'], ['&'], ['==', '!=', 'eq', 'ne', 'in', 'ni'], ['<=', '>=', '<<', '>>', '<', '>'], ['+', '-'], ['*', '/', '%'], ['**']];
  // shifts bind stronger than comparisons, they are sorted out below
  LEVELS.splice( 6, 1, ['<=', '>=', '<', '>'], ['<<', '>>'] );

  P.expr = function ( src, a, b ) {
    var self = this;
    var t = src.t;
    var i = a;
    var live = 1; // the side that is not needed is read but not computed

    function skip() {
      while( i<b&&( /\s/.test( t[i] )||( t[i]==='\\'&&t[i+1]==='\n' ) ) ) {
        i += t[i]==='\\' ? 2 : 1;
      }
    }
    function op( list ) {
      var hit;
      skip();
      hit = list.filter( function ( o ) {
        var word = /^[a-z]/.test( o );
        var next = t[i+o.length]||'';
        if( t.slice( i, i+o.length )!==o||i+o.length>b ) {
          return false;
        }
        if( word ) {
          return !/\w/.test( next );
        }
        // no part of a longer operator
        return !( /^[|&*<>]$/.test( o )&&next===o )&&!( /^[<>]$/.test( o )&&next==='=' );
      } )[0];
      if( hit ) {
        i += hit.length;
      }
      return hit;
    }
    function num( v ) {
      var q = typeof v==='string' ? number( v ) : v;
      if( !q ) {
        throw new Error( 'can\'t use non-numeric string "'+v+'" as operand' );
      }
      return q;
    }
    function flag( v ) {
      return { d: false, v: v ? 1 : 0 };
    }
    function isTrue( v ) {
      return typeof v==='string' ? truth( v ) : v.v!==0;
    }
    function compute( o, x, y ) {
      var p;
      var q;
      var d;
      var v;
      var zero;
      if( o==='eq'||o==='ne' ) {
        return flag( ( show( x )===show( y ) )===( o==='eq' ) );
      }
      if( o==='in'||o==='ni' ) {
        return flag( ( toList( show( y ) ).indexOf( show( x ) )>=0 )===( o==='in' ) );
      }
      p = typeof x==='string' ? number( x ) : x;
      q = typeof y==='string' ? number( y ) : y;
      if( /^(==|!=|<|>|<=|>=)$/.test( o ) ) {
        v = p&&q ? p.v-q.v : ( show( x )<show( y ) ? -1 : ( show( x )>show( y ) ? 1 : 0 ) );
        return flag( { '==': v===0, '!=': v!==0, '<': v<0, '>': v>0, '<=': v<=0, '>=': v>=0 }[o] );
      }
      p = num( x );
      q = num( y );
      d = p.d||q.d;
      zero = ( o==='/'||o==='%' )&&q.v===0;
      if( zero ) {
        throw new Error( 'divide by zero' );
      }
      switch( o ) {
        case '+': return { d: d, v: p.v+q.v };
        case '-': return { d: d, v: p.v-q.v };
        case '*': return { d: d, v: p.v*q.v };
        case '/': return { d: d, v: d ? p.v/q.v : Math.floor( p.v/q.v ) };
        case '%': return { d: false, v: p.v-q.v*Math.floor( p.v/q.v ) };
        case '**': return { d: d, v: d ? Math.pow( p.v, q.v ) : Math.trunc( Math.pow( p.v, q.v ) ) };
        case '<<': return { d: false, v: p.v*Math.pow( 2, q.v ) };
        case '>>': return { d: false, v: Math.floor( p.v/Math.pow( 2, q.v ) ) };
        case '&': return { d: false, v: p.v&q.v };
        case '|': return { d: false, v: p.v|q.v };
        default: return { d: false, v: p.v^q.v };
      }
    }
    function level( k ) {
      var x;
      var y;
      var o;
      if( k>=LEVELS.length ) {
        return unary();
      }
      x = level( k+1 );
      for( o=op( LEVELS[k] ); o; o=op( LEVELS[k] ) ) {
        if( o==='&&'||o==='||' ) {
          y = live&&isTrue( x );
          live = live&&( y===( o==='&&' ) ) ? live : 0;
          x = level( k+1 );
          x = flag( live ? isTrue( x ) : y );
          live = 1;
          continue;
        }
        y = level( o==='**' ? k : k+1 );
        x = live ? compute( o, x, y ) : flag( 0 );
      }
      return x;
    }
    function unary() {
      var c;
      var v;
      var sign;
      skip();
      c = t[i];
      if( c==='!'&&t[i+1]!=='=' ) {
        i += 1;
        v = unary();
        return live ? flag( !isTrue( v ) ) : flag( 0 );
      }
      sign = c==='-'||c==='+'||c==='~';
      if( sign ) {
        i += 1;
        v = unary();
        if( !live ) {
          return flag( 0 );
        }
        v = num( v );
        return { d: v.d, v: c==='-' ? -v.v : ( c==='~' ? ~v.v : v.v ) };
      }
      return primary();
    }
    function primary() {
      var c;
      var j;
      var v;
      var m;
      skip();
      c = t[i];
      if( i>=b ) {
        throw new Error( 'missing operand' );
      }
      if( c==='(' ) {
        i += 1;
        v = choice();
        skip();
        if( t[i]!==')' ) {
          throw new Error( 'missing )' );
        }
        i += 1;
        return v;
      }
      if( c==='$' ) {
        v = live ? self.variable( src, i, b ) : ['0', i];
        if( live ) {
          i = v[1];
        } else {
          m = /^\$(\{[^}]*\}|[\w:]+)/.exec( t.slice( i, b ) );
          i += m ? m[0].length : 1;
          if( t[i]==='(' ) {
            i = close( t, i, b )+1;
          }
        }
        return number( v[0] )||v[0];
      }
      if( c==='[' ) {
        j = brackets( t, i, b );
        v = live ? self.script( src, i+1, j-1 ) : '0';
        i = j;
        return number( v )||v;
      }
      if( c==='"' ) {
        j = quotes( t, i, b );
        v = live ? self.subst( src, i+1, j-1 ) : '';
        i = j;
        return v;
      }
      if( c==='{' ) {
        j = braces( t, i, b );
        v = t.slice( i+1, j-1 );
        i = j;
        return v;
      }
      m = /^(0[xX][0-9a-fA-F]+|0[bB][01]+|(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?)/.exec( t.slice( i, b ) );
      if( m ) {
        i += m[0].length;
        return number( m[0] );
      }
      m = /^[A-Za-z_]\w*/.exec( t.slice( i, b ) );
      if( !m ) {
        throw new Error( 'syntax error in expression "'+t.slice( a, b )+'"' );
      }
      i += m[0].length;
      skip();
      if( t[i]==='(' ) {
        return call( m[0] );
      }
      if( /^(true|false|yes|no|on|off)$/i.test( m[0] ) ) {
        return m[0];
      }
      throw new Error( 'invalid bareword "'+m[0]+'" in expression' );
    }
    function call( name ) {
      var args = [];
      var v;
      i += 1;
      skip();
      while( t[i]!==')' ) {
        args.push( choice() );
        skip();
        if( t[i]===',' ) {
          i += 1;
          skip();
        } else if( t[i]!==')' ) {
          throw new Error( 'missing )' );
        }
      }
      i += 1;
      if( !live ) {
        return flag( 0 );
      }
      args = args.map( num );
      v = args.map( function ( q ) { return q.v; } );
      switch( name ) {
        case 'int': case 'wide': case 'entier': return { d: false, v: Math.trunc( v[0] ) };
        case 'double': return { d: true, v: v[0] };
        case 'round': return { d: false, v: v[0]<0 ? -Math.round( -v[0] ) : Math.round( v[0] ) };
        case 'abs': return { d: args[0].d, v: Math.abs( v[0] ) };
        case 'max': return args.reduce( function ( x, y ) { return y.v>x.v ? y : x; } );
        case 'min': return args.reduce( function ( x, y ) { return y.v<x.v ? y : x; } );
        case 'bool': return flag( v[0]!==0 );
        default:
          if( typeof Math[name==='ceil'||name==='floor' ? name : ( name==='fmod' ? 'abs' : name )]!=='function' ) {
            throw new Error( 'unknown math function "'+name+'"' );
          }
          return { d: true, v: name==='fmod' ? v[0]%v[1] : Math[name].apply( null, v ) };
      }
    }
    function choice() {
      var c = level( 0 );
      var x;
      var y;
      var yes;
      skip();
      if( t[i]!=='?' ) {
        return c;
      }
      i += 1;
      yes = live&&isTrue( c );
      x = side( live&&yes );
      skip();
      if( t[i]!==':' ) {
        throw new Error( 'missing : in expression' );
      }
      i += 1;
      y = side( live&&!yes );
      return yes ? x : y;
    }
    function side( on ) {
      var was = live;
      var v;
      live = on ? 1 : 0;
      v = choice();
      live = was;
      return v;
    }
    a = choice();
    skip();
    if( i<b ) {
      throw new Error( 'syntax error in expression "'+t.slice( i, b )+'"' );
    }
    return a;
  };

  /** Value of the arguments of expr, or of the condition of if and while. */
  P.calc = function ( args ) {
    var text;
    if( args.length===1&&args[0].src ) {
      return this.expr( args[0].src, args[0].a, args[0].b );
    }
    text = args.map( function ( w ) { return w.v; } ).join( ' ' );
    return this.expr( { t: text, f: -1 }, 0, text.length );
  };

  P.test = function ( w ) {
    var v = this.calc( [w] );
    return typeof v==='string' ? truth( v ) : v.v!==0;
  };

  // ------------------------------------------------------------------------
  // commands of the language
  // ------------------------------------------------------------------------
  function texts( args ) {
    return args.map( function ( w ) { return w.v; } );
  }

  /** Position in a list or text: number, end, end-1 */
  function place( text, n ) {
    var m = /^\s*(end|\d+|-\d+)?\s*([+-]\s*\d+)?\s*$/.exec( text );
    var base;
    if( !m ) {
      throw new Error( 'bad index "'+text+'"' );
    }
    base = m[1]==='end' ? n-1 : Number( m[1]||0 );
    return base+Number( ( m[2]||'0' ).replace( /\s/g, '' ) );
  }

  /** Run the body of a loop. True when the loop has to end. */
  P.round = function ( w ) {
    try {
      this.body( w );
    } catch( err ) {
      if( err instanceof Stop&&err.kind==='break' ) {
        return true;
      }
      if( !( err instanceof Stop&&err.kind==='continue' ) ) {
        throw err;
      }
    }
    return false;
  };

  function format( list ) {
    var k = 1;
    return list[0].replace( /%(-?0?\+?)(\d*|\*)(?:\.(\d+))?([lh]?)([a-zA-Z%])/g, function ( all, flags, width, digits, size, type ) {
      var v;
      var q;
      var plus;
      if( type==='%' ) {
        return '%';
      }
      if( width==='*' ) {
        width = list[k];
        k += 1;
      }
      v = list[k]===undefined ? '' : list[k];
      k += 1;
      q = number( v );
      if( 'dixXobu'.indexOf( type )>=0 ) {
        if( !q ) {
          throw new Error( 'expected integer but got "'+v+'"' );
        }
        v = Math.trunc( q.v ).toString( { x: 16, X: 16, o: 8, b: 2 }[type]||10 );
        v = type==='X' ? v.toUpperCase() : v;
      } else if( 'feEgG'.indexOf( type )>=0 ) {
        if( !q ) {
          throw new Error( 'expected floating-point number but got "'+v+'"' );
        }
        if( type==='f' ) {
          v = q.v.toFixed( digits===undefined ? 6 : Number( digits ) );
        } else if( type==='e'||type==='E' ) {
          v = q.v.toExponential( digits===undefined ? 6 : Number( digits ) ).replace( /e([+-])(\d)$/, 'e$10$2' );
        } else {
          v = String( Number( q.v.toPrecision( Number( digits )||6 ) ) );
        }
      } else if( digits!==undefined ) {
        v = v.slice( 0, Number( digits ) );
      }
      plus = flags.indexOf( '+' )>=0&&q&&q.v>=0;
      if( plus ) {
        v = '+'+v;
      }
      while( v.length<Number( width||0 ) ) {
        v = flags.indexOf( '-' )>=0 ? v+' ' : ( flags.indexOf( '0' )>=0 ? '0' : ' ' )+v;
      }
      return v;
    } );
  }

  /** Options in front of the arguments: { o: options, a: arguments } */
  function options( list, withValue ) {
    var out = { o: {}, a: list.slice() };
    while( out.a.length&&/^-[a-z-]/.test( out.a[0] ) ) {
      if( out.a[0]==='--' ) {
        out.a.shift();
        break;
      }
      if( ( withValue||[] ).indexOf( out.a[0] )>=0 ) {
        out.o[out.a[0]] = out.a[1];
        out.a.shift();
      } else {
        out.o[out.a[0]] = true;
      }
      out.a.shift();
    }
    return out;
  }

  function regex( text, flags ) {
    var s = text.replace( /\\[mM]/g, '\\b' ).replace( /\\y/g, '\\b' ).replace( /\[\[:alpha:\]\]/g, '[A-Za-z]' ).replace( /\[:digit:\]/g, '0-9' ).replace( /\[:alnum:\]/g, 'A-Za-z0-9' ).replace( /\[:space:\]/g, '\\s' );
    if( /^\(\?i\)/.test( s ) ) {
      s = s.slice( 4 );
      flags += 'i';
    }
    return new RegExp( s, flags );
  }

  var STRING = {
    length: function ( a ) { return a[0].length; }
   ,index: function ( a ) { return a[0].charAt( place( a[1], a[0].length ) ); }
   ,range: function ( a ) { return a[0].slice( Math.max( 0, place( a[1], a[0].length ) ), Math.max( 0, place( a[2], a[0].length )+1 ) ); }
   ,tolower: function ( a ) { return a[0].toLowerCase(); }
   ,toupper: function ( a ) { return a[0].toUpperCase(); }
   ,totitle: function ( a ) { return a[0].charAt( 0 ).toUpperCase()+a[0].slice( 1 ).toLowerCase(); }
   ,trim: function ( a ) { return cut( a, true, true ); }
   ,trimleft: function ( a ) { return cut( a, true, false ); }
   ,trimright: function ( a ) { return cut( a, false, true ); }
   ,reverse: function ( a ) { return a[0].split( '' ).reverse().join( '' ); }
   ,repeat: function ( a ) { return new Array( Math.max( 0, Number( a[1] ) )+1 ).join( a[0] ); }
   ,first: function ( a ) { return a[1].indexOf( a[0], a[2] ? place( a[2], a[1].length ) : 0 ); }
   ,last: function ( a ) { return a[1].lastIndexOf( a[0] ); }
   ,cat: function ( a ) { return a.join( '' ); }
   ,compare: function ( a ) {
      var q = options( a );
      var p = q.o['-nocase'] ? q.a.map( function ( s ) { return s.toLowerCase(); } ) : q.a;
      return p[0]<p[1] ? -1 : ( p[0]>p[1] ? 1 : 0 );
    }
   ,equal: function ( a ) { return STRING.compare( a )===0 ? 1 : 0; }
   ,match: function ( a ) {
      var q = options( a );
      return glob( q.a[0], q.o['-nocase'] ).test( q.a[1] ) ? 1 : 0;
    }
   ,map: function ( a ) {
      var q = options( a );
      var pairs = toList( q.a[0] );
      var s = q.a[1];
      var out = '';
      var i = 0;
      var k;
      var hit;
      while( i<s.length ) {
        hit = false;
        for( k=0; k<pairs.length&&!hit; k+=2 ) {
          if( pairs[k]!==''&&s.substr( i, pairs[k].length )===pairs[k] ) {
            out += pairs[k+1];
            i += pairs[k].length;
            hit = true;
          }
        }
        if( !hit ) {
          out += s[i];
          i += 1;
        }
      }
      return out;
    }
   ,replace: function ( a ) { return a[0].slice( 0, place( a[1], a[0].length ) )+( a[3]||'' )+a[0].slice( place( a[2], a[0].length )+1 ); }
   ,is: function ( a ) {
      var s = a[a.length-1];
      var q = number( s );
      var ok = {
        integer: !!q&&!q.d, wideinteger: !!q&&!q.d, entier: !!q&&!q.d, double: !!q, digit: /^\d+$/.test( s ), alpha: /^[A-Za-z]+$/.test( s )
       ,alnum: /^[A-Za-z0-9]+$/.test( s ), space: /^\s+$/.test( s ), upper: /^[A-Z]+$/.test( s ), lower: /^[a-z]+$/.test( s ), xdigit: /^[0-9a-fA-F]+$/.test( s )
       ,boolean: /^(true|false|yes|no|on|off|0|1)$/i.test( s ), 'true': /^(true|yes|on|1)$/i.test( s ), 'false': /^(false|no|off|0)$/i.test( s ), list: true, ascii: true
      }[a[0]];
      return ok||( s===''&&a.indexOf( '-strict' )<0 ) ? 1 : 0;
    }
  };

  function cut( a, left, right ) {
    var set = a[1]===undefined ? ' \t\n\r\f\v' : a[1];
    var i = 0;
    var j = a[0].length;
    while( left&&i<j&&set.indexOf( a[0][i] )>=0 ) {
      i += 1;
    }
    while( right&&j>i&&set.indexOf( a[0][j-1] )>=0 ) {
      j -= 1;
    }
    return a[0].slice( i, j );
  }

  /** Dictionaries keep their order, like the lists they are written as. */
  function toDict( text ) {
    var list = toList( text );
    var out = [];
    var i;
    for( i=0; i+1<list.length; i+=2 ) {
      put( out, list[i], list[i+1] );
    }
    return out;
  }

  function put( dict, key, value ) {
    var old = dict.filter( function ( q ) { return q[0]===key; } )[0];
    if( old ) {
      old[1] = value;
    } else {
      dict.push( [key, value] );
    }
  }

  function fromDict( dict ) {
    return fromList( dict.reduce( function ( all, q ) { return all.concat( q ); }, [] ) );
  }

  function dig( text, keys ) {
    return keys.reduce( function ( t, key ) {
      var hit = t===undefined ? null : toDict( t ).filter( function ( q ) { return q[0]===key; } )[0];
      return hit ? hit[1] : undefined;
    }, text );
  }

  function bury( text, keys, value ) {
    var d = toDict( text );
    var inner = keys.length>1 ? bury( dig( text, [keys[0]] )||'', keys.slice( 1 ), value ) : value;
    put( d, keys[0], inner );
    return fromDict( d );
  }

  function sorted( list, o ) {
    var out;
    function key( s ) {
      var l;
      if( o['-index']===undefined ) {
        return s;
      }
      l = toList( s );
      return l[place( o['-index'], l.length )];
    }
    function dict( a, b ) {
      var x = a.toLowerCase().match( /\d+|\D+/g )||[];
      var y = b.toLowerCase().match( /\d+|\D+/g )||[];
      var i;
      var d;
      for( i=0; i<Math.min( x.length, y.length ); i++ ) {
        d = /^\d/.test( x[i] )&&/^\d/.test( y[i] ) ? Number( x[i] )-Number( y[i] ) : ( x[i]<y[i] ? -1 : ( x[i]>y[i] ? 1 : 0 ) );
        if( d ) {
          return d;
        }
      }
      return x.length-y.length;
    }
    out = list.map( function ( s, i ) { return [key( s ), i, s]; } ).sort( function ( p, q ) {
      var d;
      if( o['-integer']||o['-real'] ) {
        d = Number( p[0] )-Number( q[0] );
      } else if( o['-dictionary'] ) {
        d = dict( p[0], q[0] );
      } else {
        d = p[0]<q[0] ? -1 : ( p[0]>q[0] ? 1 : 0 );
      }
      return ( o['-decreasing'] ? -d : d )||p[1]-q[1];
    } );
    if( o['-unique'] ) {
      // the last one of equal elements stays
      out = out.filter( function ( p, i ) { return i===out.length-1||out[i+1][0]!==p[0]; } );
    }
    return out.map( function ( p ) { return p[2]; } );
  }

  var CMD = {
    set: function ( a ) { return a.length>1 ? this.set( a[0].v, a[1].v ) : this.get( a[0].v ); }
   ,unset: function ( a ) {
      var self = this;
      texts( a ).forEach( function ( n ) {
        if( n[0]!=='-' ) {
          self.unset( n );
        }
      } );
    }
   ,append: function ( a ) { return this.set( a[0].v, ( this.look( a[0].v )||'' )+texts( a.slice( 1 ) ).join( '' ) ); }
   ,lappend: function ( a ) {
      var old = this.look( a[0].v );
      var more = fromList( texts( a.slice( 1 ) ) );
      return this.set( a[0].v, old ? old+( more ? ' '+more : '' ) : more );
    }
   ,incr: function ( a ) { return this.set( a[0].v, String( Number( this.look( a[0].v )||0 )+( a[1] ? Number( a[1].v ) : 1 ) ) ); }
   ,list: function ( a ) { return fromList( texts( a ) ); }
   ,concat: function ( a ) { return texts( a ).map( function ( s ) { return s.trim(); } ).filter( Boolean ).join( ' ' ); }
   ,llength: function ( a ) { return toList( a[0].v ).length; }
   ,lindex: function ( a ) {
      var path = a.length>2 ? texts( a.slice( 1 ) ) : ( a[1] ? toList( a[1].v ) : [] );
      return path.reduce( function ( t, k ) {
        var l = toList( t );
        var v = l[place( k, l.length )];
        return v===undefined ? '' : v;
      }, a[0].v );
    }
   ,lrange: function ( a ) {
      var l = toList( a[0].v );
      return fromList( l.slice( Math.max( 0, place( a[1].v, l.length ) ), Math.max( 0, place( a[2].v, l.length )+1 ) ) );
    }
   ,linsert: function ( a ) {
      var l = toList( a[0].v );
      l.splice.apply( l, [a[1].v==='end' ? l.length : place( a[1].v, l.length ), 0].concat( texts( a.slice( 2 ) ) ) );
      return fromList( l );
    }
   ,lreplace: function ( a ) {
      var l = toList( a[0].v );
      var i = Math.max( 0, place( a[1].v, l.length ) );
      l.splice.apply( l, [i, Math.max( 0, place( a[2].v, l.length )-i+1 )].concat( texts( a.slice( 3 ) ) ) );
      return fromList( l );
    }
   ,lreverse: function ( a ) { return fromList( toList( a[0].v ).reverse() ); }
   ,lrepeat: function ( a ) {
      var out = [];
      var i;
      for( i=0; i<Number( a[0].v ); i++ ) {
        out = out.concat( texts( a.slice( 1 ) ) );
      }
      return fromList( out );
    }
   ,lassign: function ( a ) {
      var self = this;
      var l = toList( a[0].v );
      a.slice( 1 ).forEach( function ( w, i ) { self.set( w.v, l[i]||'' ); } );
      return fromList( l.slice( a.length-1 ) );
    }
   ,lsort: function ( a ) {
      var q = options( texts( a ), ['-index', '-command'] );
      return fromList( sorted( toList( q.a[0] ), q.o ) );
    }
   ,lsearch: function ( a ) {
      var q = options( texts( a ), ['-index', '-start'] );
      var l = toList( q.a[0] );
      var re = q.o['-regexp'] ? regex( q.a[1], '' ) : ( q.o['-exact'] ? null : glob( q.a[1], q.o['-nocase'] ) );
      var hits = [];
      l.forEach( function ( s, i ) {
        if( ( re ? re.test( s ) : s===q.a[1] )!==!!q.o['-not'] ) {
          hits.push( q.o['-inline'] ? s : i );
        }
      } );
      if( q.o['-all'] ) {
        return fromList( hits );
      }
      return hits.length ? hits[0] : ( q.o['-inline'] ? '' : -1 );
    }
   ,lmap: function ( a ) {
      var self = this;
      var out = [];
      toList( a[1].v ).forEach( function ( v ) {
        self.set( a[0].v, v );
        out.push( self.body( a[2] ) );
      } );
      return fromList( out );
    }
   ,join: function ( a ) { return toList( a[0].v ).join( a[1] ? a[1].v : ' ' ); }
   ,split: function ( a ) {
      var set = a[1] ? a[1].v : ' \t\n\r';
      var out = [''];
      if( set==='' ) {
        return fromList( a[0].v.split( '' ) );
      }
      a[0].v.split( '' ).forEach( function ( c ) {
        if( set.indexOf( c )>=0 ) {
          out.push( '' );
        } else {
          out[out.length-1] += c;
        }
      } );
      return a[0].v==='' ? '' : fromList( out );
    }
   ,'if': function ( a ) {
      var i = 0;
      while( i<a.length ) {
        if( this.test( a[i] ) ) {
          i += 1;
          return this.body( a[a[i].v==='then' ? i+1 : i] );
        }
        i += a[i+1]&&a[i+1].v==='then' ? 3 : 2;
        if( i>=a.length ) {
          return '';
        }
        if( a[i].v==='elseif' ) {
          i += 1;
        } else {
          return this.body( a[a[i].v==='else' ? i+1 : i] );
        }
      }
      return '';
    }
   ,'while': function ( a ) {
      while( this.test( a[0] ) ) {
        this.count += 1;
        if( this.round( a[1] ) ) {
          break;
        }
      }
    }
   ,'for': function ( a ) {
      for( this.body( a[0] ); this.test( a[1] ); this.body( a[2] ) ) {
        if( this.round( a[3] ) ) {
          break;
        }
      }
    }
   ,foreach: function ( a ) {
      var self = this;
      var pairs = [];
      var rounds = 0;
      var i;
      for( i=0; i+1<a.length; i+=2 ) {
        pairs.push( { n: toList( a[i].v ), l: toList( a[i+1].v ) } );
      }
      pairs.forEach( function ( p ) { rounds = Math.max( rounds, Math.ceil( p.l.length/p.n.length ) ); } );
      function bind( p ) {
        p.n.forEach( function ( n, k ) {
          var v = p.l[i*p.n.length+k];
          self.set( n, v===undefined ? '' : v );
        } );
      }
      for( i=0; i<rounds; i++ ) {
        pairs.forEach( bind );
        if( this.round( a[a.length-1] ) ) {
          break;
        }
      }
    }
   ,foreach_in_collection: function ( a ) {
      var self = this;
      toList( this.host.call( '_items', [a[1].v] )||'' ).some( function ( v ) {
        self.set( a[0].v, v );
        return self.round( a[2] );
      } );
    }
   ,'break': function () { throw new Stop( 'break', '' ); }
   ,'continue': function () { throw new Stop( 'continue', '' ); }
   ,'return': function ( a ) { throw new Stop( 'return', a.length ? a[a.length-1].v : '' ); }
   ,'switch': function ( a ) {
      var i = 0;
      var mode = '-exact';
      var value;
      var list;
      var k;
      var hit;
      var src;
      var c;
      while( /^-/.test( a[i].v ) ) {
        if( a[i].v==='--' ) {
          i += 1;
          break;
        }
        mode = a[i].v;
        i += 1;
      }
      value = a[i].v;
      list = a.slice( i+1 );
      if( list.length===1 ) {
        // the pairs stand in one braced word and keep their place in the text
        src = list[0].src||{ t: list[0].v, f: -1 };
        c = command( src.t.slice( 0, list[0].src ? list[0].b : src.t.length ).replace( /\n/g, ' ' ), list[0].src ? list[0].a : 0, list[0].src ? list[0].b : src.t.length );
        list = c.w.map( function ( w ) { return { v: src.t.slice( w.a, w.b ), src: w.k==='brace' ? src : null, a: w.a, b: w.b }; } );
      }
      for( k=0; k+1<list.length; k+=2 ) {
        hit = list[k].v==='default'&&k===list.length-2;
        hit = hit||( mode==='-glob' ? glob( list[k].v ).test( value ) : ( mode==='-regexp' ? regex( list[k].v, '' ).test( value ) : list[k].v===value ) );
        if( hit ) {
          while( list[k+1].v==='-'&&k+3<list.length ) {
            k += 2;
          }
          return this.body( list[k+1] );
        }
      }
      return '';
    }
   ,expr: function ( a ) { return show( this.calc( a ) ); }
   ,proc: function ( a ) {
      this.procs[a[0].v.replace( /^::/, '' )] = { args: toList( a[1].v ).map( function ( q ) { return toList( q ); } ), body: a[2] };
    }
   ,global: function ( a ) {
      var self = this;
      var top = this.frames[this.frames.length-1];
      a.forEach( function ( w ) {
        if( top.$link ) {
          top.$link[w.v] = [self.global, w.v];
        }
      } );
    }
   ,variable: function ( a ) {
      if( a[1] ) {
        this.global[a[0].v] = a[1].v;
      }
      CMD.global.call( this, a.slice( 0, 1 ) );
    }
   ,upvar: function ( a ) {
      var list = /^#?\d+$/.test( a[0].v ) ? a.slice( 1 ) : a;
      var top = this.frames[this.frames.length-1];
      var up = /^#/.test( a[0].v ) ? this.global : this.frames[Math.max( 0, this.frames.length-1-( list.length<a.length ? Number( a[0].v ) : 1 ) )];
      var i;
      for( i=0; i+1<list.length; i+=2 ) {
        if( top.$link ) {
          top.$link[list[i+1].v] = up.$link&&up.$link[list[i].v] ? up.$link[list[i].v] : [up, list[i].v];
        }
      }
    }
   ,uplevel: function ( a ) {
      var list = /^#?\d+$/.test( a[0].v ) ? a.slice( 1 ) : a;
      var saved = this.frames;
      this.frames = /^#/.test( a[0].v ) ? saved.slice( 0, 1 ) : saved.slice( 0, Math.max( 1, saved.length-1 ) );
      try {
        return CMD.eval.call( this, list );
      } finally {
        this.frames = saved;
      }
    }
   ,'eval': function ( a ) {
      var text;
      if( a.length===1 ) {
        return this.body( a[0] );
      }
      text = CMD.concat.call( this, a );
      return this.script( { t: text, f: -1 }, 0, text.length );
    }
   ,'catch': function ( a ) {
      var out = '';
      var code = 0;
      try {
        out = this.body( a[0] );
      } catch( err ) {
        if( err instanceof Stop ) {
          if( err.kind==='limit' ) {
            throw err;
          }
          code = { 'return': 2, 'break': 3, 'continue': 4 }[err.kind];
          out = err.value;
        } else {
          code = 1;
          out = err.message;
        }
      }
      if( a[1] ) {
        this.set( a[1].v, out );
      }
      return code;
    }
   ,error: function ( a ) { throw new Error( a[0].v ); }
   ,string: function ( a ) {
      if( !Object.prototype.hasOwnProperty.call( STRING, a[0].v ) ) {
        throw new Error( 'unknown subcommand "string '+a[0].v+'"' );
      }
      return STRING[a[0].v]( texts( a.slice( 1 ) ) );
    }
   ,format: function ( a ) { return format( texts( a ) ); }
   ,regexp: function ( a ) {
      var self = this;
      var q = options( texts( a ), ['-start'] );
      var re = regex( q.a[0], ( q.o['-nocase'] ? 'i' : '' )+( q.o['-all'] ? 'g' : '' ) );
      var all = q.o['-all'] ? q.a[1].match( re )||[] : [];
      var m = regex( q.a[0], q.o['-nocase'] ? 'i' : '' ).exec( q.a[1] );
      if( q.o['-inline'] ) {
        return fromList( q.o['-all'] ? all : Array.prototype.slice.call( m||[] ).map( function ( s ) { return s||''; } ) );
      }
      if( m ) {
        q.a.slice( 2 ).forEach( function ( n, i ) { self.set( n, m[i]||'' ); } );
      }
      return q.o['-all'] ? all.length : ( m ? 1 : 0 );
    }
   ,regsub: function ( a ) {
      var q = options( texts( a ), ['-start'] );
      var n = 0;
      var out = q.a[1].replace( regex( q.a[0], ( q.o['-nocase'] ? 'i' : '' )+( q.o['-all'] ? 'g' : '' ) ), function () {
        var m = arguments;
        n += 1;
        return q.a[2].replace( /\\(\d)|\\?&|\\\\/g, function ( s, d ) { return s==='\\\\' ? '\\' : ( s==='\\&' ? '&' : ( m[d||0]||'' ) ); } );
      } );
      if( q.a[3]===undefined ) {
        return out;
      }
      this.set( q.a[3], out );
      return n;
    }
   ,info: function ( a ) {
      var self = this;
      var f;
      var re;
      switch( a[0].v ) {
        case 'exists':
          f = this.frame( split( a[1].v )[0] );
          return this.look( a[1].v )!==undefined||typeof f[0][f[1]]==='object'&&split( a[1].v )[1]===null ? 1 : 0;
        case 'script': return this.reading.length ? this.files[this.reading[this.reading.length-1]].n : '';
        case 'level': return this.frames.length-1;
        case 'procs': case 'commands':
          re = glob( a[1] ? a[1].v : '*' );
          return fromList( Object.keys( this.procs ).concat( a[0].v==='procs' ? [] : Object.keys( CMD ).concat( this.host.names ? this.host.names() : [] ) ).filter( function ( n ) { return re.test( n ); } ) );
        case 'vars': case 'globals': case 'locals':
          re = glob( a[1] ? a[1].v : '*' );
          return fromList( Object.keys( a[0].v==='globals' ? this.global : self.frames[self.frames.length-1] ).filter( function ( n ) { return n!=='$link'&&re.test( n ); } ) );
        case 'tclversion': return '8.6';
        case 'patchlevel': return '8.6.0';
        case 'nameofexecutable': case 'hostname': return '';
        default: throw new Error( 'unknown subcommand "info '+a[0].v+'"' );
      }
    }
   ,array: function ( a ) {
      var self = this;
      var f = this.frame( a[1].v );
      var arr = f[0][f[1]]&&typeof f[0][f[1]]==='object' ? f[0][f[1]] : null;
      var re = glob( a[2] ? a[2].v : '*' );
      var keys = arr ? Object.keys( arr ) : [];
      switch( a[0].v ) {
        case 'set':
          if( !arr ) {
            f[0][f[1]] = Object.create( null );
          }
          toDict( a[2].v ).forEach( function ( q ) { self.set( a[1].v+'('+q[0]+')', q[1] ); } );
          return '';
        case 'get': return fromList( keys.filter( function ( k ) { return re.test( k ); } ).reduce( function ( all, k ) { return all.concat( [k, arr[k]] ); }, [] ) );
        case 'names': return fromList( keys.filter( function ( k ) { return re.test( k ); } ) );
        case 'size': return keys.length;
        case 'exists': return arr ? 1 : 0;
        case 'unset':
          keys.forEach( function ( k ) {
            if( re.test( k ) ) {
              delete arr[k];
            }
          } );
          return '';
        default: throw new Error( 'unknown subcommand "array '+a[0].v+'"' );
      }
    }
   ,dict: function ( a ) {
      var self = this;
      var t = texts( a.slice( 1 ) );
      var v;
      switch( a[0].v ) {
        case 'create': return fromDict( toDict( fromList( t ) ) );
        case 'get':
          v = dig( t[0], t.slice( 1 ) );
          if( v===undefined ) {
            throw new Error( 'key "'+t[t.length-1]+'" not known in dictionary' );
          }
          return v;
        case 'exists': return dig( t[0], t.slice( 1 ) )===undefined ? 0 : 1;
        case 'keys': return fromList( toDict( t[0] ).map( function ( q ) { return q[0]; } ).filter( function ( k ) { return glob( t[1]||'*' ).test( k ); } ) );
        case 'values': return fromList( toDict( t[0] ).map( function ( q ) { return q[1]; } ) );
        case 'size': return toDict( t[0] ).length;
        case 'set': return this.set( t[0], bury( this.look( t[0] )||'', t.slice( 1, -1 ), t[t.length-1] ) );
        case 'unset': return this.set( t[0], fromDict( toDict( this.look( t[0] )||'' ).filter( function ( q ) { return q[0]!==t[1]; } ) ) );
        case 'lappend':
          v = dig( this.look( t[0] )||'', [t[1]] );
          return this.set( t[0], bury( this.look( t[0] )||'', [t[1]], ( v ? v+' ' : '' )+fromList( t.slice( 2 ) ) ) );
        case 'for':
          toDict( t[1] ).some( function ( q ) {
            var names = toList( t[0] );
            self.set( names[0], q[0] );
            self.set( names[1], q[1] );
            return self.round( a[3] );
          } );
          return '';
        default: throw new Error( 'unknown subcommand "dict '+a[0].v+'"' );
      }
    }
   ,file: function ( a ) {
      var t = texts( a.slice( 1 ) );
      var s = t[0]||'';
      switch( a[0].v ) {
        case 'join': return t.reduce( function ( all, q ) { return all===''||q[0]==='/' ? q : all.replace( /\/$/, '' )+'/'+q; }, '' );
        case 'dirname': return s.indexOf( '/' )<0 ? '.' : s.replace( /\/[^/]*$/, '' )||'/';
        case 'tail': return s.replace( /^.*\//, '' );
        case 'rootname': return s.replace( /\.[^./]*$/, '' );
        case 'extension': return ( /\.[^./]*$/.exec( s )||[''] )[0];
        case 'normalize': case 'nativename': return s;
        case 'split': return fromList( s.split( '/' ).filter( Boolean ) );
        case 'exists': case 'isfile': case 'readable':
          return this.files.some( function ( f ) { return f.n===s||f.n.slice( -s.replace( /^(\.\.?\/)+/, '' ).length-1 )==='/'+s.replace( /^(\.\.?\/)+/, '' )||f.n===s.replace( /^(\.\.?\/)+/, '' ); } ) ? 1 : 0;
        case 'isdirectory': return 0;
        default: throw new Error( '"file '+a[0].v+'" is not possible here' );
      }
    }
   ,pwd: function () { return '.'; }
   ,glob: function ( a ) {
      var t = texts( a );
      var self = this;
      var dir = '';
      var tails = false;
      var out = [];
      while( /^-/.test( t[0]||'' ) ) {
        tails = tails||t[0]==='-tails';
        if( /^-(directory|dir|path|types)$/.test( t[0] ) ) {
          dir = t[0]==='-directory'||t[0]==='-dir' ? t[1] : dir;
          t.shift();
        }
        t.shift();
      }
      t.forEach( function ( p ) {
        var path = dir ? dir+'/'+p : p;
        var near = self.near( path );
        var far = path.split( '/' ).filter( function ( s ) { return s&&s!=='.'&&s!=='..'; } );
        function fits( parts, whole ) {
          return self.files.map( function ( f ) { return f.n; } ).filter( function ( n ) {
            var have = n.split( '/' );
            var at = have.length-parts.length;
            return at>=0&&( !whole||at===0 )&&parts.every( function ( q, k ) { return glob( q ).test( have[at+k] ); } );
          } );
        }
        var hits = near ? fits( near, true ) : [];
        out = out.concat( ( hits.length ? hits : fits( far, false ) ).sort() );
      } );
      return fromList( out.filter( function ( n, i ) { return out.indexOf( n )===i; } ).map( function ( n ) { return tails ? n.split( '/' ).pop() : n; } ) );
    }
   ,source: function ( a ) {
      var name = texts( a ).filter( function ( s ) { return s[0]!=='-'&&s!=='utf-8'; } ).pop()||'';
      if( !this.include( name ) ) {
        throw new Error( 'file not available: '+name );
      }
    }
   ,namespace: function ( a ) { return a[0].v==='eval' ? this.body( a[2] ) : ''; }
   ,'package': function () { return ''; }
   ,puts: function () { return ''; }
   ,echo: function () { return ''; }
   ,after: function () { return ''; }
   ,update: function () { return ''; }
   ,exit: function () { throw new Stop( 'return', '' ); }
  };

  /** Names of files as short as they are different:
      'a/upf/x.upf', 'b/upf/x.upf', 'b/y.upf' -> 'a/upf/x.upf', 'b/upf/x.upf', 'y.upf' */
  function tails( names ) {
    var all = names.map( function ( n ) { return { p: n.split( '/' ), k: 1 }; } );
    var again = true;
    var count;
    function tail( q ) {
      return q.p.slice( -q.k ).join( '/' );
    }
    function grow( q ) {
      if( count[tail( q )]>1&&q.k<q.p.length ) {
        q.k += 1;
        again = true;
      }
    }
    while( again ) {
      again = false;
      count = Object.create( null );
      all.forEach( function ( q ) { count[tail( q )] = ( count[tail( q )]||0 )+1; } );
      all.forEach( grow );
    }
    return all.map( tail );
  }

  /** Environment variables that name a folder in a text: {name: name}. For
      files that come without their environment, where the rest of the path
      tells which file is meant. */
  function folders( text ) {
    var out = {};
    ( text.match( /\benv\(\w+\)\}?(?=\/)/g )||[] ).forEach( function ( q ) {
      var name = /\((\w+)\)/.exec( q )[1];
      out[name] = name;
    } );
    return out;
  }

  /** Numbers of the files that another one reads: they are no start of their
      own. reads: commands that read a file, the others do nothing here. */
  function inner( files, reads ) {
    var out = {};
    files.forEach( function ( f, k ) {
      var T = new Interp( files, { call: function ( name, args ) {
        var free = args.filter( function ( q ) { return q[0]!=='-'; } );
        var word = args.filter( function ( q, i ) { return q[0]!=='-'&&!/^-(?!hide_globals)/.test( args[i-1]||'' ); } )[0]||free.pop();
        if( reads.test( name )&&word ) {
          T.include( word );
        }
        return '';
      } } );
      try {
        T.file( k );
      } catch( err ) {
        // an endless loop: what was found until then counts
        T.used[k] = 1;
      }
      Object.keys( T.used ).forEach( function ( i ) { out[i] = out[i]||Number( i )!==k; } );
    } );
    return Object.keys( out ).filter( function ( i ) { return out[i]; } ).map( Number );
  }

  return { Interp: Interp, inner: inner, folders: folders, tails: tails, toList: toList, fromList: fromList, glob: glob, number: number, show: show, command: command, CMD: CMD };
}() );
if( typeof module!=='undefined' ) {
  module.exports = RT;
}
